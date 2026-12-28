"""Browser-scoped LangGraph checkpoints for hosted deployments."""

import hashlib
import hmac
import os
import re
from functools import lru_cache
from uuid import uuid4

from fastapi import HTTPException, Request, Response
from langgraph.checkpoint.memory import MemorySaver

COOKIE = "__Host-nexus-session"
local_memory = MemorySaver()


@lru_cache(maxsize=1)
def postgres_pool():
    url = os.getenv("NEXUS_DATABASE_URL")
    if not url:
        raise RuntimeError("Persistent conversation storage is not configured.")

    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool

    def configure(connection):
        connection.execute("SET search_path TO nexus_memory")

    return ConnectionPool(
        url, min_size=0, max_size=2, timeout=8, open=True, configure=configure,
        kwargs={"autocommit": True, "prepare_threshold": None, "row_factory": dict_row,
                "connect_timeout": 6, "sslmode": "require"},
    )


@lru_cache(maxsize=1)
def checkpoint_store():
    if not (os.getenv("NEXUS_DATABASE_URL") or os.getenv("VERCEL") or os.getenv("NEXUS_VERCEL") == "1"):
        return local_memory

    from langgraph.checkpoint.postgres import PostgresSaver

    return PostgresSaver(postgres_pool())


def browser_thread_id(request: Request, response: Response, session_id: str) -> str:
    if not (os.getenv("NEXUS_DATABASE_URL") or os.getenv("VERCEL") or os.getenv("NEXUS_VERCEL") == "1"):
        return session_id

    secret = os.getenv("NEXUS_SESSION_SECRET", "").encode()
    if len(secret) < 32:
        raise HTTPException(503, "Hosted conversation storage is not configured.")
    if not 1 <= len(session_id) <= 128:
        raise HTTPException(422, "Invalid conversation ID.")

    def sign(value: str) -> str:
        return hmac.new(secret, value.encode(), hashlib.sha256).hexdigest()

    browser_id, _, signature = request.cookies.get(COOKIE, "").partition(".")
    if (not re.fullmatch(r"[0-9a-f]{32}", browser_id)
        or not re.fullmatch(r"[0-9a-f]{64}", signature)
        or not hmac.compare_digest(signature, sign(f"cookie:{browser_id}"))):
        browser_id = uuid4().hex
        response.set_cookie(
            COOKIE, f"{browser_id}.{sign(f'cookie:{browser_id}')}",
            max_age=30 * 24 * 60 * 60, secure=True, httponly=True, samesite="strict", path="/",
        )
    return sign(f"thread:{browser_id}:{session_id}")
