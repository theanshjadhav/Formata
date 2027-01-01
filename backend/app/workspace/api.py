import json
import os
import secrets
import time
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import (
    BackgroundTasks,
    Depends,
    FastAPI,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, StrictInt
from sqlalchemy import func, text
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError
from starlette.concurrency import run_in_threadpool

from . import accounts, drift, engine, formats
from .store import Base, Record, checksum, db, expire, purge, put, read, record, uid
from .tasks import broker, process


@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(db)
    expire()
    yield


app = FastAPI(title="Formata Workspace", lifespan=lifespan)
app.include_router(accounts.router)


@app.middleware("http")
async def session_cookie(request: Request, call_next):
    if request.method != "GET" and request.headers.get("x-formata") != "workspace":
        return JSONResponse({"detail": "Missing workspace header"}, 403)
    token = request.cookies.get(accounts.COOKIE)
    if request.url.path.rstrip("/") in {
        "/api/v1/login",
        "/api/v1/login/supabase",
        "/api/v1/logout",
        "/health",
    }:
        response = await call_next(request)
    elif token and token.startswith("acct."):
        request.state.owner = await run_in_threadpool(accounts.resolve, token)
        if not request.state.owner:
            response = JSONResponse({"detail": "Sign in again"}, 401)
            response.delete_cookie(accounts.COOKIE)
        else:
            response = await call_next(request)
    else:
        guest = token or secrets.token_urlsafe(32)
        request.state.owner = checksum(guest.encode())
        response = await call_next(request)
        if not token and request.url.path.rstrip("/") != "/api/v1/session":
            accounts.set_cookie(response, guest)
    response.headers["Cache-Control"] = "private, no-store"
    return response


@app.exception_handler(StaleDataError)
async def conflict(request, exc):
    return JSONResponse({"detail": "Concurrent edit. Reload this plan."}, 409)


@app.exception_handler(ValueError)
async def invalid(request, exc):
    return JSONResponse({"detail": str(exc)[:300]}, 422)


class Scope:
    def __init__(self, request: Request, tasks: BackgroundTasks):
        self.owner = request.state.owner
        self.tasks = tasks
        self.session = Session(db, expire_on_commit=False)

    def get(self, key, kind, lock=False):
        obj = self.session.get(Record, key, with_for_update=lock)
        if not obj or obj.owner != self.owner or obj.kind != kind:
            raise HTTPException(404, "Resource unavailable")
        dataset = self.session.get(Record, obj.dataset)
        if not dataset or dataset.created < time.time() - 86400:
            raise HTTPException(410, "Dataset expired")
        return obj

    def enqueue(self, dataset, **params):
        job = record(
            self.session,
            "job",
            dataset,
            self.owner,
            {"params": params, "status": "queued"},
        )
        self.session.commit()
        self.tasks.add_task(process.delay if broker else process.run, job.id)
        return {"job_id": job.id}


def scope(request: Request, tasks: BackgroundTasks):
    ctx = Scope(request, tasks)
    try:
        yield ctx
    finally:
        ctx.session.close()


def public(obj):
    return dict(
        id=obj.id,
        dataset=obj.dataset,
        revision=obj.revision,
        **{
            k: v
            for k, v in obj.data.items()
            if k not in ("source", "output", "diff", "params", "lease", "revision")
        },
    )


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.get("/api/v1/datasets")
def datasets(ctx=Depends(scope)):
    return [
        {"id": d.id, "name": d.data["name"], "analyzed": "info" in d.data}
        for d in ctx.session.query(Record)
        .filter_by(kind="dataset", owner=ctx.owner)
        .filter(Record.created > time.time() - 86400)
        .order_by(Record.created.desc())
    ]


@app.post("/api/v1/datasets")
def upload(file: UploadFile, ctx=Depends(scope)):
    fmt = (file.filename or "").lower().rpartition(".")[2]
    if "." not in (file.filename or "") or fmt not in {"csv", "xlsx", "json"}:
        raise ValueError("Choose a CSV, XLSX or JSON file")
    if len(datasets(ctx)) >= 20:
        raise HTTPException(429, "Delete a dataset to free space")
    raw = file.file.read(25_000_001)
    if len(raw) > 25_000_000:
        raise HTTPException(413, "File exceeds 25 MB")
    if limit := os.getenv("FORMATA_SOURCE_QUOTA_BYTES"):
        if db.dialect.name == "postgresql":
            ctx.session.execute(
                text("SELECT pg_advisory_xact_lock(hashtext(:owner))"),
                {"owner": ctx.owner},
            )
        used = (
            ctx.session.query(func.sum(Record.data["bytes"].as_integer()))
            .filter_by(kind="dataset", owner=ctx.owner)
            .filter(Record.created > time.time() - 86400)
            .scalar()
            or 0
        )
        if used + len(raw) > int(limit):
            raise HTTPException(
                429, "Source storage limit reached. Delete a dataset to free space."
            )
    key = uid()
    obj = record(
        ctx.session,
        "dataset",
        key,
        ctx.owner,
        {
            "format": fmt,
            "bytes": len(raw),
            "name": file.filename[:256],
            "source": put(key, raw),
            "sha": checksum(raw),
        },
        key,
    )
    ctx.session.commit()
    return public(obj)


@app.get("/api/v1/datasets/{key}")
def dataset(key: str, ctx=Depends(scope)):
    return public(ctx.get(key, "dataset"))


@app.get("/api/v1/datasets/{key}/history")
def history(key: str, ctx=Depends(scope)):
    ctx.get(key, "dataset")
    return [
        {
            "id": item.id,
            "created": item.created,
            "sha": item.data["sha"],
            "rows": item.data["report"]["rows"],
        }
        for item in ctx.session.query(Record)
        .filter_by(dataset=key, kind="preview", owner=ctx.owner)
        .order_by(Record.created.desc())
        if item.data.get("published")
    ]


@app.delete("/api/v1/datasets/{key}")
def remove(key: str, ctx=Depends(scope)):
    ctx.get(key, "dataset", True)
    purge(key)
    ctx.session.query(Record).filter_by(dataset=key).delete(synchronize_session=False)
    ctx.session.commit()
    return {"deleted": True}


@app.get("/api/v1/datasets/{key}/rows")
def rows(key: str, offset: int = Query(0, ge=0), ctx=Depends(scope)):
    obj = ctx.get(key, "dataset")
    names, data = formats.parse(read(obj.data["source"]), obj.data.get("format", "csv"))
    return {"columns": names, "rows": data[offset : offset + 50]}


@app.post("/api/v1/datasets/{key}/analyze", status_code=202)
def analyze(key: str, ctx=Depends(scope)):
    ctx.get(key, "dataset")
    return ctx.enqueue(key, kind="analysis")


@app.get("/api/v1/datasets/{key}/profile")
def profile(key: str, ctx=Depends(scope)):
    info = ctx.get(key, "dataset").data.get("info")
    if not info:
        raise HTTPException(409, "Run analysis first")
    return info


@app.get("/api/v1/datasets/{key}/issues")
def issues(key: str, ctx=Depends(scope)):
    return profile(key, ctx)["issues"]


class Prompt(BaseModel):
    instruction: str = Field(default="", max_length=1500)
    hosted: bool = False


def propose(key, body, ctx, current=None):
    profile(key, ctx)
    if body.hosted:
        count = (
            ctx.session.query(Record)
            .filter_by(kind="job", owner=ctx.owner)
            .filter(Record.created > time.time() - 3600)
            .count()
        )
        if count >= 60:
            raise HTTPException(429, "Session limit reached")
    return ctx.enqueue(key, kind="plan", current=current, **body.model_dump())


@app.post("/api/v1/datasets/{key}/plans", status_code=202)
def generate(key: str, body: Prompt, ctx=Depends(scope)):
    return propose(key, body, ctx)


@app.post("/api/v1/plans/{key}/refine", status_code=202)
def refine(key: str, body: Prompt, ctx=Depends(scope)):
    obj = ctx.get(key, "plan")
    return propose(obj.dataset, body, ctx, obj.data["plan"])


@app.get("/api/v1/jobs/{key}")
def job(key: str, ctx=Depends(scope)):
    return public(ctx.get(key, "job"))


@app.delete("/api/v1/jobs/{key}")
def cancel(key: str, ctx=Depends(scope)):
    obj = ctx.get(key, "job", True)
    if obj.data["status"] in ("queued", "running"):
        obj.data = {"status": "cancelled"}
        ctx.session.commit()
    return public(obj)


def reviewed_plan(obj, ctx):
    counts = {"accept": 0, "reject": 0, "edit": 0}
    rows = ctx.session.query(Record.data).filter_by(
        kind="feedback", owner=ctx.owner, dataset=obj.dataset
    )
    for (data,) in rows:
        # Older clients send a boolean via the operations endpoint.
        outcome = data.get("outcome") or ("accept" if data["accepted"] else "reject")
        counts[outcome] += 1
    return {**public(obj), "feedback": counts}


@app.get("/api/v1/plans/{key}")
def get_plan(key: str, ctx=Depends(scope)):
    return reviewed_plan(ctx.get(key, "plan"), ctx)


class Decision(BaseModel, extra="forbid"):
    index: int = Field(ge=0, strict=True)
    outcome: Literal["accept", "reject", "edit"]


class Edit(BaseModel):
    decisions: list[Decision] = Field(default_factory=list, max_length=200)
    revision: int
    plan: engine.Plan


@app.patch("/api/v1/plans/{key}")
def edit(key: str, body: Edit, ctx=Depends(scope)):
    obj = ctx.get(key, "plan", True)
    if obj.revision != body.revision:
        raise HTTPException(409, "Stale plan")
    engine.validate(body.plan, profile(obj.dataset, ctx))
    indices = {item.index for item in body.decisions}
    if len(indices) != len(body.decisions) or any(
        i >= len(obj.data["plan"]["operations"]) for i in indices
    ):
        raise ValueError("Duplicate or unknown recommendation")
    for item in body.decisions:
        record(
            ctx.session,
            "feedback",
            obj.dataset,
            ctx.owner,
            {"plan": key, "revision": body.revision, **item.model_dump()},
        )
    obj.data = {**obj.data, "plan": body.plan.model_dump(), "edit_id": uid()}
    ctx.session.commit()
    return reviewed_plan(obj, ctx)


@app.post("/api/v1/plans/{key}/preview", status_code=202)
def preview(key: str, revision: int, ctx=Depends(scope)):
    obj = ctx.get(key, "plan")
    if obj.revision != revision:
        raise HTTPException(409, "Stale plan")
    return ctx.enqueue(obj.dataset, kind="preview", plan_id=key, revision=revision)


@app.get("/api/v1/previews/{key}/diff")
def diff(key: str, offset: int = Query(0, ge=0), ctx=Depends(scope)):
    obj = ctx.get(key, "preview")
    return {
        **public(obj),
        "changes": json.loads(read(obj.data["diff"]))[offset : offset + 50],
    }


class Approval(BaseModel):
    confirmed: list[StrictInt]


@app.post("/api/v1/previews/{key}/approve")
def approve(key: str, body: Approval, ctx=Depends(scope)):
    obj = ctx.get(key, "preview", True)
    data = obj.data
    if data.get("published"):
        return {"id": key}
    plan = ctx.get(data["plan_id"], "plan", True)
    if data["revision"] != plan.revision or data["engine"] != engine.ENGINE:
        raise HTTPException(409, "Preview expired after edit")
    for i, op in enumerate(data["plan"]["operations"]):
        if op["type"] in engine.HIGH and i not in body.confirmed:
            raise HTTPException(409, "Confirm each high-risk step")
    if checksum(read(data["output"])) != data["sha"]:
        raise HTTPException(409, "Candidate checksum failed")
    plan.data = {**plan.data, "approved_preview": key}
    obj.data = {**data, "published": True}
    try:
        ctx.session.commit()
    except StaleDataError:
        # SQLite ignores FOR UPDATE. A concurrent approval of this same
        # preview is an idempotent replay, but a plan edit is still a conflict.
        ctx.session.rollback()
        if not ctx.get(key, "preview").data.get("published"):
            raise
    return {"id": key}


def published(key, ctx):
    obj = ctx.get(key, "preview")
    if not obj.data.get("published"):
        raise HTTPException(409, "Approve the preview first")
    return obj


@app.get("/api/v1/executions/{key}/download")
def download(key: str, ctx=Depends(scope)):
    obj = published(key, ctx)
    raw = read(obj.data["output"])
    if checksum(raw) != obj.data["sha"]:
        raise HTTPException(409, "Output integrity check failed")
    return Response(
        raw,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=cleaned.csv"},
    )


@app.get("/api/v1/executions/{key}/report")
def report(key: str, ctx=Depends(scope)):
    obj = published(key, ctx)
    return {**public(obj), "audit": json.loads(read(obj.data["diff"]))}


@app.post("/api/v1/plans/{key}/recipe")
def recipe(key: str, ctx=Depends(scope)):
    obj = ctx.get(key, "plan")
    return {
        "engine": engine.ENGINE,
        "columns": [c["name"] for c in profile(obj.dataset, ctx)["columns"]],
        "plan": obj.data["plan"],
    }


@app.post("/api/v1/operations/{key}/feedback")
def feedback(key: str, index: int, accepted: bool, ctx=Depends(scope)):
    obj = ctx.get(key, "plan")
    if not 0 <= index < len(obj.data["plan"]["operations"]):
        raise ValueError("Unknown step")
    record(
        ctx.session,
        "feedback",
        obj.dataset,
        ctx.owner,
        {"plan": key, "revision": obj.revision, "index": index, "accepted": accepted},
    )
    ctx.session.commit()
    return {"saved": True}


@app.post("/api/v1/convert/{direction}")
def convert(direction: str, file: UploadFile):
    raw = file.file.read(25_000_001)
    if len(raw) > 25_000_000:
        raise HTTPException(413, "Maximum upload is 25 MB")
    if direction == "csv-to-json":
        names, rows = engine.parse(raw)
        return JSONResponse([dict(zip(names, row)) for row in rows])
    if direction == "json-to-csv":
        data = json.loads(raw)
        if isinstance(data, dict):
            data = data.get("records")
        if (
            not isinstance(data, list)
            or not data
            or not all(isinstance(row, dict) for row in data)
        ):
            raise ValueError("Expected a JSON array of records")
        names = list(dict.fromkeys(key for row in data for key in row))
        return Response(
            engine.encode(names, ([row.get(k) for k in names] for row in data)),
            media_type="text/csv",
        )
    raise HTTPException(404)


@app.post("/api/v1/datasets/{key}/replay/{execution}", status_code=202)
def replay(key: str, execution: str, ctx=Depends(scope)):
    """Schedule a fresh preview for an analyzed import using an approved snapshot."""
    incoming = profile(key, ctx)
    source = published(execution, ctx)
    if source.data["engine"] != engine.ENGINE:
        raise HTTPException(409, "Engine changed. Review the recipe.")
    reason = drift.review_reason(profile(source.dataset, ctx), incoming)
    if reason:
        raise HTTPException(409, f"{reason}. Review the import before proceeding.")
    plan = engine.Plan.model_validate(source.data["plan"])
    engine.validate(plan, incoming)
    obj = record(
        ctx.session,
        "plan",
        key,
        ctx.owner,
        {
            "plan": plan.model_dump(),
            "questions": [],
            "trace": {"mode": "replay", "tokens": 0, "replayed_from": execution},
        },
    )
    ctx.session.flush()
    return ctx.enqueue(key, kind="preview", plan_id=obj.id, revision=obj.revision)
