import json
import sys
from unittest.mock import MagicMock

import openai
import pytest
from evals import runner


def response(issue=None):
    answer = runner.planner.Answer(
        choices=[{"issue_id": issue, "action": "default"}] if issue else [],
        classifications=[],
        questions=[],
    )
    result = MagicMock(usage=None)
    result.choices[0].message.parsed = answer
    return result


def test_hybrid_records_retries_before_stopping_on_fallback(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "private-key")
    client = MagicMock()
    monkeypatch.setattr(openai, "OpenAI", client)
    parse = client.return_value.chat.completions.parse
    parse.side_effect = [
        response("invented"),
        response(),
        RuntimeError("private-error"),
    ]
    monkeypatch.setattr(
        sys, "argv", ["runner", "--system", "hybrid", "--output", str(tmp_path)]
    )
    with pytest.raises(SystemExit, match="No hybrid score"):
        runner.main()
    assert parse.call_count == 3
    assert not list(tmp_path.glob("*.json"))
    (log,) = tmp_path.glob("hybrid-test-*.jsonl")
    raw = log.read_text()
    events = [json.loads(line) for line in raw.splitlines()]
    assert [
        (e["repeat"], e["case"], e["rejected_plans"], e["fallback"]) for e in events
    ] == [(1, 1, 1, False), (1, 2, 0, True)]
    assert all(
        s not in raw for s in ("private-", "Person", "invented", "Fix whitespace")
    )


def test_repeated_rejection_preserves_identifiers(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    client = MagicMock()
    monkeypatch.setattr(openai, "OpenAI", client)
    client.return_value.chat.completions.parse.return_value = response("unknown")
    item = runner.evaluate(next(runner.cases("test")), "hybrid")
    assert item["protected"]
    assert item["mode"] == "fallback"
    assert item["rejected_plans"] == 2
