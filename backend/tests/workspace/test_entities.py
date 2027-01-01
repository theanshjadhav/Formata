import pytest
from app.workspace import engine, entities


def test_only_approved_names_change():
    raw = (
        b"id,org\n001,Apex Auto\n002,Apex Automotive\n"
        b"003,Summit Labs\n004,Summit Laboratories\n005,Apex Automotive\n"
    )
    asked = []

    def decide(pair):
        asked.append(pair)
        return pair.target == "Apex Auto"

    result = entities.review(raw, "org", decide)
    assert len(asked) == 2
    assert all(p.semantic == 1 and p.lexical < 1 for p in asked)
    assert engine.parse(result) == engine.parse(
        raw.replace(b"Apex Automotive", b"Apex Auto")
    )
    assert entities.review(raw, "org", lambda p: None) == raw
    with pytest.raises(ValueError, match="Protected"):
        entities.review(raw, "id", decide)


def test_direct_approvals_only():
    raw = b"org\nApex Tech\nApex Technology\nApex Technologies\n"
    seen = []
    result = entities.review(raw, "org", lambda p: seen.append(p) is None)
    assert len(seen) == 2
    assert all(p.target == "Apex Tech" for p in seen)
    assert engine.parse(result)[1] == [["Apex Tech"]] * 3
    assert entities.review(raw, "org", lambda p: "yes") == raw


def test_blocking_and_limits():
    assert not list(entities.candidates(["Apple", "Orange", "Apple", " "]))
    with pytest.raises(ValueError, match="Split"):
        list(entities.candidates(["Company " + str(i) for i in range(200)]))
    with pytest.raises(ValueError, match="Split"):
        list(entities.candidates(["x" * 257]))


def test_calibration_and_holdout():
    from evals.entities import TEST, counts, tune

    assert tune() == entities.THRESHOLD
    tp, fp, fn = counts(TEST, entities.THRESHOLD)
    assert tp >= 5 and fp <= 1 and fn <= 1


def test_explicit_terminal_decision(monkeypatch):
    from app.workspace.review_names import confirm

    replies = iter(["", "yes", "merge"])
    monkeypatch.setattr("builtins.input", lambda _: next(replies))
    pair = entities.Pair("A", "B", 1, 1)
    assert [confirm(pair) for _ in range(3)] == [False, False, True]
