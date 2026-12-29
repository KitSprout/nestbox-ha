<div align="center">

<img alt="Nestbox" src="brand/nestbox-logo-light.svg#gh-light-mode-only" width="420">
<img alt="Nestbox" src="brand/nestbox-logo-dark.svg#gh-dark-mode-only" width="420">

<br><br>

[![App version](https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2FKitSprout%2Fnestbox-ha%2Fmain%2Fnestbox%2Fconfig.yaml&query=%24.version&label=app&color=B9582B)](nestbox/CHANGELOG.md)
[![Integration version](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2FKitSprout%2Fnestbox-ha%2Fmain%2Fcustom_components%2Fnestbox%2Fmanifest.json&query=%24.version&label=integration&color=B9582B)](https://github.com/KitSprout/nestbox-ha/releases)
[![License: MIT](https://img.shields.io/github/license/KitSprout/nestbox-ha?label=license)](LICENSE)
[![Architecture](https://img.shields.io/badge/arch-amd64%20%7C%20aarch64-B9582B)](#安裝)
[![Home Assistant app and integration](https://img.shields.io/badge/Home%20Assistant-app%20%2B%20integration-4A4540)](#安裝)

[English](README.md) | **繁體中文**

</div>

**在你的 Home Assistant 主機上，讓每個資料夾的 Claude Code Remote Control 持續運作。**

[Nestbox](https://github.com/KitSprout/nestbox/blob/main/README.zh-TW.md) 為你列出的每個資料夾執行一個 Claude Code Remote Control 服務，每個資料夾都會出現在手機 Claude app 的「Code → Devices」中，列在你的 Home Assistant 主機底下，用的是你自己的 Claude 帳號；當掉、斷網或重新啟動後都會自動恢復。電腦上的 Claude app 與 [claude.ai/code](https://claude.ai/code) 也能開啟相同的 session。這個儲存庫包含 Home Assistant 使用的兩個部分：

- **App** 在你的 Home Assistant 主機上執行 Nestbox，並提供用來設定、登入和使用 Claude Code 的面板。只安裝 app 就能使用 Nestbox。
- **整合**讓自動化更容易使用 Nestbox：提供操作、事件、現成的通知與修復提示。安裝 app 後，隨時都能從 app 的面板加入。

<p align="center">
  ▶️ <a href="https://kitsprout.github.io/nestbox-ha/zh-TW/">操作示範</a> ·
  📖 <a href="nestbox/DOCS.md">App 說明文件（英文）</a> ·
  📝 <a href="nestbox/CHANGELOG.md">App 變更紀錄（英文）</a> ·
  🛠️ <a href="docs/development.md">開發（英文）</a> ·
  🐦 <a href="https://kitsprout.github.io/nestbox/zh-TW/">Nestbox</a>
</p>

<p align="center">
  <img alt="Home Assistant 裡的 Nestbox 面板，總覽列出資料夾、session 與用量；旁邊的手機在 Claude app 列出相同的 session 與資料夾" src="docs/images/panel.png">
</p>

## 用途

- **從手機或電腦在你的資料夾中工作**：使用 Claude app；列入清單的話，也包括 Home Assistant 的設定資料夾。在一台裝置輸入的內容，其他裝置也會顯示。
- **將檔案與螢幕截圖交給 Claude**：在 Claude app 或 claude.ai/code 附加。面板只能輸入文字。
- **在瀏覽器使用 Claude Code**：關閉網頁後，面板的每個視窗仍繼續執行。用滑鼠或手指就能開啟、切換與分割視窗、加入資料夾及查看 Nestbox 的狀態，不需要會用 tmux。
- **需要你處理時收到通知**：session 等你回覆、登入已失效、資料夾未運作。整合提供現成的藍圖。
- **讓自動化詢問 Claude Code**：在你的某個資料夾執行提示詞，答案存入變數。有整合時是一個操作；沒有整合時，需先加入一段腳本。
- **在儀表板查看用量上限**，並保留歷史紀錄。

## 安裝

需要 amd64 或 aarch64 上的 Home Assistant OS，以及能使用 Remote Control 的 Claude 帳號。建議先安裝 app；使用自動化時，再加入整合。

### App

[![在你的 Home Assistant 開啟這個 app。](https://my.home-assistant.io/badges/supervisor_addon.svg)](https://my.home-assistant.io/redirect/supervisor_addon/?addon=44225ccf_nestbox&repository_url=https%3A%2F%2Fgithub.com%2FKitSprout%2Fnestbox-ha)

1. 按 **Open link**，確認加入這個儲存庫，再按「安裝」與「啟動」。App 會在你的主機上建置，需要數分鐘。
2. 在 app 的頁面按「開啟 Web UI」。打開的頁面就是**面板**：Home Assistant 裡的 Nestbox，看起來像終端機。用面板顯示的連結登入 Claude，將代碼貼回面板，再按 Enter。面板最上面那一行（開頭是 **Nestbox**）出現綠點，就完成了。如果也要在側邊欄顯示面板，請在 app 的頁面開啟「於側邊欄顯示」。
3. 加入第一個資料夾：點面板最上面那一行（圖中 1），再點 **+ Add a folder**（2）。輸入路徑，例如 Home Assistant 的設定資料夾 `/config`，按 Enter；再輸入 `y`，按 Enter。加入即表示信任該資料夾。

   <img alt="打開總覽的面板。1：最上面那一行，開頭是 Nestbox。2：Folders 下面的 + Add a folder。3：最後一行 + Install the integration" src="docs/images/panel-steps.png" width="620">

4. 在 Claude app 的「Code → Devices」選擇你的 Home Assistant 主機與該資料夾，輸入第一則訊息。Nestbox 自己的資料夾也在這裡，名稱是 `nestbox-entry`：可以從手機請它加入或變更資料夾。

### 整合：讓自動化更容易使用

只安裝 app，Home Assistant 就有[感測器，也能從自動化執行 Claude Code（英文）](nestbox/DOCS.md#nestbox-in-home-assistant)。加入整合後，還有：

- 自動化編輯器中的操作 `nestbox.run`：從選單選擇資料夾，答案存入變數；
- session 等你回覆、有事需要你處理、執行結束時的事件，以及傳送通知的[藍圖](#藍圖)；
- 說明問題與處理方式的修復提示；
- 更多感測器，並集中在一個裝置，可以重新命名實體與指定區域。

需要 Home Assistant 2026.12.0 以上，以及 app 0.4.1.2 以上。

有兩種安裝方式，**請選一種，之後都用同一種**。

**從面板安裝（建議）**：不需要其他帳號，之後會隨 app 一起更新。

1. 點面板最上面那一行（上圖 1），再點清單最下面的 **+ Install the integration**（3）。輸入 `y`，再按 Enter。
2. 在方便的時候重新啟動 Home Assistant：「設定 → 系統」，按右上角的電源按鈕，再選「重新啟動 Home Assistant」。
3. 約一分鐘後，到「設定 → 裝置與服務」，在 Nestbox 卡片按「增加」，再按「傳送」。App 原有的實體會保留 entity ID 與歷史紀錄。

**或從 Marketplace 安裝**：需要 GitHub 帳號並保持連接；第一次安裝不用重新啟動。之後整合與 app 分開更新；其中一個對另一個來說太舊時，會有修復提示。如果已經從面板安裝，請不要再從 Marketplace 安裝：它會取代原本的整合，app 之後就不再更新它。

[![在你的 Home Assistant 的 Marketplace 開啟這個儲存庫。](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=KitSprout&repository=nestbox-ha&category=integration)

1. 按 **Open link**。如果 Home Assistant 要求，請先同意 Marketplace 的警告並連接 GitHub 帳號，再按「重試」。
2. 按「增加」加入儲存庫，再按「安裝」，並在確認視窗再按一次「安裝」。
3. 設定視窗會開啟，並使用你已安裝的 app；實體會保留原本的 entity ID 與歷史紀錄。如果 app 已停止，會先詢問再啟動；有多個 app 時，請在「App」選擇一個。如果沒有安裝 app，會顯示安裝步驟。

<details>
<summary>按鈕無法使用，或設定視窗沒有開啟</summary>

- **App**：進入「設定 → 應用程式 → 安裝應用程式 → ⋮ → 管理存放庫」，加入 `https://github.com/KitSprout/nestbox-ha`，再到商店開啟 **Nestbox**。
- **從面板安裝整合**：尚未安裝整合時，總覽才會有 **+ Install the integration** 這一行。安裝後如果還沒有重新啟動 Home Assistant，總覽會提示。
- **從 Marketplace 安裝整合**：進入「設定 → Marketplace → 從連結新增」，輸入 `https://github.com/KitSprout/nestbox-ha`；這也需要 GitHub 帳號。不使用 Marketplace 時，將這個儲存庫的 `custom_components/nestbox` 資料夾複製到 Home Assistant 設定資料夾的 `custom_components` 中，再重新啟動 Home Assistant。
- **設定**：進入「設定 → 裝置與服務」，在 Nestbox 卡片按「增加」（app 執行時才會出現），或在同一頁選擇「增加整合 → Nestbox」，或按：

  [![在你的 Home Assistant 加入這個整合。](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=nestbox)

  安裝了多個 Nestbox app 時，每個 app 各新增一次整合。

</details>

## 多個帳戶

每個 Claude 帳戶在各自的 Nestbox app 中執行：有自己的容器、登入、資料夾與 session。第一個帳戶就是你安裝的 app；其他帳戶都從整合新增，所以需要 app 和整合兩者。

1. 設定好整合（見[安裝](#安裝)）。
2. 到「設定 → 裝置與服務 → Nestbox → 增加服務 → Add an account」。
3. 為帳戶取名：小寫英文字母與數字，最多 16 個字元。這個名稱會用於 app「Nestbox (user)」、它的資料夾 `/share/nestbox-user`，以及它的實體，例如 `sensor.nestbox_user_status`。閱讀說明、勾選「I understand」，等待 app 在你的主機上建置完成，約需幾分鐘。
4. 從最後一頁的連結開啟新 app 的面板，用那個帳戶登入。想放在側邊欄的話，到「設定 → 應用程式 → Nestbox (user)」開啟「於側邊欄顯示」。側邊欄的名稱和第一個 app 一樣是「Nestbox」；想顯示為「Nestbox (user)」，到「設定 → 裝置與服務 → Nestbox」，在這個帳戶的項目按「設定」，開啟 **Show the account in the sidebar**。

每個帳戶都可以同時使用相同的資料夾，包括 `/config`；每個帳戶的 Claude app 只會列出自己的 session。

- **更新**：帳戶跟著第一個 app。第一個 app 更新後，整合會把每個帳戶更新到相同版本。整合沒有載入時，帳戶會停在原本的版本。
- **移除**：在「設定 → 應用程式」移除帳戶，它的登入、session 與資料會一起刪除，備份也不保留登入。有兩個資料夾會留下：`/addons/nestbox-user`，要刪除時在第一個 app 的面板執行 `rm -r /addons/nestbox-user`；以及放著你的檔案的 `/share/nestbox-user`，移走之前這個名稱不能再用。第一個 app 被移除時，「設定 → 系統 → 修復」會詢問一次是否一併移除其他帳戶；回答之前，它們會繼續執行但不再更新。如果只是重新安裝，請選擇「Keep」。
- **隔離**：帳戶之間不會保護彼此的登入。每個帳戶都能修改 `/config` 和其他 app，因此某個帳戶的 session，尤其是第一個帳戶，可以刻意取得其他帳戶的登入。只加入彼此信任的人的帳戶。
- **不是 Home Assistant 官方的方式**：Home Assistant 無法讓同一個 app 執行多份；這些帳戶是放在本機 app 資料夾中的 app，在商店中顯示為本機 app。如果這種方式日後失效，帳戶需要在新的 app 重新登入；共用資料夾中的檔案不受影響。

## App 的選項

位於「設定 → 應用程式 → Nestbox → 設定」。開始使用時不必變更任何選項。變更後請重新啟動 app；部分選項會在下次開啟面板時套用。詳細說明見 [Configuration（英文）](nestbox/DOCS.md#configuration)。

| 選項 | 作用 | 預設值 |
| --- | --- | --- |
| `entry_folder` | Nestbox 自己的資料夾；只在第一次設定時使用 | 留空：存放在 app 的私有資料中 |
| `terminal_folder` | Claude Code 在面板中啟動時所在的資料夾 | `/share/nestbox/terminal` |
| `extra_folders` | 面板中的 Claude Code 可以使用的其他資料夾；列入清單即表示信任該資料夾 | `/config` |
| `start_claude` | 面板的新視窗啟動 Claude Code；關閉時開啟命令列 | 開啟 |
| `claude_updates` | `auto`：檢查並切換到新版的 Claude Code；`off`：提出要求時才更新 | `auto` |
| `claude_channel` | 提供哪些 Claude Code 版本：`stable` 或 `latest` | `stable` |
| `supervisor_api` | session 可以使用 `ha` 指令，以及 Supervisor 與 Home Assistant 的 API | 開啟 |
| `apk_packages` | 每次啟動時安裝的 Alpine 套件 | 無 |
| `init_commands` | 每次啟動時以 root 身分執行的指令 | 無 |
| `ha_entities` | 整合未提供 Nestbox 的實體時，由 app 自行寫入 | 開啟 |
| `ha_runs` | 自動化可以讓 Claude Code 回答提示詞 | 開啟 |

## 實體與事件

這一節與接下來兩節說明整合提供的內容；沒有整合時 app 提供的內容，見 [Nestbox in Home Assistant（英文）](nestbox/DOCS.md#nestbox-in-home-assistant)。

整合為每個 app 建立一個裝置。`<name>` 是資料夾的短名稱，改為小寫，其他字元以 `_` 代替；`<kind>` 是用量上限的種類，例如 `weekly_all`。不論 Home Assistant 設定成哪種語言，顯示名稱都是英文。其他帳戶的 app 有同樣的實體，在 `nestbox_` 後面加上帳戶名稱，例如 `sensor.nestbox_user_status`（見[多個帳戶](#多個帳戶)）。

| 實體 | 內容 |
| --- | --- |
| `sensor.nestbox_status`、`sensor.nestbox_login`、`sensor.nestbox_folder_<name>`、`sensor.nestbox_events_open`、`sensor.nestbox_sessions_waiting`、`sensor.nestbox_usage_<kind>`、`sensor.nestbox_run` | 與沒有整合時相同：見[狀態與屬性（英文）](nestbox/DOCS.md#nestbox-in-home-assistant)。資料夾另有屬性 `needs_restart`、`pending_version` 與 `expires` |
| `sensor.nestbox_sessions_working` | 工作中的 session 數，包含在背景工作的 |
| `sensor.nestbox_pending_changes` | 等你回覆的 Nestbox 變更數 |
| `sensor.nestbox_messages_left_unread` | Nestbox 收件匣中逾時未讀的訊息數（Nestbox 的設定 `inbox.unread_warn_after`，預設一天） |
| `sensor.nestbox_login_expires` | Claude 登入的到期時間 |
| `sensor.nestbox_reset_<kind>`、`sensor.nestbox_memory_<name>`、`sensor.nestbox_last_backup`、`sensor.nestbox_nestbox_version`、`sensor.nestbox_claude_code_version` | 用量重設時間、資料夾使用的記憶體、Nestbox 的上次備份、兩者的版本。預設停用，需自行啟用 |
| `sensor.nestbox_sessions` | 執行中的 session 數；屬性 `sessions` 是清單，不寫入歷史紀錄。預設停用，需自行啟用 |

| 事件實體 | 事件類型 | 屬性 |
| --- | --- | --- |
| `event.nestbox_attention` | `opened`：需要你處理；`closed`：已解決 | `code`、`folder`、`what`、`todo` |
| `event.nestbox_session` | `waiting`：session 等你回覆；`finished`：Claude 已回答，或背景工作已結束，因此經常發生 | `folder`、`title`、`address` |
| `event.nestbox_run_finished` | 自動化要求的執行如何結束：`ok`、`error`、`timeout`、`busy`、`disabled`、`not_ready` 或 `interrupted` | `folder`、`duration_s` |

**選項。** 在「設定 → 裝置與服務 → Nestbox」按「設定」，可以變更：

- **Show the titles of sessions**（顯示 session 標題），預設開啟。你的 Home Assistant 的每位使用者都能讀取實體的狀態，也就看得到標題；不想顯示時請關閉。
- **Show the account in the sidebar**（在側邊欄顯示帳戶），只有你新增的帳戶才有，預設關閉：開啟後，側邊欄會把它的 app 顯示為「Nestbox (user)」，而不是「Nestbox」（見[多個帳戶](#多個帳戶)）。

## 操作

| 操作 | 說明 | 欄位 | 傳回 |
| --- | --- | --- | --- |
| `nestbox.run` | 讓 Claude Code 在資料夾中回答提示詞；每次執行都會消耗你的 Claude 用量 | `folder`、`prompt`；選填 `model`、`timeout`（1 到 3600 秒，預設 900） | `status`、`result`、`exit_code`、`duration_s`、`truncated` |
| `nestbox.get_sessions` | 列出執行中的 session | 選填 `folder`、`activity`（`turn`、`background`、`waiting`、`idle`） | `sessions`，每筆含 `title`、`address`、`folder`、`activity`、`model`、`context_percent`、`started_at` |
| `nestbox.get_events` | 列出尚未解決、需要你處理的事件 | | `events`，每筆含 `id`、`code`、`folder`、`what`、`todo`、`started_at` |

設定了多個 Nestbox app 時，每個操作還需要 `config_entry_id`：在「Nestbox」欄位選擇 app。

下面的自動化每天早上請 Claude Code 讀取一個檔案，並傳送答案（`my-folder` 代表你的某個資料夾）：

```yaml
alias: Morning reminder from my notes
triggers:
  - trigger: time
    at: "07:00:00"
actions:
  - action: nestbox.run
    data:
      folder: my-folder
      prompt: Read notes.md and name the three most urgent items, one line each.
      timeout: 300
    response_variable: answer
  - action: notify.notify
    data:
      title: "Notes: {{ answer.status }}"
      message: "{{ answer.result }}"
```

每種 `status` 的意義、操作在哪些情況下會直接失敗，以及沒有整合時的做法，見 [Runs from automations（英文）](nestbox/DOCS.md#runs-from-automations)。

## 藍圖

藍圖需要整合。每個藍圖都以你選擇的操作傳送通知，例如 `notify.mobile_app_my_phone`。

| 通知時機 | 匯入 |
| --- | --- |
| Nestbox 有需要你處理的事，並說明該做什麼 | [![匯入這個藍圖。](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FKitSprout%2Fnestbox-ha%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fnestbox%2Fattention.yaml) |
| session 等你回覆；也可以選擇在完成時通知 | [![匯入這個藍圖。](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FKitSprout%2Fnestbox-ha%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fnestbox%2Fsession.yaml) |
| 用量超過指定的百分比 | [![匯入這個藍圖。](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FKitSprout%2Fnestbox-ha%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fnestbox%2Fusage.yaml) |

## 資料更新方式

App 每 30 秒查詢一次 Nestbox，並在主機內將結果送給整合；整合只在載入時要求一次。App 停止，或超過 180 秒沒有資料時，實體會變成無法使用。用量取自 Nestbox 最近一次記錄的讀數（Nestbox 的設定 `usage.interval`，預設 10 分鐘）。

## 限制

- 持續時間不到 30 秒的狀態可能不會被發現，例如 session 短暫的等待。
- Home Assistant 或 app 啟動後，最多約一分鐘內實體無法使用，操作也會失敗。
- 執行期間 Claude Code 無法請你確認，需要確認的工具會被拒絕。
- 提示詞最長約 1 MB；答案超過約 24 KB 會被截斷，此時 `truncated` 為 `true`。
- 停止自動化不會停止它要求的執行：執行會繼續，並消耗用量。
- 只有管理員與自動化可以使用 `nestbox.run`；其他使用者執行呼叫它的腳本時會被拒絕。另外兩個操作每位使用者都能使用。
- 整合接手實體時（設定整合，以及停用後再啟用），沒有寫 `from:` 的狀態觸發器可能會觸發一次。

## 疑難排解

可以由你解決的問題會列在「設定 → 系統 → 修復」，以英文顯示，解決後自動消失：

| 修復提示 | 處理方式 |
| --- | --- |
| 完成 Nestbox 的設定；為 Nestbox 加入資料夾 | 完成提示列出的步驟。如果不需要 `entry` 以外的資料夾，請忽略第二項 |
| Nestbox 沒有登入 Claude | 開啟面板，按 **+** 開新視窗，就能重新登入 |
| Claude 拒絕 Nestbox 使用 Remote Control | 使用你信任的裝置重新登入，或洽你組織的管理員 |
| Nestbox 因錯誤而結束 | 從修復提示啟動 app；此狀態持續 10 分鐘後才會出現。由你自己停止的 app 不會有提示 |
| Nestbox 沒有送來資料 | app 的日誌可能會說明原因；有可用的更新時請更新 app |
| Nestbox 需要更新 | 在修復提示按 **Update**；開啟中的 session 會結束 |
| 整合需要更新，或其中一方對另一方來說太舊 | 更新提示指出的那一個 |
| 重新啟動 Home Assistant 以使用新版的 Nestbox 整合 | 在方便的時候，在修復提示按 **Restart**；在那之前會繼續使用先前的版本 |
| Nestbox 已不在這個系統上 | 依修復提示列出的步驟重新安裝 app，或移除整合設定 |
| 另一個 Nestbox app 正在執行，但尚未設定整合 | 從修復提示設定，或忽略 |
| 某個帳戶的 app 沒有更新 | 修復提示會說明原因；排除後按 **Try again**，或等一小時內自動再試。如果是檔案被手動改過，請還原那些檔案 |
| Nestbox 已移除，其他帳戶仍在 | 選擇是否一併移除這些帳戶，或選「Keep」保留，但不再更新 |

- **操作失敗**：錯誤訊息會說明該怎麼做。
- **設定時找不到 app**：建置期間 app 還沒有安裝完成。請等到 app 的頁面出現「啟動」，啟動後再按一次「傳送」。
- **回報問題**：開啟 [issue](https://github.com/KitSprout/nestbox-ha/issues)，附上 app 的日誌，以及從「設定 → 裝置與服務 → Nestbox → ⋮ → 下載診斷資料」取得的檔案。檔案不含標題、位址，以及資料夾、主機與帳號的名稱。

## 更新

App 與從 Marketplace 安裝的整合，都會出現在「設定 → 系統 → 更新」：

- **App** 更新時會重新啟動，所有 session 也會跟著重新啟動。新的 Nestbox 隨 app 更新提供；Nestbox 在這裡不會自行更新。
- **整合**更新後需要重新啟動 Home Assistant。從面板安裝的整合會隨 app 更新，並由修復提示請你重新啟動；其他情況由 Marketplace 更新，自行複製的整合則需要自行替換。
- **你新增的帳戶**跟著 app：app 更新後，整合會接著更新它們（見[多個帳戶](#多個帳戶)）。

## 移除

**你新增的帳戶**：先在「設定 → 應用程式」移除它們，或在 app 移除後回答出現的修復。

1. **整合**：在「設定 → 裝置與服務 → Nestbox」選擇「⋮ → 刪除」，會移除裝置與它的實體。接著，從 Marketplace 安裝的整合在 Marketplace 移除；其他情況請刪除 Home Assistant 設定資料夾中的 `custom_components/nestbox`，例如在面板的命令列執行 `rm -r /config/custom_components/nestbox`。最後重新啟動 Home Assistant。如果 app 仍然安裝著，它會繼續執行，並重新寫入自己的實體（選項 `ha_entities`）；你改過的 entity ID 會變回原本的。只有整合提供的內容會消失，例如 `sensor.nestbox_login_expires` 與事件。
2. **App**：見 [Removing the app（英文）](nestbox/DOCS.md#removing-the-app)，其中也說明會留下什麼。
3. **自動化**：以藍圖建立的自動化與匯入的藍圖會保留，直到你刪除它們。

## 安全

Nestbox 和它的 session 在 app 的容器裡以 root 執行，Claude Code 的沙箱在那裡不會啟動：session 執行的指令可以改動 app 以可寫方式掛載的任何內容，包括 Home Assistant 的設定，把關的是你在 Claude Code 裡的確認。選項 `supervisor_api` 預設開啟，session 因此也能管理 app 並使用 Home Assistant 的 API。其他 app 中的帳戶與這些 session 之間沒有隔離（見[多個帳戶](#多個帳戶)）。自動化要求的執行沒有人確認，由該資料夾的 Claude Code 設定決定。面板只給管理員使用。見[安全（英文）](nestbox/DOCS.md#security)和 [SECURITY.md（英文）](SECURITY.md)。

## 文件

- [App 說明文件（英文）](nestbox/DOCS.md)：面板、每個選項、自動化要求的執行、更新、資料夾與限制（也是 app 的「相關文件」分頁）。
- [App 變更紀錄（英文）](nestbox/CHANGELOG.md)：每個 app 版本改了什麼（更新前 Home Assistant 會顯示）。整合的變更列在它的[發行版（英文）](https://github.com/KitSprout/nestbox-ha/releases)。
- [開發（英文）](docs/development.md)：儲存庫結構、試用變更、檢查與發行。
- [參與（英文）](CONTRIBUTING.md)：如何提出變更，以及 pull request 要具備什麼。
- [安全政策（英文）](SECURITY.md)：如何私下回報安全漏洞。

## 授權

MIT；見 [LICENSE](LICENSE)。Nestbox 是獨立的工具，不是 Anthropic 或 Home Assistant 專案製作的。
