# netdeck

A personal cockpit for network engineering work: a local web app on a Windows laptop
that bundles tools for migrations, presales and documentation in one place. It runs
offline, listens on localhost only and keeps customer data on the laptop.

> [!NOTE]
> Personal project, built with AI coding agents under my supervision. Review the code carefully before you use it.

## What it will do

netdeck is in early development. The first phase
([#1](https://github.com/SG303/netdeck/issues/1)) delivers:

- **Platform**: start page with open sessions and tools, settings, backups,
  installable as a PWA, Start menu entry and optional autostart on Windows.
- **Ping monitor** for migrations: capture which devices are reachable before a
  change, then see live which ones are still missing, which are back (and since
  when), and export the result as an Excel protocol.
- **Bandwidth calculator**: the existing
  [network-bandwidth-calculator](https://github.com/SG303/network-bandwidth-calculator),
  embedded unchanged.

Planned later: MAC address table compare before/after a switch migration,
professional-services effort estimation, and a redundancy risk calculator.

The architecture is described in the
[first comment of #1](https://github.com/SG303/netdeck/issues/1#issuecomment-7578442064);
the UI concept and mockups are in [docs/mockups](docs/mockups/README.md).

## Install and run

Not available yet. Installation will use `uv tool install` with a wheel from the
GitHub releases; this section is filled in with the first release.

## Status

Personal project, built with AI coding agents under my supervision. There is
no support and no stability guarantee; review the code carefully before you
rely on it. See [LICENSE](LICENSE) for the warranty terms.

## License

[MIT](LICENSE)
