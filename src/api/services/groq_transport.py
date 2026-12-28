"""Groq transport configuration and credential-free failure diagnostics."""

import errno
import http.client
import logging
import os
import socket
import ssl
from functools import lru_cache

import certifi
import httpx

logger = logging.getLogger("uvicorn.error")


class GroqConfigurationError(ValueError):
    """A Groq setting cannot be used to construct an HTTP request."""


def groq_api_key() -> str:
    key = os.getenv("GROQ_API_KEY", "").strip()
    if len(key) >= 2 and key[0] in "\"'" and key[0] == key[-1]:
        key = key[1:-1].strip()
    if not key:
        raise GroqConfigurationError("GROQ_API_KEY is missing.")
    if any(not 33 <= ord(character) <= 126 for character in key):
        raise GroqConfigurationError("GROQ_API_KEY contains invalid whitespace or characters.")
    return key


def is_hosted() -> bool:
    return bool(os.getenv("VERCEL") or os.getenv("NEXUS_VERCEL") == "1")


@lru_cache(maxsize=1)
def hosted_groq_client() -> httpx.Client:
    return httpx.Client(
        verify=ssl.create_default_context(cafile=certifi.where()),
        trust_env=False,
        timeout=httpx.Timeout(25.0, connect=8.0),
    )


def error_categories(error: BaseException) -> str:
    categories = []
    visited = set()
    while error is not None and id(error) not in visited:
        visited.add(id(error))
        category = type(error).__name__
        if isinstance(error, ssl.SSLCertVerificationError):
            category += f":verify_code={error.verify_code}"
        elif isinstance(error, socket.gaierror):
            category += f":dns_code={error.errno}"
        elif isinstance(error, OSError) and error.errno is not None:
            category += f":errno={errno.errorcode.get(error.errno, error.errno)}"
        categories.append(category)
        error = error.__cause__ or error.__context__
    return " <- ".join(categories)


@lru_cache(maxsize=1)
def log_groq_connectivity() -> None:
    """GET the public API without credentials. HTTP 401 confirms transport."""
    try:
        with_ssl = ssl.create_default_context(cafile=certifi.where())
        connection = http.client.HTTPSConnection("api.groq.com", timeout=4, context=with_ssl)
        try:
            connection.request("GET", "/openai/v1/models")
            logger.warning("Groq unauthenticated DNS/TLS/HTTPS probe: HTTP %d", connection.getresponse().status)
        finally:
            connection.close()
    except Exception as error:
        logger.warning("Groq unauthenticated DNS/TLS/HTTPS probe failed: %s", error_categories(error))
