"""Optional operator-provisioned accounts. Never persist bearer credentials."""

import json
import os
import secrets
import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from .store import Record, checksum, db, record

router = APIRouter(prefix="/api/v1")
COOKIE = "formata_session"
TTL = 86400


def set_cookie(response, token):
    response.set_cookie(
        COOKIE,
        token,
        httponly=True,
        samesite="strict",
        secure=os.getenv("SECURE_COOKIE") == "1",
        max_age=TTL,
    )


def account(digest):
    try:
        keys = json.loads(os.getenv("FORMATA_ACCOUNTS", "{}"))
    except ValueError:
        return None
    name = keys.get(digest) if isinstance(keys, dict) else None
    if isinstance(name, str) and name.strip():
        return "account:" + checksum(name.encode())
    return None


def session_id(token):
    return "login:" + checksum(token.encode())


def resolve(token):
    with Session(db) as session:
        login = session.get(Record, session_id(token))
        if (
            login
            and login.created > time.time() - TTL
            and account(login.data["key_hash"]) == login.owner
        ):
            return login.owner
    return None


def revoke(session, token):
    if token.startswith("acct."):
        session.query(Record).filter_by(kind="login", id=session_id(token)).delete()


async def credentials(request: Request):
    key = bytearray()
    async for chunk in request.stream():
        if len(key) + len(chunk) > 128:
            raise HTTPException(401, "Invalid credentials")
        key.extend(chunk)
    digest = checksum(key)
    owner = account(digest)
    if len(key) < 32 or not owner:
        raise HTTPException(401, "Invalid credentials")
    return digest, owner


@router.post("/login")
def login(request: Request, response: Response, identity=Depends(credentials)):
    digest, owner = identity
    token = "acct." + secrets.token_urlsafe(32)
    sid = session_id(token)
    with Session(db) as session:
        revoke(session, request.cookies.get(COOKIE, ""))
        session.query(Record).filter(
            Record.kind == "login", Record.created <= time.time() - TTL
        ).delete()
        record(session, "login", sid, owner, {"key_hash": digest}, key=sid)
        session.commit()
    set_cookie(response, token)
    return {"authenticated": True}


@router.post("/logout")
def logout(request: Request, response: Response):
    with Session(db) as session:
        revoke(session, request.cookies.get(COOKIE, ""))
        session.commit()
    response.delete_cookie(COOKIE)
    return {"authenticated": False}
