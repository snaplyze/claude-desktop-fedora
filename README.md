# Claude Desktop for Fedora

[Русская версия](README.ru.md)

Installer and updater for Anthropic's **official** Claude Desktop on Fedora,
including Atomic desktops (Silverblue, Kinoite, Bazzite). Everything lives in your
home directory: no root, no `rpm-ostree` layering, nothing to rebuild.

> Unofficial. Not affiliated with or endorsed by Anthropic. See [NOTICE.md](NOTICE.md).

## Install

```bash
curl -fsSL https://github.com/snaplyze/claude-desktop-fedora/releases/latest/download/install.sh | bash
```

`install.sh` downloads `claude-update` from the latest release, checks it against
`SHA256SUMS`, puts it in `~/.local/bin` and runs `claude-update install`.
Prefer to read first? Clone the repository and run `./install.sh`.

Needs `python3`, `gpg` (package `gnupg2`), `curl` and `sha256sum`. On Fedora they
are already there.

Make sure `~/.local/bin` is on your `PATH`, then start Claude from the app grid
or with `claude-desktop`.

## What it does

1. Downloads Anthropic's signing key and checks that its fingerprint is the one
   pinned in `claude-update`.
2. Verifies that the repository's `InRelease` (or `Release` + `Release.gpg`) is
   signed by that key and has not expired.
3. Checks the `Packages` index and then the `.deb` against the signed checksums.
4. Unpacks the package itself (no `dpkg` needed) into
   `~/.local/share/claude-desktop-fedora/versions/<version>` and switches the
   `current` symlink.
5. Adds a launcher, desktop entry, icons, the `claude://` handler and, on GNOME,
   the search provider.

Nothing is redistributed: your machine talks to Anthropic's repository directly.
The files from the package are used unmodified, apart from the paths in the
desktop entry and the search-provider service.

## Commands

| Command | What it does |
| --- | --- |
| `claude-update install` | Install Claude Desktop (`--force`, `--dry-run`, `--no-timer`) |
| `claude-update update` | Install the newest version if there is one |
| `claude-update check [--json]` | Compare versions; exits with status 100 if an update is available |
| `claude-update status [--json]` | Installed version, paths, running processes, timer |
| `claude-update doctor` | Check keyring, tray, Cowork prerequisites and print fixes |
| `claude-update timer enable\|disable\|status` | Daily background check |
| `claude-update config --auto-update on\|off` | Install updates automatically instead of notifying |
| `claude-update cowork` | Set up Cowork prerequisites (QEMU, OVMF, virtiofsd, kvm) |
| `claude-update self-update` | Update `claude-update` itself from GitHub Releases |
| `claude-update uninstall` | Remove everything it installed (`--self` also removes the CLI) |

## Updates

A systemd user timer checks once a day. By default you get a desktop
notification with an **Update** button (falling back to a plain notification if
`systemd-run` is unavailable, and skipped quietly when no notification daemon is
running); `claude-update config --auto-update on` installs updates automatically
instead. The previous version is kept next to the new one, so a running Claude
keeps working until you restart it.

## Fedora Atomic

The app itself needs nothing beyond your home directory. Cowork runs a VM and
needs QEMU, UEFI firmware and virtiofsd, which have to be layered:
`claude-update cowork` prints the exact `rpm-ostree` commands on Atomic systems
instead of running `dnf`.

## Desktops other than GNOME

The GNOME-specific parts are conditional: the search provider is just a pair of
files that other desktops ignore, and the launcher only skips the
global-shortcut request when `XDG_CURRENT_DESKTOP` contains `GNOME`. The dark GTK
theme hint can be turned off with `CLAUDE_UPDATE_NO_DARK_FIX=1`.

## Uninstall

```bash
claude-update uninstall
```

Only files listed in the install manifest are removed. Your sign-in and chats in
`~/.config/Claude` are kept.

## Status

Version 0.1.0. The signature chain, unpacking and the install/update/uninstall
flows are covered by tests against a mock repository signed with a throwaway
key. A weekly workflow runs `claude-update verify-upstream --download` against
Anthropic's real repository to catch changes in its layout early.

Claude Desktop for Linux is Anthropic's beta. If Anthropic changes the package
layout, `claude-update` refuses to install rather than guessing.

## Development

```bash
python3 -m pip install -r requirements-dev.txt
make check
```

See [CONTRIBUTING.md](CONTRIBUTING.md) and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## License

MIT. See [LICENSE](LICENSE) and [NOTICE.md](NOTICE.md).
