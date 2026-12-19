"""Python stdlib HTTP client with secret redaction and rate-limit header capture."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import re
import socket
import ssl
from typing import Any, Mapping, Protocol
import urllib.error
import urllib.parse
import urllib.request


@dataclass(frozen=True)
class HttpResponse:
    status_code: int
    body: str | dict[str, Any]
    headers: Mapping[str, str] = field(default_factory=dict)


class HttpClient(Protocol):
    """Injectable HTTP client protocol (no AWS or global secrets inside package)."""

    def get(
        self,
        url: str,
        *,
        headers: Mapping[str, str] | None = None,
        params: Mapping[str, Any] | None = None,
        timeout_s: float = 3.0,
    ) -> HttpResponse: ...


class HttpTimeoutError(Exception):
    pass


class HttpNetworkError(Exception):
    pass


_SECRET_QUERY_RE = re.compile(
    r"((?:access_key|apiKey|api_key|token|key)=)([^&\s]+)",
    re.IGNORECASE,
)
_BEARER_RE = re.compile(r"(Bearer\s+)([^\s,;\"']+)", re.IGNORECASE)
_HEADER_KEY_RE = re.compile(
    r"(['\"]?(?:Authorization|X-Api-Key|apiKey|api_key|access_key)['\"]?\s*[:=]\s*['\"]?)([^'\",\s}]+)",
    re.IGNORECASE,
)

RATE_LIMIT_HEADER_NAMES = (
    "retry-after",
    "x-ratelimit-limit-month",
    "x-ratelimit-remaining-month",
    "x-ratelimit-limit-min",
    "x-ratelimit-remaining-min",
    "date",
    "x-request-id",
)


def redact_secrets(text: str) -> str:
    """Redact Bearer tokens, access_key/apiKey query parameters, and auth headers."""
    if not text:
        return text
    cleaned = _SECRET_QUERY_RE.sub(r"\1[REDACTED]", text)
    cleaned = _BEARER_RE.sub(r"\1[REDACTED]", cleaned)
    cleaned = _HEADER_KEY_RE.sub(r"\1[REDACTED]", cleaned)
    return cleaned


def parse_retry_after(value: str | None, now: datetime | None = None) -> int | None:
    """Parse Retry-After header as integer seconds or HTTP-date."""
    if not value:
        return None
    stripped = value.strip()
    if not stripped:
        return None
    try:
        secs = int(stripped)
        return max(0, secs)
    except ValueError:
        pass
    try:
        target = parsedate_to_datetime(stripped)
        if target.tzinfo is None:
            target = target.replace(tzinfo=timezone.utc)
        ref = now or datetime.now(timezone.utc)
        if ref.tzinfo is None:
            ref = ref.replace(tzinfo=timezone.utc)
        return max(0, int((target - ref).total_seconds()))
    except (TypeError, ValueError):
        return None


def extract_rate_limit_headers(headers: Mapping[str, str]) -> dict[str, str]:
    """Capture rate-limit, date, and request-id headers case-insensitively."""
    captured: dict[str, str] = {}
    for k, v in headers.items():
        lk = k.lower()
        if lk in RATE_LIMIT_HEADER_NAMES:
            captured[k] = str(v)
    return captured


class UrllibHttpClient:
    """Stdlib urllib HttpClient implementation for Lambda and CLI probes."""

    def __init__(self, user_agent: str = "BaraatDispatch/1.0") -> None:
        self.user_agent = user_agent

    def get(
        self,
        url: str,
        *,
        headers: Mapping[str, str] | None = None,
        params: Mapping[str, Any] | None = None,
        timeout_s: float = 3.0,
    ) -> HttpResponse:
        full_url = url
        if params:
            filtered = {k: v for k, v in params.items() if v is not None}
            if filtered:
                qs = urllib.parse.urlencode(filtered, doseq=True)
                sep = "&" if "?" in full_url else "?"
                full_url = f"{full_url}{sep}{qs}"

        req_headers = {"User-Agent": self.user_agent, "Accept": "application/json"}
        if headers:
            for k, v in headers.items():
                req_headers[str(k)] = str(v)

        req = urllib.request.Request(full_url, headers=req_headers, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                raw_body = resp.read().decode("utf-8", errors="replace")
                resp_headers = extract_rate_limit_headers(dict(resp.headers.items()))
                return HttpResponse(
                    status_code=int(resp.status),
                    body=raw_body,
                    headers=resp_headers,
                )
        except urllib.error.HTTPError as err:
            raw_body = ""
            try:
                raw_body = err.read().decode("utf-8", errors="replace")
            except Exception:
                raw_body = ""
            resp_headers = extract_rate_limit_headers(dict(err.headers.items()) if err.headers else {})
            return HttpResponse(
                status_code=int(err.code),
                body=raw_body,
                headers=resp_headers,
            )
        except (socket.timeout, TimeoutError) as exc:
            raise HttpTimeoutError(redact_secrets(f"Request timed out: {exc}")) from None
        except (urllib.error.URLError, ssl.SSLError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            if isinstance(reason, (socket.timeout, TimeoutError)):
                raise HttpTimeoutError(redact_secrets(f"Request timed out: {reason}")) from None
            raise HttpNetworkError(redact_secrets(f"Network error: {reason}")) from None
