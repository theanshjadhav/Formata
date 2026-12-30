import json

import httpx
import pytest
from evals import runner


@pytest.fixture
def requests(monkeypatch):
    seen = []
    monkeypatch.setenv("FORMATA_LOCAL_MODEL", "fixture:1")
    monkeypatch.setenv("OPENAI_API_KEY", "never-send-this")
    monkeypatch.setenv("HTTP_PROXY", "http://proxy.invalid")
    monkeypatch.setenv("NO_PROXY", "")

    def respond(self, request):
        seen.append(request)
        answer = {
            "choices": [{"issue_id": "1-whitespace", "action": "default"}],
            "classifications": [],
            "questions": [],
        }
        return httpx.Response(
            200,
            json={
                "done": True,
                "message": {"content": json.dumps(answer)},
                "prompt_eval_count": 10,
                "eval_count": 4,
            },
        )

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", respond)
    return seen


def test_local_scoring_uses_filtered_schema_and_preserves_ids(requests):
    cases = runner.cases("test")
    next(cases)
    case = next(cases)
    assert not runner.evaluate(case, "rules")["instruction_pass"]
    result = runner.evaluate(case, "local")
    assert result["instruction_pass"] and result["protected"]
    assert (result["mode"], result["tokens"], result["model"]) == (
        "local",
        14,
        "fixture:1",
    )
    (request,) = requests
    assert str(request.url) == "http://127.0.0.1:11434/api/chat"
    assert "authorization" not in request.headers
    assert all(
        x not in request.content
        for x in (b"Person", b"example.org", b"customers_label", b"never-send-this")
    )
    assert (
        json.loads(request.content)["format"]
        == runner.planner.Answer.model_json_schema()
    )


@pytest.mark.parametrize(
    "reply",
    [
        "private-text",
        json.dumps(
            {
                "choices": [{"issue_id": "invented", "action": "default"}],
                "questions": [],
                "classifications": [],
            }
        ),
    ],
)
def test_invalid_local_answer_stops_scoring(requests, monkeypatch, reply):
    def invalid(self, request):
        return httpx.Response(200, json={"done": True, "message": {"content": reply}})

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", invalid)
    with pytest.raises(SystemExit, match="No local score"):
        runner.evaluate(next(runner.cases("test")), "local")


@pytest.mark.parametrize("model", ["", "example:cloud", "example-cloud"])
def test_missing_or_cloud_model_never_sends(requests, monkeypatch, model):
    monkeypatch.setenv("FORMATA_LOCAL_MODEL", model)
    with pytest.raises(SystemExit, match="No local score"):
        runner.evaluate(next(runner.cases("test")), "local")
    assert not requests


def test_local_redirect_never_followed(requests, monkeypatch):
    def redirect(self, request):
        requests.append(request)
        return httpx.Response(307, headers={"Location": "https://outside.invalid"})

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", redirect)
    with pytest.raises(SystemExit, match="No local score"):
        runner.evaluate(next(runner.cases("test")), "local")
    assert len(requests) == 1
