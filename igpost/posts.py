"""讀取與檢查 posts/<資料夾>/post.json。

post.json 格式（與內容團隊約定）：
{
  "id": "2026-12-09-sample",
  "type": "image" | "carousel" | "reels",
  "publish_at": "2026-12-09T20:00:00+08:00",
  "images": ["1.jpg", "2.jpg"],
  "video": "reel.mp4" 或 null,
  "cover": "cover.jpg"（選填，Reels 封面）,
  "caption": "文案全文含 hashtag",
  "status": "draft" | "approved" | "published" | "failed" | "missed"
}
發文後程式會回填 ig_media_id、ig_permalink、published_at。
images / video / cover 可以是資料夾內的檔名，也可以是 https:// 開頭的公開網址。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

TAIPEI = timezone(timedelta(hours=8))

TYPES = {"image", "carousel", "reels"}
STATUSES = {"draft", "approved", "published", "failed", "missed"}
CAPTION_MAX = 2200
HASHTAG_MAX = 30
CAROUSEL_MIN, CAROUSEL_MAX = 2, 20
IMAGE_MAX_BYTES = 8 * 1024 * 1024
VIDEO_MAX_BYTES = 300 * 1024 * 1024
# 透過 GitHub API 推到素材程式庫，單檔上限約 100 MB
UPLOAD_MAX_BYTES = 95 * 1024 * 1024
HASHTAG_RE = re.compile(r"#[^\s#]+")


@dataclass
class Post:
    folder: Path
    data: dict[str, Any] = field(default_factory=dict)

    @property
    def path(self) -> Path:
        return self.folder / "post.json"

    @property
    def id(self) -> str:
        return str(self.data.get("id") or self.folder.name)

    @property
    def type(self) -> str:
        return self.data.get("type", "")

    @property
    def status(self) -> str:
        return self.data.get("status", "draft")

    @property
    def caption(self) -> str:
        return self.data.get("caption") or ""

    @property
    def images(self) -> list[str]:
        return list(self.data.get("images") or [])

    @property
    def video(self) -> str | None:
        return self.data.get("video") or None

    @property
    def cover(self) -> str | None:
        return self.data.get("cover") or None

    @property
    def publish_at(self) -> datetime:
        return parse_time(self.data["publish_at"])

    def save(self) -> None:
        self.path.write_text(json.dumps(self.data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def parse_time(value: str) -> datetime:
    dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if dt.tzinfo is None:  # 沒寫時區就當台灣時間
        dt = dt.replace(tzinfo=TAIPEI)
    return dt


def load_posts(root: Path) -> list[Post]:
    posts = []
    for p in sorted(root.glob("*/post.json")):
        posts.append(Post(p.parent, json.loads(p.read_text(encoding="utf-8"))))
    return posts


def is_url(ref: str) -> bool:
    return ref.startswith("https://")


def _is_jpeg(path: Path) -> bool:
    with path.open("rb") as f:
        return f.read(3) == b"\xff\xd8\xff"


def _is_mp4(path: Path) -> bool:
    with path.open("rb") as f:
        head = f.read(12)
    return head[4:8] == b"ftyp"


def _check_file(post: Post, ref: str, kind: str, errors: list[str]) -> None:
    if is_url(ref):
        return
    if ref.startswith("http://"):
        errors.append(f"{ref}：網址必須是 https")
        return
    f = post.folder / ref
    if not f.is_file():
        errors.append(f"找不到檔案 {ref}")
        return
    size = f.stat().st_size
    if kind == "image":
        if not _is_jpeg(f):
            errors.append(f"{ref} 不是 JPEG。IG API 只收 JPEG，請另存成 .jpg")
        if size > IMAGE_MAX_BYTES:
            errors.append(f"{ref} 超過 8 MB")
    else:
        if not _is_mp4(f):
            errors.append(f"{ref} 不是 MP4 影片")
        if size > min(VIDEO_MAX_BYTES, UPLOAD_MAX_BYTES):
            errors.append(f"{ref} 超過 95 MB，請壓縮或改用公開網址")


def validate(post: Post) -> list[str]:
    """回傳錯誤清單；空清單代表沒問題。"""
    errors: list[str] = []
    d = post.data
    if post.type not in TYPES:
        errors.append(f"type 必須是 {sorted(TYPES)} 其中之一")
    if post.status not in STATUSES:
        errors.append(f"status 必須是 {sorted(STATUSES)} 其中之一")
    if "publish_at" not in d:
        errors.append("缺少 publish_at")
    else:
        try:
            post.publish_at
        except ValueError:
            errors.append("publish_at 格式錯誤，範例：2026-12-09T20:00:00+08:00")
    cap = post.caption
    if not cap.strip():
        errors.append("caption 不能空白")
    if len(cap) > CAPTION_MAX:
        errors.append(f"caption 有 {len(cap)} 字，超過 {CAPTION_MAX} 字上限")
    tags = HASHTAG_RE.findall(cap)
    if len(tags) > HASHTAG_MAX:
        errors.append(f"hashtag 有 {len(tags)} 個，超過 {HASHTAG_MAX} 個上限")

    if post.type == "image":
        if len(post.images) != 1:
            errors.append("單圖貼文的 images 必須剛好 1 張")
    elif post.type == "carousel":
        n = len(post.images) + (1 if post.video else 0)
        if not CAROUSEL_MIN <= n <= CAROUSEL_MAX:
            errors.append(f"輪播需要 {CAROUSEL_MIN} 到 {CAROUSEL_MAX} 個項目，目前 {n} 個")
    elif post.type == "reels":
        if not post.video:
            errors.append("Reels 需要 video")

    for ref in post.images:
        _check_file(post, ref, "image", errors)
    if post.cover:
        _check_file(post, post.cover, "image", errors)
    if post.video:
        _check_file(post, post.video, "video", errors)
    return errors


def due_posts(posts: list[Post], now: datetime) -> list[Post]:
    """已核准、時間已到、還沒發的貼文，依時間排序。"""
    ready = [p for p in posts if p.status == "approved" and p.publish_at <= now]
    return sorted(ready, key=lambda p: p.publish_at)
