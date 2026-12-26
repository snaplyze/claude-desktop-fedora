<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/banner-light.svg">
  <img alt="Claude Desktop for Fedora — User-local verified installer and updater" src="docs/assets/banner-dark.svg" width="100%">
</picture>

<br>

**English** · [Русский](README.ru.md)

**User-local installer and updater for Anthropic's official Claude Desktop on Fedora (`x86_64` & `aarch64`)**
*Pinned OpenPGP verification · Atomic symlink updates · Native Wayland & GNOME integration · Zero root*

[![Latest release](https://img.shields.io/github/v/release/snaplyze/claude-desktop-fedora?style=flat-square&label=release&color=D97757&logo=claude&logoColor=white)](https://github.com/snaplyze/claude-desktop-fedora/releases/latest)
[![CI](https://img.shields.io/github/actions/workflow/status/snaplyze/claude-desktop-fedora/ci.yml?branch=main&style=flat-square&label=CI)](https://github.com/snaplyze/claude-desktop-fedora/actions/workflows/ci.yml)
[![CodeQL](https://img.shields.io/github/actions/workflow/status/snaplyze/claude-desktop-fedora/codeql.yml?branch=main&style=flat-square&label=CodeQL)](https://github.com/snaplyze/claude-desktop-fedora/actions/workflows/codeql.yml)
[![Fedora Workstation & Atomic](https://img.shields.io/badge/Fedora-Workstation%20%26%20Atomic-3C6EB4?style=flat-square&logo=fedora&logoColor=white)](#fedora-atomic-and-cowork)
[![Pinned OpenPGP](https://img.shields.io/badge/verified-Pinned%20OpenPGP-2EA043?style=flat-square)](#security-and-trust-chain)
[![Python 3.10–3.15 stdlib](https://img.shields.io/badge/Python-3.10%E2%80%933.15%20stdlib-3776AB?style=flat-square&logo=python&logoColor=white)](#development-and-verification)
[![MIT License](https://img.shields.io/badge/license-MIT-6E7681?style=flat-square)](LICENSE)

[Website](https://snaplyze.github.io/claude-desktop-fedora/) · [Quick Start](#quick-start) · [Highlights](#highlights) · [Security & Trust Chain](#security-and-trust-chain) · [CLI Reference](#cli-reference) · [Updates](#automatic-updates) · [Fedora Atomic & Cowork](#fedora-atomic-and-cowork) · [Desktop](#desktop-integration) · [Uninstall](#uninstall)

</div>

---

> [!NOTE]
> **Unofficial community project.** Not affiliated with or endorsed by Anthropic.
> Nothing is repackaged or redistributed — your machine downloads directly from `downloads.claude.ai` and verifies Anthropic's signature locally. See [NOTICE.md](NOTICE.md).

## Quick Start

Install Claude Desktop directly into `~/.local` (no `sudo`, no `rpm-ostree` layering):

```bash
curl -fsSL https://github.com/snaplyze/claude-desktop-fedora/releases/latest/download/install.sh | bash
```

`install.sh` fetches `claude-update` and `SHA256SUMS` from the latest GitHub Release over HTTPS, verifies the SHA-256 checksum, installs the CLI into `~/.local/bin`, and runs `claude-update install`.

Requires `python3` (3.10+), `gpg` (`gnupg2`), `curl`, and `sha256sum` — all preinstalled on Fedora. Ensure `~/.local/bin` is on your `PATH`, then launch **Claude** from your application menu or run `claude-desktop`.

<details>
<summary>Alternative: preview with <code>--dry-run</code> or install from a local clone</summary>

Preview what would be downloaded and verified without modifying anything on disk:

```bash
curl -fsSL https://github.com/snaplyze/claude-desktop-fedora/releases/latest/download/install.sh | bash -s -- --dry-run
```

Prefer to audit the code first? Clone the repository and run the local bootstrap shim (trusted user-owned clones run the local `claude-update` directly):

```bash
git clone https://github.com/snaplyze/claude-desktop-fedora.git
cd claude-desktop-fedora
./install.sh
```

`install.sh` forwards flags to `claude-update install`: `--dry-run`, `--force`, `--no-timer`, and `-y` / `--yes`.

</details>

---

## Highlights

| Area | What it provides |
| --- | --- |
| **Zero-root & Atomic-native** | Lives entirely under `~/.local` and `~/.config`. Runs identically on Fedora Workstation, Silverblue, Kinoite, and Bazzite with zero `sudo` and zero `rpm-ostree` layering. |
| **Pinned cryptographic verification** | Authenticity rests on Anthropic's RSA-4096 fingerprint pinned in code — never on TLS or URLs alone — checking `key.asc`, signed `InRelease` / `Release` + `Release.gpg`, `Valid-Until`, `Packages`, and `.deb` size + SHA-256. |
| **Hardened stdlib unpacker** | Reads the `.deb` `ar` container and compressed data tar directly in Python's standard library (no `dpkg`), extracts only the 3 expected subtrees, rejects traversal/hardlinks/devices/escaping symlinks, drops setuid/setgid bits, and caps total extracted size. |
| **Safe live upgrades** | Stages on the same filesystem, switches `current` via an atomic symlink swap, and retains the previous / running version directory so an open Claude session keeps working until restart. |
| **Actionable daily updates** | Ships a `systemd --user` daily timer that sends a desktop notification with a one-click **Update** action, or upgrades silently when `auto_update` is enabled. |
| **Desktop & Cowork ready** | Native Wayland, Electron sandbox without SUID, icons, `claude://` URI handler, GNOME Shell search provider, automatic dark GTK hint, clean `xdg-open` shim, `doctor` diagnostics, JSON scripting output, and guided Cowork VM setup. |

---

## Security and Trust Chain

Every install and update verifies the full chain locally before anything touches the active installation:

```mermaid
flowchart LR
  Repo["downloads.claude.ai"] -->|"HTTPS only"| Key["key.asc"]
  Key -->|"pinned RSA-4096 FPR"| Sig["InRelease / Release.gpg"]
  Sig -->|"GOODSIG + VALIDSIG + Valid-Until"| Pkg["Packages"]
  Pkg -->|"signed SHA-256"| Deb["claude-desktop .deb"]
  Deb -->|"size + SHA-256 + no downgrade"| Unpack["Hardened stdlib unpack"]
  Unpack -->|"atomic symlink swap"| Current["~/.local/.../current"]
```

- **Pinned primary key:** `31DD DE24 DDFA B679 F42D  7BD2 BAA9 29FF 1A7E CACE` (`Anthropic Claude Code Release Signing <security@anthropic.com>`). There is no environment variable or CLI flag to override it.
- **Strict transport & anti-replay:** HTTPS only (redirects to non-HTTPS are refused), `Valid-Until` freshness check against replay of old signed indices, and downgrade protection unless `--force` is passed.
- **Unmodified upstream payload:** Only the desktop entry `Exec=` (and `TryExec=`, if present) paths are rewritten to the `~/.local/bin/claude-desktop` launcher, and the GNOME search provider D-Bus `Exec=` path is rewritten to `~/.local/share/claude-desktop-fedora/current`.
- **Checksum-verified self-updates:** `install.sh` and `claude-update self-update` verify `SHA256SUMS` from GitHub Releases over HTTPS before installing or replacing the CLI.

<details>
<summary>Verify Anthropic's repository manually & inspect the install layout</summary>

Check Anthropic's live signed index and `.deb` layout without installing anything:

```bash
claude-update verify-upstream --download
```

All installed files live under your home directory; desktop and launcher integration files are tracked in `manifest.json`:

| Path | Purpose |
| --- | --- |
| `~/.local/share/claude-desktop-fedora/versions/<ver>/` | Versioned unpacked Claude Desktop trees |
| `~/.local/share/claude-desktop-fedora/current` | Relative symlink to the active version |
| `~/.local/share/claude-desktop-fedora/manifest.json` | Installed version and list of integration files |
| `~/.local/share/claude-desktop-fedora/shims/xdg-open` | Link opener that clears `CHROME_DESKTOP` |
| `~/.local/bin/claude-desktop`, `~/.local/bin/claude-update` | App launcher and CLI |
| `~/.local/share/applications/com.anthropic.Claude.desktop` | Desktop entry & `claude://` URI actions |
| `~/.local/share/icons/hicolor/`, `mime/packages/`, `gnome-shell/search-providers/`, `dbus-1/services/` | Icons, MIME types, and GNOME search provider |
| `~/.config/claude-update/config.json` | User settings (`auto_update`, `timer`) |
| `~/.config/systemd/user/claude-update.{service,timer}` | Daily background check units |
| `~/.local/state/claude-update/` | Lock file and last notified version |

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full threat model and implementation details.

</details>

---

## CLI Reference

| Command | Description |
| --- | --- |
| `claude-update install` | Install Claude Desktop (`--force`, `--dry-run`, `--no-timer`, `-y`) |
| `claude-update update` | Upgrade to the newest version (`--force`, `--dry-run`) |
| `claude-update check [--json]` | Compare installed vs. upstream version; exits `100` when an update is available |
| `claude-update status [--json]` | Show CLI version, installed app path, running PIDs, and timer/config state |
| `claude-update doctor` | Inspect `PATH`, keyring, tray, and Cowork prerequisites and print fixes |
| `claude-update timer [enable\|disable\|status]` | Manage the daily `systemd --user` update timer |
| `claude-update config [--auto-update on\|off]` | View configuration or toggle automatic background upgrades |
| `claude-update cowork [--dry-run] [-y]` | Set up Cowork VM prerequisites (`qemu-system-x86-core`, `edk2-ovmf`, `virtiofsd`, `kvm`) |
| `claude-update self-update` | Update `claude-update` itself from GitHub Releases (`SHA256SUMS` verified) |
| `claude-update verify-upstream [--download]` | Verify Anthropic's signed repository (and `.deb` layout with `--download`) |
| `claude-update uninstall` | Remove installed files (`--self` / `--purge` also removes `claude-update`; `--dry-run`, `-y`) |

<details>
<summary>Exit codes, JSON output, and environment variables</summary>

**Exit codes:** `0` success · `1` error · `75` transient network error · `100` update available (`check`).

**JSON output examples:**

```json
// claude-update check --json
{
  "installed": "18.35363.2",
  "latest": "18.35363.2",
  "update_available": false,
  "arch": "amd64",
  "size": 195787872
}
```

```json
// claude-update status --json
{
  "cli_version": "0.2.2",
  "installed": "18.35363.2",
  "app_path": "/home/user/.local/share/claude-desktop-fedora/versions/18.35363.2",
  "launcher": "/home/user/.local/bin/claude-desktop",
  "running_pids": [],
  "timer_active": true,
  "auto_update": false,
  "timer_configured": true
}
```

**Environment variables:**

| Variable | Effect |
| --- | --- |
| `CLAUDE_UPDATE_NO_DARK_FIX=1` | Disable automatic `GTK_THEME=Adwaita:dark` hint in the launcher |
| `CLAUDE_UPDATE_NO_KEYRING_FIX=1` | Disable automatic `--password-store` selection on non-standard desktops |
| `CLAUDE_UPDATE_RELEASE_REPO` | Override `owner/repo` for `install.sh`, `uninstall.sh`, and `self-update` |
| `CLAUDE_UPDATE_RELEASE_BASE_URL` | Override HTTPS base URL for `install.sh`, `uninstall.sh`, and `self-update` |

</details>

---

## Automatic Updates

Installing enables `claude-update.timer` (once daily via `systemd --user`).

- **Notify mode (default):** displays a desktop notification with an **Update** button backed by a transient `systemd-run --user` unit. Clicking **Update** runs `claude-update update` in the background and reports the result in a follow-up notification. Falls back to a plain notification if `systemd-run` is unavailable, and skips quietly when no notification daemon is active.
- **Auto-update mode:** run `claude-update config --auto-update on` to install new versions automatically in the background.
- **Zero-disruption upgrades:** the previous version stays side-by-side with the new one (and running version directories are never pruned), so an active Claude Desktop window keeps running cleanly until you restart it.

---

## Fedora Atomic and Cowork

Claude Desktop itself requires **nothing outside `$HOME`** on Silverblue, Kinoite, and Bazzite.

Anthropic's **Cowork** feature runs a local VM and requires `qemu-system-x86-core`, `edk2-ovmf`, `virtiofsd`, the `vhost_vsock` kernel module, and read/write access to `/dev/kvm` (granted by udev by default on Fedora; otherwise `kvm` group membership) (`x86_64` only):

```bash
claude-update cowork --dry-run   # inspect commands first
claude-update cowork             # guided setup
```

> [!TIP]
> On Fedora Atomic systems (`/run/ostree-booted`), `claude-update cowork` never invokes `dnf` or `sudo` — it detects Atomic automatically and prints the exact `rpm-ostree install`, `vhost_vsock`, and (when needed) `usermod` commands to run before rebooting.

---

## Desktop Integration

- **Wayland & Sandbox:** launches natively on Wayland with Electron's user-namespace sandbox enabled (`chrome-sandbox` is unpacked `0755`, no setuid bit).
- **Links, Icons & Tray:** registers hicolor icons, `claude://` URI handling, custom MIME types (`*.mcpb`, `*.dxt`, `*.skill`), system tray support, and a clean `xdg-open` shim so external links open in your default browser.
- **GNOME & Other Desktops:** GNOME-specific pieces stay out of the way on KDE Plasma, Sway, Hyprland, and other compositors — the search provider is ignored outside GNOME, and the global-shortcut flag is only applied when `XDG_CURRENT_DESKTOP` contains `GNOME` or `umbriel` (case-insensitive `Umbriel` included). On compositors and desktops outside Chromium's built-in keyring list, the launcher detects an active `org.freedesktop.secrets` or KWallet daemon and passes `--password-store` so Electron's `safeStorage` persists sign-in instead of falling back to plaintext (disable with `CLAUDE_UPDATE_NO_KEYRING_FIX=1`). Automatic dark GTK theme detection can be disabled via `CLAUDE_UPDATE_NO_DARK_FIX=1`.

---

## Uninstall

```bash
claude-update uninstall
```

To also remove `claude-update` itself:

```bash
claude-update uninstall --self
```

> [!IMPORTANT]
> Uninstall removes desktop/launcher integration files recorded in `manifest.json` inside `$HOME`, the installer's own directories (`~/.local/share/claude-desktop-fedora`, `~/.config/claude-update`, `~/.local/state/claude-update`), the `claude-update.{service,timer}` units (and `~/.local/bin/claude-update` with `--self`/`--purge`), and refuses to run while Claude Desktop is open. Your Anthropic sign-in and chats in `~/.config/Claude` are always preserved.

---

## Development and Verification

- **Offline test suite:** comprehensive unit and integration tests running against a real Ed25519-signed mock APT repository on `127.0.0.1` across Python `3.10`–`3.15` ([ci.yml](.github/workflows/ci.yml)).
- **Static analysis & linting:** `ruff`, `shellcheck`, `bash -n`, and GitHub CodeQL for Python and GitHub Actions ([codeql.yml](.github/workflows/codeql.yml)).
- **Live upstream monitor:** weekly scheduled workflow running `claude-update verify-upstream --download` against `downloads.claude.ai` to catch upstream layout changes early ([upstream-smoke-test.yml](.github/workflows/upstream-smoke-test.yml)).
- **Automated upstream releases:** releases are built and published automatically from verified upstream versions (`v<X.Y.Z>`, or `v<X.Y.Z>.<N>` on installer updates) with `SHA256SUMS` ([release.yml](.github/workflows/release.yml), [Releasing](docs/RELEASING.md)).
- **Tracker:** open tasks, plans, audits, milestones, and hypotheses live in [GitHub Issues](https://github.com/snaplyze/claude-desktop-fedora/issues); local plan or audit files are not kept in the repository.

```bash
python3 -m pip install -r requirements-dev.txt
make check
```

> [!NOTE]
> Claude Desktop for Linux is Anthropic's beta. If Anthropic changes the package layout, `claude-update` refuses to install rather than guessing.

**Documentation:** [Architecture](docs/ARCHITECTURE.md) · [Upstream Notes](docs/UPSTREAM-NOTES.md) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Security Policy](SECURITY.md) · [Releasing](docs/RELEASING.md) · [Issues](https://github.com/snaplyze/claude-desktop-fedora/issues)

---

## License

Released under the **MIT License** — see [LICENSE](LICENSE) and [NOTICE.md](NOTICE.md).
Claude and Claude Desktop remain proprietary software of Anthropic.
