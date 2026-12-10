import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from igpost.http import HttpError
from igpost.instagram import InstagramClient, PublishError
from igpost.media_host import GitHubPagesHost, MediaHostError, PassthroughHost
from igpost.posts import TAIPEI, Post, load_posts, validate
from igpost.publisher import run

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 100
MP4 = b"\x00\x00\x00\x18ftypmp42" + b"0" * 100
NOW = datetime(2026, 12, 9, 20, 5, tzinfo=TAIPEI)


def make_post(tmp_path: Path, name="2026-12-09-sample", **overrides) -> Post:
    folder = tmp_path / name
    folder.mkdir(parents=True)
    (folder / "1.jpg").write_bytes(JPEG)
    (folder / "2.jpg").write_bytes(JPEG)
    (folder / "reel.mp4").write_bytes(MP4)
    data = {
        "id": name,
        "type": "image",
        "publish_at": "2026-12-09T20:00:00+08:00",
        "images": ["1.jpg"],
        "video": None,
        "caption": "新品上市 #羽球",
        "status": "approved",
        **overrides,
    }
    (folder / "post.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return load_posts(tmp_path)[0]


class FakeApi:
    """模擬 graph.instagram.com。"""

    def __init__(self, statuses=None):
        self.calls = []
        self.statuses = list(statuses or [])
        self.n = 0

    def __call__(self, method, url, params=None, data=None, **_):
        self.calls.append((method, url, params or data))
        if url.endswith("/media_publish"):
            return {"id": "MEDIA1"}
        if url.endswith("/media"):
            self.n += 1
            return {"id": f"C{self.n}"}
        if method == "GET" and (params or {}).get("fields", "").startswith("status_code"):
            return {"status_code": self.statuses.pop(0) if self.statuses else "FINISHED"}
        if method == "GET" and (params or {}).get("fields") == "permalink":
            return {"permalink": "https://www.instagram.com/p/abc/"}
        raise AssertionError(f"unexpected {method} {url}")


def client(api):
    return InstagramClient("TOKEN", user_id="IGID", request=api, sleep=lambda s: None)


def urls_host():
    class H:
        def resolve(self, post):
            refs = [*post.images, *(r for r in (post.video, post.cover) if r)]
            return {r: f"https://cdn.test/{r}" for r in refs}
    return H()


# ---------- validate ----------

def test_valid_image_post(tmp_path):
    assert validate(make_post(tmp_path)) == []


def test_rejects_png_and_missing_file(tmp_path):
    post = make_post(tmp_path, images=["x.jpg"])
    (post.folder / "x.jpg").write_bytes(b"\x89PNG....")
    assert any("不是 JPEG" in e for e in validate(post))
    post.data["images"] = ["nope.jpg"]
    assert any("找不到檔案" in e for e in validate(post))


def test_caption_limits(tmp_path):
    post = make_post(tmp_path, caption=" ".join(f"#t{i}" for i in range(31)))
    assert any("hashtag" in e for e in validate(post))
    post.data["caption"] = "a" * 2201
    assert any("2200" in e for e in validate(post))


def test_carousel_and_reels_rules(tmp_path):
    post = make_post(tmp_path, type="carousel", images=["1.jpg"])
    assert any("輪播" in e for e in validate(post))
    post.data.update(type="reels", images=[], video=None)
    assert any("Reels 需要 video" in e for e in validate(post))


def test_naive_time_is_taipei(tmp_path):
    post = make_post(tmp_path, publish_at="2026-12-09T20:00:00")
    assert post.publish_at.utcoffset() == timedelta(hours=8)


# ---------- publish ----------

def test_publishes_single_image_and_writes_back(tmp_path):
    post = make_post(tmp_path)
    api = FakeApi()
    stats = run(client(api), urls_host(), [post], NOW, log=lambda *a: None)
    assert stats["published"] == [post.id]
    saved = json.loads(post.path.read_text(encoding="utf-8"))
    assert saved["status"] == "published"
    assert saved["ig_media_id"] == "MEDIA1"
    assert saved["ig_permalink"] == "https://www.instagram.com/p/abc/"
    create = api.calls[0]
    assert create[2]["image_url"] == "https://cdn.test/1.jpg"
    assert create[2]["caption"] == "新品上市 #羽球"


def test_carousel_flow(tmp_path):
    post = make_post(tmp_path, type="carousel", images=["1.jpg", "2.jpg"])
    api = FakeApi()
    run(client(api), urls_host(), [post], NOW, log=lambda *a: None)
    creates = [c for c in api.calls if c[1].endswith("/media")]
    assert [c[2].get("is_carousel_item") for c in creates[:2]] == ["true", "true"]
    assert "caption" not in creates[0][2]
    assert creates[2][2]["media_type"] == "CAROUSEL"
    assert creates[2][2]["children"] == "C1,C2"


def test_reels_waits_for_processing(tmp_path):
    post = make_post(tmp_path, type="reels", images=[], video="reel.mp4", cover="1.jpg")
    api = FakeApi(statuses=["IN_PROGRESS", "IN_PROGRESS", "FINISHED"])
    stats = run(client(api), urls_host(), [post], NOW, log=lambda *a: None)
    assert stats["published"] == [post.id]
    create = api.calls[0][2]
    assert create["media_type"] == "REELS"
    assert create["cover_url"] == "https://cdn.test/1.jpg"


def test_skips_drafts_future_and_published(tmp_path):
    posts = [
        make_post(tmp_path / "a", status="draft"),
        make_post(tmp_path / "b", publish_at="2026-12-10T20:00:00+08:00"),
        make_post(tmp_path / "c", status="published"),
    ]
    api = FakeApi()
    stats = run(client(api), urls_host(), posts, NOW, log=lambda *a: None)
    assert stats["published"] == [] and api.calls == []


def test_too_late_marked_missed(tmp_path):
    post = make_post(tmp_path, publish_at="2026-12-08T20:00:00+08:00")
    api = FakeApi()
    stats = run(client(api), urls_host(), [post], NOW, log=lambda *a: None)
    assert stats["missed"] == [post.id] and api.calls == []
    assert json.loads(post.path.read_text())["status"] == "missed"


def test_failure_retries_then_fails(tmp_path):
    post = make_post(tmp_path)
    api = FakeApi(statuses=["ERROR"] * 3)
    for i in range(3):
        stats = run(client(api), urls_host(), load_posts(tmp_path), NOW, log=lambda *a: None)
        assert stats["failed"]
    saved = json.loads(post.path.read_text())
    assert saved["status"] == "failed" and saved["attempts"] == 3
    assert not any(c[1].endswith("/media_publish") for c in api.calls)


def test_dry_run_changes_nothing(tmp_path):
    post = make_post(tmp_path)
    before = post.path.read_text()
    stats = run(None, None, [post], NOW, dry_run=True, log=lambda *a: None)
    assert stats["skipped"] == [post.id]
    assert post.path.read_text() == before


def test_wait_until_ready_times_out():
    api = FakeApi(statuses=["IN_PROGRESS"] * 100)
    with pytest.raises(PublishError):
        client(api).wait_until_ready("C1", timeout=30, interval=10)


# ---------- media host ----------

def test_pages_host_uploads_and_waits(tmp_path):
    post = make_post(tmp_path, type="carousel", images=["1.jpg", "https://ex.com/a.jpg"])
    calls = []

    def req(method, url, params=None, json_body=None, headers=None, **_):
        calls.append((method, url, json_body))
        if method == "GET":
            raise HttpError(404, "", url)
        return {}

    heads = iter([404, 200])
    host = GitHubPagesHost("Shop/ig-auto-post-media", "PAT", request=req,
                           head=lambda u: next(heads), sleep=lambda s: None)
    mapping = host.resolve(post)
    assert mapping["https://ex.com/a.jpg"] == "https://ex.com/a.jpg"
    assert mapping["1.jpg"] == "https://shop.github.io/ig-auto-post-media/2026-12-09-sample/1.jpg"
    puts = [c for c in calls if c[0] == "PUT"]
    assert puts[0][1].endswith("/contents/.nojekyll")
    assert puts[1][1].endswith("/contents/2026-12-09-sample/1.jpg")


def test_pages_host_permission_error(tmp_path):
    post = make_post(tmp_path)

    def req(method, url, **_):
        if method == "GET":
            raise HttpError(404, "", url)
        raise HttpError(403, "denied", url)

    host = GitHubPagesHost("a/b", "PAT", request=req, head=lambda u: 200, sleep=lambda s: None)
    with pytest.raises(MediaHostError, match="GH_PAT"):
        host.resolve(post)


def test_passthrough_requires_urls(tmp_path):
    post = make_post(tmp_path)
    with pytest.raises(MediaHostError):
        PassthroughHost().resolve(post)
    post.data["images"] = ["https://ex.com/a.jpg"]
    assert PassthroughHost().resolve(post) == {"https://ex.com/a.jpg": "https://ex.com/a.jpg"}


def test_http_error_hides_token():
    from igpost.http import _strip_secrets
    assert "SECRET" not in _strip_secrets("https://x.com/a?access_token=SECRET&b=1")
