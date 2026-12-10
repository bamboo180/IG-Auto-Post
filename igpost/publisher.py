"""把一篇貼文從「檔案」變成「IG 上的貼文」。"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Protocol

from .instagram import InstagramClient
from .posts import TAIPEI, Post, due_posts, validate

MAX_ATTEMPTS = 3


class Host(Protocol):
    def resolve(self, post: Post) -> dict[str, str]: ...


def publish_post(client: InstagramClient, host: Host, post: Post) -> str:
    """發布一篇貼文，回傳 IG media id。失敗時丟出例外。"""
    errors = validate(post)
    if errors:
        raise ValueError("；".join(errors))
    urls = host.resolve(post)

    if post.type == "image":
        container = client.create_image(urls[post.images[0]], caption=post.caption)
    elif post.type == "carousel":
        children = [client.create_image(urls[ref], carousel_item=True) for ref in post.images]
        if post.video:
            children.append(client.create_video_item(urls[post.video]))
        for child in children:
            client.wait_until_ready(child)
        container = client.create_carousel(children, post.caption)
    elif post.type == "reels":
        cover = urls[post.cover] if post.cover else None
        container = client.create_reel(urls[post.video], post.caption, cover_url=cover)
    else:  # validate() 已擋掉，保險起見
        raise ValueError(f"未知的 type：{post.type}")

    client.wait_until_ready(container)
    return client.publish(container)


def run(
    client: InstagramClient | None,
    host: Host | None,
    posts: list[Post],
    now: datetime,
    *,
    dry_run: bool = False,
    max_late: timedelta = timedelta(hours=12),
    log=print,
) -> dict[str, Any]:
    """發布所有到期的貼文。回傳統計；每篇的結果會寫回它的 post.json。"""
    stats = {"published": [], "failed": [], "missed": [], "skipped": []}
    due = due_posts(posts, now)
    if not due:
        log("沒有到期的貼文。")
        return stats

    for post in due:
        late = now - post.publish_at
        if late > max_late:
            log(f"⏭  {post.id}：已超過預定時間 {late}，不補發，標記為 missed")
            if not dry_run:
                post.data["status"] = "missed"
                post.data["error"] = f"排程延誤超過 {max_late}，未發布。要發請改 publish_at 並把 status 改回 approved。"
                post.save()
            stats["missed"].append(post.id)
            continue

        if dry_run:
            errors = validate(post)
            log(f"🔎 {post.id}（{post.type}）{'可以發布' if not errors else '有問題：' + '；'.join(errors)}")
            stats["skipped"].append(post.id)
            continue

        log(f"🚀 發布 {post.id}（{post.type}）…")
        try:
            assert client is not None and host is not None
            media_id = publish_post(client, host, post)
        except Exception as e:  # noqa: BLE001 - 每篇獨立，記下錯誤繼續下一篇
            attempts = int(post.data.get("attempts", 0)) + 1
            post.data["attempts"] = attempts
            post.data["error"] = str(e)[:1000]
            if attempts >= MAX_ATTEMPTS:
                post.data["status"] = "failed"
            post.save()
            log(f"❌ {post.id} 失敗（第 {attempts} 次）：{e}")
            stats["failed"].append(post.id)
            continue

        # 先把成功寫回檔案，避免重複發文
        post.data.update(
            status="published",
            ig_media_id=media_id,
            published_at=datetime.now(TAIPEI).isoformat(timespec="seconds"),
        )
        post.data.pop("error", None)
        post.save()
        link = client.permalink(media_id) if client else None
        if link:
            post.data["ig_permalink"] = link
            post.save()
        log(f"✅ {post.id} 已發布 {link or media_id}")
        stats["published"].append(post.id)
    return stats
