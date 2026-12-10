# GitHub 設定教學

做完 [meta-setup.md](meta-setup.md) 拿到 IG 權杖後，照這份把 GitHub 設定好，約 10 分鐘。

## 為什麼需要第二個「素材」程式庫？

IG API 不能直接上傳檔案，只能給它一個**公開網址**讓它去抓。
`ig-auto-post` 是私人程式庫，網址別人打不開，所以程式會在發文前，
把該篇的圖片/影片推到一個**公開**的素材程式庫，用 GitHub Pages 網址交給 IG。

> 素材程式庫是公開的，別人知道網址就看得到圖片。程式只會在**發文當下**才推上去，
> 所以還沒發的貼文不會提前曝光；文案和排程一直留在私人的 `ig-auto-post` 裡。

## 第 1 步：建立公開的素材程式庫

1. 打開 <https://github.com/new>。
2. Repository name 填 **`ig-auto-post-media`**（用這個名字程式就不用另外設定）。
3. 選 **Public**，勾選 **Add a README file**，按 **Create repository**。
4. 進入這個新程式庫 → **Settings** → 左邊 **Pages**。
5. Source 選 **Deploy from a branch**，Branch 選 **main**、資料夾 **/(root)**，按 **Save**。

## 第 2 步：建立 GitHub 權杖（GH_PAT）

這把權杖讓程式能：①把素材推到素材程式庫、②自動把延長後的 IG 權杖存回 Secrets。

1. 打開 <https://github.com/settings/personal-access-tokens/new>（Fine-grained token）。
2. Token name：`ig-auto-post`；Expiration：選 **1 year**（或 No expiration）。
3. Repository access：選 **Only select repositories**，勾選 **`ig-auto-post`** 和 **`ig-auto-post-media`**。
4. Permissions → Repository permissions：
   - **Contents**：Read and write
   - **Secrets**：Read and write
5. 按 **Generate token**，複製（只會顯示一次）。

## 第 3 步：把兩把鑰匙存進 ig-auto-post

1. 打開 `ig-auto-post` 程式庫 → **Settings** → **Secrets and variables** → **Actions**。
2. **New repository secret**，新增兩個：

| Name | Secret |
| --- | --- |
| `IG_ACCESS_TOKEN` | Meta 第 5 步複製的 IG 權杖 |
| `GH_PAT` | 上一步的 GitHub 權杖 |

選填（在同一頁的 **Variables** 分頁）：

| Name | 用途 | 預設 |
| --- | --- | --- |
| `MEDIA_REPO` | 素材程式庫名稱，格式 `帳號/名稱` | `<你的帳號>/ig-auto-post-media` |
| `MAX_LATE_HOURS` | 排程延誤超過幾小時就不補發 | `12` |

## 第 4 步：測試連線

1. `ig-auto-post` → **Actions** → 左邊 **IG 排程發文** → **Run workflow**。
2. mode 選 **check** → **Run workflow**。
3. 跑完點進去看，出現「帳號：@你的IG」就代表成功。

接著可以用 **dry-run** 看看哪些貼文會被發，不會真的發出去。
