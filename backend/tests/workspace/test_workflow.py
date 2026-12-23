import os
import tempfile

import pytest
from fastapi.testclient import TestClient
from hypothesis import given, strategies as st

storage = tempfile.TemporaryDirectory()
os.environ.update(
    DATABASE_URL="sqlite:///" + storage.name + "/test.db", FORMATA_STORAGE=storage.name
)
for name in ("REDIS_URL", "S3_BUCKET", "OPENAI_API_KEY"):
    os.environ.pop(name, None)

from app.workspace.api import app
from app.workspace import engine, planner

sample = b"id,name,date,amount\n001, Alice ,2024/12/25,23\n002,Bob,04/05/2024,\n002,Bob,04/05/2024,\n"


def task(client, path, **kwargs):
    response = client.post("/api/v1/" + path, **kwargs)
    assert response.status_code == 202, response.text
    return client.get("/api/v1/jobs/" + response.json()["job_id"]).json()


def test_workflow():
    with TestClient(app, headers={"x-formata": "workspace"}) as client:
        base = "/api/v1/"
        key = client.post(
            base + "datasets", files={"file": ("records.csv", sample)}
        ).json()["id"]
        path = "datasets/" + key
        assert TestClient(app).get(base + path).status_code == 404
        assert task(client, path + "/analyze")["status"] == "completed"
        plan = task(client, path + "/plans", json={})["result"]
        url = "plans/" + plan
        result = client.get(base + url).json()
        first = task(client, url + "/preview?revision=1")["result"]
        edit = {"revision": 1, "plan": result["plan"]}
        assert client.patch(base + url, json=edit).json()["revision"] == 2
        assert client.patch(base + url, json=edit).status_code == 409
        assert (
            client.post(
                base + "previews/" + first + "/approve", json={"confirmed": [0]}
            ).status_code
            == 409
        )
        second = task(client, url + "/preview?revision=2")["result"]
        preview = base + "previews/" + second
        execution = base + "executions/" + second
        assert client.get(execution + "/download").status_code == 409
        assert (
            client.post(preview + "/approve", json={"confirmed": []}).status_code == 409
        )
        for _ in range(2):
            assert (
                client.post(preview + "/approve", json={"confirmed": [0]}).status_code
                == 200
            )
        data = client.get(execution + "/download").content
        from hashlib import sha256

        assert sha256(data).hexdigest() == client.get(preview + "/diff").json()["sha"]
        assert b"001,Alice,2024-12-25" in data
        assert b"04/05/2024" in data
        assert client.get(execution + "/report").json()["report"]["removed"] == 1
        assert client.delete(base + path).status_code == 200
        assert client.get(execution + "/download").status_code == 404
        bad = client.post(
            base + "datasets", files={"file": ("bad.csv", b"a,b\n1,2,3\n")}
        ).json()
        assert task(client, "datasets/" + bad["id"] + "/analyze")["status"] == "failed"


def test_constraints():
    names, rows = engine.parse(sample)
    info = engine.profile(names, rows)
    for op in (
        {"type": "trim_whitespace", "column": 0},
        {"type": "normalize_case", "column": 1, "option": "exec"},
    ):
        with pytest.raises(ValueError):
            engine.validate(engine.Plan(operations=[op]), info)
    ctx = planner.context(info, "fix name and contact a@b.com")
    assert "Alice" not in str(ctx) and "a@b.com" not in str(ctx)
    with pytest.raises(ValueError):
        planner.compile_answer(
            planner.Answer(
                choices=[{"issue_id": "fake", "action": "default"}],
                classifications=[],
                questions=[],
            ),
            info,
        )


@given(st.lists(st.text(alphabet="ABC xyz0123,", max_size=20), min_size=1, max_size=20))
def test_identity(values):
    rows = [["001", v] for v in values]
    names = ["id", "label"]
    output, changes, _ = engine.execute(
        names, rows, engine.profile(names, rows), engine.Plan(operations=[])
    )
    assert engine.parse(output) == (names, rows)
    assert not changes


def test_model_boundary(monkeypatch):
    from types import SimpleNamespace
    import openai

    calls = []
    names, rows = engine.parse(sample)
    info = engine.profile(names, rows)
    monkeypatch.setenv("OPENAI_API_KEY", "test-only")

    def parse(**params):
        calls.append(params)
        assert "Alice" not in str(params["messages"])
        assert "001," not in str(params["messages"])
        choice = "1-whitespace" if len(calls) == 2 else "invented"
        answer = planner.Answer(
            choices=[{"issue_id": choice, "action": "default"}],
            classifications=[],
            questions=[],
        )
        return SimpleNamespace(
            usage=SimpleNamespace(
                total_tokens=30, prompt_tokens=20, completion_tokens=10
            ),
            choices=[SimpleNamespace(message=SimpleNamespace(parsed=answer))],
        )

    monkeypatch.setattr(
        openai,
        "OpenAI",
        lambda **kw: SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(parse=parse))
        ),
    )
    plan, _, trace = planner.suggest(info, "trim name", True)
    assert trace["mode"] == "ai" and trace["tokens"] == 60
    assert [s.type for s in plan.operations] == ["trim_whitespace"]
    assert plan.protected == [0]
    failed, warnings, trace = planner.suggest(
        info, "remove duplicates", True, current=plan
    )
    assert trace["mode"] == "fallback" and warnings and failed == plan


@pytest.mark.parametrize(
    "text,expected",
    [
        ("2025/01/02", "2025-01-02"),
        ("03/04/2025", None),
        ("2025-02-29", None),
        ("2024-02-29", "2024-02-29"),
        ("31/01/2024", "2024-01-31"),
    ],
)
def test_dates(text, expected):
    assert engine.date_value(text) == expected


def test_cleaning_and_limits():
    names, rows = engine.parse(b"id;value;label\n001;10;NA\n002;;abc\n003;20;ABC\n")
    info = engine.profile(names, rows)
    plan = engine.Plan(
        operations=[
            {"type": "impute_missing", "column": 1, "option": "median"},
            {"type": "map_categories", "column": 2, "mapping": {"abc": "ABC"}},
            {"type": "rename_column", "column": 2, "value": "description"},
        ]
    )
    output, _changes, report = engine.execute(names, rows, info, plan)
    assert engine.parse(output) == (
        ["id", "value", "description"],
        [["001", "10", "NA"], ["002", "15", "ABC"], ["003", "20", "ABC"]],
    )
    assert report["changes"] == 3
    assert rows[1][1] == ""
    with pytest.raises(ValueError):
        engine.parse(b"a,b\nx,y\n\n")
    with pytest.raises(ValueError):
        engine.parse(b"a,b\nx,y\n1,2,3")


def test_sdk_structured_output(monkeypatch):
    import json

    import httpx
    import openai

    names, rows = engine.parse(sample)
    info = engine.profile(names, rows)
    sdk = openai.OpenAI

    def respond(request):
        payload = json.loads(request.content)
        assert payload["response_format"]["type"] == "json_schema"
        assert payload["response_format"]["json_schema"]["strict"]
        assert "Alice" not in str(payload)
        return httpx.Response(
            200,
            json={
                "id": "test",
                "model": "gpt-4.1-mini",
                "object": "chat.completion",
                "created": 1,
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(
                                {
                                    "choices": [
                                        {
                                            "issue_id": "1-whitespace",
                                            "action": "default",
                                        }
                                    ],
                                    "classifications": [],
                                    "questions": [],
                                }
                            ),
                        },
                    }
                ],
            },
        )

    monkeypatch.setenv("OPENAI_API_KEY", "local-fixture")
    monkeypatch.setattr(
        openai,
        "OpenAI",
        lambda **options: sdk(
            http_client=httpx.Client(transport=httpx.MockTransport(respond)), **options
        ),
    )
    plan, _, trace = planner.suggest(info, "Only trim name", True)
    assert trace["mode"] == "ai", trace
    assert plan.operations == [engine.Operation(type="trim_whitespace", column=1)]


def test_recurring_import():
    with TestClient(app, headers={"x-formata": "workspace"}) as client:

        def ingest(raw):
            key = client.post(
                "/api/v1/datasets", files={"file": ("batch.csv", raw)}
            ).json()["id"]
            path = f"datasets/{key}"
            assert task(client, path + "/analyze")["status"] == "completed"
            return path

        original = ingest(sample)
        plan = task(client, original + "/plans", json={})["result"]
        source = task(client, f"plans/{plan}/preview?revision=1")["result"]
        batch = ingest(sample.replace(b"Alice", b"Carol"))
        suffix = f"/replay/{source}"
        url = "/api/v1/" + batch + suffix
        assert client.post(url).status_code == 409
        assert client.post(
            f"/api/v1/previews/{source}/approve", json={"confirmed": [0]}
        ).is_success
        with TestClient(app, headers={"x-formata": "workspace"}) as other:
            assert other.post(url).status_code == 404
        for raw in [
            sample.replace(b"id,name", b"name,id"),
            sample.replace(b"23", b"99"),
            sample.replace(b" Alice ", b""),
        ]:
            response = client.post("/api/v1/" + ingest(raw) + suffix)
            assert response.status_code == 409
            assert "review" in response.json()["detail"].lower()
        fresh = task(client, batch + suffix)["result"]
        download = f"/api/v1/executions/{fresh}/download"
        assert client.get(download).status_code == 409
        approve = f"/api/v1/previews/{fresh}/approve"
        assert client.post(approve, json={"confirmed": []}).status_code == 409
        assert client.post(approve, json={"confirmed": [0]}).is_success
        assert b"001,Carol," in client.get(download).content


def test_drift_rates_scale_with_batch_size():
    from app.workspace.drift import review_reason

    baseline = engine.profile(["email"], [[f"{i}@example.org"] for i in range(10)])
    rows = [[f"{i}@example.org"] for i in range(20)]
    rows[0] = ["invalid"]
    assert review_reason(baseline, engine.profile(["email"], rows)) is None
    rows[1] = ["invalid2"]
    assert review_reason(baseline, engine.profile(["email"], rows))
