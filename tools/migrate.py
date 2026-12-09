"""Run the pinned CLI with an explicit remote target and protected environment."""
import argparse
import os
import re
import subprocess
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["preview","apply","status"])
    parser.add_argument("--project-ref",required=True)
    args=parser.parse_args()
    config=dotenv_values(ROOT/"tools/.env",interpolate=False)
    ref=args.project_ref
    if not re.fullmatch("[a-z0-9]{20}",ref) or ref!=config.get("SUPABASE_PROJECT_REF"):
        raise SystemExit("Confirmed project reference must match tools/.env")
    if dotenv_values(ROOT/"apps/api/.env").get("SUPABASE_URL")!=f"https://{ref}.supabase.co":
        raise SystemExit("API project does not match migration target")
    env=os.environ.copy()
    for name in ("SUPABASE_ACCESS_TOKEN","SUPABASE_DB_PASSWORD"):
        if not config.get(name): raise SystemExit("Missing "+name)
        env[name]=config[name]
    cli=ROOT/("tools/node_modules/.bin/supabase.cmd" if os.name=="nt" else "tools/node_modules/.bin/supabase")
    def run(*args):
        subprocess.run([str(cli),*args], cwd=ROOT, env=env, check=True)
    target="--remote="+ref
    if args.action=="status": run("migration","list",target);return
    run("db","push",target,"--dry-run","--skip-vault")
    if args.action=="apply":
        if input("After reviewing this preview, enter the development project ref to apply: ").strip()!=ref:
            raise SystemExit("Cancelled before applying migrations")
        run("db","push",target,"--skip-vault","--yes")
        run("migration","list",target)
if __name__=="__main__":main()

