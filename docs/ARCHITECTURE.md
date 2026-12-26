# Architecture

## Goals

- **No root for normal use.** The app, launcher, icons and state live in the home directory.
- **Fedora Atomic friendly.** Nothing is layered; `cowork` only prints the layering commands there.
- **Verified end to end.** Authenticity comes from a signing-key fingerprint pinned in
  the code, never from a URL or TLS alone.
- **Safe updates.** A new version is unpacked beside the old one and activated with an
  atomic symlink swap; a failure leaves the old install untouched.
- **Small dependency surface.** The CLI uses only the Python standard library plus the
  `gpg` binary (OpenPGP is not in the standard library).

## Components

### Bootstrap shims

`install.sh` uses a sibling `claude-update` when run from a trusted local clone
(user-owned, not a symlink, not world-writable) and neither `CLAUDE_UPDATE_RELEASE_BASE_URL`
nor `CLAUDE_UPDATE_RELEASE_REPO` is set; otherwise it downloads `claude-update` and
`SHA256SUMS` from the configured HTTPS base URL or the latest GitHub release (resolved via
`HEAD`), verifies the checksum, and runs the CLI.

`uninstall.sh` prefers an already installed `~/.local/bin/claude-update`, then a
trusted sibling `claude-update` in a local clone, then `claude-update` on `PATH`
(unless `CLAUDE_UPDATE_RELEASE_BASE_URL` or `CLAUDE_UPDATE_RELEASE_REPO` is set),
falling back to downloading and verifying `claude-update` and `SHA256SUMS` from the
configured HTTPS base URL or the latest GitHub release (resolved via `HEAD`).

### `claude-update`

A single-file Python CLI.

| Area | Functions |
| --- | --- |
| Trust chain | `resolve_latest`, `verify_inrelease`, `verify_release_detached`, `parse_release`, `parse_packages`, `select_latest` |
| Unpacking | `open_ar_data_member`, `extract_data_stream`, `extract_deb_data`, `validate_layout` |
| Install | `cmd_install`, `activate`, `install_integration`, `install_launchers` |
| Background | `timer_enable`, `cmd_background_check`, `notify_update`, `cmd_notify_wait`, `notify` |

## Trust chain

1. `key.asc` is imported into a throw-away `GNUPGHOME`; its fingerprint must equal
   `KEY_FINGERPRINT`.
2. `InRelease` is fetched first and verified with `gpg --decrypt`. If `gpg --decrypt`
   reports `BADSIG` on an unambiguous LF clearsign envelope carrying a single
   OpenPGP v4 binary-document signature packet (`sigtype=0x00`, accepted by
   Sequoia `sqv` / Debian `apt 3.0`), `verify_inrelease` verifies the exact
   extracted body bytes directly with `gpg --verify --` and warns on stderr.
   If `InRelease` returns HTTP 404, `Release` and `Release.gpg` are fetched and
   verified with `gpg --verify`. In every path the status output must contain a
   `VALIDSIG` whose primary key is the pinned fingerprint and a matching `GOODSIG`.
   A bad `InRelease` never falls back to `Release.gpg`, and a second key placed
   in `key.asc` cannot sign for Anthropic.
3. `Valid-Until` must be in the future (stops replay of an old signed index).
4. The SHA-256 of `Packages` must match the signed `Release` entry.
5. The chosen `Filename`, `Version`, `SHA256` and `Size` are validated against strict
   patterns; the highest version by Debian ordering wins.
6. The `.deb` must match the size and SHA-256 from `Packages`.
7. Downgrades are refused unless `--force` is given.

## Unpacking

The `.deb` is an `ar` archive; the data member is read directly. Only
`usr/lib/claude-desktop`, `usr/share/icons/hicolor` and the `.desktop` file are
extracted. `..` components abort the install; hard links, devices and symlinks that
leave the app are skipped; setuid/setgid bits are dropped; total size is capped.

## Install layout

| Path | Purpose |
| --- | --- |
| `~/.local/share/claude-desktop-fedora/versions/<version>/` | One unpacked app per version |
| `~/.local/share/claude-desktop-fedora/current` | Relative symlink to the active version |
| `~/.local/share/claude-desktop-fedora/manifest.json` | Version metadata and desktop/launcher integration files installed outside the app directory |
| `~/.local/share/claude-desktop-fedora/shims/xdg-open` | Link opener that drops `CHROME_DESKTOP` |
| `~/.local/bin/claude-desktop`, `~/.local/bin/claude-update` | Launcher and CLI |
| `~/.local/share/applications/com.anthropic.Claude.desktop` | Desktop entry |
| `~/.local/share/icons/hicolor/`, `mime/packages/`, `gnome-shell/search-providers/`, `dbus-1/services/` | Integration files |
| `~/.config/claude-update/config.json` | `auto_update`, `timer` |
| `~/.config/systemd/user/claude-update.{service,timer}` | Background check |
| `~/.local/state/claude-update/` | Lock file, last notified version |

## Install flow

1. Take the lock; verify the signed index; compare versions.
2. Stage under `app_root/.staging-*` (same filesystem as the target, not tmpfs).
3. Download, verify, unpack, validate the layout.
4. Move the app into `versions/<version>`, write integration files, swap `current`.
5. Write the manifest, keep the new, the previous, and any currently running version directories, prune the rest.

Any failure before step 4 leaves the existing installation as it was.

## Automatic updates

`claude-update.timer` runs `claude-update background-check` daily via `systemd --user`.
With `auto_update` off, the check sends a notification with an `Update` action
(`notify-send -A update=Update`) through a transient `systemd-run --user` unit
(`claude-update-notify.service`); clicking **Update** runs the locked update path in the
background and sends a follow-up notification with the installed version or failure
message. With `auto_update` on, the background check installs through the same locked path
and notifies only when a version was actually installed. A `notified` state marker
suppresses repeated notifications for the same version, and no-op checks stay quiet.

## Releases

`.github/scripts/auto-release.py` and `.github/workflows/release.yml` automate releases
from verified upstream Anthropic versions (`amd64` and `arm64` must match), tagging
`v<X.Y.Z>` for new upstream releases and `v<X.Y.Z>.<N>` when installer assets change.
Published `claude-update` artifacts stamp `VERSION` to match the release tag; all four
assets (`claude-update`, `install.sh`, `uninstall.sh`, `SHA256SUMS`) are staged once,
checked across Python `3.10`–`3.15`, and published via draft promotion compatible with
GitHub Immutable Releases. See `docs/RELEASING.md` for details.

## Testing

`tests/support.py` builds a real signed APT repository (throwaway ed25519 key, `ar`
archive with an `xz` data tarball) and serves it on `127.0.0.1`. Tests cover each link of
the trust chain, hostile archives, the install/update/uninstall flows, the launcher
scripts (run for real against a fake app) and the workflows. The `Upstream` object lets
tests point the CLI at the mock; there is no environment override for the key
fingerprint.
