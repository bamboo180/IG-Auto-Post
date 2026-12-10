# Meta（Instagram）開發者設定教學

這份教學帶你拿到程式發文需要的 **存取權杖（Access Token）**。全程大約 20–30 分鐘，只需要做一次。

> 我們用的是 Meta 官方的「Instagram API（Instagram 登入版）」，**不需要綁 Facebook 粉絲專頁**。
> Meta 的後台介面常常改版，按鈕名稱可能和下面寫的略有不同，找意思相近的就可以。

---

## 第 1 步：把 IG 改成專業帳號

1. 打開 Instagram App → 個人檔案 → 右上角 ☰ → **設定和隱私**。
2. 找到 **帳號類型和工具** → **切換為專業帳號**。
3. 選 **商家**（門市建議選這個）或 **創作者** 都可以。

已經是商家或創作者帳號就跳過這步。

## 第 2 步：註冊 Meta 開發者帳號

1. 用電腦打開 <https://developers.facebook.com/>，右上角 **開始使用**（Get Started）。
2. 用你的 Facebook 帳號登入，照畫面驗證手機或 Email。

## 第 3 步：建立 App

1. 進入 **我的應用程式**（My Apps）→ **建立應用程式**（Create App）。
2. 應用程式名稱隨便取，例如「門市 IG 自動發文」，聯絡 Email 填你的。
3. 使用案例（Use case）選 **管理 Instagram 上的訊息和內容**（Manage messaging & content on Instagram）。
   如果畫面先問「應用程式類型」，選 **商業**（Business）。
4. 商家資產管理組合（Business portfolio）可以先選「我還不想連結」。
5. 一路按下一步，最後 **建立應用程式**。

## 第 4 步：把你的 IG 加為測試人員

App 在「開發模式」下，只能操作有角色的帳號。發自己的 IG 不需要送審，只要把自己加進來：

1. 左邊選單 **應用程式角色**（App roles）→ **角色**（Roles）。
2. **新增用戶** → 選 **Instagram 測試人員**（Instagram Tester）→ 輸入你門市的 IG 帳號名稱 → 送出。
3. 用電腦登入 IG 網頁版，打開 <https://www.instagram.com/accounts/manage_access/> → **測試人員邀請**（Tester invites）→ **接受**。

## 第 5 步：產生權杖

1. 回到 App 後台，左邊選單 **Instagram** → **使用 Instagram 商家登入設定 API**（API setup with Instagram business login）。
2. 在「**產生存取權杖**」（Generate access tokens）區塊，按 **新增帳號**（Add account），用門市 IG 登入並允許權限。
   權限裡要有 `instagram_business_basic` 和 `instagram_business_content_publish`。
3. 帳號出現後，按旁邊的 **產生權杖**（Generate token），再登入一次 IG。
4. 畫面會跳出一長串文字，就是 **權杖**。按複製。

> ⚠️ 權杖等於你 IG 的發文鑰匙，**不要貼在聊天、Email 或程式碼裡**，只貼到下一步的 GitHub Secrets。
> 這裡產生的是 **60 天的長期權杖**。程式每週會自動延長，你不用每 60 天重做一次。

## 第 6 步：存進 GitHub

照 [github-setup.md](github-setup.md) 把權杖存成 `IG_ACCESS_TOKEN`。

---

## 常見問題

**Q：看不到「新增帳號」或加不進去？**
確認第 1 步已經是專業帳號，而且第 4 步的測試人員邀請已經接受。

**Q：需要送 App 審查（App Review）嗎？**
只發你自己的 IG 帳號不需要。要幫「別人的」IG 帳號發文才需要送審。

**Q：權杖過期了怎麼辦？**
重做第 5 步產生新權杖，再更新 GitHub Secrets 裡的 `IG_ACCESS_TOKEN`。程式自動延長失敗時，會在 GitHub 開一張 Issue 提醒你。

**Q：一天可以發幾篇？**
IG API 限制每 24 小時 100 篇（輪播算 1 篇），門市使用綽綽有餘。

參考：Meta 官方文件 [Content Publishing](https://developers.facebook.com/docs/instagram-platform/content-publishing/)、
[Get started](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-instagram-login/get-started)、
[Refresh Access Token](https://developers.facebook.com/documentation/instagram-platform/reference/refresh_access_token)。
