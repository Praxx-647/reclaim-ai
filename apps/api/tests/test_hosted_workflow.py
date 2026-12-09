"""End-to-end Phases 4-8 hosted workflow test (intake, private upload, agents, matching, verification, handover)."""
import io
import os
import secrets
import time
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import psycopg
import pytest
from dotenv import dotenv_values
from fastapi.testclient import TestClient
from PIL import Image

from app.config import Settings
from app.main import create_app
from app.worker import drain_ready_jobs

ROOT = Path(__file__).resolve().parents[3]


def _make_png() -> bytes:
    img = Image.new("RGB", (32, 32), color=(240, 240, 240))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _wait_investigation_settled(api: TestClient, headers: dict[str, str], report_id: str, cfg: Settings) -> dict:
    for _ in range(25):
        drain_ready_jobs(cfg)
        inv = api.get(f"/v1/investigations/{report_id}", headers=headers).json()
        if inv["report"]["stage"] in ("watching", "matched", "failed", "closed"):
            return inv
        time.sleep(0.4)
    raise AssertionError("Investigation did not settle in time")


@pytest.mark.skipif(not os.getenv("RECLAIM_TEST_PROJECT_REF"), reason="Requires confirmed hosted development project")
def test_end_to_end_mvp_recovery_workflow():
    base = Settings.load()
    ref = os.environ["RECLAIM_TEST_PROJECT_REF"]
    ops = dotenv_values(ROOT / "tools/.env", interpolate=False)
    assert ref == ops.get("SUPABASE_PROJECT_REF")
    dsn = ops["DATABASE_URL"]
    secret = ops["SUPABASE_SECRET_KEY"]
    cfg = Settings(
        url=base.url,
        publishable=base.publishable,
        origin=base.origin,
        database_url=dsn,
        secret_key=secret,
        gemini_api_key=base.gemini_api_key,
        handover_hmac_key=base.handover_hmac_key or "test-hmac-key",
        generation_model=base.generation_model,
        embedding_model=base.embedding_model,
    )
    run = uuid4()

    with ExitStack() as stack:
        admin = stack.enter_context(httpx.Client(base_url=cfg.url, headers={"apikey": secret}, timeout=15))
        public = stack.enter_context(httpx.Client(base_url=cfg.url, headers={"apikey": cfg.publishable}, timeout=15))
        db = stack.enter_context(psycopg.connect(dsn, sslmode="require", connect_timeout=10, autocommit=True))
        api = stack.enter_context(TestClient(create_app(cfg)))

        uploaded_keys: list[str] = []
        created_users: list[UUID] = []

        def cleanup():
            with psycopg.connect(dsn, sslmode="require", connect_timeout=10, autocommit=True) as cdb:
                rids = [r[0] for r in cdb.execute("select id from public.reclaim_reports where campus_id = %s", (run,)).fetchall()]
                if rids:
                    cdb.execute("delete from reclaim_internal.private_evidence where report_id = any(%s)", (rids,))
                    cdb.execute("delete from reclaim_internal.workflow_jobs where report_id = any(%s)", (rids,))
                    cdb.execute("delete from reclaim_internal.audit_events where report_id = any(%s)", (rids,))
                cdb.execute("delete from public.reclaim_reports where campus_id = %s", (run,))
                cdb.execute("delete from public.reclaim_profiles where campus_id = %s", (run,))
                cdb.execute("delete from reclaim_internal.campuses where id = %s", (run,))
            for key in uploaded_keys:
                admin.delete(f"/storage/v1/object/reclaim-evidence/{key}")
            for uid in created_users:
                admin.delete(f"/auth/v1/admin/users/{uid}")

        stack.callback(cleanup)
        db.execute("insert into reclaim_internal.campuses(id, name) values (%s, %s)", (run, f"Workflow {run}"))

        actors = {}
        for role in ("owner", "finder", "outsider", "staff"):
            email = f"wf-{run.hex}-{role}@example.invalid"
            pw = secrets.token_urlsafe(24)
            created = admin.post("/auth/v1/admin/users", json={"email": email, "password": pw, "email_confirm": True})
            created.raise_for_status()
            uid = UUID(created.json()["id"])
            created_users.append(uid)
            db.execute(
                "insert into public.reclaim_profiles(id, campus_id, role, display_name) values (%s, %s, %s, %s)",
                (uid, run, "admin" if role == "staff" else "user", f"WF {role}"),
            )
            login = public.post("/auth/v1/token?grant_type=password", json={"email": email, "password": pw})
            login.raise_for_status()
            actors[role] = (uid, {"Authorization": "Bearer " + login.json()["access_token"]})

        t_lost = datetime.now(timezone.utc) - timedelta(hours=2)
        t_found = t_lost + timedelta(minutes=35)

        # 1. Owner submits lost report without photo
        lost_res = api.post(
            "/v1/reports",
            headers=actors["owner"][1],
            json={
                "kind": "lost",
                "name": "Wireless earbuds",
                "category": "Electronics",
                "zone": "North Library",
                "summary": "White wireless earbuds in oval charging case lost near ground floor desk.",
                "attributes": "White shell, oval case",
                "event_time": t_lost.isoformat(),
                "private_detail": "Engraved initials PK-99 inside lid",
                "submit": True,
            },
        )
        assert lost_res.status_code == 201
        lost_id = lost_res.json()["id"]

        inv_lost = _wait_investigation_settled(api, actors["owner"][1], lost_id, cfg)
        assert inv_lost["report"]["stage"] == "watching"

        # 2. Finder creates draft, uploads private photo, and submits
        found_draft = api.post(
            "/v1/reports",
            headers=actors["finder"][1],
            json={
                "kind": "found",
                "name": "White wireless earbuds in case",
                "category": "Electronics",
                "zone": "Library entrance",
                "summary": "Found white wireless earbuds inside an oval charging case near entrance desk.",
                "attributes": "White shell, oval case",
                "event_time": t_found.isoformat(),
                "private_detail": "Engraved PK-99 inside charging lid",
                "submit": False,
            },
        )
        assert found_draft.status_code == 201
        found_id = found_draft.json()["id"]

        up = api.post(
            f"/v1/reports/{found_id}/photos",
            headers=actors["finder"][1],
            files={"file": ("earbuds.png", _make_png(), "image/png")},
        )
        assert up.status_code == 201
        photo_id = up.json()["id"]
        row = db.execute("select object_key from reclaim_internal.report_photos where id = %s", (UUID(photo_id),)).fetchone()
        uploaded_keys.append(row[0])

        sub = api.post(f"/v1/reports/{found_id}/submit", headers=actors["finder"][1])
        assert sub.status_code == 202
        inv_found = _wait_investigation_settled(api, actors["finder"][1], found_id, cfg)
        assert inv_found["report"]["stage"] == "matched"
        if cfg.gemini_ready:
            assert any(o["provenance"].startswith("gemini:") for o in inv_found["observations"])

        # 3. Autonomous Detective matched & Recovery notified owner
        ws_owner = api.get("/v1/workspace", headers=actors["owner"][1]).json()
        assert len(ws_owner["matches"]) == 1
        match_id = ws_owner["matches"][0]["id"]
        assert ws_owner["matches"][0]["score"] >= 78
        assert len(ws_owner["notices"]) >= 1

        # Owner can get signed photo URL for invited match; outsider is denied
        assert api.get(f"/v1/photos/{photo_id}/access", headers=actors["owner"][1]).status_code == 200
        assert api.get(f"/v1/photos/{photo_id}/access", headers=actors["outsider"][1]).status_code == 404

        # 4. Verification claim + answers + human reviewer decision
        claim_res = api.post(f"/v1/matches/{match_id}/claims", headers=actors["owner"][1])
        assert claim_res.status_code == 201
        claim_id = claim_res.json()["id"]

        claim_data = api.get(f"/v1/claims/{claim_id}", headers=actors["owner"][1]).json()
        assert len(claim_data["questions"]) >= 1
        assert "PK-99" not in claim_data["questions"][0]["prompt"]

        ans_res = api.post(
            f"/v1/claims/{claim_id}/answers",
            headers=actors["owner"][1],
            json={"answers": [{"question_id": claim_data["questions"][0]["id"], "text": "Engraved PK-99 inside the charging lid"}]},
        )
        assert ans_res.status_code == 202

        # Outsider cannot inspect admin evidence or decide claim
        assert api.get(f"/v1/admin/claims/{claim_id}/evidence", headers=actors["outsider"][1]).status_code == 403
        assert api.get(f"/v1/admin/claims/{claim_id}/evidence", headers=actors["staff"][1]).status_code == 200

        dec = api.post(
            f"/v1/admin/claims/{claim_id}/decision",
            headers=actors["staff"][1],
            json={
                "decision": "approve",
                "reason": "Exact hidden engraving confirmed.",
                "collection_point": "North Library service counter",
                "pickup_window": "Today 15:00-18:00",
            },
        )
        assert dec.status_code == 200
        handover_id = dec.json()["handover_id"]

        # 5. Owner reveals one-time pickup token; staff confirms handover
        tok_res = api.post(f"/v1/handovers/{handover_id}/token", headers=actors["owner"][1])
        assert tok_res.status_code == 200
        pickup_token = tok_res.json()["token"]

        bad_confirm = api.post(
            f"/v1/admin/handovers/{handover_id}/confirm",
            headers=actors["staff"][1],
            json={"token": "wrong-token"},
        )
        assert bad_confirm.status_code == 409

        ok_confirm = api.post(
            f"/v1/admin/handovers/{handover_id}/confirm",
            headers=actors["staff"][1],
            json={"token": pickup_token},
        )
        assert ok_confirm.status_code == 200
        receipt_id = ok_confirm.json()["receipt_id"]

        # Replay returns same receipt without error
        replay = api.post(
            f"/v1/admin/handovers/{handover_id}/confirm",
            headers=actors["staff"][1],
            json={"token": pickup_token},
        )
        assert replay.status_code == 200
        assert replay.json()["receipt_id"] == receipt_id

        # Both reports are now recovered & closed
        assert api.get(f"/v1/reports/{lost_id}", headers=actors["owner"][1]).json()["status"] == "recovered"
        assert api.get(f"/v1/reports/{found_id}", headers=actors["finder"][1]).json()["status"] == "recovered"
