import json

from sqlalchemy import create_engine
from sqlalchemy.orm import Session


def test_alerts_are_aggregate_only(capsys, caplog):
    from app.workspace.monitor import check
    from app.workspace.store import Base, record

    db = create_engine("sqlite://")
    Base.metadata.create_all(db)
    secret = "private-cell sk-test-credential"
    with Session(db) as session:
        assert check(session, since=100, queue_limit=1, budget=0.5) == 0
        capsys.readouterr()
        for status, created in [
            ("queued", 1),
            ("failed", 1),
            ("failed", 101),
            ("running", 101),
        ]:
            record(
                session, "job", secret, secret, {"status": status, "error": secret}
            ).created = created
        for mode in ["fallback", "ai"]:
            record(
                session,
                "plan",
                secret,
                secret,
                {
                    "trace": {
                        "mode": mode,
                        "model": secret,
                        "invalid_responses": 1,
                        "cost_usd": 0.25,
                    }
                },
            ).created = 101
        record(session, "plan", secret, secret, {"trace": {"cost_usd": 99}}).created = 1
        record(
            session, "plan", secret, secret, {"trace": {"mode": "rules"}}
        ).created = 101
        assert check(session, since=100, queue_limit=1, budget=0.5) == 1
        output = capsys.readouterr()
        for value in secret.split():
            assert value not in output.out + output.err + caplog.text
        report = json.loads(output.out)
        assert report["metrics"] == {
            "queued": 1,
            "failed": 1,
            "fallbacks": 1,
            "invalid_responses": 2,
            "cost_usd": 0.5,
        }
        assert set(report["alerts"]) == set(report["metrics"])


def test_unavailable_database_hides_credentials(monkeypatch, capsys):
    import sys
    from app.workspace import monitor

    def unavailable(*args, **kwargs):
        raise RuntimeError("postgres://user:secret@db")

    monkeypatch.setattr(sys, "argv", ["monitor", "--budget-usd", "1"])
    monkeypatch.setattr(monitor, "Session", unavailable)
    assert monitor.main() == 2
    output = capsys.readouterr()
    assert json.loads(output.out) == {"alerts": ["monitor_unavailable"]}
    assert not output.err
