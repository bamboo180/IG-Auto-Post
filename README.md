# ig-auto-post

門市 IG 自動排程發文。審核過的貼文放進 `posts/`，時間到了 GitHub Actions 會自動發到 IG，**你的電腦不用開著**。

支援：單張圖片、輪播（2–20 張，可混一支影片）、Reels。

## 第一次使用

1. [Meta 開發者設定](docs/meta-setup.md)：拿到 IG 權杖（約 20–30 分鐘）
2. [GitHub 設定](docs/github-setup.md)：建立素材程式庫、存好兩把鑰匙（約 10 分鐘）
3. Actions → **IG 排程發文** → Run workflow，選 `check` 確認連線成功

## 怎麼排一篇貼文

每篇貼文一個資料夾 `posts/<YYYY-MM-DD>-<名稱>/`，裡面放圖片/影片和 `post.json`：

```json
{
  "id": "2026-12-09-axforce",
  "type": "carousel",
  "publish_at": "2026-12-09T20:00:00+08:00",
  "images": ["01.jpg", "02.jpg", "03.jpg"],
  "video": null,
  "caption": "文案全文，含 #hashtag",
  "status": "approved"
}
```

| 欄位 | 說明 |
| --- | --- |
| `type` | `image` 單圖（images 1 張）、`carousel` 輪播、`reels`（填 `video`，可加 `cover` 封面圖） |
| `publish_at` | 發文時間，台灣時間請加 `+08:00` |
| `images` / `video` / `cover` | 資料夾內的檔名，或 `https://` 公開網址。圖片**只能是 JPEG**，影片用 MP4 |
| `status` | `draft` 草稿（不會發）→ 審核後改 `approved` 才會發 |

**審核流程**：內容團隊交稿時是 `draft`。你看過沒問題，把 `status` 改成 `approved` 合併進 `main`，就進入排程。

發完後程式會自動把 `status` 改成 `published`，並寫回 `ig_permalink`（IG 貼文連結）。

| 狀態 | 意思 | 怎麼處理 |
| --- | --- | --- |
| `published` | 已發布 | 不用做事 |
| `failed` | 試了 3 次都失敗，原因寫在 `error` | 修好後改回 `approved` |
| `missed` | 排程延誤超過 12 小時沒發 | 改 `publish_at` 並改回 `approved` |

## 什麼時候會發？

- 台灣時間 **07:00–23:30，每 30 分鐘**檢查一次，到時間的貼文就發。
  實際發文時間會比 `publish_at` 晚 0–30 分鐘左右（GitHub 排程尖峰時可能再晚幾分鐘）。
- 想馬上發：Actions → **IG 排程發文** → Run workflow → mode 選 `publish`。
- 這個頻率每月大約用掉 1,000 分鐘的 GitHub Actions 免費額度（私人程式庫每月 2,000 分鐘）。

## 權杖到期

IG 權杖 60 天到期。**延長 IG 權杖** 這個排程每週一自動延長並存回 Secrets。
失敗時會在本程式庫開一張 Issue 提醒你（GitHub 會寄信通知）。

## 在自己電腦上執行（選用）

```bash
python -m igpost validate               # 檢查所有貼文格式
python -m igpost publish --dry-run      # 列出會發的貼文，不真的發
pip install -r requirements-dev.txt && python -m pytest
```

只用 Python 標準函式庫，不需要安裝其他套件（測試需要 pytest）。
