"""Shared quotas for hosted requests that invoke Groq."""

import hmac
import ipaddress
import os
from functools import lru_cache

from fastapi import Request

from src.api.services.checkpoints import postgres_pool

CLIENT_REQUESTS_PER_MINUTE = 10
APP_REQUESTS_PER_DAY = 240


class ChatRateLimitExceeded(Exception):
    def __init__(self, retry_after: int):
        super().__init__("Chat rate limit reached.")
        self.retry_after = retry_after


@lru_cache(maxsize=1)
def ensure_quota_table() -> None:
    with postgres_pool().connection() as connection, connection.transaction():
        connection.execute("SELECT pg_advisory_xact_lock(hashtext('nexus_memory.chat_quota'))")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS nexus_memory.chat_quota (
                bucket text NOT NULL,
                expires_at bigint NOT NULL,
                requests integer NOT NULL,
                PRIMARY KEY (bucket, expires_at)
            )
        """)
        connection.execute("REVOKE ALL ON nexus_memory.chat_quota FROM PUBLIC")


def client_bucket(request: Request) -> str:
    # Vercel sets this header at its edge. A missing or malformed address
    # falls into one shared bucket, never a new bucket supplied by the caller.
    header = request.headers.get("x-vercel-forwarded-for") or request.headers.get("x-forwarded-for", "")
    try:
        address = ipaddress.ip_address(header.strip())
        if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
            address = address.ipv4_mapped
        identity = str(ipaddress.ip_network((address, 64), strict=False)) if address.version == 6 else str(address)
    except ValueError:
        identity = "unknown"

    secret = os.environ["NEXUS_SESSION_SECRET"].encode()
    return hmac.digest(secret, f"chat-rate:{identity}".encode(), "sha256").hex()


def reserve_chat_request(request: Request) -> None:
    ensure_quota_table()
    environment = "production" if os.getenv("VERCEL_ENV") == "production" else "preview"
    limits = (
        (f"{environment}:daily", 86400, APP_REQUESTS_PER_DAY),
        (f"{environment}:client:{client_bucket(request)}", 60, CLIENT_REQUESTS_PER_MINUTE),
    )
    with postgres_pool().connection() as connection, connection.transaction():
        now = connection.execute("SELECT floor(extract(epoch FROM now()))::bigint AS seconds").fetchone()["seconds"]
        for bucket, window, limit in limits:
            expires_at = now - (now % window) + window
            row = connection.execute("""
                INSERT INTO nexus_memory.chat_quota AS quota (bucket, expires_at, requests)
                VALUES (%s, %s, 1)
                ON CONFLICT (bucket, expires_at) DO UPDATE SET requests = quota.requests + 1
                WHERE quota.requests < %s
                RETURNING requests
            """, (bucket, expires_at, limit)).fetchone()
            if row is None:
                raise ChatRateLimitExceeded(expires_at - now)
            if window == 86400 and row["requests"] == 1:
                connection.execute("DELETE FROM nexus_memory.chat_quota WHERE expires_at <= %s", (now,))
