import hashlib
import hmac
import json
import secrets
from datetime import datetime
from uuid import UUID, uuid4

import psycopg

from .ai import (
    assess_claim_answers,
    embed_image,
    embed_text,
    extract_evidence,
    generate_verification_questions,
)
from .config import Settings
from .media import download_private_photo_sync
from .scoring import compute_match_score, cosine_similarity


def _parse_pgvector(raw: object) -> list[float]:
    if isinstance(raw, list):
        return [float(x) for x in raw]
    text = str(raw).strip()
    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1]
    return [float(x) for x in text.split(",") if x]


def _format_pgvector(vec: list[float]) -> str:
    return "[" + ",".join(f"{x:.8f}" for x in vec) + "]"


def _record_event(
    db: psycopg.Connection,
    *,
    campus_id: UUID,
    report_id: UUID,
    agent: str,
    action: str,
    summary: str,
    outcome: str,
    status: str = "done",
) -> None:
    db.execute(
        "insert into reclaim_internal.audit_events(campus_id, report_id, agent, action, summary, outcome, status) "
        "values (%s, %s, %s, %s, %s, %s, %s)",
        (campus_id, report_id, agent, action, summary, outcome, status),
    )


def _enqueue_job(
    db: psycopg.Connection,
    *,
    report_id: UUID,
    task: str,
    source_revision: int,
    payload: dict | None = None,
) -> None:
    db.execute(
        "insert into reclaim_internal.workflow_jobs(report_id, task, source_revision, state, payload) "
        "values (%s, %s, %s, 'ready', %s::jsonb) "
        "on conflict (task, report_id, source_revision) do update "
        "set state = 'ready', run_after = now(), lease_until = null, updated_at = now() "
        "where reclaim_internal.workflow_jobs.state in ('done', 'dead', 'superseded')",
        (report_id, task, source_revision, json.dumps(payload or {})),
    )


def run_intelligence_agent(
    db: psycopg.Connection,
    cfg: Settings,
    report_id: UUID,
    expected_revision: int,
) -> None:
    row = db.execute(
        "select id, campus_id, kind, name, category, zone, summary, attributes, status, revision "
        "from public.reclaim_reports where id = %s",
        (report_id,),
    ).fetchone()
    if not row:
        return
    _, campus_id, _kind, name, category, zone, summary, attributes, status, revision = row
    if status != "open" or revision != expected_revision:
        return

    db.execute(
        "update public.reclaim_reports set investigation_stage = 'extracting' where id = %s and revision = %s",
        (report_id, revision),
    )

    photo_rows = db.execute(
        "select id, object_key, mime_type from reclaim_internal.report_photos "
        "where report_id = %s and state = 'accepted' order by created_at asc limit 3",
        (report_id,),
    ).fetchall()

    images: list[tuple[bytes, str]] = []
    if cfg.storage_ready:
        for _, object_key, mime_type in photo_rows:
            try:
                images.append((download_private_photo_sync(cfg, object_key), mime_type))
            except Exception:
                pass

    extracted = extract_evidence(cfg, name, category, summary, attributes, images)

    db.execute(
        "delete from reclaim_internal.evidence_observations where report_id = %s and source_revision = %s",
        (report_id, revision),
    )
    obs_fields = {
        "item_type": extracted.item_type,
        "brand": extracted.brand,
        "colour": extracted.colour,
        "material": extracted.material,
        "distinctive_notes": extracted.distinctive_notes,
    }
    provenance = f"{extracted.mode}:{extracted.model}"
    for field, val in obs_fields.items():
        db.execute(
            "insert into reclaim_internal.evidence_observations"
            "(report_id, source_revision, field, value, confidence, provenance, visibility) "
            "values (%s, %s, %s, %s, %s, %s, 'public')",
            (report_id, revision, field, val, extracted.confidence, provenance),
        )

    embed_input = (
        f"{name}. Category: {category}. Description: {summary}. "
        f"Attributes: {attributes}. Extracted: {extracted.colour} {extracted.material} {extracted.brand} {extracted.distinctive_notes}"
    )
    text_vec, text_space = embed_text(cfg, embed_input)
    db.execute(
        "insert into reclaim_internal.report_embeddings(report_id, source_revision, modality, space_id, embedding) "
        "values (%s, %s, 'text', %s, %s::extensions.vector) "
        "on conflict (report_id, source_revision, modality, space_id) do update set embedding = excluded.embedding",
        (report_id, revision, text_space, _format_pgvector(text_vec)),
    )

    if images:
        img_vec_res = embed_image(cfg, images[0][0], images[0][1])
        if img_vec_res is not None:
            img_vec, img_space = img_vec_res
            db.execute(
                "insert into reclaim_internal.report_embeddings(report_id, source_revision, modality, space_id, embedding) "
                "values (%s, %s, 'image', %s, %s::extensions.vector) "
                "on conflict (report_id, source_revision, modality, space_id) do update set embedding = excluded.embedding",
                (report_id, revision, img_space, _format_pgvector(img_vec)),
            )

    _record_event(
        db,
        campus_id=campus_id,
        report_id=report_id,
        agent="Intelligence",
        action="evidence_extracted",
        summary=f"Extracted item attributes and indexed embeddings ({extracted.mode})",
        outcome=f"item_type={extracted.item_type}, colour={extracted.colour}, model={extracted.model}",
    )
    db.execute(
        "update public.reclaim_reports set investigation_stage = 'retrieving' where id = %s and revision = %s",
        (report_id, revision),
    )
    _enqueue_job(db, report_id=report_id, task="detective", source_revision=revision)


def _load_obs_map(db: psycopg.Connection, report_id: UUID, revision: int) -> dict[str, str]:
    rows = db.execute(
        "select field, value from reclaim_internal.evidence_observations "
        "where report_id = %s and source_revision = %s",
        (report_id, revision),
    ).fetchall()
    return {f: v for f, v in rows}


def _load_embeddings(
    db: psycopg.Connection, report_id: UUID, revision: int
) -> dict[str, tuple[str, list[float]]]:
    rows = db.execute(
        "select modality, space_id, embedding::text from reclaim_internal.report_embeddings "
        "where report_id = %s and source_revision = %s",
        (report_id, revision),
    ).fetchall()
    return {mod: (space, _parse_pgvector(raw)) for mod, space, raw in rows}


def run_detective_agent(
    db: psycopg.Connection,
    cfg: Settings,
    report_id: UUID,
    expected_revision: int,
) -> None:
    src = db.execute(
        "select id, campus_id, author_id, kind, name, category, zone, summary, attributes, event_time, status, revision "
        "from public.reclaim_reports where id = %s",
        (report_id,),
    ).fetchone()
    if not src:
        return
    (
        _,
        campus_id,
        author_id,
        kind,
        name,
        category,
        zone,
        summary,
        attributes,
        event_time,
        status,
        revision,
    ) = src
    if status != "open" or revision != expected_revision:
        return

    db.execute(
        "update public.reclaim_reports set investigation_stage = 'evaluating' where id = %s and revision = %s",
        (report_id, revision),
    )

    opposite = "found" if kind == "lost" else "lost"
    counterparts = db.execute(
        "select id, author_id, name, category, zone, summary, attributes, event_time, revision "
        "from public.reclaim_reports "
        "where campus_id = %s and kind = %s and status = 'open' and author_id <> %s "
        "order by created_at desc limit 50",
        (campus_id, opposite, author_id),
    ).fetchall()

    src_obs = _load_obs_map(db, report_id, revision)
    src_emb = _load_embeddings(db, report_id, revision)
    src_text = f"{name} {summary} {attributes}"

    invited_count = 0
    for c_row in counterparts:
        c_id, c_author, c_name, c_cat, c_zone, c_summary, c_attr, c_time, c_rev = c_row
        c_obs = _load_obs_map(db, c_id, c_rev)
        c_emb = _load_embeddings(db, c_id, c_rev)
        c_text = f"{c_name} {c_summary} {c_attr}"

        text_cosine: float | None = None
        if "text" in src_emb and "text" in c_emb and src_emb["text"][0] == c_emb["text"][0]:
            text_cosine = cosine_similarity(src_emb["text"][1], c_emb["text"][1])

        image_cosine: float | None = None
        if "image" in src_emb and "image" in c_emb and src_emb["image"][0] == c_emb["image"][0]:
            image_cosine = cosine_similarity(src_emb["image"][1], c_emb["image"][1])

        if kind == "lost":
            lost_id, found_id = report_id, c_id
            lost_rev, found_rev = revision, c_rev
            lost_owner = author_id
            lost_name = name
            score = compute_match_score(
                lost_category=category,
                found_category=c_cat,
                lost_zone=zone,
                found_zone=c_zone,
                lost_time=event_time,
                found_time=c_time,
                lost_obs=src_obs,
                found_obs=c_obs,
                lost_text=src_text,
                found_text=c_text,
                text_cosine=text_cosine,
                image_cosine=image_cosine,
            )
        else:
            lost_id, found_id = c_id, report_id
            lost_rev, found_rev = c_rev, revision
            lost_owner = c_author
            lost_name = c_name
            score = compute_match_score(
                lost_category=c_cat,
                found_category=category,
                lost_zone=c_zone,
                found_zone=zone,
                lost_time=c_time,
                found_time=event_time,
                lost_obs=c_obs,
                found_obs=src_obs,
                lost_text=c_text,
                found_text=src_text,
                text_cosine=text_cosine,
                image_cosine=image_cosine,
            )

        upserted = db.execute(
            "insert into reclaim_internal.matches("
            "campus_id, lost_report_id, found_report_id, lost_revision, found_revision, "
            "semantic_score, visual_score, physical_score, location_score, time_score, "
            "total_score, coverage, contradiction, explanation, status) "
            "values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
            "on conflict (lost_report_id, found_report_id) do update set "
            "lost_revision=excluded.lost_revision, found_revision=excluded.found_revision, "
            "semantic_score=excluded.semantic_score, visual_score=excluded.visual_score, "
            "physical_score=excluded.physical_score, location_score=excluded.location_score, "
            "time_score=excluded.time_score, total_score=excluded.total_score, "
            "coverage=excluded.coverage, contradiction=excluded.contradiction, "
            "explanation=excluded.explanation, status=excluded.status, updated_at=now() "
            "returning id",
            (
                campus_id,
                lost_id,
                found_id,
                lost_rev,
                found_rev,
                score.semantic,
                score.visual,
                score.physical,
                score.location,
                score.time,
                score.total,
                score.coverage,
                score.contradiction,
                score.explanation,
                score.status,
            ),
        ).fetchone()
        match_id = upserted[0]

        if score.status == "invited":
            invited_count += 1
            # Reopen/update counterpart lost report stage to matched
            db.execute(
                "update public.reclaim_reports set investigation_stage = 'matched' "
                "where id = %s and status = 'open'",
                (lost_id,),
            )
            run_recovery_match_notification(
                db,
                campus_id=campus_id,
                recipient_id=lost_owner,
                lost_report_id=lost_id,
                match_id=match_id,
                item_name=lost_name,
            )

    final_stage = "matched" if invited_count > 0 else "watching"
    if kind == "found":
        # Check if this found report has any invited match
        has_invited = db.execute(
            "select exists(select 1 from reclaim_internal.matches where found_report_id = %s and status = 'invited')",
            (report_id,),
        ).fetchone()[0]
        final_stage = "matched" if has_invited else "watching"

    db.execute(
        "update public.reclaim_reports set investigation_stage = %s where id = %s and revision = %s",
        (final_stage, report_id, revision),
    )
    _record_event(
        db,
        campus_id=campus_id,
        report_id=report_id,
        agent="Detective",
        action="candidates_evaluated",
        summary=f"Evaluated {len(counterparts)} opposite-kind report(s)",
        outcome=f"{invited_count} invited candidate(s); stage={final_stage}",
    )


def run_recovery_match_notification(
    db: psycopg.Connection,
    *,
    campus_id: UUID,
    recipient_id: UUID,
    lost_report_id: UUID,
    match_id: UUID,
    item_name: str,
) -> None:
    target = f"/app/matches/{match_id}"
    inserted = db.execute(
        "insert into reclaim_internal.notifications(campus_id, recipient_id, kind, title, target) "
        "values (%s, %s, 'match_invited', %s, %s) "
        "on conflict (recipient_id, target, kind) do nothing returning id",
        (campus_id, recipient_id, f"Potential match found for {item_name}", target),
    ).fetchone()
    if inserted:
        _record_event(
            db,
            campus_id=campus_id,
            report_id=lost_report_id,
            agent="Recovery",
            action="match_notification_sent",
            summary="Queued potential match notification for lost-report owner",
            outcome="Notification added to user inbox",
        )


def start_verification_claim(
    db: psycopg.Connection,
    cfg: Settings,
    *,
    match_id: UUID,
    claimant_id: UUID,
    campus_id: UUID,
) -> UUID:
    match_row = db.execute(
        "select m.id, m.lost_report_id, m.found_report_id, m.status, "
        "lr.author_id, lr.status, fr.name, fr.summary "
        "from reclaim_internal.matches m "
        "join public.reclaim_reports lr on lr.id = m.lost_report_id "
        "join public.reclaim_reports fr on fr.id = m.found_report_id "
        "where m.id = %s and m.campus_id = %s",
        (match_id, campus_id),
    ).fetchone()
    if not match_row:
        raise KeyError("Match not found")
    _, lost_id, found_id, m_status, lost_author, lost_status, found_name, found_summary = match_row
    if lost_author != claimant_id or lost_status != "open" or m_status != "invited":
        raise PermissionError("Claim is not eligible for this match")

    existing = db.execute(
        "select id from reclaim_internal.claims where match_id = %s and claimant_id = %s",
        (match_id, claimant_id),
    ).fetchone()
    if existing:
        return existing[0]

    priv_rows = db.execute(
        "select detail from reclaim_internal.private_evidence where report_id = %s order by created_at desc limit 1",
        (found_id,),
    ).fetchall()
    private_detail = priv_rows[0][0] if priv_rows else ""

    questions, q_mode = generate_verification_questions(cfg, found_name, found_summary, private_detail)
    claim_id = db.execute(
        "insert into reclaim_internal.claims(match_id, campus_id, claimant_id, status, questions) "
        "values (%s, %s, %s, 'answering', %s::jsonb) returning id",
        (match_id, campus_id, claimant_id, json.dumps(questions)),
    ).fetchone()[0]

    _record_event(
        db,
        campus_id=campus_id,
        report_id=lost_id,
        agent="Verification",
        action="questions_generated",
        summary=f"Generated {len(questions)} neutral ownership question(s) ({q_mode})",
        outcome="Awaiting claimant response",
    )
    return claim_id


def submit_verification_answers(
    db: psycopg.Connection,
    cfg: Settings,
    *,
    claim_id: UUID,
    claimant_id: UUID,
    campus_id: UUID,
    answers: list[dict[str, str]],
) -> str:
    row = db.execute(
        "select c.id, c.status, c.questions, m.lost_report_id, m.found_report_id "
        "from reclaim_internal.claims c "
        "join reclaim_internal.matches m on m.id = c.match_id "
        "where c.id = %s and c.campus_id = %s and c.claimant_id = %s for update",
        (claim_id, campus_id, claimant_id),
    ).fetchone()
    if not row:
        raise KeyError("Claim not found")
    _, c_status, questions, lost_id, found_id = row
    if c_status not in ("answering", "needs_evidence"):
        raise ValueError("This claim has already been submitted for review.")

    priv_rows = db.execute(
        "select detail from reclaim_internal.private_evidence where report_id = %s order by created_at desc limit 1",
        (found_id,),
    ).fetchall()
    private_detail = priv_rows[0][0] if priv_rows else ""

    assessment = assess_claim_answers(cfg, questions, answers, private_detail)
    new_status = "review"
    db.execute(
        "update reclaim_internal.claims "
        "set status = %s, answers = %s::jsonb, assessment = %s::jsonb, updated_at = now() "
        "where id = %s",
        (new_status, json.dumps(answers), json.dumps(assessment), claim_id),
    )
    _record_event(
        db,
        campus_id=campus_id,
        report_id=lost_id,
        agent="Verification",
        action="answers_assessed",
        summary=f"Assessed claimant answers ({assessment.get('mode')})",
        outcome=f"Routed to human reviewer (recommendation={assessment.get('recommendation')})",
    )
    return new_status


def _token_digest(cfg: Settings, handover_id: UUID, token: str) -> str:
    key = (cfg.handover_hmac_key or cfg.secret_key or cfg.publishable).encode("utf-8")
    msg = f"{handover_id}:{token}".encode("utf-8")
    return hmac.new(key, msg, hashlib.sha256).hexdigest()


def decide_claim(
    db: psycopg.Connection,
    *,
    claim_id: UUID,
    reviewer_id: UUID,
    campus_id: UUID,
    decision: str,
    reason: str,
    collection_point: str,
    pickup_window: str,
) -> UUID | None:
    row = db.execute(
        "select c.id, c.status, c.claimant_id, m.lost_report_id, m.found_report_id, "
        "lr.author_id, fr.author_id, lr.name "
        "from reclaim_internal.claims c "
        "join reclaim_internal.matches m on m.id = c.match_id "
        "join public.reclaim_reports lr on lr.id = m.lost_report_id "
        "join public.reclaim_reports fr on fr.id = m.found_report_id "
        "where c.id = %s and c.campus_id = %s for update",
        (claim_id, campus_id),
    ).fetchone()
    if not row:
        raise KeyError("Claim not found")
    _, c_status, claimant_id, lost_id, found_id, lost_author, found_author, item_name = row
    if reviewer_id in (lost_author, found_author):
        raise PermissionError("Reviewer cannot decide a claim involving their own report.")
    if c_status not in ("review", "needs_evidence"):
        raise ValueError("Claim is not awaiting decision.")

    handover_id: UUID | None = None
    if decision == "approve":
        db.execute(
            "update reclaim_internal.claims set status = 'approved', reviewer_id = %s, decision_reason = %s, updated_at = now() where id = %s",
            (reviewer_id, reason, claim_id),
        )
        handover_id = db.execute(
            "insert into reclaim_internal.handovers(claim_id, campus_id, collection_point, pickup_window, status) "
            "values (%s, %s, %s, %s, 'scheduled') "
            "on conflict (claim_id) do update set collection_point = excluded.collection_point, pickup_window = excluded.pickup_window, status = 'scheduled' "
            "returning id",
            (claim_id, campus_id, collection_point, pickup_window),
        ).fetchone()[0]
        db.execute(
            "insert into reclaim_internal.notifications(campus_id, recipient_id, kind, title, target) "
            "values (%s, %s, 'claim_approved', %s, %s) on conflict (recipient_id, target, kind) do nothing",
            (campus_id, claimant_id, f"Collection approved for {item_name}", f"/app/recovery/{handover_id}"),
        )
        _record_event(
            db,
            campus_id=campus_id,
            report_id=lost_id,
            agent="Recovery",
            action="handover_scheduled",
            summary=f"Human reviewer approved claim; pickup scheduled at {collection_point}",
            outcome=f"Window: {pickup_window}",
        )
    elif decision == "reject":
        db.execute(
            "update reclaim_internal.claims set status = 'rejected', reviewer_id = %s, decision_reason = %s, updated_at = now() where id = %s",
            (reviewer_id, reason, claim_id),
        )
        db.execute(
            "insert into reclaim_internal.notifications(campus_id, recipient_id, kind, title, target) "
            "values (%s, %s, 'claim_rejected', %s, %s) on conflict (recipient_id, target, kind) do nothing",
            (campus_id, claimant_id, f"Claim decision updated for {item_name}", f"/app/claims/{claim_id}"),
        )
        _record_event(
            db,
            campus_id=campus_id,
            report_id=lost_id,
            agent="Verification",
            action="claim_rejected",
            summary="Human reviewer declined ownership claim",
            outcome="Neutral decision recorded",
        )
    else:
        db.execute(
            "update reclaim_internal.claims set status = 'needs_evidence', reviewer_id = %s, decision_reason = %s, updated_at = now() where id = %s",
            (reviewer_id, reason, claim_id),
        )
        db.execute(
            "insert into reclaim_internal.notifications(campus_id, recipient_id, kind, title, target) "
            "values (%s, %s, 'needs_evidence', %s, %s) on conflict (recipient_id, target, kind) do nothing",
            (campus_id, claimant_id, f"Additional evidence requested for {item_name}", f"/app/claims/{claim_id}"),
        )
    return handover_id


def issue_handover_token(
    db: psycopg.Connection,
    cfg: Settings,
    *,
    handover_id: UUID,
    actor_id: UUID,
    campus_id: UUID,
) -> str:
    row = db.execute(
        "select h.id, h.status, c.claimant_id "
        "from reclaim_internal.handovers h "
        "join reclaim_internal.claims c on c.id = h.claim_id "
        "where h.id = %s and h.campus_id = %s for update",
        (handover_id, campus_id),
    ).fetchone()
    if not row:
        raise KeyError("Handover not found")
    _, h_status, claimant_id = row
    if claimant_id != actor_id:
        raise PermissionError("Only the approved claimant can issue a pickup token.")
    if h_status != "scheduled":
        raise ValueError("Handover is no longer active.")

    token = secrets.token_urlsafe(16)
    digest = _token_digest(cfg, handover_id, token)
    db.execute(
        "update reclaim_internal.handovers set token_digest = %s, token_attempts = 0 where id = %s",
        (digest, handover_id),
    )
    return token


def confirm_handover(
    db: psycopg.Connection,
    cfg: Settings,
    *,
    handover_id: UUID,
    staff_id: UUID,
    campus_id: UUID,
    token: str,
) -> UUID:
    row = db.execute(
        "select h.id, h.status, h.token_digest, h.token_attempts, h.receipt_id, "
        "h.claim_id, c.claimant_id, m.lost_report_id, m.found_report_id, lr.author_id, fr.author_id, lr.name "
        "from reclaim_internal.handovers h "
        "join reclaim_internal.claims c on c.id = h.claim_id "
        "join reclaim_internal.matches m on m.id = c.match_id "
        "join public.reclaim_reports lr on lr.id = m.lost_report_id "
        "join public.reclaim_reports fr on fr.id = m.found_report_id "
        "where h.id = %s and h.campus_id = %s for update",
        (handover_id, campus_id),
    ).fetchone()
    if not row:
        raise KeyError("Handover not found")
    (
        _,
        h_status,
        stored_digest,
        attempts,
        receipt_id,
        claim_id,
        claimant_id,
        lost_id,
        found_id,
        lost_author,
        found_author,
        item_name,
    ) = row
    if h_status == "confirmed" and receipt_id is not None:
        return receipt_id
    if staff_id in (lost_author, found_author):
        raise PermissionError("Staff cannot confirm a handover involving their own report.")
    if h_status != "scheduled":
        raise ValueError("Handover is not scheduled.")
    if not stored_digest or attempts >= 5:
        raise ValueError("Pickup token unavailable or attempt limit reached.")

    candidate = _token_digest(cfg, handover_id, token.strip())
    if not hmac.compare_digest(stored_digest, candidate):
        db.execute(
            "update reclaim_internal.handovers set token_attempts = token_attempts + 1 where id = %s",
            (handover_id,),
        )
        raise ValueError("Invalid pickup token.")

    new_receipt = uuid4()
    now = datetime.utcnow()
    db.execute(
        "update reclaim_internal.handovers "
        "set status = 'confirmed', confirmed_by = %s, confirmed_at = %s, receipt_id = %s, token_digest = null "
        "where id = %s",
        (staff_id, now, new_receipt, handover_id),
    )
    db.execute(
        "update reclaim_internal.claims set status = 'fulfilled', updated_at = now() where id = %s",
        (claim_id,),
    )
    db.execute(
        "update public.reclaim_reports set status = 'recovered', investigation_stage = 'closed' where id in (%s, %s)",
        (lost_id, found_id),
    )
    db.execute(
        "update reclaim_internal.matches set status = 'archived', updated_at = now() "
        "where lost_report_id = %s or found_report_id = %s",
        (lost_id, found_id),
    )
    for recipient in {lost_author, found_author}:
        db.execute(
            "insert into reclaim_internal.notifications(campus_id, recipient_id, kind, title, target) "
            "values (%s, %s, 'recovery_confirmed', %s, %s) on conflict (recipient_id, target, kind) do nothing",
            (campus_id, recipient, f"Item recovered: {item_name}", f"/app/recovery/{handover_id}"),
        )
    for rid in (lost_id, found_id):
        _record_event(
            db,
            campus_id=campus_id,
            report_id=rid,
            agent="Recovery",
            action="handover_confirmed",
            summary="Staff verified pickup token and confirmed collection",
            outcome=f"Receipt {new_receipt}; report recovered and closed",
        )
    return new_receipt
