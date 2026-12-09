import asyncio
import logging
from datetime import datetime, timedelta, timezone

import psycopg

from .agents import run_detective_agent, run_intelligence_agent
from .config import Settings

log = logging.getLogger("reclaim.worker")


def process_one_job(cfg: Settings) -> bool:
    if not cfg.db_ready:
        return False
    with psycopg.connect(cfg.database_url, sslmode="require", connect_timeout=10) as db:
        with db.transaction():
            leased = db.execute(
                "with candidate as ("
                "  select id from reclaim_internal.workflow_jobs "
                "  where state in ('ready', 'retry_wait') and run_after <= now() "
                "  order by run_after asc for update skip locked limit 1"
                ") "
                "update reclaim_internal.workflow_jobs j "
                "set state = 'running', lease_until = now() + interval '60 seconds', "
                "    fence = j.fence + 1, attempts = j.attempts + 1, updated_at = now() "
                "from candidate c where j.id = c.id "
                "returning j.id, j.report_id, j.task, j.source_revision, j.fence, j.attempts",
            ).fetchone()
            if not leased:
                return False
            job_id, report_id, task, source_revision, fence, attempts = leased

        try:
            with db.transaction():
                if task == "intelligence":
                    run_intelligence_agent(db, cfg, report_id, source_revision)
                elif task == "detective":
                    run_detective_agent(db, cfg, report_id, source_revision)
                db.execute(
                    "update reclaim_internal.workflow_jobs "
                    "set state = 'done', lease_until = null, updated_at = now() "
                    "where id = %s and fence = %s",
                    (job_id, fence),
                )
        except Exception as exc:
            log.exception("Job %s (%s) failed", job_id, task)
            with db.transaction():
                next_state = "dead" if attempts >= 3 else "retry_wait"
                retry_at = datetime.now(timezone.utc) + timedelta(seconds=5 * attempts)
                db.execute(
                    "update reclaim_internal.workflow_jobs "
                    "set state = %s, run_after = %s, lease_until = null, last_error = %s, updated_at = now() "
                    "where id = %s and fence = %s",
                    (next_state, retry_at, str(exc)[:300], job_id, fence),
                )
        return True


def drain_ready_jobs(cfg: Settings, max_jobs: int = 20) -> int:
    processed = 0
    while processed < max_jobs and process_one_job(cfg):
        processed += 1
    return processed


async def run_worker_loop(cfg: Settings, stop_event: asyncio.Event) -> None:
    while not stop_event.is_set():
        try:
            worked = await asyncio.to_thread(process_one_job, cfg)
            delay = 0.25 if worked else 1.5
        except Exception:
            log.exception("Worker loop error")
            delay = 3.0
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=delay)
        except asyncio.TimeoutError:
            pass


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    settings = Settings.load()
    stop = asyncio.Event()
    asyncio.run(run_worker_loop(settings, stop))
