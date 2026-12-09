import time
from types import SimpleNamespace
from uuid import uuid4

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from app.config import Settings
from app.main import create_app

URL = "https://abcdefghijklmnopqrst.supabase.co"
subject, campus, report = (str(uuid4()) for _ in range(3))
key = ec.generate_private_key(ec.SECP256R1())

def token(**changes):
    claims = dict(sub=subject, iss=URL+"/auth/v1", aud="authenticated", role="authenticated", iat=int(time.time()),exp=int(time.time())+60)
    return jwt.encode(claims|changes, key, algorithm="ES256", headers={"kid":"test"})

@pytest.fixture
def api():
    def remote(req):
        assert req.headers['apikey'].startswith('sb_publishable_')
        if req.url.path.endswith("profiles"):
            assert req.url.params['id']=="eq."+subject
            return httpx.Response(200,json=[dict(id=subject,campus_id=campus,role="user",display_name="Fixture",locale="en")])
        if req.url.path.endswith("reports"):
            assert req.url.params['author_id']=="eq."+subject
            rows=[dict(id=report,name="Fixture",kind="lost",status="open",revision=1)] if req.url.params.get('id')=="eq."+report else []
            return httpx.Response(200,json=rows)
        return httpx.Response(200,json={})
    settings=Settings(URL,"sb_publishable_test","http://127.0.0.1:5173")
    keys=SimpleNamespace(get_signing_key_from_jwt=lambda _:SimpleNamespace(key=key.public_key(),algorithm_name="ES256"))
    with TestClient(create_app(settings,transport=httpx.MockTransport(remote),signing_keys=keys)) as client:
        yield client

@pytest.mark.parametrize("claims",[{"aud":"other"},{"iss":"wrong"},{"role":"service_role"},{"exp":1},{"sub":"invalid"}])
def test_reject_invalid_claims(api,claims):
    assert api.get("/v1/me",headers={"Authorization":"Bearer "+token(**claims)}).status_code==401

def test_signature_and_missing_token(api):
    assert api.get("/v1/me").status_code==401
    wrong=jwt.encode({"sub":subject},ec.generate_private_key(ec.SECP256R1()),algorithm="ES256",headers={"kid":"test"})
    assert api.get("/v1/me",headers={"Authorization":"Bearer "+wrong}).status_code==401

def test_scoped_reads(api):
    headers={"Authorization":"Bearer "+token(user_metadata={"role":"admin"})}
    assert api.get("/v1/me",headers=headers).json()["role"]=="user"
    assert api.get("/v1/admin/cases",headers=headers).status_code==403
    assert api.get("/v1/reports/"+report,headers=headers).status_code==200
    assert api.get("/v1/reports/"+str(uuid4()),headers=headers).status_code==404
    assert api.get("/v1/reports?limit=99",headers=headers).status_code==422
    invalid_query = api.get("/v1/reports?limit=99", headers=headers)
    assert invalid_query.status_code == 422
    body = invalid_query.json()
    assert body["code"] == "validation_error"
    assert "request_id" in body
    assert body["field_errors"]
    ready = api.get("/v1/health/ready").json()
    assert ready["status"] == "ready"
    assert ready["scope"] == "auth"

def test_config_fails_closed():
    with pytest.raises(ValueError): Settings(URL,"sb_secret_test","http://localhost:5173")
    with pytest.raises(ValueError): Settings("http://localhost","sb_publishable_test","http://localhost:5173")
    with pytest.raises(ValueError): Settings(URL,"sb_publishable_test","http://example.com")
    prod = Settings(URL,"sb_publishable_test","https://reclaim-ai.vercel.app,http://127.0.0.1:5173", serverless=True)
    assert prod.allowed_origins == ["https://reclaim-ai.vercel.app", "http://127.0.0.1:5173"]
    assert prod.serverless is True


def test_admin_scope_pagination_and_unassigned_denial():
    admin_id, report_one, report_two, unassigned_id = (str(uuid4()) for _ in range(4))
    if report_one > report_two:
        report_one, report_two = report_two, report_one

    def remote(req):
        if req.url.path.endswith("profiles"):
            return httpx.Response(200, json=[dict(id=admin_id, campus_id=campus, role="admin", display_name="Staff Reviewer", locale="en")])
        if req.url.path.endswith("reports"):
            if req.url.params.get("id") == "eq." + unassigned_id:
                assert req.url.params["or"] == f"(author_id.eq.{admin_id},reviewer_id.eq.{admin_id})"
                return httpx.Response(200, json=[])
            if req.url.params.get("id") == "eq." + report_one:
                return httpx.Response(200, json=[dict(id=report_one, name="Assigned earbuds", kind="lost", status="open", revision=2)])
            assert req.url.params["reviewer_id"] == "eq." + admin_id
            assert req.url.params["campus_id"] == "eq." + campus
            if req.url.params.get("id") == "gt." + report_one:
                return httpx.Response(200, json=[dict(id=report_two, name="Assigned camera", kind="found", status="open", revision=1)])
            return httpx.Response(200, json=[
                dict(id=report_one, name="Assigned earbuds", kind="lost", status="open", revision=2),
                dict(id=report_two, name="Assigned camera", kind="found", status="open", revision=1),
            ])
        return httpx.Response(200, json={})

    settings = Settings(URL, "sb_publishable_test", "http://127.0.0.1:5173")
    keys = SimpleNamespace(get_signing_key_from_jwt=lambda _: SimpleNamespace(key=key.public_key(), algorithm_name="ES256"))
    admin_token = jwt.encode(
        dict(sub=admin_id, iss=URL + "/auth/v1", aud="authenticated", role="authenticated", iat=int(time.time()), exp=int(time.time()) + 60),
        key,
        algorithm="ES256",
        headers={"kid": "test"},
    )
    headers = {"Authorization": "Bearer " + admin_token}
    with TestClient(create_app(settings, transport=httpx.MockTransport(remote), signing_keys=keys)) as client:
        page_one = client.get("/v1/admin/cases?limit=1", headers=headers)
        assert page_one.status_code == 200
        assert page_one.headers["cache-control"] == "no-store"
        assert page_one.json() == {
            "items": [{"id": report_one, "name": "Assigned earbuds", "kind": "lost", "status": "open", "revision": 2}],
            "next_cursor": report_one,
        }
        page_two = client.get(f"/v1/admin/cases?limit=1&cursor={report_one}", headers=headers)
        assert page_two.status_code == 200
        assert page_two.json() == {
            "items": [{"id": report_two, "name": "Assigned camera", "kind": "found", "status": "open", "revision": 1}],
            "next_cursor": None,
        }
        assert client.get("/v1/reports/" + report_one, headers=headers).status_code == 200
        denied = client.get("/v1/reports/" + unassigned_id, headers=headers)
        assert denied.status_code == 404
        assert denied.json()["code"] == "not_found"


def test_unenrolled_member_symmetric_alg_and_error_envelopes():
    from jwt.exceptions import PyJWKClientConnectionError

    def remote_empty(req):
        if req.url.path.endswith("profiles"):
            return httpx.Response(200, json=[])
        if req.url.path.endswith("/auth/v1/health"):
            return httpx.Response(503, json={"status": "down"})
        return httpx.Response(200, json={})

    settings = Settings(URL, "sb_publishable_test", "http://127.0.0.1:5173")
    keys = SimpleNamespace(get_signing_key_from_jwt=lambda _: SimpleNamespace(key=key.public_key(), algorithm_name="ES256"))
    with TestClient(create_app(settings, transport=httpx.MockTransport(remote_empty), signing_keys=keys)) as client:
        assert client.get("/v1/health/live").json() == {"status": "live"}
        assert client.get("/v1/health/ready").status_code == 503

        unenrolled = client.get("/v1/me", headers={"Authorization": "Bearer " + token()})
        assert unenrolled.status_code == 403
        assert unenrolled.headers["cache-control"] == "no-store"
        assert unenrolled.json()["code"] == "forbidden"

        hs_token = jwt.encode(
            dict(sub=subject, iss=URL + "/auth/v1", aud="authenticated", role="authenticated", iat=int(time.time()), exp=int(time.time()) + 60),
            "not-allowed-symmetric-secret-32b",
            algorithm="HS256",
            headers={"kid": "test"},
        )
        assert client.get("/v1/me", headers={"Authorization": "Bearer " + hs_token}).status_code == 401

        no_kid = jwt.encode(
            dict(sub=subject, iss=URL + "/auth/v1", aud="authenticated", role="authenticated", iat=int(time.time()), exp=int(time.time()) + 60),
            key,
            algorithm="ES256",
        )
        assert client.get("/v1/me", headers={"Authorization": "Bearer " + no_kid}).status_code == 401

    def failing_jwks(_token):
        raise PyJWKClientConnectionError("network error")

    with TestClient(create_app(settings, transport=httpx.MockTransport(remote_empty), signing_keys=SimpleNamespace(get_signing_key_from_jwt=failing_jwks))) as client:
        jwks_down = client.get("/v1/me", headers={"Authorization": "Bearer " + token()})
        assert jwks_down.status_code == 503
        assert jwks_down.json()["code"] == "unavailable"

