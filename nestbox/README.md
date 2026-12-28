# Home Assistant app: Nestbox

Keeps Claude Code Remote Control running for the folders you list, on your Home Assistant host. Each folder is in the
Claude app under **Code → Devices** and your host, in your own Claude account, and comes back by itself after a crash, a
lost network or a restart.

- A panel sets Nestbox up the first time it is opened: Claude Code downloaded and verified, then your sign-in.
- Claude Code in the browser, in windows that keep running; the button **RC** opens one that is in the Claude app too.
- Nestbox's status, login, folders, events that need you, sessions waiting and usage as Home Assistant entities,
  and a script for automations to run Claude Code with a prompt in a folder. The integration `nestbox`, which
  the panel can install, makes automations easier: an action, events, blueprints and repairs.
- The app version is the Nestbox version it ships (0.4.1.1 ships 0.2.3); Nestbox never updates itself here.

See the **Documentation** tab, and [Nestbox](https://github.com/KitSprout/nestbox) for Nestbox itself.
