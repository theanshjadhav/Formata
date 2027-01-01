"""Exchange Supabase access tokens for short-lived Formata sessions."""

import os
import re
from uuid import UUID

import httpx
from fastapi import HTTPException


def public_config():
    url = os.getenv("SUPABASE_URL", "").rstrip("/")
    key = os.getenv("SUPABASE_PUBLISHABLE_KEY", "")
    if re.fullmatch(r"https://[a-z0-9-]+\.supabase\.co", url) and key.startswith(
        "sb_publishable_"
    ):
        return {"url": url, "key": key}
    return None


def verify(token):
    config = public_config()
    if not config:
        raise HTTPException(404, "Supabase login disabled")
    if not token or not re.fullmatch(rb"[A-Za-z0-9_.-]{1,8192}", token):
        raise HTTPException(401, "Invalid session")
    try:
        response = httpx.get(
            config["url"] + "/auth/v1/user",
            headers={
                "apikey": config["key"],
                "Authorization": "Bearer " + token.decode("ascii"),
            },
            timeout=8,
            follow_redirects=False,
            trust_env=False,
        )
        if response.status_code in (400, 401, 403):
            raise HTTPException(401, "Invalid session")
        if response.status_code != 200:
            raise HTTPException(503, "Sign-in unavailable")
        user = response.json()
        if user.get("is_anonymous"):
            raise HTTPException(401, "Account required")
        return config["url"], str(UUID(user["id"]))
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(503, "Sign-in unavailable") from None
