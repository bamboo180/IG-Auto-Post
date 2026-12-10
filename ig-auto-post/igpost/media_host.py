"""把貼文用的圖片和影片放到公開網址。

IG API 只接受公開網址，而 ig-auto-post 是私人程式庫，所以發文前會把檔案
推到另一個「公開」的素材程式庫（預設 <帳號>/ig-auto-post-media），
並用 GitHub Pages 的網址交給 IG（Pages 會回傳正確的 image/jpeg、video/mp4）。
"""

from __future__ import annotations

import base64
import time
import urllib.parse
from pathlib import Path
from typing import Any, Callable

from .http import HttpError, head_status, request_json
from .posts import Post, is_url

API = "https://api.github.com"


class MediaHostError(RuntimeError):
    pass


class GitHubPagesHost:
    def __init__(
        self,
        repo: str,
        token: str,
        branch: str = "main",
        base_url: str | None = None,
        request: Callable[..., Any] = request_json,
        head: Callable[[str], int] = head_status,
        sleep: Callable[[float], None] = time.sleep,
        wait_timeout: float = 600,
    ):
        if "/" not in repo:
            raise MediaHostError("MEDIA_REPO 要寫成 帳號/程式庫名稱")
        owner, name = repo.split("/", 1)
        self.repo = repo
        self.token = token
        self.branch = branch
        self.base_url = (base_url or f"https://{owner.lower()}.github.io/{name}").rstrip("/")
        self._request = request
        self._head = head
        self._sleep = sleep
        self.wait_timeout = wait_timeout

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    def _contents_url(self, path: str) -> str:
        return f"{API}/repos/{self.repo}/contents/{urllib.parse.quote(path)}"

    def _existing_sha(self, path: str) -> str | None:
        try:
            info = self._request(
                "GET", self._contents_url(path), params={"ref": self.branch}, headers=self._headers()
            )
            return info.get("sha") if isinstance(info, dict) else None
        except HttpError as e:
            if e.status == 404:
                return None
            raise

    def put_file(self, path: str, content: bytes, message: str) -> None:
        body: dict[str, Any] = {
            "message": message,
            "content": base64.b64encode(content).decode(),
            "branch": self.branch,
        }
        sha = self._existing_sha(path)
        if sha:
            body["sha"] = sha
        try:
            self._request("PUT", self._contents_url(path), json_body=body, headers=self._headers())
        except HttpError as e:
            if e.status in (401, 403, 404):
                raise MediaHostError(
                    f"無法寫入素材程式庫 {self.repo}（HTTP {e.status}）。"
                    "請確認程式庫存在，且 GH_PAT 有它的 Contents 讀寫權限。"
                ) from None
            raise

    def ensure_nojekyll(self) -> None:
        if self._existing_sha(".nojekyll") is None:
            self.put_file(".nojekyll", b"", "ig-auto-post: 關閉 Jekyll 處理")

    def url_for(self, path: str) -> str:
        return f"{self.base_url}/{urllib.parse.quote(path)}"

    def wait_until_live(self, urls: list[str]) -> None:
        pending = list(urls)
        waited = 0.0
        while pending:
            pending = [u for u in pending if self._head(u) != 200]
            if not pending:
                return
            if waited >= self.wait_timeout:
                raise MediaHostError(
                    "素材網址一直打不開：" + ", ".join(pending) +
                    "。請確認素材程式庫是公開的，並已開啟 GitHub Pages（main 分支、根目錄）。"
                )
            self._sleep(15)
            waited += 15

    def resolve(self, post: Post) -> dict[str, str]:
        """把貼文裡的檔名換成公開網址。回傳 {原本的參照: 公開網址}。"""
        refs = [*post.images, *(r for r in (post.video, post.cover) if r)]
        mapping: dict[str, str] = {}
        uploaded: list[str] = []
        for ref in refs:
            if ref in mapping:
                continue
            if is_url(ref):
                mapping[ref] = ref
                continue
            local = post.folder / ref
            dest = f"{post.id}/{Path(ref).name}"
            if not uploaded:
                self.ensure_nojekyll()
            self.put_file(dest, local.read_bytes(), f"ig-auto-post: {post.id} {ref}")
            mapping[ref] = self.url_for(dest)
            uploaded.append(mapping[ref])
        if uploaded:
            self.wait_until_live(uploaded)
        return mapping


class PassthroughHost:
    """不設定素材程式庫時使用：只接受已經是公開網址的媒體。"""

    def resolve(self, post: Post) -> dict[str, str]:
        refs = [*post.images, *(r for r in (post.video, post.cover) if r)]
        local = [r for r in refs if not is_url(r)]
        if local:
            raise MediaHostError(
                f"貼文 {post.id} 用了本機檔案 {local}，但沒有設定素材程式庫"
                "（MEDIA_REPO 與 GH_PAT）。請照 docs/github-setup.md 設定，或改用公開網址。"
            )
        return {r: r for r in refs}
