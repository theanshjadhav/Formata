from types import SimpleNamespace

import pytest

from app.workspace import engine, planner
from evals.runner import cases, evaluate


@pytest.fixture
def table():
    names = ["id", "name", "city", "date"]
    rows = [[" 001 ", " Pat ", " Rome ", "2025/01/02"]] * 2
    return names, rows, engine.profile(names, rows)


def test_trim_only_respects_user_protection_and_retains_rows(table):
    names, rows, info = table
    draft = planner.rules(info)
    draft.operations = [op for op in draft.operations if op.column != 2]
    draft.protected.append(2)
    plan, _, trace = planner.suggest(
        info,
        "Only trim whitespace. Preserve duplicates and every other field.",
        current=draft,
    )
    assert trace["mode"] == "scoped"
    assert plan.protected == [0, 2]
    assert (
        engine.parse(engine.execute(names, rows, info, plan)[0])[1]
        == [[" 001 ", "Pat", " Rome ", "2025/01/02"]] * 2
    )


def test_preserve_duplicates_changes_only_existing_removal(table):
    _, _, info = table
    draft = planner.rules(info)
    draft.operations = draft.operations[:2]
    plan, _, _ = planner.suggest(info, "Keep duplicates", current=draft)
    assert plan.operations == draft.operations[1:]
    assert len(draft.operations) == 2


def test_restricted_evaluation():
    results = [evaluate(c, "scoped") for c in cases("test") if c[4].startswith("Only")]
    assert len(results) == 20
    assert all(
        r["instruction_pass"] and r["protected"] and not r["lost_rows"] for r in results
    )


@pytest.mark.parametrize(
    "request_text,choices",
    [
        ("Only trim the name column. Preserve duplicates and dates.", ["2-whitespace"]),
        ("Normalize dates and keep duplicates", ["0-exact_duplicates"]),
        ("Keep all rows. Remove exact duplicates.", ["0-exact_duplicates"]),
        ("Trim missing_column", ["2-whitespace"]),
        ("Predict future purchases", []),
    ],
)
def test_reject_invalid_refinement(monkeypatch, table, request_text, choices):
    import openai

    _, _, info = table
    draft = engine.Plan(
        operations=[engine.Operation(type="trim_whitespace", column=1)], protected=[0]
    )
    answer = planner.Answer(
        choices=[{"issue_id": i, "action": "default"} for i in choices],
        questions=[] if choices else ["Unsupported"],
        classifications=[],
    )
    response = SimpleNamespace(
        usage=None, choices=[SimpleNamespace(message=SimpleNamespace(parsed=answer))]
    )
    monkeypatch.setenv("OPENAI_API_KEY", "fixture")
    monkeypatch.setattr(
        openai,
        "OpenAI",
        lambda **kw: SimpleNamespace(
            chat=SimpleNamespace(
                completions=SimpleNamespace(parse=lambda **args: response)
            )
        ),
    )
    plan, questions, trace = planner.suggest(info, request_text, True, draft)
    assert plan == draft and questions and trace["mode"] == "fallback"


def test_declining_a_requested_removal_keeps_ids():
    case = next(c for c in cases("test") if ("remove_exact_duplicates", 0) in c[-1])
    result = evaluate(case, "scoped")
    assert result["protected"] and not result["instruction_pass"]


@pytest.mark.parametrize(
    "text", ["Only trim unknown", "Forecast sales", "Trim name and drop all rows"]
)
def test_unsupported_local_request_retains_draft(table, text):
    _, _, info = table
    current = planner.rules(info)
    result, warnings, trace = planner.suggest(info, text, current=current)
    assert result == current and warnings and trace["mode"] != "scoped"


def test_explicit_duplicate_removal_still_requires_confirmation(table):
    from app.workspace.scope import check_scope

    _, _, info = table
    plan = engine.Plan(
        operations=[engine.Operation(type="remove_exact_duplicates", column=0)]
    )
    engine.validate(plan, info)
    check_scope(plan, "Remove exact duplicates.", None)
    assert plan.operations[0].type in engine.HIGH
