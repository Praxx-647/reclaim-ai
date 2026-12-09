"""Opt-in acceptance against the explicitly confirmed synthetic development project."""
import os
import secrets
import subprocess
from contextlib import ExitStack
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import httpx
import psycopg
import pytest
from dotenv import dotenv_values
from fastapi.testclient import TestClient
from app.config import Settings
from app.main import create_app

ROOT=Path(__file__).resolve().parents[3]
@pytest.mark.skipif(not os.getenv("RECLAIM_TEST_PROJECT_REF"),reason="Requires confirmed hosted development project")
def test_hosted_acceptance():
    cfg=Settings.load()
    ref=os.environ["RECLAIM_TEST_PROJECT_REF"]
    ops=dotenv_values(ROOT/"tools/.env",interpolate=False)
    if ref!=ops.get("SUPABASE_PROJECT_REF") or cfg.url!=f"https://{ref}.supabase.co":
        pytest.fail("Hosted test target mismatch",pytrace=False)
    dsn=ops.get("DATABASE_URL") or ""
    url=urlsplit(dsn)
    if not(url.scheme in ("postgres","postgresql") and url.username=="postgres."+ref and (url.hostname or "").endswith(".pooler.supabase.com") and url.port==5432 and url.path=="/postgres" and not url.query and not url.fragment):
        pytest.fail("Expected project-specific session pooler URI (5432), without query options",pytrace=False)
    secret=ops.get("SUPABASE_SECRET_KEY") or ""
    if not secret.startswith("sb_secret_"):pytest.fail("Missing operator secret key",pytrace=False)
    run=uuid4()
    with ExitStack() as stack:
        # Resources are removed in reverse dependency order, solely by returned IDs.
        admin=stack.enter_context(httpx.Client(base_url=cfg.url,headers={"apikey":secret},timeout=15))
        public=stack.enter_context(httpx.Client(base_url=cfg.url,headers={"apikey":cfg.publishable},timeout=15))
        db=stack.enter_context(psycopg.connect(dsn,sslmode="require",connect_timeout=10,autocommit=True))
        api=stack.enter_context(TestClient(create_app(cfg)))
        assert db.execute("select exists(select 1 from pg_extension where extname='vector')").fetchone()==(True,)
        assert db.execute("select version from supabase_migrations.schema_migrations where version=%s",("20261209000100",)).fetchone()
        assert db.execute("select public from storage.buckets where id='reclaim-evidence'").fetchone()==(False,)
        def cleanup_campus():
            with psycopg.connect(dsn,sslmode="require",connect_timeout=10,autocommit=True) as cleanup_db:
                cleanup_db.execute("delete from public.reclaim_reports where campus_id=%s",(run,))
                cleanup_db.execute("delete from public.reclaim_profiles where campus_id=%s",(run,))
                cleanup_db.execute("delete from reclaim_internal.campuses where id=%s",(run,))
        stack.callback(cleanup_campus)
        db.execute("insert into reclaim_internal.campuses(id,name) values(%s,%s)",(run,"Synthetic "+str(run)))
        users=[]
        for role in ("owner","outsider","staff"):
            email=f"reclaim-{run.hex}-{role}@example.invalid"
            password=secrets.token_urlsafe(30)
            created=admin.post("/auth/v1/admin/users",json={"email":email,"password":password,"email_confirm":True,"user_metadata":{"role":"admin"}})
            created.raise_for_status()
            uid=UUID(created.json()["id"])
            def remove_user(user_id):
                admin.delete("/auth/v1/admin/users/"+str(user_id)).raise_for_status()
            stack.callback(remove_user,uid)
            db.execute("insert into public.reclaim_profiles(id,campus_id,role,display_name) values(%s,%s,%s,%s)",(uid,run,"admin" if role=="staff" else "user","Synthetic "+role))
            login=public.post("/auth/v1/token?grant_type=password",json={"email":email,"password":password})
            login.raise_for_status()
            headers={"Authorization":"Bearer "+login.json()["access_token"]}
            users.append((uid,headers,email,password))
        owner,outsider,staff=users
        rid=uuid4()
        db.execute("insert into public.reclaim_reports(id,author_id,reviewer_id,campus_id,kind,name) values(%s,%s,%s,%s,'lost','Synthetic acceptance report')",(rid,owner[0],staff[0],run))
        def cleanup_report():
            with psycopg.connect(dsn,sslmode="require",connect_timeout=10,autocommit=True) as cleanup_db:
                cleanup_db.execute("delete from public.reclaim_reports where id=%s and campus_id=%s",(rid,run))
        stack.callback(cleanup_report)
        detail="/v1/reports/"+str(rid)
        assert api.get("/v1/me",headers=owner[1]).json()["id"]==str(owner[0])
        assert api.get(detail,headers=owner[1]).status_code==200
        assert api.get(detail,headers=outsider[1]).status_code==404
        assert api.get(detail,headers=staff[1]).status_code==200
        assert api.get("/v1/admin/cases",headers=outsider[1]).status_code==403
        assert api.get("/v1/admin/cases",headers=staff[1]).json()["items"][0]["id"]==str(rid)
        table="/rest/v1/reclaim_reports"
        assert public.get(table,headers=outsider[1],params={"id":"eq."+str(rid)}).json()==[]
        assert public.patch("/rest/v1/reclaim_profiles",headers=outsider[1],params={"id":"eq."+str(outsider[0])},json={"role":"admin"}).status_code in (401,403)
        assert api.get("/v1/me",headers=outsider[1]).json()["role"]=="user"
        assert public.get("/rest/v1/private_evidence",headers=owner[1]).status_code in (403,404)
        object_path="reclaim-evidence/"+run.hex+"/fixture.png"
        blob=b"synthetic storage isolation fixture"
        route="/storage/v1/object/"+object_path
        admin.post(route,content=blob,headers={"Content-Type":"image/png"}).raise_for_status()
        def remove_blob():admin.delete(route).raise_for_status()
        stack.callback(remove_blob)
        assert admin.get(route).content==blob
        for actor in (owner,outsider):
            assert public.get(route,headers=actor[1]).status_code in (400,401,403,404)
            assert public.post("/storage/v1/object/sign/"+object_path,headers=actor[1],json={"expiresIn":60}).status_code in (400,401,403,404)
        assert public.get("/storage/v1/object/public/"+object_path).status_code>=400
        # Supply only public config and this run's synthetic login to the browser harness.
        env={k:v for k,v in os.environ.items() if not any(x in k.upper() for x in ("SUPABASE","DATABASE_URL","SECRET","PASSWORD","TOKEN","VITE_"))}
        env.update(VITE_SUPABASE_URL=cfg.url,VITE_SUPABASE_PUBLISHABLE_KEY=cfg.publishable,VITE_API_BASE_URL="http://127.0.0.1:8137",
                   SUPABASE_URL=cfg.url,SUPABASE_PUBLISHABLE_KEY=cfg.publishable,WEB_ORIGIN="http://127.0.0.1:4187",
                   TEST_EMAIL=owner[2],TEST_PASSWORD=owner[3])
        runner=ROOT/"apps/web/node_modules/.bin"/("playwright.cmd" if os.name=="nt" else "playwright")
        subprocess.run([str(runner),"test","--config","playwright.hosted.config.ts"],cwd=ROOT/"apps/web",env=env,check=True)

