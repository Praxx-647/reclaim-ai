"""Seed or inspect synthetic-only development records on the confirmed hosted project."""
import argparse
import re
import secrets
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID, uuid5

import httpx
import psycopg
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
SEED_NAMESPACE = UUID("6f3f6c6e-9c1d-4d4a-9e9e-4b3a6c5a1000")
CAMPUS_NAME = "Synthetic Campus (Dev)"

DEV_USERS = [
    ("student-dev@example.invalid", "Synthetic Student", "user"),
    ("outsider-dev@example.invalid", "Synthetic Outsider", "user"),
    ("reviewer-dev@example.invalid", "Synthetic Reviewer", "admin"),
]


def load_target(ref: str) -> tuple[str, str, str, str]:
    if not re.fullmatch("[a-z0-9]{20}", ref):
        raise SystemExit("Invalid Supabase project reference format.")
    ops = dotenv_values(ROOT / "tools/.env", interpolate=False)
    api = dotenv_values(ROOT / "apps/api/.env", interpolate=False)
    if ref != ops.get("SUPABASE_PROJECT_REF"):
        raise SystemExit("Confirmed project reference must match tools/.env SUPABASE_PROJECT_REF.")
    url = f"https://{ref}.supabase.co"
    if api.get("SUPABASE_URL") != url:
        raise SystemExit("apps/api/.env SUPABASE_URL does not match target project.")
    secret = ops.get("SUPABASE_SECRET_KEY") or ""
    if not secret.startswith("sb_secret_"):
        raise SystemExit("Missing tools/.env SUPABASE_SECRET_KEY.")
    dsn = ops.get("DATABASE_URL") or ""
    parsed = urlsplit(dsn)
    if not (
        parsed.scheme in ("postgres", "postgresql")
        and parsed.username == f"postgres.{ref}"
        and (parsed.hostname or "").endswith(".pooler.supabase.com")
        and parsed.port == 5432
        and parsed.path == "/postgres"
        and not parsed.query
        and not parsed.fragment
    ):
        raise SystemExit("tools/.env DATABASE_URL must be the session pooler URI (port 5432) without query options.")
    return url, secret, dsn, ref


def find_user_by_email(admin: httpx.Client, email: str) -> UUID | None:
    page = 1
    while True:
        resp = admin.get("/auth/v1/admin/users", params={"page": page, "per_page": 100})
        resp.raise_for_status()
        users = resp.json().get("users", [])
        for user in users:
            if (user.get("email") or "").lower() == email.lower():
                return UUID(user["id"])
        if len(users) < 100:
            return None
        page += 1


def ensure_user(
    admin: httpx.Client,
    email: str,
    rotate_passwords: bool,
) -> tuple[UUID, str | None]:
    existing_id = find_user_by_email(admin, email)
    if existing_id is None:
        password = secrets.token_urlsafe(20)
        resp = admin.post(
            "/auth/v1/admin/users",
            json={"email": email, "password": password, "email_confirm": True},
        )
        resp.raise_for_status()
        return UUID(resp.json()["id"]), password
    if rotate_passwords:
        password = secrets.token_urlsafe(20)
        resp = admin.put(
            f"/auth/v1/admin/users/{existing_id}",
            json={"password": password, "email_confirm": True},
        )
        resp.raise_for_status()
        return existing_id, password
    return existing_id, None


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage synthetic dev records on hosted Supabase.")
    parser.add_argument("action", choices=["seed", "status", "reset"])
    parser.add_argument("--project-ref", required=True)
    parser.add_argument(
        "--rotate-passwords",
        action="store_true",
        help="Generate new one-time passwords for existing synthetic dev accounts.",
    )
    args = parser.parse_args()

    url, secret, dsn, ref = load_target(args.project_ref)
    campus_id = uuid5(SEED_NAMESPACE, f"{ref}:campus:{CAMPUS_NAME}")
    report_ids = {
        "earbuds": uuid5(SEED_NAMESPACE, f"{ref}:report:earbuds"),
        "backpack": uuid5(SEED_NAMESPACE, f"{ref}:report:backpack"),
        "bottle": uuid5(SEED_NAMESPACE, f"{ref}:report:bottle"),
    }

    with (
        httpx.Client(base_url=url, headers={"apikey": secret}, timeout=15) as admin,
        psycopg.connect(dsn, sslmode="require", connect_timeout=10, autocommit=True) as db,
    ):
        if args.action == "status":
            campus_exists = db.execute(
                "select exists(select 1 from reclaim_internal.campuses where id = %s)",
                (campus_id,),
            ).fetchone()[0]
            profile_count = db.execute(
                "select count(*) from public.reclaim_profiles where campus_id = %s",
                (campus_id,),
            ).fetchone()[0]
            report_count = db.execute(
                "select count(*) from public.reclaim_reports where campus_id = %s",
                (campus_id,),
            ).fetchone()[0]
            print(f"Campus present: {campus_exists}; profiles: {profile_count}; reports: {report_count}")
            return

        if args.action == "reset":
            confirm = input(f"Enter project ref ({ref}) to remove synthetic dev records: ").strip()
            if confirm != ref:
                raise SystemExit("Cancelled before modifying hosted records.")
            db.execute("delete from public.reclaim_reports where campus_id = %s", (campus_id,))
            db.execute("delete from public.reclaim_profiles where campus_id = %s", (campus_id,))
            db.execute("delete from reclaim_internal.campuses where id = %s", (campus_id,))
            for email, _, _ in DEV_USERS:
                uid = find_user_by_email(admin, email)
                if uid is not None:
                    admin.delete(f"/auth/v1/admin/users/{uid}").raise_for_status()
            print("Removed synthetic dev campus, profiles, reports and @example.invalid users.")
            return

        # Seed action
        db.execute(
            "insert into reclaim_internal.campuses(id, name) values (%s, %s) "
            "on conflict (id) do update set name = excluded.name",
            (campus_id, CAMPUS_NAME),
        )

        user_ids: dict[str, UUID] = {}
        issued_credentials: list[tuple[str, str, str]] = []
        for email, display_name, role in DEV_USERS:
            uid, password = ensure_user(admin, email, args.rotate_passwords)
            user_ids[email] = uid
            db.execute(
                "insert into public.reclaim_profiles(id, campus_id, display_name, role, locale) "
                "values (%s, %s, %s, %s, 'en') "
                "on conflict (id) do update set campus_id = excluded.campus_id, "
                "display_name = excluded.display_name, role = excluded.role",
                (uid, campus_id, display_name, role),
            )
            if password is not None:
                issued_credentials.append((role, email, password))

        student_id = user_ids["student-dev@example.invalid"]
        outsider_id = user_ids["outsider-dev@example.invalid"]
        reviewer_id = user_ids["reviewer-dev@example.invalid"]

        seeded_reports = [
            (report_ids["earbuds"], student_id, reviewer_id, "lost", "Wireless earbuds (synthetic)", "open"),
            (report_ids["backpack"], student_id, None, "lost", "Canvas backpack (synthetic)", "draft"),
            (report_ids["bottle"], outsider_id, None, "found", "Steel water bottle (synthetic)", "open"),
        ]
        for rid, author_id, rev_id, kind, name, status in seeded_reports:
            db.execute(
                "insert into public.reclaim_reports(id, campus_id, author_id, reviewer_id, kind, name, status) "
                "values (%s, %s, %s, %s, %s, %s, %s) "
                "on conflict (id) do update set reviewer_id = excluded.reviewer_id, "
                "name = excluded.name, status = excluded.status",
                (rid, campus_id, author_id, rev_id, kind, name, status),
            )

        print(f"Seeded {CAMPUS_NAME} ({campus_id}) with 3 profiles and 3 synthetic reports.")
        if issued_credentials:
            print("Generated synthetic dev credentials (store locally if needed; not saved to Git):")
            for role, email, password in issued_credentials:
                print(f"  [{role}] {email} / {password}")
        else:
            print("Existing synthetic dev accounts preserved (pass --rotate-passwords to generate new passwords).")


if __name__ == "__main__":
    main()
