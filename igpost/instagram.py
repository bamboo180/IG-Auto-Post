"""Instagram API（Instagram 登入版，graph.instagram.com）發文用的最小客戶端。

官方文件：https://developers.facebook.com/docs/instagram-platform/content-publishing/
"""

from __future__ import annotations

import time
from typing import Any, Callable

from .http import request_json

DEFAULT_API_VERSION = "v27.0"
BASE = "https://graph.instagram.com"


class PublishError(RuntimeError):
    pass


class InstagramClient:
    def __init__(
        self,
        access_token: str,
        user_id: str | None = None,
        api_version: str = DEFAULT_API_VERSION,
        request: Callable[..., Any] = request_json,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.token = access_token
        self.api_version = api_version
        self._request = request
        self._sleep = sleep
        self._user_id = user_id

    # ---- 低階 ----
    def _url(self, path: str) -> str:
        return f"{BASE}/{self.api_version}/{path.lstrip('/')}"

    def get(self, path: str, **params: Any) -> Any:
        return self._request("GET", self._url(path), params={**params, "access_token": self.token})

    def post(self, path: str, **data: Any) -> Any:
        return self._request("POST", self._url(path), data={**data, "access_token": self.token})

    # ---- 帳號 ----
    def me(self) -> dict[str, Any]:
        return self.get("me", fields="user_id,username,account_type")

    @property
    def user_id(self) -> str:
        if not self._user_id:
            self._user_id = str(self.me()["user_id"])
        return self._user_id

    def publishing_limit(self) -> dict[str, Any]:
        return self.get(f"{self.user_id}/content_publishing_limit", fields="quota_usage,config")

    # ---- 建立容器 ----
    def create_image(self, image_url: str, caption: str | None = None, carousel_item: bool = False) -> str:
        data: dict[str, Any] = {"image_url": image_url}
        if carousel_item:
            data["is_carousel_item"] = "true"
        else:
            data["caption"] = caption
        return self.post(f"{self.user_id}/media", **data)["id"]

    def create_video_item(self, video_url: str) -> str:
        return self.post(
            f"{self.user_id}/media", media_type="VIDEO", video_url=video_url, is_carousel_item="true"
        )["id"]

    def create_carousel(self, children: list[str], caption: str) -> str:
        return self.post(
            f"{self.user_id}/media", media_type="CAROUSEL", children=",".join(children), caption=caption
        )["id"]

    def create_reel(self, video_url: str, caption: str, cover_url: str | None = None) -> str:
        return self.post(
            f"{self.user_id}/media",
            media_type="REELS",
            video_url=video_url,
            caption=caption,
            cover_url=cover_url,
            share_to_feed="true",
        )["id"]

    # ---- 等待處理完成 ----
    def wait_until_ready(self, container_id: str, timeout: float = 600, interval: float = 10) -> None:
        waited = 0.0
        while True:
            info = self.get(container_id, fields="status_code,status")
            code = info.get("status_code")
            if code in ("FINISHED", "PUBLISHED"):
                return
            if code in ("ERROR", "EXPIRED"):
                raise PublishError(f"媒體處理失敗（{code}）：{info.get('status', '')}")
            if waited >= timeout:
                raise PublishError(f"等候媒體處理逾時（{timeout:.0f} 秒），最後狀態 {code}")
            self._sleep(interval)
            waited += interval

    # ---- 發布 ----
    def publish(self, container_id: str) -> str:
        return self.post(f"{self.user_id}/media_publish", creation_id=container_id)["id"]

    def permalink(self, media_id: str) -> str | None:
        try:
            return self.get(media_id, fields="permalink").get("permalink")
        except Exception:  # 連結拿不到不影響發文結果
            return None


def refresh_long_lived_token(token: str, request: Callable[..., Any] = request_json) -> dict[str, Any]:
    """把 60 天長期權杖延長為新的 60 天。權杖要至少 24 小時以上且未過期才能刷新。"""
    return request(
        "GET",
        f"{BASE}/refresh_access_token",
        params={"grant_type": "ig_refresh_token", "access_token": token},
    )
