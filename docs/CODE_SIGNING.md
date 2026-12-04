# Code signing policy

Chip555's Windows installer and `chip555.exe` are built from this public repository by GitHub Actions
(`.github/workflows/instalador.yml`) when a version tag is pushed. Nothing is built or signed on a personal machine.

Once the project is accepted into the SignPath Foundation open-source program, those two files will be signed:
*Free code signing provided by [SignPath.io](https://about.signpath.io), certificate by
[SignPath Foundation](https://signpath.org).* Until then, releases are unsigned and Windows SmartScreen may warn
before running the installer.

## Roles

| Role | Who |
|---|---|
| Committers and reviewers | [Tomás Arancibia](https://github.com/ChuchuTEA) and contributors through reviewed pull requests |
| Approver of every signing request | [Tomás Arancibia](https://github.com/ChuchuTEA) |

All members with write access use multi-factor authentication on GitHub and SignPath.

## What gets signed

Only files built from this repository: `chip555.exe` and `Chip555-instalador-<version>.exe`. Third-party
components bundled inside them (the Python runtime, the MCP SDK, see [THIRD_PARTY.md](THIRD_PARTY.md)) are not
claimed as Chip555's code.

## Privacy

Chip555 reviews designs locally and sends nothing about them anywhere. On its own it makes two kinds of network
request: a daily check of the latest version number on GitHub, and downloading the manufacturer's datasheet PDF of
a part that has a Chip Card, to show the page that backs a finding (it is cached afterwards). Both are plain
downloads that send no design data, and `CHIP555_SIN_INTERNET=1` turns both off. The optional `--explicar` feature
sends the text of the findings to the AI service the user configures, and only when asked.
