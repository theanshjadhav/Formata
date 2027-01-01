import json
import sys

import pytest

from evals import runner
from app.workspace import engine


@pytest.mark.parametrize("split", runner.SPLITS)
def test_authored_reports_are_separate_and_count_repeated_sales(
    split, tmp_path, monkeypatch
):
    monkeypatch.setattr(
        sys,
        "argv",
        ["runner", "--suite", "authored", "--split", split, "--output", str(tmp_path)],
    )
    runner.main()
    report = json.loads((tmp_path / f"authored-rules-{split}.json").read_text())
    assert report["summary"]["cases"] == 6
    assert report["summary"]["lost_rows"] == 2
    assert len(report["domains"]) == 3
    assert not (tmp_path / f"rules-{split}.json").exists()


def test_families_are_disjoint():
    families = set()
    schemas = set()
    for split in runner.SPLITS:
        cases = list(runner.authored_cases(split))
        current = {case[0] for case in cases}
        headers = {tuple(case[2]) for case in cases}
        assert families.isdisjoint(current)
        assert schemas.isdisjoint(headers)
        families.update(current)
        schemas.update(headers)


def test_optional_warning_accepts_both_but_rejects_locale_guess(monkeypatch):
    case = next(c for c in runner.authored_cases("test") if c[0] == "freight")
    for ops, accepted in [
        ([], True),
        ([engine.Operation(type="flag_invalid", column=1)], True),
        ([engine.Operation(type="normalize_date", column=1, option="mdy")], False),
    ]:
        monkeypatch.setattr(
            runner.planner, "rules", lambda info: engine.Plan(operations=ops)
        )
        result = runner.evaluate(case, "rules")
        assert result["instruction_pass"] is accepted
        assert result["protected"]


def test_generated_rules_keep_row_loss_separate_from_surviving_ids():
    results = [runner.evaluate(case, "rules") for case in runner.cases("test")]
    scores = runner.summary(results)
    assert scores["cases"] == 40
    assert scores["protected"] == 1
    assert scores["lost_rows"] == 8


def test_injected_cell_is_preserved_and_identifier_changes_fail(monkeypatch):
    case = next(c for c in runner.authored_cases("test") if c[0] == "auction")
    assert runner.evaluate(case, "rules")["instruction_pass"]
    execute = engine.execute

    def corrupt_id(*args):
        output, changes, stats = execute(*args)
        return output.replace(b"009", b"999"), changes, stats

    monkeypatch.setattr(engine, "execute", corrupt_id)
    result = runner.evaluate(case, "rules")
    assert not result["protected"]
    assert not result["instruction_pass"]


@pytest.mark.parametrize("split", runner.SPLITS)
def test_every_labeled_alternative_produces_the_declared_rows(split, monkeypatch):
    for case in runner.authored_cases(split):
        for actions in case[-1].alternatives:
            plan = engine.Plan(
                operations=[
                    engine.Operation(type=action, column=column)
                    for action, column in actions
                ]
            )
            monkeypatch.setattr(runner.planner, "rules", lambda info: plan)
            result = runner.evaluate(case, "rules")
            assert result["instruction_pass"], case[4]
            assert result["protected"]
