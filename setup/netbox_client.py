"""Tiny NetBox REST client (standard library only).

Configuration (environment variables):
  NETBOX_URL         e.g. http://netbox.example.com:8080   (required)
  NETBOX_TOKEN       API token with write access; either the bare token ("nbt_xxx.yyy" or a v1 key)
                     or a full header value ("Bearer nbt_..." / "Token abc...")
  NETBOX_TOKEN_FILE  alternative to NETBOX_TOKEN: file containing the token or an "Authorization: ..." line
  NETBOX_VERIFY_TLS  "false" to accept self-signed certificates (default: true)
"""
import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

CO = "/plugins/custom-objects"


class NetBoxError(Exception):
    pass


def _auth_header():
    raw = os.environ.get("NETBOX_TOKEN", "").strip()
    if not raw and os.environ.get("NETBOX_TOKEN_FILE"):
        raw = open(os.environ["NETBOX_TOKEN_FILE"]).read().strip()
    if not raw:
        sys.exit("Set NETBOX_TOKEN (or NETBOX_TOKEN_FILE) to a NetBox API token with write access.")
    if raw.lower().startswith("authorization:"):
        raw = raw.split(":", 1)[1].strip()
    if raw.startswith(("Bearer ", "Token ")):
        return raw
    return f"Bearer {raw}" if raw.startswith("nbt_") else f"Token {raw}"


def _base():
    url = os.environ.get("NETBOX_URL", "").rstrip("/")
    if not url:
        sys.exit("Set NETBOX_URL, e.g. NETBOX_URL=http://netbox.example.com:8080")
    return url + "/api"


_CTX = None
if os.environ.get("NETBOX_VERIFY_TLS", "true").lower() in ("0", "false", "no"):
    _CTX = ssl._create_unverified_context()


def api(method, path, body=None, _tries=6) -> Any:
    req = urllib.request.Request(_base() + path, method=method,
                                 data=None if body is None else json.dumps(body).encode(),
                                 headers={"Authorization": _auth_header(), "Accept": "application/json",
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60, context=_CTX) as r:
            data = r.read()
            return json.loads(data) if data else None
    except urllib.error.HTTPError as e:
        # Right after schema changes, other NetBox worker processes can briefly serve a stale
        # custom-objects model (HTTP 500 "Invalid field name"). Reads are safe to retry.
        if method == "GET" and e.code >= 500 and _tries > 1:
            time.sleep(3)
            return api(method, path, body, _tries - 1)
        raise NetBoxError(f"{method} {path} -> {e.code}: {e.read().decode()[:800]}") from None
    except urllib.error.URLError as e:
        raise NetBoxError(f"{method} {path} -> {e.reason}") from None


def get_all(path, **params) -> list[Any]:
    params.setdefault("limit", 500)
    url = path + ("&" if "?" in path else "?") + urllib.parse.urlencode(params, doseq=True)
    out = []
    while url:
        page = api("GET", url) or {}
        out += page.get("results", [])
        nxt = page.get("next")
        url = nxt.split("/api", 1)[1] if nxt else None
    return out


def first(path, **params) -> Any:
    r = get_all(path, **params)
    return r[0] if r else None


def ensure(path, lookup, body) -> tuple[Any, bool]:
    """Return (object, created). Looks up by `lookup` filters, creates with `body` if missing."""
    obj = first(path, **lookup)
    if obj:
        return obj, False
    return api("POST", path, body), True


def upload_file(method, path, filename, content, field="file") -> Any:
    """Multipart upload (used for NetBox script modules)."""
    import uuid
    boundary = uuid.uuid4().hex
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"; filename=\"{filename}\"\r\n"
            f"Content-Type: text/x-python\r\n\r\n").encode() + content + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(_base() + path, data=body, method=method,
                                 headers={"Authorization": _auth_header(), "Accept": "application/json",
                                          "Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(req, timeout=60, context=_CTX) as r:
            return json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        raise NetBoxError(f"{method} {path} -> {e.code}: {e.read().decode()[:800]}") from None
