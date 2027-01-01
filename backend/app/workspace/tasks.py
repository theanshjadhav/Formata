import json
import os
import time

from celery import Celery
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from . import engine, formats, planner
from .store import Record, checksum, db, expire, put, read, record, uid

broker = os.getenv("REDIS_URL")
queue = Celery("formata", broker=broker or "memory://")
queue.conf.update(
    task_ignore_result=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_time_limit=300,
    beat_schedule={"recover": {"task": "recover", "schedule": 60}},
)


def work(session, job, params):
    dataset = session.get(Record, job.dataset)
    raw = read(dataset.data["source"])
    if checksum(raw) != dataset.data["sha"]:
        raise ValueError("Source checksum mismatch")
    fmt = dataset.data.get("format", "csv")
    names, rows = formats.parse(raw, fmt)
    kind = params["kind"]
    if kind == "analysis":
        info = engine.profile(names, rows)
        dataset.data = {**dataset.data, "info": info}
        return dataset.id
    info = dataset.data["info"]
    if kind == "plan":
        current = (
            engine.Plan.model_validate(params["current"])
            if params.get("current")
            else None
        )
        plan, questions, trace = planner.suggest(
            info, params["instruction"], params["hosted"], current
        )
        return record(
            session,
            "plan",
            dataset.id,
            job.owner,
            {"plan": plan.model_dump(), "questions": questions, "trace": trace},
        ).id
    plan = session.get(Record, params["plan_id"])
    if plan.revision != params["revision"]:
        raise ValueError("Plan changed. Preview again.")
    output, changes, report = engine.execute(
        names, rows, info, engine.Plan.model_validate(plan.data["plan"])
    )
    if fmt != "csv":
        report.update(
            source_format=fmt,
            source_columns=names,
            source_row_offset=1 if fmt == "xlsx" else -1,
        )
    return record(
        session,
        "preview",
        dataset.id,
        job.owner,
        {
            "plan_id": plan.id,
            "revision": plan.revision,
            "engine": engine.ENGINE,
            "source_sha": dataset.data["sha"],
            "output": put(dataset.id, output),
            "sha": checksum(output),
            "plan": plan.data["plan"],
            "diff": put(dataset.id, json.dumps(changes).encode()),
            "report": report,
        },
    ).id


@queue.task(name="process")
def process(key):
    with Session(db, expire_on_commit=False) as session:
        job = session.get(Record, key)
        if not job or job.data["status"] != "queued":
            return
        params = job.data["params"]
        job.data = {
            **job.data,
            "status": "running",
            "started": time.time(),
            "lease": uid(),
        }
        try:
            session.commit()
            result = work(session, job, params)
            job.data = {"status": "completed", "result": result}
            session.commit()
        except StaleDataError:
            session.rollback()
        except Exception as exc:
            lease = job.__dict__.get("data", {}).get("lease")
            session.rollback()
            job = session.get(Record, key)
            if (
                not job
                or job.data.get("lease") != lease
                or job.data["status"] != "running"
            ):
                return
            if isinstance(exc, ValueError):
                job.data = {"status": "failed", "error": str(exc)[:300]}
            elif broker and job.data.get("retry", 0) < 3:
                job.data = {
                    "status": "queued",
                    "params": params,
                    "retry": job.data.get("retry", 0) + 1,
                }
            else:
                job.data = {
                    "status": "failed",
                    "error": "Processing failed. Please retry.",
                }
            session.commit()


@queue.task(name="recover")
def recover():
    expire()
    with Session(db) as session:
        for job in session.query(Record).filter_by(kind="job"):
            if (
                job.data["status"] == "running"
                and time.time() - job.data["started"] > 360
            ):
                attempts = job.data.get("retry", 0)
                job.data = (
                    {**job.data, "status": "queued", "retry": attempts + 1}
                    if attempts < 3
                    else {"status": "failed", "error": "Worker timeout"}
                )
                session.commit()
            if job.data["status"] == "queued":
                process.delay(job.id)
