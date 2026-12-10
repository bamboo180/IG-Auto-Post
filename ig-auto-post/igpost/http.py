"""極簡 HTTP 工具，只用 Python 標準函式庫，方便在 GitHub Actions 直接執行。"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


class HttpError(RuntimeError):
    def __init__(self, status: int, body: str, url: str):
        self.status = status
        self.body = body
        self.url = url
        super().__init__(f"HTTP {status} {url}: {body[:500]}")


def _strip_secrets(url: str) -> str:
    """錯誤訊息裡不要出現權杖。"""
    parts = urllib.parse.urlsplit(url)
    query = [
        (k, "***" if k in {"access_token", "client_secret"} else v)
        for k, v in urllib.parse.parse_qsl(parts.query)
    ]
    return urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(query)))


def request_json(
    method: str,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    data: dict[str, Any] | None = None,
    json_body: Any = None,
    headers: dict[str, str] | None = None,
    timeout: float = 60,
) -> Any:
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"
    body: bytes | None = None
    hdrs = {"User-Agent": "ig-auto-post", **(headers or {})}
    if json_body is not None:
        body = json.dumps(json_body).encode()
        hdrs["Content-Type"] = "application/json"
    elif data is not None:
        body = urllib.parse.urlencode({k: v for k, v in data.items() if v is not None}).encode()
        hdrs["Content-Type"] = "application/x-www-form-urlencoded"
    req = urllib.request.Request(url, data=body, method=method, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode()
    except urllib.error.HTTPError as e:
        raise HttpError(e.code, e.read().decode(errors="replace"), _strip_secrets(url)) from None
    return json.loads(raw) if raw else None


def head_status(url: str, timeout: float = 30) -> int:
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "ig-auto-post"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status
    except urllib.error.HTTPError as e:
        return e.code
    except urllib.error.URLError:
        return 0
