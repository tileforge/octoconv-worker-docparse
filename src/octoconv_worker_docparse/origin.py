"""HTTPS-only dialing. Redirects are not followed."""

import http.client
import ssl
from urllib.parse import urlsplit


class OriginRejected(Exception):
    """The URL is not HTTPS, or the peer answered with a redirect."""


def require_https(raw: str):
    try:
        if isinstance(raw, str):
            parsed = urlsplit(raw)
            if (
                parsed.scheme == "https"
                and parsed.hostname
                and parsed.username is None
                and not parsed.fragment
                and parsed.port != 0
            ):
                return parsed
    except ValueError:
        pass
    raise OriginRejected("invalid HTTPS origin")


def request(
    method,
    raw_url,
    body=None,
    headers=None,
    timeout=60,
    context=None,
    limit=8 * 1024 * 1024,
    *,
    read_body=True,
):
    parsed = require_https(raw_url)
    port = parsed.port or 443
    path = parsed.path or "/"
    if parsed.query:
        path = path + "?" + parsed.query
    ctx = context or ssl.create_default_context()
    conn = http.client.HTTPSConnection(parsed.hostname, port, timeout=timeout, context=ctx)
    resp = None
    try:
        conn.request(method, path, body=body, headers=headers or {})
        resp = conn.getresponse()
        if 300 <= resp.status < 400:
            resp.read(1024)
            raise OriginRejected("storage response rejected")
        if not read_body:
            return resp.status, b""
        payload = resp.read(limit + 1)
        if len(payload) > limit:
            raise OriginRejected("storage response rejected")
        return resp.status, payload
    finally:
        if resp is not None:
            resp.close()
        conn.close()
