# Security policy

## Supported versions

Security fixes go into the latest version of the app and of the integration only. Home Assistant shows them under
**Settings → System → Updates**.

## Reporting a vulnerability

Please report a vulnerability privately through GitHub: on this repository's **Security** tab, choose **Report a
vulnerability**. Do not open a public issue, pull request or discussion for it.

Include what you found, the versions of the app and the integration, the Home Assistant and Supervisor versions, and the
steps that show it. You will get an answer in the private report. Once a fix is released, the report is published as a
security advisory, crediting you if you wish.

## Scope

The app runs Nestbox as root in its container on your Home Assistant host, maps Home Assistant's configuration,
`/share` and `/media` writable, and serves its panel to administrators through Home Assistant. In scope: the app's
image and how its build checks the Nestbox release, its services and panel, what it passes to Nestbox and to Claude
Code, and its front, which accepts only the Supervisor; and the integration: its setup, the address `/api/nestbox/state`
that takes the app's data, and its actions.

Out of scope: Nestbox itself (see [its security policy](https://github.com/KitSprout/nestbox/blob/main/SECURITY.md)),
Claude Code, the Claude app and Anthropic's services, Home Assistant and its Supervisor; anything a Home Assistant
administrator can already do; and what you allow Claude Code to do in a folder you listed.
