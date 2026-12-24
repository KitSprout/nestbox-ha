<div align="center">

<img alt="Nestbox" src="brand/nestbox-logo-light.svg#gh-light-mode-only" width="420">
<img alt="Nestbox" src="brand/nestbox-logo-dark.svg#gh-dark-mode-only" width="420">

<br><br>

[![Version](https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2FKitSprout%2Fnestbox-ha%2Fmain%2Fnestbox%2Fconfig.yaml&query=%24.version&label=version&color=B9582B)](nestbox/CHANGELOG.md)
[![License: MIT](https://img.shields.io/github/license/KitSprout/nestbox-ha?label=license)](LICENSE)
[![Architecture](https://img.shields.io/badge/arch-amd64%20%7C%20aarch64-B9582B)](#安裝)
[![Home Assistant app](https://img.shields.io/badge/Home%20Assistant-app-4A4540)](#安裝)

[English](README.md) | **繁體中文**

</div>

**在你的 Home Assistant 主機上，讓每個資料夾的 Claude Code Remote Control 持續運作。**

這個儲存庫放的是 [Nestbox](https://github.com/KitSprout/nestbox/blob/main/README.zh-TW.md) 的 Home Assistant app。Nestbox 為你列出的每個資料夾執行一個 Claude Code Remote Control 服務，每個資料夾以 `<主機>/<資料夾>` 出現在手機的 Claude App 裡，用的是你自己的 Claude 帳號；當掉、斷網或重開機後都會自動恢復。

<p align="center">
  📖 <a href="nestbox/DOCS.md">說明文件（英文）</a> ·
  📝 <a href="nestbox/CHANGELOG.md">變更紀錄（英文）</a> ·
  🛠️ <a href="docs/development.md">開發（英文）</a> ·
  🐦 <a href="https://kitsprout.github.io/nestbox/zh-TW/">Nestbox</a>
</p>

<p align="center">
  <img alt="Home Assistant 側邊欄裡的 Nestbox 面板：nestbox status、folders 和 sessions，以及開著 Remote Control 的 Claude Code" src="docs/images/panel.png">
</p>

## 這個 app 多了什麼

- **在側邊欄面板完成設定**：第一次開啟時，它下載並驗證 Claude Code，再請你登入 Claude；不用輸入任何指令。
- **Nestbox 進入 Home Assistant**：狀態、資料夾、事件、等你回覆的 session 和用量都成為有歷史紀錄的實體；另有一個腳本，讓你的自動化請 Claude Code 在某個資料夾回答提示詞。
- **在瀏覽器裡使用 Claude Code**：面板的每個視窗都在 tmux 裡執行 Claude Code，開啟 Remote Control 時也會出現在 Claude App；關掉網頁後視窗繼續執行。
- **由你決定何時更新**：app 版本就是它內含的 Nestbox 版本，Nestbox 在這裡不會自行更新。你更新 app 之後，安裝會自動換到新的 Nestbox。
- **檢查過的下載**：app 在你的主機上用 Nestbox 發行版的執行檔建置，使用前先對照發行版簽署過的 `SHA256SUMS` 檢查。
- **Home Assistant 的設定在 `/config`**，和其他終端機 app 一樣，另外還有 `/share`、`/media` 和本機 app 資料夾 `/addons`。
- **`ha` 指令和 Home Assistant 的 API**：面板和 Nestbox 的 session 都能用，帶有 Supervisor 的 manager 權限；選項 `supervisor_api` 決定是否交給面板和 Nestbox 的 session。

## 安裝

1. 按下面的按鈕，在你的 Home Assistant 開啟這個 app；詢問是否加入這個儲存庫時，按確認：

   [![在你的 Home Assistant 開啟這個 app。](https://my.home-assistant.io/badges/supervisor_addon.svg)](https://my.home-assistant.io/redirect/supervisor_addon/?addon=44225ccf_nestbox&repository_url=https%3A%2F%2Fgithub.com%2FKitSprout%2Fnestbox-ha)

   不用按鈕時，進入 **Settings → Apps → App store → ⋮ → Repositories**，加入 `https://github.com/KitSprout/nestbox-ha`，再到商店開啟 **Nestbox**。

2. 安裝 **Nestbox**，啟動它，再開啟側邊欄的 **Nestbox**。
3. 面板要求時登入。主機入口（Nestbox 自己的資料夾）接著會出現在 Claude App 裡，列在你的 Home Assistant 主機名稱底下。

需要 amd64 或 aarch64 上的 Home Assistant OS，以及能使用 Remote Control 的 Claude 帳號。

## 這個儲存庫裡的 app

| App | 做什麼 |
| --- | --- |
| [Nestbox](nestbox/) | Nestbox，加上用來設定、登入和在 tmux 裡使用 Claude Code 的側邊欄面板 |

## 安全

Nestbox 和它的對話在 app 的容器裡以 root 執行，Claude Code 的沙箱在那裡不會啟動：對話執行的指令可以改動 app 以可寫方式掛載的任何內容，包括 Home Assistant 的設定，把關的是你在 Claude Code 裡的確認。面板只給管理員使用。見[安全（英文）](nestbox/DOCS.md#security)和 [SECURITY.md（英文）](SECURITY.md)。

## 文件

- [說明文件（英文）](nestbox/DOCS.md)：面板、每個選項、更新、資料夾與限制（也是 app 的 Documentation 分頁）。
- [變更紀錄（英文）](nestbox/CHANGELOG.md)：每個 app 版本改了什麼（更新前 Home Assistant 會顯示）。
- [開發（英文）](docs/development.md)：儲存庫結構、在本機試改動，以及換到新的 Nestbox 發行版。
- [參與（英文）](CONTRIBUTING.md)：如何提出變更，以及 pull request 要具備什麼。
- [安全政策（英文）](SECURITY.md)：如何私下回報安全漏洞。

## 授權

MIT；見 [LICENSE](LICENSE)。Nestbox 是獨立的工具，不是 Anthropic 或 Home Assistant 專案製作的。
