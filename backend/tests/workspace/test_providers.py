import json
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from app.workspace import engine, planner, store
from app.workspace.api import app

BASE = "/api/v1/"
HEADERS = {"x-formata": "workspace"}


@pytest.fixture
def supabase(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_example")
    monkeypatch.setenv("SUPABASE_S3_SECRET", "private-secret")


def test_login_isolation_and_logout(monkeypatch, supabase):
    owner = str(uuid4())

    def user(url, **kwargs):
        assert url == "https://example.supabase.co/auth/v1/user"
        assert kwargs["headers"]["apikey"] == "sb_publishable_example"
        if kwargs["headers"]["Authorization"] != "Bearer verified":
            return httpx.Response(401, json={"error": "private"})
        return httpx.Response(200, json={"id": owner})

    monkeypatch.setattr(httpx, "get", user)
    with TestClient(app, headers=HEADERS) as a, TestClient(app, headers=HEADERS) as b:
        status = a.get(BASE + "session")
        assert status.json()["authenticated"] is False
        assert "private-secret" not in status.text
        endpoint = BASE + "login/supabase"
        assert a.post(endpoint, content=owner).status_code == 401
        assert a.post(endpoint, content="verified").status_code == 200
        assert a.get(BASE + "session").json()["authenticated"]
        ds = a.post(BASE + "datasets", files={"file": ("a.csv", b"id\n01\n")}).json()[
            "id"
        ]
        assert b.get(BASE + "datasets/" + ds).status_code == 404
        assert b.post(endpoint, content="verified").status_code == 200
        assert b.get(BASE + "datasets/" + ds).status_code == 200
        old = a.cookies["formata_session"]
        assert a.post(BASE + "logout").status_code == 200
        a.cookies.clear()
        a.cookies.set("formata_session", old)
        assert a.get(BASE + "datasets/" + ds).status_code == 401


def test_login_disabled(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    with TestClient(app, headers=HEADERS) as c:
        assert c.post(BASE + "login/supabase", content="verified").status_code == 404


def test_storage(monkeypatch, supabase):
    import boto3

    monkeypatch.setenv(
        "SUPABASE_S3_ENDPOINT", "https://example.storage.supabase.co/storage/v1/s3"
    )
    monkeypatch.setenv("SUPABASE_S3_ACCESS_KEY", "test")
    monkeypatch.setenv("SUPABASE_REGION", "ap-south-1")
    monkeypatch.setattr(boto3, "client", lambda service, **kwargs: kwargs)
    client = store.client()
    assert client["endpoint_url"].endswith("/storage/v1/s3")
    assert client["config"].s3["addressing_style"] == "path"
    assert client["aws_secret_access_key"] == "private-secret"
    assert client["region_name"] == "ap-south-1"


@pytest.mark.parametrize("result", ["success", "invalid", "limited"])
def test_groq(monkeypatch, result):
    import openai

    monkeypatch.setenv("FORMATA_AI_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_private")
    monkeypatch.setenv("OPENAI_API_KEY", "unrelated")
    calls = []
    real = openai.OpenAI

    def respond(request):
        calls.append(request)
        assert str(request.url) == "https://api.groq.com/openai/v1/chat/completions"
        assert request.headers["authorization"] == "Bearer gsk_private"
        assert b"PrivateAlice" not in request.content
        if result == "limited":
            return httpx.Response(429, json={"error": {"message": "private"}})
        data = {"choices": [], "classifications": [], "questions": []}
        content = json.dumps(data) if result == "success" else "malformed"
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": content},
                    }
                ],
                "usage": {
                    "total_tokens": 7,
                    "prompt_tokens": 4,
                    "completion_tokens": 3,
                },
            },
        )

    def fake(**kwargs):
        return real(
            **kwargs, http_client=httpx.Client(transport=httpx.MockTransport(respond))
        )

    monkeypatch.setattr(openai, "OpenAI", fake)
    info = engine.profile(["name"], [["PrivateAlice"]])
    planner.suggest(info)
    assert not calls
    _, _, trace = planner.suggest(info, hosted=True)
    assert len(calls) == 1
    assert trace["mode"] == ("ai" if result == "success" else "fallback")
    assert trace["provider"] == "groq"
    assert "private" not in str(trace)
    assert trace.get("cost_usd", 0) == 0


def test_upload_quota_by_owner(monkeypatch):
    monkeypatch.setenv("FORMATA_SOURCE_QUOTA_BYTES", "10")
    with TestClient(app, headers=HEADERS) as a, TestClient(app, headers=HEADERS) as b:
        path = BASE + "datasets"
        files = {"file": ("data.csv", b"name\nA\n")}
        first = a.post(path, files=files).json()["id"]
        assert a.post(path, files=files).status_code == 429
        assert b.post(path, files=files).is_success
        assert a.delete(path + "/" + first).is_success
        assert a.post(path, files=files).is_success


def test_groq_missing_key_never_switches_to_openai(monkeypatch):
    import openai

    monkeypatch.setenv("FORMATA_AI_PROVIDER", "groq")
    monkeypatch.setenv("OPENAI_API_KEY", "private")
    monkeypatch.setattr(openai, "OpenAI", lambda **kw: pytest.fail("wrong provider"))
    info = engine.profile(["name"], [[" Alice "]])
    plan, _, trace = planner.suggest(info, hosted=True)
    assert plan == planner.rules(info)
    assert trace["attempts"] == 0
