import asyncio
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4

import httpx
import jwt
import psycopg
from fastapi import Depends, FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.exceptions import PyJWKClientConnectionError
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from .agents import (
    confirm_handover,
    decide_claim,
    issue_handover_token,
    start_verification_claim,
    submit_verification_answers,
)
from .config import Settings
from .media import create_signed_photo_url, sanitize_image, upload_private_photo
from .worker import drain_ready_jobs, run_worker_loop


class Profile(BaseModel):
    id: UUID
    campus_id: UUID
    display_name: str
    role: Literal["user", "admin"]
    locale: str


class Report(BaseModel):
    id: UUID
    name: str
    kind: Literal["lost", "found"]
    status: Literal["draft", "open", "invalid", "cancelled", "recovered"]
    revision: int


class ReportPage(BaseModel):
    items: list[Report]
    next_cursor: UUID | None


class CreateReportRequest(BaseModel):
    kind: Literal["lost", "found"]
    name: str = Field(min_length=1, max_length=100)
    category: str = Field(default="Other", min_length=1, max_length=40)
    zone: str = Field(default="North Library", min_length=1, max_length=80)
    summary: str = Field(min_length=1, max_length=1500)
    attributes: str = Field(default="", max_length=200)
    event_time: datetime
    private_detail: str = Field(default="", max_length=500)
    submit: bool = False


class AnswerItem(BaseModel):
    question_id: str = Field(min_length=1, max_length=32)
    text: str = Field(min_length=1, max_length=500)


class SubmitAnswersRequest(BaseModel):
    answers: list[AnswerItem] = Field(min_length=1, max_length=5)


class AdminDecisionRequest(BaseModel):
    decision: Literal["approve", "reject", "request_proof"]
    reason: str = Field(min_length=1, max_length=400)
    collection_point: str = Field(default="North Library service counter", max_length=120)
    pickup_window: str = Field(default="Next 24 hours · 09:00-18:00 campus time", max_length=120)


class ConfirmHandoverRequest(BaseModel):
    token: str = Field(min_length=4, max_length=128)


bearer = HTTPBearer(auto_error=False)
report_fields = "id,name,kind,status,revision"


def create_app(settings: Settings | None = None, *, transport=None, signing_keys=None):
    cfg = settings or Settings.load()
    issuer = cfg.url + "/auth/v1"
    keys = signing_keys or jwt.PyJWKClient(issuer + "/.well-known/jwks.json", lifespan=300, timeout=5)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        stop_event = asyncio.Event()
        wake_event = asyncio.Event()
        app.state.worker_wake = wake_event
        worker_task = None
        if cfg.db_ready and transport is None and not cfg.serverless:
            worker_task = asyncio.create_task(run_worker_loop(cfg, stop_event, wake_event))
        async with httpx.AsyncClient(
            base_url=cfg.url,
            headers={"apikey": cfg.publishable},
            timeout=8,
            transport=transport,
        ) as client:
            app.state.client = client
            try:
                yield
            finally:
                stop_event.set()
                if worker_task is not None:
                    worker_task.cancel()
                    try:
                        await worker_task
                    except asyncio.CancelledError:
                        pass

    app = FastAPI(title="RECLAIM", version="0.4", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.allowed_origins,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.exception_handler(HTTPException)
    async def error(request, exc):
        return JSONResponse(
            {
                "code": {401: "invalid_session", 403: "forbidden", 404: "not_found", 409: "conflict", 413: "payload_too_large", 415: "unsupported_media_type", 503: "unavailable"}.get(exc.status_code, "error"),
                "message": exc.detail,
                "request_id": str(uuid4()),
            },
            status_code=exc.status_code,
            headers={"Cache-Control": "no-store", **(exc.headers or {})},
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc: RequestValidationError):
        fields = [
            {
                "field": ".".join(str(part) for part in err.get("loc", []) if part != "query"),
                "message": err.get("msg", "Invalid value"),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            {
                "code": "validation_error",
                "message": "Invalid request parameters",
                "request_id": str(uuid4()),
                "field_errors": fields,
            },
            status_code=422,
            headers={"Cache-Control": "no-store"},
        )

    @app.middleware("http")
    async def cache_control(request: Request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    async def principal(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
        try:
            if not credentials:
                raise ValueError()
            token = credentials.credentials
            header = jwt.get_unverified_header(token)
            if header.get("alg") not in ("RS256", "ES256") or not isinstance(header.get("kid"), str):
                raise ValueError()
            key = await run_in_threadpool(keys.get_signing_key_from_jwt, token)
            claims = jwt.decode(
                token,
                key.key,
                algorithms=[key.algorithm_name],
                audience="authenticated",
                issuer=issuer,
                options={"require": ["sub", "exp", "iat", "aud", "iss", "role"]},
            )
            if claims["role"] != "authenticated":
                raise ValueError()
            return str(UUID(claims["sub"])), token
        except PyJWKClientConnectionError:
            raise HTTPException(503, "Identity service unavailable") from None
        except (jwt.PyJWTError, ValueError, TypeError):
            raise HTTPException(401, "Valid authentication required", headers={"WWW-Authenticate": "Bearer"}) from None

    async def rows(table, token, params):
        try:
            response = await app.state.client.get(
                "/rest/v1/" + table,
                params=params,
                headers={"Authorization": "Bearer " + token},
            )
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 401:
                raise HTTPException(401, "Session expired") from None
            raise HTTPException(503, "Database service unavailable") from None
        except (httpx.HTTPError, ValueError):
            raise HTTPException(503, "Database service unavailable") from None

    async def member(identity=Depends(principal)):
        subject, token = identity
        data = await rows("reclaim_profiles", token, {"select": "id,campus_id,role,display_name,locale", "id": "eq." + subject})
        if not data:
            raise HTTPException(403, "Campus enrollment required")
        return Profile.model_validate(data[0]), token

    def require_db():
        if not cfg.db_ready:
            raise HTTPException(503, "Backend database connection is not configured.")
        return psycopg.connect(cfg.database_url, sslmode="require", connect_timeout=10)

    def require_admin(profile: Profile):
        if profile.role != "admin":
            raise HTTPException(403, "Staff access required")

    @app.get("/v1/health/live")
    def live():
        return {"status": "live"}

    @app.get("/v1/health/ready")
    async def ready():
        try:
            response = await app.state.client.get("/auth/v1/health")
            response.raise_for_status()
        except httpx.HTTPError:
            raise HTTPException(503, "Hosted service unavailable") from None
        return {
            "status": "ready",
            "scope": "auth",
            "db_ready": cfg.db_ready,
            "storage_ready": cfg.storage_ready,
            "ai_mode": "gemini" if cfg.gemini_ready else "deterministic_fallback",
            "serverless": cfg.serverless,
        }

    @app.get("/v1/me", response_model=Profile)
    async def me(actor=Depends(member)):
        return actor[0]

    @app.get("/v1/workspace")
    async def workspace_snapshot(actor=Depends(member)):
        profile, _ = actor

        def _load():
            with require_db() as db:
                reports_rows = db.execute(
                    "select r.id, r.name, r.kind, r.category, r.zone, r.summary, r.attributes, "
                    "       r.event_time, r.status, r.investigation_stage, r.revision, "
                    "       coalesce((select array_agg(p.id order by p.created_at) from reclaim_internal.report_photos p where p.report_id = r.id and p.state = 'accepted'), '{}') as photo_ids "
                    "from public.reclaim_reports r "
                    "where r.campus_id = %s and r.author_id = %s "
                    "order by r.created_at desc limit 50",
                    (profile.campus_id, profile.id),
                ).fetchall()

                matches_rows = db.execute(
                    "select m.id, m.lost_report_id, m.found_report_id, m.semantic_score, m.visual_score, "
                    "       m.physical_score, m.location_score, m.time_score, m.total_score, m.coverage, "
                    "       m.contradiction, m.explanation, m.status, "
                    "       lr.name, lr.zone, lr.event_time, lr.author_id, "
                    "       fr.name, fr.zone, fr.event_time, fr.attributes, fr.author_id, "
                    "       (select p.id from reclaim_internal.report_photos p where p.report_id = fr.id and p.state = 'accepted' order by p.created_at asc limit 1) as found_photo_id, "
                    "       c.id as claim_id, c.status as claim_status, h.id as handover_id, h.status as handover_status "
                    "from reclaim_internal.matches m "
                    "join public.reclaim_reports lr on lr.id = m.lost_report_id "
                    "join public.reclaim_reports fr on fr.id = m.found_report_id "
                    "left join reclaim_internal.claims c on c.match_id = m.id and c.claimant_id = lr.author_id "
                    "left join reclaim_internal.handovers h on h.claim_id = c.id "
                    "where m.campus_id = %s and (lr.author_id = %s or fr.author_id = %s) and m.status in ('invited', 'archived') "
                    "order by m.updated_at desc limit 30",
                    (profile.campus_id, profile.id, profile.id),
                ).fetchall()

                events_rows = db.execute(
                    "select e.report_id, e.agent, e.summary, e.outcome, e.status, e.created_at "
                    "from reclaim_internal.audit_events e "
                    "join public.reclaim_reports r on r.id = e.report_id "
                    "where r.campus_id = %s and r.author_id = %s "
                    "order by e.created_at desc limit 30",
                    (profile.campus_id, profile.id),
                ).fetchall()

                notice_rows = db.execute(
                    "select id, kind, title, target, read_at, created_at "
                    "from reclaim_internal.notifications "
                    "where campus_id = %s and recipient_id = %s "
                    "order by created_at desc limit 30",
                    (profile.campus_id, profile.id),
                ).fetchall()

                return {
                    "profile": profile.model_dump(mode="json"),
                    "ai_mode": "gemini" if cfg.gemini_ready else "deterministic_fallback",
                    "reports": [
                        {
                            "id": str(r[0]),
                            "name": r[1],
                            "kind": r[2],
                            "category": r[3],
                            "zone": r[4],
                            "summary": r[5],
                            "attributes": r[6],
                            "time": r[7].isoformat(),
                            "status": r[8],
                            "stage": r[9],
                            "revision": r[10],
                            "photo_ids": [str(pid) for pid in (r[11] or [])],
                        }
                        for r in reports_rows
                    ],
                    "matches": [
                        {
                            "id": str(m[0]),
                            "lost_report_id": str(m[1]),
                            "found_report_id": str(m[2]),
                            "components": [m[3], m[4], m[5], m[6], m[7]],
                            "score": round(float(m[8]) * 100),
                            "coverage": round(float(m[9]) * 100),
                            "contradiction": m[10],
                            "explanation": m[11],
                            "status": m[12],
                            "lost_name": m[13],
                            "found_name": m[17],
                            "found_zone": m[18],
                            "found_time": m[19].isoformat(),
                            "found_attributes": m[20],
                            "found_photo_id": str(m[22]) if m[22] else None,
                            "is_lost_owner": m[16] == profile.id,
                            "claim_id": str(m[23]) if m[23] else None,
                            "claim_status": m[24],
                            "handover_id": str(m[25]) if m[25] else None,
                            "handover_status": m[26],
                        }
                        for m in matches_rows
                    ],
                    "events": [
                        {
                            "case_id": str(ev[0]),
                            "agent": ev[1],
                            "summary": ev[2],
                            "outcome": ev[3],
                            "status": ev[4],
                            "time": ev[5].isoformat(),
                        }
                        for ev in events_rows
                    ],
                    "notices": [
                        {
                            "id": str(n[0]),
                            "kind": n[1],
                            "title": n[2],
                            "target": n[3],
                            "read": n[4] is not None,
                            "time": n[5].isoformat(),
                        }
                        for n in notice_rows
                    ],
                }

        return await run_in_threadpool(_load)

    @app.get("/v1/reports", response_model=ReportPage)
    async def reports(limit: Annotated[int, Query(ge=1, le=50)] = 20, cursor: UUID | None = None, actor=Depends(member)):
        profile, token = actor
        params = {"select": report_fields, "campus_id": "eq." + str(profile.campus_id), "author_id": "eq." + str(profile.id), "order": "id.asc", "limit": str(limit + 1)}
        if cursor:
            params["id"] = "gt." + str(cursor)
        data = await rows("reclaim_reports", token, params)
        return ReportPage(items=data[:limit], next_cursor=data[limit - 1]["id"] if len(data) > limit else None)

    @app.post("/v1/reports", status_code=201)
    async def create_report(body: CreateReportRequest, actor=Depends(member)):
        profile, _ = actor
        if body.submit and body.kind == "found":
            raise HTTPException(422, "Found reports require an uploaded photo before submission.")

        def _create():
            with require_db() as db:
                with db.transaction():
                    initial_status = "open" if body.submit else "draft"
                    stage = "queued"
                    report_id = db.execute(
                        "insert into public.reclaim_reports("
                        "campus_id, author_id, kind, name, category, zone, summary, attributes, event_time, status, investigation_stage"
                        ") values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) returning id",
                        (
                            profile.campus_id,
                            profile.id,
                            body.kind,
                            body.name.strip(),
                            body.category.strip(),
                            body.zone.strip(),
                            body.summary.strip(),
                            body.attributes.strip(),
                            body.event_time,
                            initial_status,
                            stage,
                        ),
                    ).fetchone()[0]

                    if body.private_detail.strip():
                        db.execute(
                            "insert into reclaim_internal.private_evidence(report_id, detail) values (%s, %s)",
                            (report_id, body.private_detail.strip()),
                        )

                    if body.submit:
                        db.execute(
                            "insert into reclaim_internal.workflow_jobs(report_id, task, source_revision, state) "
                            "values (%s, 'intelligence', 1, 'ready')",
                            (report_id,),
                        )
                        db.execute(
                            "insert into reclaim_internal.audit_events(campus_id, report_id, agent, action, summary, outcome, status) "
                            "values (%s, %s, 'System', 'report_submitted', 'Report submitted for autonomous investigation', 'Queued for Intelligence agent', 'done')",
                            (profile.campus_id, report_id),
                        )
                    return {"id": str(report_id), "status": initial_status, "revision": 1}

        res = await run_in_threadpool(_create)
        if body.submit:
            if cfg.serverless and cfg.db_ready:
                await run_in_threadpool(drain_ready_jobs, cfg, 4, True)
            elif hasattr(app.state, "worker_wake"):
                app.state.worker_wake.set()
        return res

    @app.post("/v1/reports/{report_id}/photos", status_code=201)
    async def upload_photo(report_id: UUID, file: UploadFile = File(...), actor=Depends(member)):
        profile, _ = actor
        raw = await file.read()
        if len(raw) > 8 * 1024 * 1024:
            raise HTTPException(413, "Image exceeds 8 MiB limit.")
        try:
            clean_bytes, mime, width, height = await run_in_threadpool(sanitize_image, raw)
        except ValueError as exc:
            raise HTTPException(415, str(exc)) from None

        def _check_owner():
            with require_db() as db:
                row = db.execute(
                    "select author_id, campus_id, revision, "
                    "       (select count(*) from reclaim_internal.report_photos where report_id = %s) "
                    "from public.reclaim_reports where id = %s and campus_id = %s",
                    (report_id, report_id, profile.campus_id),
                ).fetchone()
                if not row or row[0] != profile.id:
                    raise HTTPException(404, "Report unavailable")
                if row[3] >= 3:
                    raise HTTPException(409, "Maximum of 3 photos per report reached.")
                return row[2]

        revision = await run_in_threadpool(_check_owner)
        try:
            object_key = await upload_private_photo(cfg, profile.campus_id, report_id, clean_bytes, mime)
        except RuntimeError as exc:
            raise HTTPException(503, str(exc)) from None
        except httpx.HTTPError:
            raise HTTPException(503, "Storage upload failed.") from None

        def _record():
            with require_db() as db:
                with db.transaction():
                    pid = db.execute(
                        "insert into reclaim_internal.report_photos("
                        "report_id, campus_id, object_key, mime_type, byte_size, width, height, state, revision"
                        ") values (%s,%s,%s,%s,%s,%s,%s,'accepted',%s) returning id",
                        (report_id, profile.campus_id, object_key, mime, len(clean_bytes), width, height, revision),
                    ).fetchone()[0]
                    return {"id": str(pid), "mime_type": mime, "width": width, "height": height, "state": "accepted"}

        return await run_in_threadpool(_record)

    @app.post("/v1/reports/{report_id}/submit", status_code=202)
    async def submit_report(report_id: UUID, actor=Depends(member)):
        profile, _ = actor

        def _submit():
            with require_db() as db:
                with db.transaction():
                    row = db.execute(
                        "select author_id, kind, status, revision, "
                        "       (select count(*) from reclaim_internal.report_photos where report_id = %s and state = 'accepted') "
                        "from public.reclaim_reports where id = %s and campus_id = %s for update",
                        (report_id, report_id, profile.campus_id),
                    ).fetchone()
                    if not row or row[0] != profile.id:
                        raise HTTPException(404, "Report unavailable")
                    _, kind, status, revision, photo_count = row
                    if status not in ("draft", "open"):
                        raise HTTPException(409, "Report cannot be submitted in its current state.")
                    if kind == "found" and photo_count < 1:
                        raise HTTPException(422, "Found reports require at least one accepted JPEG or PNG photo.")

                    db.execute(
                        "update public.reclaim_reports set status = 'open', investigation_stage = 'queued' where id = %s",
                        (report_id,),
                    )
                    db.execute(
                        "insert into reclaim_internal.workflow_jobs(report_id, task, source_revision, state) "
                        "values (%s, 'intelligence', %s, 'ready') "
                        "on conflict (task, report_id, source_revision) do update set state = 'ready', run_after = now()",
                        (report_id, revision),
                    )
                    db.execute(
                        "insert into reclaim_internal.audit_events(campus_id, report_id, agent, action, summary, outcome, status) "
                        "values (%s, %s, 'System', 'report_submitted', 'Report submitted for autonomous investigation', 'Queued for Intelligence agent', 'done')",
                        (profile.campus_id, report_id),
                    )
                    return {"id": str(report_id), "status": "open", "stage": "queued"}

        res = await run_in_threadpool(_submit)
        if cfg.serverless and cfg.db_ready:
            await run_in_threadpool(drain_ready_jobs, cfg, 4, True)
        elif hasattr(app.state, "worker_wake"):
            app.state.worker_wake.set()
        return res

    @app.get("/v1/reports/{report_id}", response_model=Report)
    async def detail(report_id: UUID, actor=Depends(member)):
        profile, token = actor
        params = {"select": report_fields, "id": "eq." + str(report_id), "campus_id": "eq." + str(profile.campus_id)}
        if profile.role == "admin":
            params["or"] = f"(author_id.eq.{profile.id},reviewer_id.eq.{profile.id})"
        else:
            params["author_id"] = "eq." + str(profile.id)
        data = await rows("reclaim_reports", token, params)
        if not data:
            raise HTTPException(404, "Report unavailable")
        return data[0]

    @app.get("/v1/investigations/{report_id}")
    async def investigation_detail(report_id: UUID, actor=Depends(member)):
        profile, _ = actor

        def _maybe_catchup():
            if not (cfg.serverless and cfg.db_ready):
                return
            with require_db() as db:
                row = db.execute(
                    "select author_id, investigation_stage from public.reclaim_reports where id = %s and campus_id = %s",
                    (report_id, profile.campus_id),
                ).fetchone()
                if row and (row[0] == profile.id or profile.role == "admin") and row[1] in ("queued", "extracting", "retrieving", "evaluating"):
                    drain_ready_jobs(cfg, max_jobs=2, recover_leases=True)

        await run_in_threadpool(_maybe_catchup)

        def _load():
            with require_db() as db:
                row = db.execute(
                    "select id, campus_id, author_id, reviewer_id, kind, name, category, zone, summary, attributes, event_time, status, investigation_stage, revision "
                    "from public.reclaim_reports where id = %s and campus_id = %s",
                    (report_id, profile.campus_id),
                ).fetchone()
                if not row:
                    raise HTTPException(404, "Investigation unavailable")
                _, _, author_id, _reviewer_id, kind, name, category, zone, summary, attributes, event_time, status, stage, revision = row
                if author_id != profile.id and profile.role != "admin":
                    raise HTTPException(404, "Investigation unavailable")

                photos = db.execute(
                    "select id, mime_type, width, height, state from reclaim_internal.report_photos "
                    "where report_id = %s order by created_at asc",
                    (report_id,),
                ).fetchall()
                obs = db.execute(
                    "select field, value, confidence, provenance from reclaim_internal.evidence_observations "
                    "where report_id = %s and source_revision = %s and visibility = 'public' order by created_at asc",
                    (report_id, revision),
                ).fetchall()
                events = db.execute(
                    "select agent, summary, outcome, status, created_at from reclaim_internal.audit_events "
                    "where report_id = %s order by created_at asc",
                    (report_id,),
                ).fetchall()
                matches = db.execute(
                    "select m.id, lr.name, fr.name, m.total_score, m.coverage, m.status, c.id, c.status "
                    "from reclaim_internal.matches m "
                    "join public.reclaim_reports lr on lr.id = m.lost_report_id "
                    "join public.reclaim_reports fr on fr.id = m.found_report_id "
                    "left join reclaim_internal.claims c on c.match_id = m.id and c.claimant_id = lr.author_id "
                    "where (m.lost_report_id = %s or m.found_report_id = %s) and m.status in ('invited', 'archived') "
                    "order by m.total_score desc",
                    (report_id, report_id),
                ).fetchall()
                return {
                    "report": {
                        "id": str(report_id),
                        "kind": kind,
                        "name": name,
                        "category": category,
                        "zone": zone,
                        "summary": summary,
                        "attributes": attributes,
                        "time": event_time.isoformat(),
                        "status": status,
                        "stage": stage,
                        "revision": revision,
                        "is_owner": author_id == profile.id,
                    },
                    "photos": [
                        {"id": str(p[0]), "mime_type": p[1], "width": p[2], "height": p[3], "state": p[4]}
                        for p in photos
                    ],
                    "observations": [
                        {"field": o[0], "value": o[1], "confidence": o[2], "provenance": o[3]}
                        for o in obs
                    ],
                    "events": [
                        {"agent": e[0], "summary": e[1], "outcome": e[2], "status": e[3], "time": e[4].isoformat()}
                        for e in events
                    ],
                    "matches": [
                        {
                            "id": str(m[0]),
                            "name": m[2] if kind == "lost" else m[1],
                            "score": round(float(m[3]) * 100),
                            "coverage": round(float(m[4]) * 100),
                            "status": m[5],
                            "claim_id": str(m[6]) if m[6] else None,
                            "claim_status": m[7],
                        }
                        for m in matches
                    ],
                }

        return await run_in_threadpool(_load)

    @app.get("/v1/photos/{photo_id}/access")
    async def photo_access(photo_id: UUID, actor=Depends(member)):
        profile, _ = actor

        def _authorize():
            with require_db() as db:
                row = db.execute(
                    "select p.object_key, p.report_id, r.author_id, r.kind "
                    "from reclaim_internal.report_photos p "
                    "join public.reclaim_reports r on r.id = p.report_id "
                    "where p.id = %s and p.campus_id = %s and p.state = 'accepted'",
                    (photo_id, profile.campus_id),
                ).fetchone()
                if not row:
                    raise HTTPException(404, "Photo unavailable")
                object_key, rid, author_id, kind = row
                if author_id == profile.id or profile.role == "admin":
                    return object_key
                if kind == "found":
                    invited = db.execute(
                        "select exists("
                        "  select 1 from reclaim_internal.matches m "
                        "  join public.reclaim_reports lr on lr.id = m.lost_report_id "
                        "  where m.found_report_id = %s and lr.author_id = %s and m.status in ('invited', 'archived')"
                        ")",
                        (rid, profile.id),
                    ).fetchone()[0]
                    if invited:
                        return object_key
                raise HTTPException(404, "Photo unavailable")

        object_key = await run_in_threadpool(_authorize)
        try:
            url = await create_signed_photo_url(cfg, object_key, expires_in=60)
        except Exception:
            raise HTTPException(503, "Unable to sign media URL.") from None
        return {"url": url, "expires_in": 60}

    @app.get("/v1/matches/{match_id}")
    async def match_detail(match_id: UUID, actor=Depends(member)):
        profile, _ = actor

        def _load():
            with require_db() as db:
                row = db.execute(
                    "select m.id, m.semantic_score, m.visual_score, m.physical_score, m.location_score, m.time_score, "
                    "       m.total_score, m.coverage, m.contradiction, m.explanation, m.status, "
                    "       lr.id, lr.name, lr.zone, lr.event_time, lr.attributes, lr.author_id, "
                    "       fr.id, fr.name, fr.zone, fr.event_time, fr.attributes, fr.author_id, "
                    "       (select p.id from reclaim_internal.report_photos p where p.report_id = lr.id and p.state = 'accepted' order by p.created_at asc limit 1), "
                    "       (select p.id from reclaim_internal.report_photos p where p.report_id = fr.id and p.state = 'accepted' order by p.created_at asc limit 1), "
                    "       c.id, c.status, h.id, h.status "
                    "from reclaim_internal.matches m "
                    "join public.reclaim_reports lr on lr.id = m.lost_report_id "
                    "join public.reclaim_reports fr on fr.id = m.found_report_id "
                    "left join reclaim_internal.claims c on c.match_id = m.id and c.claimant_id = lr.author_id "
                    "left join reclaim_internal.handovers h on h.claim_id = c.id "
                    "where m.id = %s and m.campus_id = %s",
                    (match_id, profile.campus_id),
                ).fetchone()
                if not row:
                    raise HTTPException(404, "Match unavailable")
                if profile.id not in (row[16], row[22]) and profile.role != "admin":
                    raise HTTPException(404, "Match unavailable")
                return {
                    "id": str(row[0]),
                    "components": [row[1], row[2], row[3], row[4], row[5]],
                    "score": round(float(row[6]) * 100),
                    "coverage": round(float(row[7]) * 100),
                    "contradiction": row[8],
                    "explanation": row[9],
                    "status": row[10],
                    "can_claim": row[16] == profile.id and row[10] == "invited",
                    "lost": {
                        "id": str(row[11]),
                        "name": row[12],
                        "zone": row[13],
                        "time": row[14].isoformat(),
                        "attributes": row[15],
                        "photo_id": str(row[23]) if row[23] else None,
                    },
                    "found": {
                        "id": str(row[17]),
                        "name": row[18],
                        "zone": row[19],
                        "time": row[20].isoformat(),
                        "attributes": row[21],
                        "photo_id": str(row[24]) if row[24] else None,
                    },
                    "claim_id": str(row[25]) if row[25] else None,
                    "claim_status": row[26],
                    "handover_id": str(row[27]) if row[27] else None,
                    "handover_status": row[28],
                }

        return await run_in_threadpool(_load)

    @app.post("/v1/matches/{match_id}/claims", status_code=201)
    async def create_claim(match_id: UUID, actor=Depends(member)):
        profile, _ = actor

        def _create():
            with require_db() as db:
                with db.transaction():
                    try:
                        claim_id = start_verification_claim(
                            db, cfg, match_id=match_id, claimant_id=profile.id, campus_id=profile.campus_id
                        )
                        return {"id": str(claim_id)}
                    except KeyError:
                        raise HTTPException(404, "Match unavailable") from None
                    except PermissionError as exc:
                        raise HTTPException(409, str(exc)) from None

        res = await run_in_threadpool(_create)
        if body.submit:
            if cfg.serverless and cfg.db_ready:
                await run_in_threadpool(drain_ready_jobs, cfg, 4, True)
            elif hasattr(app.state, "worker_wake"):
                app.state.worker_wake.set()
        return res

    @app.get("/v1/claims/{claim_id}")
    async def get_claim(claim_id: UUID, actor=Depends(member)):
        profile, _ = actor

        def _load():
            with require_db() as db:
                row = db.execute(
                    "select c.id, c.match_id, c.claimant_id, c.status, c.questions, c.decision_reason, "
                    "       lr.name, h.id, h.status "
                    "from reclaim_internal.claims c "
                    "join reclaim_internal.matches m on m.id = c.match_id "
                    "join public.reclaim_reports lr on lr.id = m.lost_report_id "
                    "left join reclaim_internal.handovers h on h.claim_id = c.id "
                    "where c.id = %s and c.campus_id = %s",
                    (claim_id, profile.campus_id),
                ).fetchone()
                if not row:
                    raise HTTPException(404, "Claim unavailable")
                if row[2] != profile.id and profile.role != "admin":
                    raise HTTPException(404, "Claim unavailable")
                return {
                    "id": str(row[0]),
                    "match_id": str(row[1]),
                    "status": row[3],
                    "questions": row[4] if row[3] in ("answering", "needs_evidence") else [],
                    "item_name": row[6],
                    "decision_note": "The available evidence did not establish ownership." if row[3] == "rejected" else row[5],
                    "handover_id": str(row[7]) if row[7] else None,
                    "handover_status": row[8],
                }

        return await run_in_threadpool(_load)

    @app.post("/v1/claims/{claim_id}/answers", status_code=202)
    async def submit_answers(claim_id: UUID, body: SubmitAnswersRequest, actor=Depends(member)):
        profile, _ = actor

        def _submit():
            with require_db() as db:
                with db.transaction():
                    try:
                        status = submit_verification_answers(
                            db,
                            cfg,
                            claim_id=claim_id,
                            claimant_id=profile.id,
                            campus_id=profile.campus_id,
                            answers=[a.model_dump() for a in body.answers],
                        )
                        return {"id": str(claim_id), "status": status}
                    except KeyError:
                        raise HTTPException(404, "Claim unavailable") from None
                    except ValueError as exc:
                        raise HTTPException(409, str(exc)) from None

        res = await run_in_threadpool(_submit)
        if cfg.serverless and cfg.db_ready:
            await run_in_threadpool(drain_ready_jobs, cfg, 4, True)
        elif hasattr(app.state, "worker_wake"):
            app.state.worker_wake.set()
        return res

    @app.patch("/v1/notifications/{notification_id}")
    async def mark_notification_read(notification_id: UUID, actor=Depends(member)):
        profile, _ = actor

        def _mark():
            with require_db() as db:
                with db.transaction():
                    row = db.execute(
                        "update reclaim_internal.notifications set read_at = coalesce(read_at, now()) "
                        "where id = %s and recipient_id = %s and campus_id = %s returning id, read_at",
                        (notification_id, profile.id, profile.campus_id),
                    ).fetchone()
                    if not row:
                        raise HTTPException(404, "Notification unavailable")
                    return {"id": str(row[0]), "read": True}

        return await run_in_threadpool(_mark)

    @app.get("/v1/handovers/{handover_id}")
    async def get_handover(handover_id: UUID, actor=Depends(member)):
        profile, _ = actor

        def _load():
            with require_db() as db:
                row = db.execute(
                    "select h.id, h.claim_id, h.collection_point, h.pickup_window, h.status, h.receipt_id, h.confirmed_at, "
                    "       c.claimant_id, lr.name, lr.author_id, fr.author_id "
                    "from reclaim_internal.handovers h "
                    "join reclaim_internal.claims c on c.id = h.claim_id "
                    "join reclaim_internal.matches m on m.id = c.match_id "
                    "join public.reclaim_reports lr on lr.id = m.lost_report_id "
                    "join public.reclaim_reports fr on fr.id = m.found_report_id "
                    "where h.id = %s and h.campus_id = %s",
                    (handover_id, profile.campus_id),
                ).fetchone()
                if not row:
                    raise HTTPException(404, "Handover unavailable")
                if profile.id not in (row[7], row[9], row[10]) and profile.role != "admin":
                    raise HTTPException(404, "Handover unavailable")
                return {
                    "id": str(row[0]),
                    "claim_id": str(row[1]),
                    "collection_point": row[2],
                    "pickup_window": row[3],
                    "status": row[4],
                    "receipt_id": str(row[5]) if row[5] else None,
                    "confirmed_at": row[6].isoformat() if row[6] else None,
                    "item_name": row[8],
                    "can_reveal_token": row[7] == profile.id and row[4] == "scheduled",
                }

        return await run_in_threadpool(_load)

    @app.post("/v1/handovers/{handover_id}/token")
    async def reveal_handover_token(handover_id: UUID, actor=Depends(member)):
        profile, _ = actor

        def _issue():
            with require_db() as db:
                with db.transaction():
                    try:
                        token = issue_handover_token(
                            db, cfg, handover_id=handover_id, actor_id=profile.id, campus_id=profile.campus_id
                        )
                        return {"id": str(handover_id), "token": token}
                    except KeyError:
                        raise HTTPException(404, "Handover unavailable") from None
                    except PermissionError as exc:
                        raise HTTPException(403, str(exc)) from None
                    except ValueError as exc:
                        raise HTTPException(409, str(exc)) from None

        return await run_in_threadpool(_issue)

    @app.get("/v1/admin/cases", response_model=ReportPage)
    async def assigned(limit: Annotated[int, Query(ge=1, le=50)] = 20, cursor: UUID | None = None, actor=Depends(member)):
        profile, token = actor
        require_admin(profile)
        params = {"select": report_fields, "reviewer_id": "eq." + str(profile.id), "campus_id": "eq." + str(profile.campus_id), "order": "id.asc", "limit": str(limit + 1)}
        if cursor:
            params["id"] = "gt." + str(cursor)
        data = await rows("reclaim_reports", token, params)
        return ReportPage(items=data[:limit], next_cursor=data[limit - 1]["id"] if len(data) > limit else None)

    @app.get("/v1/admin/claims")
    async def admin_claims(actor=Depends(member)):
        profile, _ = actor
        require_admin(profile)

        def _load():
            with require_db() as db:
                rows_list = db.execute(
                    "select c.id, c.match_id, c.status, c.assessment, c.decision_reason, c.created_at, "
                    "       lr.name, lr.author_id, fr.author_id, h.id, h.status, h.receipt_id "
                    "from reclaim_internal.claims c "
                    "join reclaim_internal.matches m on m.id = c.match_id "
                    "join public.reclaim_reports lr on lr.id = m.lost_report_id "
                    "join public.reclaim_reports fr on fr.id = m.found_report_id "
                    "left join reclaim_internal.handovers h on h.claim_id = c.id "
                    "where c.campus_id = %s and lr.author_id <> %s and fr.author_id <> %s "
                    "order by c.updated_at desc limit 50",
                    (profile.campus_id, profile.id, profile.id),
                ).fetchall()
                return {
                    "items": [
                        {
                            "id": str(r[0]),
                            "match_id": str(r[1]),
                            "status": r[2],
                            "assessment": r[3],
                            "decision_reason": r[4],
                            "created_at": r[5].isoformat(),
                            "item_name": r[6],
                            "handover_id": str(r[9]) if r[9] else None,
                            "handover_status": r[10],
                            "receipt_id": str(r[11]) if r[11] else None,
                        }
                        for r in rows_list
                    ]
                }

        return await run_in_threadpool(_load)

    @app.get("/v1/admin/claims/{claim_id}/evidence")
    async def admin_claim_evidence(claim_id: UUID, actor=Depends(member)):
        profile, _ = actor
        require_admin(profile)

        def _load():
            with require_db() as db:
                row = db.execute(
                    "select c.id, c.status, c.questions, c.answers, c.assessment, "
                    "       lr.id, lr.name, lr.author_id, fr.id, fr.name, fr.author_id, "
                    "       m.total_score, m.explanation "
                    "from reclaim_internal.claims c "
                    "join reclaim_internal.matches m on m.id = c.match_id "
                    "join public.reclaim_reports lr on lr.id = m.lost_report_id "
                    "join public.reclaim_reports fr on fr.id = m.found_report_id "
                    "where c.id = %s and c.campus_id = %s",
                    (claim_id, profile.campus_id),
                ).fetchone()
                if not row:
                    raise HTTPException(404, "Claim unavailable")
                if profile.id in (row[7], row[10]):
                    raise HTTPException(403, "Reviewer cannot inspect evidence for their own report.")
                lost_priv = [r[0] for r in db.execute("select detail from reclaim_internal.private_evidence where report_id = %s", (row[5],)).fetchall()]
                found_priv = [r[0] for r in db.execute("select detail from reclaim_internal.private_evidence where report_id = %s", (row[8],)).fetchall()]
                return {
                    "id": str(row[0]),
                    "status": row[1],
                    "questions": row[2],
                    "answers": row[3] or [],
                    "assessment": row[4],
                    "lost_item": row[6],
                    "found_item": row[9],
                    "match_score": round(float(row[11]) * 100),
                    "match_explanation": row[12],
                    "lost_private_details": lost_priv,
                    "found_private_details": found_priv,
                }

        return await run_in_threadpool(_load)

    @app.post("/v1/admin/claims/{claim_id}/decision")
    async def admin_claim_decision(claim_id: UUID, body: AdminDecisionRequest, actor=Depends(member)):
        profile, _ = actor
        require_admin(profile)

        def _decide():
            with require_db() as db:
                with db.transaction():
                    try:
                        hid = decide_claim(
                            db,
                            claim_id=claim_id,
                            reviewer_id=profile.id,
                            campus_id=profile.campus_id,
                            decision=body.decision,
                            reason=body.reason.strip(),
                            collection_point=body.collection_point.strip(),
                            pickup_window=body.pickup_window.strip(),
                        )
                        return {"id": str(claim_id), "decision": body.decision, "handover_id": str(hid) if hid else None}
                    except KeyError:
                        raise HTTPException(404, "Claim unavailable") from None
                    except PermissionError as exc:
                        raise HTTPException(403, str(exc)) from None
                    except ValueError as exc:
                        raise HTTPException(409, str(exc)) from None

        return await run_in_threadpool(_decide)

    @app.post("/v1/admin/handovers/{handover_id}/confirm")
    async def admin_confirm_handover(handover_id: UUID, body: ConfirmHandoverRequest, actor=Depends(member)):
        profile, _ = actor
        require_admin(profile)

        def _confirm():
            with require_db() as db:
                with db.transaction():
                    try:
                        receipt_id = confirm_handover(
                            db,
                            cfg,
                            handover_id=handover_id,
                            staff_id=profile.id,
                            campus_id=profile.campus_id,
                            token=body.token,
                        )
                        return {"id": str(handover_id), "status": "confirmed", "receipt_id": str(receipt_id)}
                    except KeyError:
                        raise HTTPException(404, "Handover unavailable") from None
                    except PermissionError as exc:
                        raise HTTPException(403, str(exc)) from None
                    except ValueError as exc:
                        raise HTTPException(409, str(exc)) from None

        return await run_in_threadpool(_confirm)

    return app
