"""命令列入口。

  python -m igpost validate            檢查所有 post.json
  python -m igpost publish [--dry-run] 發布到期的貼文
  python -m igpost check               檢查權杖與帳號
  python -m igpost refresh-token       延長權杖（輸出新權杖到指定檔案）
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

from .instagram import DEFAULT_API_VERSION, InstagramClient, refresh_long_lived_token
from .media_host import GitHubPagesHost, PassthroughHost
from .posts import TAIPEI, load_posts, validate
from .publisher import run

POSTS_DIR = Path(os.environ.get("POSTS_DIR", "posts"))


def _env(name: str, required: bool = True) -> str | None:
    value = os.environ.get(name, "").strip() or None
    if required and not value:
        sys.exit(f"缺少環境變數 {name}，請到 GitHub 程式庫的 Settings → Secrets and variables → Actions 設定。")
    return value


def _client() -> InstagramClient:
    return InstagramClient(
        _env("IG_ACCESS_TOKEN"),
        user_id=_env("IG_USER_ID", required=False),
        api_version=os.environ.get("IG_API_VERSION") or DEFAULT_API_VERSION,
    )


def _host():
    repo = _env("MEDIA_REPO", required=False)
    if not repo:
        gh_repo = os.environ.get("GITHUB_REPOSITORY", "")
        repo = f"{gh_repo}-media" if gh_repo else None
    token = _env("GH_PAT", required=False)
    if repo and token:
        return GitHubPagesHost(repo, token, base_url=_env("MEDIA_BASE_URL", required=False))
    return PassthroughHost()


def cmd_validate(_args) -> int:
    posts = load_posts(POSTS_DIR)
    bad = 0
    ids: dict[str, str] = {}
    for p in posts:
        errors = validate(p)
        if p.id in ids:
            errors.append(f"id 與 {ids[p.id]} 重複")
        ids.setdefault(p.id, str(p.folder))
        if errors:
            bad += 1
            print(f"❌ {p.folder}")
            for e in errors:
                print(f"   - {e}")
        else:
            when = p.publish_at.astimezone(TAIPEI).strftime("%Y-%m-%d %H:%M")
            print(f"✅ {p.folder}（{p.type}，{p.status}，{when}）")
    print(f"\n共 {len(posts)} 篇，{bad} 篇有問題。")
    return 1 if bad else 0


def cmd_publish(args) -> int:
    posts = load_posts(POSTS_DIR)
    now = datetime.now(TAIPEI)
    max_late = timedelta(hours=float(os.environ.get("MAX_LATE_HOURS", "12")))
    if args.dry_run:
        stats = run(None, None, posts, now, dry_run=True, max_late=max_late)
    else:
        stats = run(_client(), _host(), posts, now, max_late=max_late)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write("### IG 發文結果\n\n")
            for k, label in [("published", "已發布"), ("failed", "失敗"), ("missed", "錯過時間"), ("skipped", "試跑")]:
                if stats[k]:
                    f.write(f"- {label}：{', '.join(stats[k])}\n")
    return 1 if stats["failed"] else 0


def cmd_check(_args) -> int:
    client = _client()
    me = client.me()
    print(f"帳號：@{me.get('username')}（{me.get('account_type')}），IG user id：{me.get('user_id')}")
    limit = client.publishing_limit()
    print("發文額度：", json.dumps(limit.get("data", limit), ensure_ascii=False))
    host = _host()
    print("素材託管：", getattr(host, "repo", "未設定（只能用公開網址）"))
    return 0


def cmd_refresh(args) -> int:
    result = refresh_long_lived_token(_env("IG_ACCESS_TOKEN"))
    token = result["access_token"]
    days = int(result.get("expires_in", 0)) // 86400
    Path(args.output).write_text(token, encoding="utf-8")
    expires = (datetime.now(TAIPEI) + timedelta(days=days)).strftime("%Y-%m-%d")
    print(f"權杖已延長，約 {days} 天後（{expires}）到期。")
    gh_out = os.environ.get("GITHUB_OUTPUT")
    if gh_out:
        with open(gh_out, "a", encoding="utf-8") as f:
            f.write(f"expires={expires}\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="igpost", description="IG 自動排程發文")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("validate", help="檢查所有 post.json").set_defaults(func=cmd_validate)
    p = sub.add_parser("publish", help="發布到期的貼文")
    p.add_argument("--dry-run", action="store_true", help="只列出會發的貼文，不真的發")
    p.set_defaults(func=cmd_publish)
    sub.add_parser("check", help="檢查權杖與帳號").set_defaults(func=cmd_check)
    r = sub.add_parser("refresh-token", help="延長 60 天權杖")
    r.add_argument("--output", required=True, help="新權杖寫到這個檔案")
    r.set_defaults(func=cmd_refresh)
    args = parser.parse_args(argv)
    return args.func(args)
