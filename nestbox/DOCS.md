# Home Assistant app: Nestbox

Nestbox keeps one Claude Code Remote Control service running for each folder you list. Each folder is in the Claude
app on your phone, under **Code → Devices** and your Home Assistant host, in your own Claude account, and comes back
by itself after a crash, a lost network or a restart. The same sessions are in the Claude app on your computer and at
[claude.ai/code](https://claude.ai/code). This app runs Nestbox on your Home Assistant host and adds a
panel for its setup, its sign-in and Claude Code in the browser. The app works on its own. The integration `nestbox`,
which you can [install from the panel](#the-integration), makes Nestbox easier to use in automations: an action, events,
blueprints, repairs and more sensors. Nestbox itself is described at
[KitSprout/nestbox](https://github.com/KitSprout/nestbox).

## Installation

1. Open the app in your Home Assistant instance:

   [![Open this app in your Home Assistant instance.](https://my.home-assistant.io/badges/supervisor_addon.svg)](https://my.home-assistant.io/redirect/supervisor_addon/?addon=44225ccf_nestbox&repository_url=https%3A%2F%2Fgithub.com%2FKitSprout%2Fnestbox-ha)

2. Select **Open link** on the page that comes between, confirm adding the repository, then select **Install** and
   **Start**.
3. Select **Open Web UI** on the app's page. The page that opens is the **panel**: Nestbox inside Home Assistant, which
   looks like a terminal. To have it in the sidebar too, turn on **Show in sidebar** on the app's page.
4. The panel sets Nestbox up: it downloads and verifies Claude Code, then shows a sign-in link. Open it, sign in with
   a Claude account that can use Remote Control, paste the code back into the panel and press Enter. It is done when the
   panel's top line, which begins with **Nestbox**, shows a green dot.
5. Add your first folder: click the panel's top line, then **+ Add a folder**. Type a path such as `/config` and press
   Enter; then type `y` and press Enter. This trusts the folder.
6. In the Claude app, under Code, Devices, your Home Assistant host, choose the folder and write the first message.
   Nestbox's own folder is there too, as `nestbox-entry`: ask there to add or change folders from your phone.

## The panel

Everything in the panel can be done with the mouse or a finger. No knowledge of tmux, the program that keeps the windows,
is needed. You can try it in the [demo](https://kitsprout.github.io/nestbox-ha/), beside a phone.

| Where | What | What it does |
|---|---|---|
| Top line | the whole line | shows how Nestbox is; a click opens the overview |
| | **Dashboard**, at the right end | starts the extension `dashboard` and opens its page; there while that extension is installed |
| Status line, left | a window's name | switches to that window |
| | **x**, beside the name of the window in front | closes it at once, without a question, and ends what runs in it, Claude too |
| Status line, right | **+** | opens a window with Claude Code in the terminal folder, in the panel only |
| | **RC** (Remote Control) | lists Nestbox's folders and opens a window with `nestbox claude` in the one you choose: that Claude Code is in the Claude app too, and `nestbox sessions` lists it |
| | **$** | goes to a window with a shell, always the same one, and from there back to the one before |
| | **≡** | opens the menu |

- **Windows** keep running when the page is closed.
- **Top line.** Nestbox's version, and how it is, read anew every 30 seconds: how many folders are online, and only
  when there is something to say, `⏸` with the number of sessions that wait for your answer, the usage from 80 % on,
  and a sign-in that has ended or ends within a week.
- **Overview.** The folders, the open sessions with their model and context, changes that wait for your answer and
  messages left unread, the plan with its usage, of five hours too where the plan has that limit, and the sign-in.
  A click anywhere but on a folder, or `q`, closes it. On a page too low for all of it, any other key or a click in it
  shows the next part, and closes it after the last; a click beside it does nothing. `nestbox events` in a shell says what else needs you.
  - A folder is `●` online, `◌` starting, `○` disabled, `⚠` waiting for something only you can do, or `✖` down or missing.
    A session is `⏵` working, `⏸` waiting for you, or `○` idle.
- **Folders.** Click one in the overview to open `nestbox claude` in it, or to restart, disable, enable or remove it;
  removing takes it off the list and leaves its files. **+ Add a folder** asks for the path, which Tab completes, makes the
  folder if it is not there, and runs `nestbox add`, which asks before it does anything.
- **Files and screenshots.** The panel takes text only. To give Claude Code a file or a picture, have the conversation in the
  Claude app: open it with **RC**, or type `/rc` in Claude Code. Then go on with it in the Claude app on your phone or your
  computer, or at [claude.ai/code](https://claude.ai/code), and attach the file there. What is written on one side is on
  the others. More is in Claude Code's [documentation](https://code.claude.com/docs/en/remote-control).
- **Dashboard.** The extension `dashboard` shows usage, sessions, messages and records as a page. Add it once, in a shell
  (**$**), with `nestbox extensions add dashboard`; within a minute **Dashboard** stands at the right end of the top line.
  A click starts it in a window of its own, `dashboard`, and opens its page; **‹ Terminal** leads back and closes it. Left in
  another way, it runs on until you open the panel in the same browser tab again, or close its window. One you start
  yourself, with `nestbox dashboard open`, is opened by the button too and not closed. The address that command prints is the
  container's own and does not open on your device; the panel shows the page on port 8420 only. The dashboard keeps its daily
  totals only when it runs, so open it at least once in 30 days to have them without gaps.
- **Integration.** While Home Assistant does not have the integration `nestbox`, the overview ends with **+ Install the
  integration**: see [The integration](#the-integration).
- **Menu.** Beside each entry stands its key: press `Ctrl+B`, let go, then the key, and it works without the menu. `c`
  opens a window, as **+** does. Where the page is too low for the menu, as it can be on a phone with its keyboard open, it does not
  open: close the keyboard, or use the key.

  | Entry | Key | What it does |
  |---|---|---|
  | **New nestbox claude window** | `a` | as **RC**. On a page too low for all folders the last entry opens the overview |
  | **Shell, and back** | `b` | as **$** |
  | **Overview and folders** | `S` | as a click on the top line |
  | **Manage the folders** | `F` | lists the folders, the disabled ones too, each with what can be done with it |
  | **Switch window** | `w` | lists the windows: choose with the arrow keys and Enter; `q` leaves the list |
  | **Rename window** | `,` | names the window in the status line; `/rename` in Claude names it in the Claude app |
  | **Scroll back** | `[` | shows earlier output, `q` goes back; in the menu only on a narrow screen, such as a phone |
  | **Split left and right**, **Split top and bottom** | `%`, `"` | opens a shell beside or below, in the same folder |
  | **Zoom this pane**, **Show all panes** | `z` | gives one part of a split window the whole window, and back |
  | **Close this pane** | `x` | asks, then closes one part of a split window |
  | **Close window** | `&` | asks, then closes the window and ends what runs in it |

- **Two devices.** Every open page shows the same windows, in the size of the page used last. After the panel was used
  on a phone it is small on the computer too, with blanks around it: click in it or press a key there.
- **Split windows.** Click a part to type in it, and drag the line between two to change their size.
- **Leaving Claude.** Press `Ctrl+C` twice: the same window becomes a shell. Type `claude` for a new conversation,
  `claude -c` to continue the last one, and `/rc` inside Claude to show it in the Claude app.
- **Mouse and clipboard.** The mouse is on, so hold `Shift` to select text. A right click opens the browser's menu,
  with **Paste**; `Ctrl+V` pastes too. Claude Code can copy to the clipboard; programs in the panel cannot read it.
- **Your own tmux settings** go in `/data/home/.tmux.local.conf`.
- **Sign-in.** When the Claude sign-in has expired, the next panel window that starts renews it. Nestbox also reminds
  you in its last week, in `nestbox status` and in the entry. Claude can also refuse Remote Control to a sign-in that is
  valid, for example from a device your organization does not trust: the next window then says so and asks once whether
  to sign in again.

### If something looks odd

| You see | What helps |
|---|---|
| A small panel with blanks around it | It was used on a smaller screen last: click in it |
| **≡** does nothing on a phone | The page is too low for the menu while the keyboard is open: close the keyboard |
| You cannot select text | Hold `Shift` while you drag; a right click opens the menu with **Paste** |
| You cannot paste a screenshot | The panel takes text only: attach it in the Claude app, as "Files and screenshots" above says |
| Typing does nothing, and numbers stand at the top right | You are scrolled back: press `q` |
| Nothing happens after `Ctrl+B` | Let go of both keys before the next one, and switch to an English keyboard |

## Configuration

The app reads its options when it starts, so a changed option needs a restart of the app; the next panel window then
applies it, since Nestbox takes setting changes only from a person at a terminal. The app's log says when one is
waiting. An option is applied only when it changed, so a value you set inside Nestbox, in the Claude app or the panel,
stays until you change that option again.

```yaml
entry_folder: ""
terminal_folder: /share/nestbox/terminal
extra_folders:
  - /config
start_claude: true
claude_updates: auto
claude_channel: stable
supervisor_api: true
apk_packages: []
init_commands: []
ha_entities: true
ha_runs: true
```

### Option: `entry_folder`

The entry's folder, where you ask Nestbox for changes in the Claude app. Empty keeps it private in the app's data
(`/data/nestbox-entry`). Used at the first setup only: moving it later needs `nestbox uninstall` and a new setup.

### Option: `terminal_folder`

Where Claude Code starts in a panel window. The default folder is created when it is missing; another missing folder
falls back to the default. Files Claude Code makes in the folder it starts in, such as `CLAUDE.md` after `/init`, stay
here rather than in Home Assistant's configuration.

### Option: `extra_folders`

More folders Claude Code in the panel works in, given to it as `--add-dir`: it reads files there without asking, as
in the terminal folder, and edits them as the permission mode allows. The default, `/config`, is Home Assistant's
configuration. To develop local apps from the panel, add `/addons`, the local apps folder; it is not in the default.

What leaving a folder off the list changes depends on the permission mode. In the default mode Claude Code asks
before reading each file outside its folders. In auto mode it reads them without asking, so the list decides only the
trust and what is loaded, below; to have Claude Code's file tools refuse such reads in auto mode too, set
`permissions.blockReadsOutsideWorkingDirectories` to `true` in Claude Code's user settings,
`/data/claude-config/settings.json`; shell commands can still read those files.

Listing a folder trusts it: the app saves Claude Code's workspace trust for it, which Claude Code would otherwise ask
for in every new window. From a trusted added folder Claude Code loads the skills, commands and agents in its
`.claude/`, and the `enabledPlugins` and `extraKnownMarketplaces` of its `.claude/settings.json`, so a plugin enabled
there runs with its hooks. Its other settings (hooks, permission rules), its `.mcp.json` and its `CLAUDE.md` are not
loaded; they are when Claude Code starts in a folder. The trust stays saved when a folder is taken off the list.

Folders are absolute paths, taken by their real path. Left out with a note: a folder that does not exist, the root,
and the app's own `/data`. The folders are added to each conversation started in the panel, including `claude` or
`claude -c` typed in a shell, but not to `claude` followed by a command or a one-word prompt (`claude mcp list`,
`claude hello`), nor to `-p`, `--version`, `--help` or arguments after `--`.

### Option: `start_claude`

`true`: a new panel window starts Claude Code. `false`: it opens a shell.

### Option: `claude_updates`

`auto`: Nestbox checks for new Claude Code versions, verifies them, and switches the folders to them one at a time,
going back when one fails. `off`: Claude Code changes only when you run `nestbox update run`.

### Option: `claude_channel`

`stable` or `latest`: the Claude Code releases offered, written to Claude Code's user settings.

### Option: `supervisor_api`

On (the default), every session gets what the Supervisor gives the app to reach it: the path of its socket as
`SUPERVISOR_SOCKET`, the path of Home Assistant's own socket as `HOMEASSISTANT_API_SOCKET` (clients that know it use
it once Home Assistant provides it, and the Supervisor's socket until then), and the token as `SUPERVISOR_TOKEN` only
while the Supervisor still gives one. This reaches the sessions in the panel, and Nestbox's sessions, which you also
reach from the Claude app. With them:

- the `ha` command works, through the socket;
- the Supervisor API answers with the manager role: the app store, installing, updating, starting and stopping apps,
  and their logs. Through the socket no token is needed:
  `curl --unix-socket "$SUPERVISOR_SOCKET" http://supervisor/addons`;
- Home Assistant's API answers through the same socket under `/core/api`: states, services and history, such as
  `curl --unix-socket "$SUPERVISOR_SOCKET" http://supervisor/core/api/states`.

The Supervisor has deprecated calls from apps over the network with `SUPERVISOR_TOKEN` (`http://supervisor` with the
token) and will remove them, so scripts should use the socket.

Off, no session gets the socket's path or the token, and the app also removes the container's own copies of them.
The socket itself stays in the container, where the Supervisor puts it. The app's own link to Home Assistant
(`ha_entities`, `ha_runs`) keeps using it.

The app applies the option when it starts: after a change, restart the app. The restart ends every session, so the
sessions that start after it follow the new value.

### Option: `apk_packages`

Alpine packages installed with `apk` at every start of the app, for tools the sessions need that the app does not
bring, such as `perl`. A package installed by hand in the panel is gone after an app update, since the container is
new; one listed here comes back at the next start. A package that cannot be installed is named in the app's log, and
the app starts anyway, also when `apk` has not finished after 2 minutes. A long list makes the start slower, and the
packages need the network at each start.

### Option: `init_commands`

Shell commands run as root at every start of the app, one after the other, after `apk_packages` and before Nestbox and
the panel start, in the app's home folder (`/data/home`). Each one is stopped after 60 seconds, so one that does not
finish cannot keep the app from starting; run a longer job in the background. The commands' output, and an exit
other than 0, are in the app's log.

### Option: `ha_entities`

On (the default), Nestbox appears in Home Assistant as entities, with history: see
[Nestbox in Home Assistant](#nestbox-in-home-assistant). Off, the app removes them. Where the integration `nestbox` is
set up, the entities come from it, whatever this option says. Applied at the app's start.

### Option: `ha_runs`

On (the default), your automations can have Claude Code answer a prompt in a folder Nestbox lists: see
[Runs from automations](#runs-from-automations). Nothing runs, and no usage is spent, until an automation or script
of yours asks. Off, a request is answered `disabled`. Applied at the app's start.

## Nestbox in Home Assistant

With `ha_entities` on, the app keeps these entities up to date (every 30 seconds) while it runs. They need no
integration and nothing to set up, and they keep history, so automations and history graphs can use them.

Where the integration `nestbox` is set up, these entities are the integration's, under the same entity ids and also with
`ha_entities` off, and there are [more of them](https://github.com/KitSprout/nestbox-ha#entities-and-events). Where it
is installed but not set up, the app has Home Assistant offer its setup under **Settings → Devices & services**. Nothing
is set up until you confirm it there.

| Entity | State | Attributes |
| --- | --- | --- |
| `sensor.nestbox_status` | the worst folder state, such as `online` or `down`; `not_set_up` before the first setup; `not_running` while Nestbox does not answer | `reason`, `nestbox_version`, `claude_code_version`, `schema_supported` (false when Nestbox answers in a form this app does not know) |
| `sensor.nestbox_login` | `valid`, `invalid` or `unknown` | |
| `sensor.nestbox_folder_<name>` | the folder's state: `online`, `starting`, `down`, `disabled`, `missing`, `needs_action` or `unknown` | `folder`, `reason`, `sessions` |
| `sensor.nestbox_events_open` | how many of Nestbox's events need you | `briefs` |
| `sensor.nestbox_sessions_waiting` | how many sessions wait for you | |
| `sensor.nestbox_usage_<kind>` | percent used of a usage limit, such as `weekly_all`, from Nestbox's newest recorded reading; gone while that reading gives no figures (with the integration: `unknown`) | `resets_at`, `severity` |
| `sensor.nestbox_run` | `idle` or `running` (only with `ha_runs` on) | `running`, `queued` |

- `<name>` is the folder's short name in lowercase, other characters as `_`. Usage entities appear once Nestbox has
  recorded a reading (`nestbox usage history`); the app never reads usage itself, since that starts Claude Code.
- When the app stops the entities become `unavailable`; after a Home Assistant restart they are back within a minute.
  Entities of a removed folder are removed.
- While the app writes them, they go through Home Assistant's state API, so they have no device and cannot be renamed
  or given an area in the UI; use their entity ids.
- The app of a further account (see [Several accounts](#several-accounts)) writes the same entities with its name after
  `nestbox_`, such as `sensor.nestbox_user_status`, named "Nestbox (user) status".

This automation notifies you when something in Nestbox needs you or a session waits for you. The end of the sign-in is
among it, from seven days before. With the integration you can use its
[blueprints](https://github.com/KitSprout/nestbox-ha#blueprints) instead.

```yaml
alias: Nestbox needs you
triggers:
  - trigger: state
    entity_id:
      - sensor.nestbox_events_open
      - sensor.nestbox_sessions_waiting
    not_from:
      - unavailable
      - unknown
conditions:
  - condition: template
    value_template: >-
      {{ trigger.from_state is not none and trigger.to_state is not none
         and trigger.to_state.state | int(0) > trigger.from_state.state | int(0) }}
actions:
  - action: notify.notify
    data:
      title: Nestbox needs you
      message: >-
        Sessions waiting: {{ states('sensor.nestbox_sessions_waiting') }}.
        {{ (state_attr('sensor.nestbox_events_open', 'briefs') or []) | join('; ') }}
```

### The integration

The app brings the integration and installs it when you ask for it:

1. Click the panel's top line, then **+ Install the integration** at the bottom of the list. Type `y` and press Enter.
   The app copies it to `/config/custom_components/nestbox`. It needs Home Assistant 2026.12.0 or later.
2. Restart Home Assistant when it suits you: **Settings → System**, the power button at the top right, **Restart Home
   Assistant**. The app never restarts it by itself.
3. About a minute later go to **Settings → Devices & services**, select **Add** on the Nestbox card, then **Submit**.

An update of the app that brings a newer integration updates this copy too, and a repair then asks for a restart of Home
Assistant; until then the earlier one goes on. A copy from the
[Marketplace](https://github.com/KitSprout/nestbox-ha#the-integration-for-automations) or made by hand, or one whose files
you have changed or added to, is left alone. So do not install it from the Marketplace as well: that replaces the app's
copy, and the app then no longer updates it.

### Several accounts

Each further Claude account runs in an app of its own, which this app makes from its own files: add one in Home
Assistant under **Settings → Devices & services → Nestbox → Add service → Add an account**, with a name such as `user`. This
app places the files in the local apps folder (`/addons/nestbox-user`), and the integration installs, starts and later
updates the app `local_nestbox-user`, "Nestbox (user)". Its panel's terminal folder is `/share/nestbox-user/terminal`.
The panel's overview lists every account under **Accounts**. In the sidebar it is called "Nestbox" too; the integration's
option **Show the account in the sidebar**, with **Configure** of its entry, makes it "Nestbox (user)".

- After this app is updated, it renews the files of each account's app that is older and whose files are as it placed
  them; the integration then updates that app, at once or within the hour. Without a loaded integration they stay on
  their version.
- An account's app is removed under **Settings → Apps**, with its sign-in, sessions and data. Two folders
  stay: `/addons/nestbox-user`, which you delete in this app's panel with `rm -r /addons/nestbox-user`, and
  `/share/nestbox-user` with your files, which keeps the name taken until you move it.
- When this app is removed, **Settings → System → Repairs** asks once whether to remove the accounts' apps too.
- The accounts are not kept apart from each other: see [Security](#security). Home Assistant cannot run one app several
  times, so this uses the local apps folder; it is not Home Assistant's own way.

## Runs from automations

With `ha_runs` on, an automation or script can ask Claude Code a question in a folder Nestbox lists and use the
answer. The app runs `nestbox claude -p` there with your prompt, and Claude Code uses that folder's settings. Add
this script once, in **Settings → Automations & scenes → Scripts** (as YAML) or in `scripts.yaml`:

```yaml
nestbox_run:
  alias: Nestbox run
  description: Runs Claude Code with a prompt in a folder Nestbox lists and returns its answer.
  mode: parallel
  fields:
    folder:
      description: The folder's short name, as nestbox folders shows it.
      required: true
      selector:
        text:
    prompt:
      description: What Claude Code is asked.
      required: true
      selector:
        text:
          multiline: true
    timeout:
      description: Seconds before the run is stopped, waiting time included (at most 3600).
      default: 900
      selector:
        number:
          min: 1
          max: 3600
  sequence:
    - variables:
        rid: "{{ context.id }}-{{ range(100000) | random }}"
        limit: "{{ timeout | default(900) | int }}"
    - event: nestbox_run
      event_data:
        id: "{{ rid }}"
        folder: "{{ folder }}"
        prompt: "{{ prompt }}"
        timeout: "{{ limit }}"
    - wait_for_trigger:
        - trigger: event
          event_type: nestbox_run_done
          event_data:
            id: "{{ rid }}"
      timeout: "{{ limit + 60 }}"
    - variables:
        answer: "{{ wait.trigger.event.data if wait.trigger else {'id': rid, 'status': 'no_answer'} }}"
    - stop: Nestbox answered
      response_variable: answer
```

Then, in an automation (`my-folder` stands for one of your folders):

```yaml
actions:
  - action: script.nestbox_run
    data:
      folder: my-folder
      prompt: Read notes.md and name the three most urgent items, one line each.
    response_variable: r
  - if: "{{ r.status == 'ok' }}"
    then:
      - action: notify.notify
        data:
          message: "{{ r.result }}"
```

Where the integration `nestbox` is set up, an automation can also use its action `nestbox.run`, which needs no script
and returns `status`, `result`, `exit_code`, `duration_s` and `truncated` as below; the script goes on working beside
it. Where it is known that the app cannot run the prompt (it does not run or has only just started, `ha_runs` is off,
Nestbox is not set up or not signed in, or the folder is not listed), the action fails at once instead, and the
automation stops unless the step has `continue_on_error: true`. A Home Assistant user who is no administrator cannot use
the action, nor a script that calls it.

The answer has `id`, `app` (the slug of the app that answers), `folder`, `status`, `result` (Claude Code's output),
`exit_code`, `truncated` and `duration_s`; the script's own `no_answer` has only `id` and `status`, so read the others
with a default, such as `r.result | default('')`. `status` is one of:

| `status` | Meaning |
| --- | --- |
| `ok` | Claude Code finished; `result` is its answer |
| `error` | it ended with an error, or the request was refused (a folder Nestbox does not list, no prompt, a bad timeout or model name); `result` says why |
| `timeout` | the time ran out, while waiting or while running |
| `busy` | already 2 runs and 3 waiting |
| `disabled` | `ha_runs` is off |
| `not_ready` | Nestbox is not set up or does not answer |
| `interrupted` | the app stopped or restarted during the run |
| `no_answer` | (from the script or the action) no answer came; the app may not be running |

- The event takes two more fields, which the script leaves out. `model`: the model for this run, such as `opus`, given
  to Claude Code as `--model`; without it the folder's settings decide. `app`: the slug of the app that is to answer,
  such as `44225ccf_nestbox`, as in the address of its page in Home Assistant. Two Nestbox apps on one Home Assistant
  both answer a request that names none, the script's too; the action always names its app. An app older than 0.4.1
  does not know `app` and runs the prompt too.
- One run at a time in a folder, at most 2 at once and 3 waiting. The timeout counts from the request.
- A prompt can be up to about 1 MB. An automation that is stopped does not stop the run it asked for.
- `result` is cut at about 24 KB (`truncated` then is `true`), because Home Assistant does not store larger events.
- Each run is one line in the app's log: its id, folder, the Home Assistant user who asked, and its status.
- In `-p`, Claude Code cannot ask you for confirmation: tools that need it are refused, and what its settings allow
  runs without asking.

## Updates

- The app version is the Nestbox version it ships; a fourth number is a change of the app only. Nestbox never updates
  itself in this app, so it changes only when you update the app.
- After an app update, the app starts with the Nestbox it had, waits until the folders are up, 90 seconds or so at
  most, then runs the new Nestbox's install by itself and Nestbox restarts on it; the log then says `now on Nestbox
  <version>`. If it says `the update did not finish`, open the panel: a new window signs you in again if needed and
  finishes the update. `nestbox status` shows the version in use, and whether the folders are online.
- Open the panel once after an update, when the log says one of these. If it asks you to, sign in to Claude; until then the folders are offline and
  runs from automations end with `error`.
- There is no way back to an earlier version: Home Assistant offers only newer ones, and restoring a backup of the app
  needs a sign-in too (see [Folders and backups](#folders-and-backups)).
- Each update restarts the app, so every folder is offline together, as a rule for about a minute. A folder that is left on
  the settings of the version before is then restarted once more, by itself: `nestbox restart --all` is not needed.
- The apps of further accounts follow this one (see [Several accounts](#several-accounts)).

## The host's name

The app uses Home Assistant's host name, set in **Settings → System → Network → Host name**: the Claude app lists this
computer under it. Nestbox takes it at the first setup, in lowercase letters, digits and hyphens and at most 32 of
them, as the first part of its addresses `<host>/<folder>` (in `nestbox status` and the entry), and keeps it. After
renaming the host, or on an install set up by an app version that had the `host_name` option, run
`nestbox settings set host_name <name>` and then `nestbox restart --all` in the panel; the folders restart once they
are idle.

## Folders and backups

- Home Assistant's configuration is at `/config`; `/share`, `/media` and the local apps folder `/addons` are mapped
  as well. List only the folders you use.
- Nestbox's data is in the app's own `/data/nestbox`, Claude Code's settings and sign-in in `/data/claude-config`.
  Home Assistant backups of the app include them, except the sign-in itself: sign in again after a restore.

## Removing the app

In **Settings → Apps → Nestbox**, select **Uninstall**. This ends every session and deletes the app's own data:
Nestbox's folder list, settings and history, Claude Code's settings and conversations, and the sign-in. Make a backup of
the app first if you may want them again (see [Folders and backups](#folders-and-backups)).

These stay until you remove them yourself:

- your folders with their files, `/share/nestbox/terminal` included;
- the script `nestbox_run`, and automations that use it;
- the repository in the app store, under **⋮ → Repositories**;
- the integration, if you use it, also when the app has installed it: see [Remove](https://github.com/KitSprout/nestbox-ha#remove);
- the apps of further accounts, which keep running without updates: **Settings → System → Repairs** asks whether to remove them
  (choose **Keep** when you only reinstall this app), and their folders in `/addons`.

Entities the app wrote itself are `unavailable` until the next restart of Home Assistant, and then gone.

## Security

- Nestbox and its sessions run as root in the app's container, and Claude Code's sandbox does not start there. A
  session's commands can change anything mapped writable, Home Assistant's configuration included; your confirmations in
  Claude Code are the guard (not for runs from automations, below). In `/addons` a session can also write local apps,
  which the Supervisor builds and runs once you install them from the app store: read what a local app asks for before
  installing it.
- Managed settings deny Claude Code's file tools on Home Assistant's secrets and credentials; shell commands are not
  covered by them.
- The panel is for administrators only, the dashboard in it too.
- With `ha_runs` on, whoever can start the script or fire the event `nestbox_run` can have Claude Code work in a folder
  Nestbox lists: Home Assistant administrators by the event or the integration's action; every Home Assistant user, and
  voice assistants, through the script; and other apps that may use Home Assistant's API. In `-p` your confirmations do
  not guard a run; the folder's Claude Code settings do. Turn `ha_runs` off if that is too much. Prompts and answers are
  kept in Home Assistant's history and backups. An automation that repeats a run can use up your usage limits: give it a
  condition.
- With `supervisor_api` on, a session can also install, update, start and stop apps, this one included, and read and
  change Home Assistant's state through its API, as your confirmations in Claude Code allow. Managed settings deny
  the file tools on the files that hold the token; a shell command can still read them. Turned off, the option gives
  sessions neither the socket's path nor the token, but the Supervisor's socket stays in the container and needs no
  token: a command that looks for it still reaches both APIs. The option decides what sessions are handed; it is not
  a barrier.
- Further accounts are kept apart by their containers, sign-ins and data, not protected from each other: every account
  can change `/config` and the other apps (their options, such as `init_commands`, and their files in `/addons`), so a
  session of one, this first app's above all, can reach another's sign-in on purpose. Add only accounts of people who
  trust each other.

## Known issues and limitations

- Supervisor 2026.07.1 or later: the app maps the local apps folder by the name `local_apps`, which older
  Supervisors do not know.
- amd64 and aarch64. The repository's checks build and run the app on arm64 machines (the services, and Claude Code
  downloaded, verified and run); it has not been tried on an aarch64 Home Assistant host.
- A panel window's Claude Code is not one of Nestbox's services: it does not restart by itself, and it ends with its
  window.
- The terminal size is set once the page has loaded; if a gap remains at the right, resize the window or collapse
  and expand the sidebar.
- Nestbox's own limits are in its [documentation](https://github.com/KitSprout/nestbox/blob/main/docs/limits.md); the
  rows for `ha-addon` concern this app.

## Support

Open an [issue](https://github.com/KitSprout/nestbox-ha/issues) for a problem with the app or the integration, or in
[Nestbox](https://github.com/KitSprout/nestbox/issues) for one with Nestbox itself. Report a vulnerability privately,
as [SECURITY.md](https://github.com/KitSprout/nestbox-ha/blob/main/SECURITY.md) says.

## License

MIT; see [LICENSE](https://github.com/KitSprout/nestbox-ha/blob/main/LICENSE). Nestbox is an independent tool, not
made by Anthropic or the Home Assistant project.
