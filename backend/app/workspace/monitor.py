"""Read-only workspace check for a scheduler or monitoring agent."""

import argparse
import json
import math
import time

from sqlalchemy import func, select
from sqlalchemy.orm import Session


def check(session, *, since, queue_limit, budget):
    from .store import Record

    status = Record.data["status"].as_string()
    trace = Record.data["trace"]
    queued, failed = session.execute(
        select(
            func.count().filter(status == "queued"),
            func.count().filter(status == "failed", Record.created >= since),
        ).where(Record.kind == "job")
    ).one()
    fallbacks, invalid, cost = session.execute(
        select(
            func.count().filter(trace["mode"].as_string() == "fallback"),
            func.sum(trace["invalid_responses"].as_integer()),
            func.sum(trace["cost_usd"].as_float()),
        ).where(Record.kind == "plan", Record.created >= since)
    ).one()
    metrics = dict(
        queued=queued,
        failed=failed,
        fallbacks=fallbacks,
        invalid_responses=invalid or 0,
        cost_usd=cost or 0,
    )
    limits = {"queued": queue_limit, "cost_usd": budget}
    alerts = [key for key, value in metrics.items() if value >= limits.get(key, 1)]
    print(json.dumps({"metrics": metrics, "alerts": alerts}, allow_nan=False))
    return int(bool(alerts))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--minutes", type=int, default=15)
    parser.add_argument("--queue-limit", type=int, default=100)
    parser.add_argument("--budget-usd", type=float, required=True)
    args = parser.parse_args()
    if min(args.minutes, args.queue_limit, args.budget_usd) <= 0 or not math.isfinite(
        args.budget_usd
    ):
        parser.error("Limits and window must be positive and finite")
    try:
        from .store import db

        with Session(db) as session:
            return check(
                session,
                since=time.time() - args.minutes * 60,
                queue_limit=args.queue_limit,
                budget=args.budget_usd,
            )
    except Exception:
        # Database exceptions can include connection details and query parameters.
        print(json.dumps({"alerts": ["monitor_unavailable"]}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
