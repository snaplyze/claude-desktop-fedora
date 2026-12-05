# Progress

Last updated: 2026-12-05

## Baseline (verified on this machine)

- Host: Fedora Linux 45 (classic, not Atomic; `dnf5 5.4.8.0`, `rpm-ostree` absent)
- Desktop session: `XDG_CURRENT_DESKTOP=umbriel`, `XDG_SESSION_TYPE=wayland`, `WAYLAND_DISPLAY=wayland-0`
- System Python: `Python 3.15.2`
- Local tools: `uv`, `podman`, `docker`, `gpg`, `ruff`, `shellcheck`, `notify-send 0.8.9`, `gdbus`
- User namespaces: `user.max_user_namespaces = 115113`
- DBus services: `org.freedesktop.Notifications` active, `org.freedesktop.secrets` active
- Existing Claude Desktop install: none found before Phase 3
- `make check` baseline: `102 tests in 36.806s`, `OK`

## Done

- **Phase 0 — Preparation** (`bf154b5`):
  - Read repo docs, CLI, and tests; recorded baseline; committed `AGENTS.md` and `docs/PROGRESS.md`.
- **Phase 1 — Measure real upstream** (`195e082`, `9e00061`):
  - Measured `downloads.claude.ai` (`key.asc`, `Release` + `Release.gpg`, `Packages`, `.deb`) in isolated temp `HOME`; recorded commands and outputs in `docs/UPSTREAM-NOTES.md`.
  - Fixed HTTP 404 fallback from `InRelease` to detached `Release` + `Release.gpg` with identical `GOODSIG` + pinned-primary `VALIDSIG` + `Valid-Until` checks; proved security tests bite via mutation.
  - Verified real `verify-upstream --download` passes (`claude-desktop 18.35363.2`, 186.7 MiB, `package layout ok`).
- **Phase 2 — Real install plan**: approved by owner.
- **Phase 3 — Real acceptance on this Fedora 45**:
  - Real `install.sh` succeeded (`claude-desktop 18.35363.2`); `chrome-sandbox` unpacked `0755` (no SUID); `desktop-file-validate` exited `0`; `xdg-mime query default x-scheme-handler/claude` -> `com.anthropic.Claude.desktop`.
  - Terminal launch (`claude-desktop`) and `.desktop` launch (`gio launch`): **verified** (main process stayed alive, `claude-update status` listed 12 running PIDs).
  - Electron sandbox without SUID: **verified** (`--enable-sandbox`, isolated `userns`/`pidns`, `NoNewPrivs=1`, `Seccomp=2` on renderers, no `--no-sandbox`).
  - Wayland: **verified** (native `--ozone-platform=wayland` on GPU and renderer processes; `main.log` confirmed Wayland session).
  - `claude://` URI (`xdg-open 'claude://claude.ai/new?surface=chat'`): **verified** (`main.log` logged `second-instance: the main window is made; it is shown now`, process stayed alive).
  - Tray icon: **verified on DBus** (`org.kde.StatusNotifierWatcher` registered 4th SNI item while running and removed it on exit; `main.log` ran `plan-usage-tray-open` cleanup).
  - Dark theme: **partially verified** (`gsettings get org.gnome.desktop.interface color-scheme` returns `'prefer-dark'`, launcher condition exports `GTK_THEME=Adwaita:dark`; visual GUI inspection not performed by agent).
  - Login: **not verified automatically** (requires interactive user credentials; `org.freedesktop.secrets` is active and `~/.config/Claude` was created).
  - GNOME Search Provider: **files verified, GNOME Shell UI not verified** (host runs Umbriel, not GNOME; installed `.ini` and `.service` with rewritten `~/.local/share/claude-desktop-fedora/current/...` path verified).
  - `status` / `check` / `doctor`: **verified** (`check` exited `0` when current and `100` on `18.0.0 -> 18.35363.2`; `doctor` accurately reported `warn not in the kvm group`).
  - Live upgrade while running: **verified** (`18.0.0` running -> `claude-update update` -> `18.35363.2` activated, running PID stayed alive, both `18.0.0` and `18.35363.2` kept). Found and fixed bug where subsequent `install --force` on same version overwrote `previous_dir` and pruned running `18.0.0`; added regression tests for `previous_dir` and `running_version_dirs`.
  - Systemd timer & notification: **verified** (`claude-update.timer` active in `list-timers`, manual `systemctl --user start claude-update.service` exited `0/SUCCESS`, wrote `~/.local/state/claude-update/notified` = `18.35363.2`).
  - Uninstall: **verified** (refused while running with exit `1`; `--dry-run` changed nothing; `uninstall -y --self` removed all 10 manifest files, `app_root`, `config_dir`, `state_dir`, CLI, and systemd units with 0 leftovers, while preserving `~/.config/Claude`).
- **Phase 4A — Python 3.10–3.14 compatibility** (`11c32b3`):
  - Found and fixed bug in `test_no_leftovers_from_the_template` scanning `.venv` (which contains Python's built-in easter egg and tripped local venv runs).
  - Verified full 111-test suite + `py_compile` + `requirements-test.txt` on Python `3.10.22`, `3.11.17`, `3.12.15`, `3.13.16`, `3.14.8` (via `uv run --no-project`) and system `3.15.2` — all `OK`.
- **Phase 4B — Actionable update notification (`notify-send -A`)** (`164a972`):
  - Added compact `has_notification_daemon`, `notify_update` (transient `systemd-run --user` unit + non-blocking fallback), and `_notify-wait` (runs `claude-update update` on `"update"` click with follow-up success/failure notification; skips notification and marker when daemon or `notify-send` is missing).
  - Verified `has_notification_daemon() == True` and `notify-send -A "update=Update"` on live Fedora 45 / Umbriel daemon; added 7 new tests.
- **Phase 4C — Atomic, `cowork`, and `dnf5`** (`bf86cac`):
  - Verified `COWORK_PACKAGES` on Fedora 45 via `dnf5 repoquery` (`qemu-system-x86-core-2:11.1.3-1.fc45.x86_64`, `edk2-ovmf-20261117-3.fc45.noarch`, `virtiofsd-1.15.0-1.fc45.x86_64`), checked file paths (`/usr/bin/qemu-system-x86_64`, `/usr/share/OVMF/OVMF_CODE.fd`, `/usr/share/edk2/ovmf/OVMF_CODE.fd`, `/usr/libexec/virtiofsd`), and verified `dnf install -y` syntax on `dnf5 5.4.8.0`.
  - Simulated Atomic (`/run/ostree-booted`) in `registry.fedoraproject.org/fedora:45` `podman` container (`cowork`, `doctor`, `install --dry-run` against real Anthropic); fixed `cowork_steps()` falling back to `pwd.getpwuid(os.getuid()).pw_name` when `USER` is unset. (Full Silverblue/Kinoite VM boot/layering not tested here.)
- **Phase 4D — `check --json` and `status --json`** (`b65f89c`):
  - Added `--json` flag to `check` (preserving exit code `100` on update available) and `status`; documented in `README.md` and `CHANGELOG.md`.
  - Verified with unit tests and live runs against real Anthropic in isolated temp `HOME`.
- **Phase 4E — `README.ru.md`** (`fd70c54`):
  - Created `README.ru.md` mirroring `README.md` and added cross-links between both READMEs.
- **Phase 4F — Release `0.1.0` dry-run preparation (no publish)**:
  - Finalized `CHANGELOG.md` for `0.1.0`.
  - Ran local dry-run of `.github/workflows/release.yml` (tag format, `VERSION` vs `CHANGELOG.md`, asset staging into `dist/`, `sha256sum -c --strict SHA256SUMS`, staged `install.sh --dry-run` against real Anthropic in temp `HOME`, cleaned `dist/`).
  - Re-verified full 121-test suite on Python `3.10.22` (via `uv`) and full `make check` on system Python `3.15.2`.
  - Confirmed no tags created, no `git push`, no GitHub release published.

## In progress

- None.

## Next

- Ready for owner review, optional re-install on this machine (`./install.sh`), and explicit instruction whenever ready to `git push` / tag `v0.1.0`.

## Open questions / Rulings

- Desktop session is `umbriel` (Wayland), not GNOME: GNOME Shell Search Provider UI and GNOME AppIndicator extension cannot be verified live here.
- Interactive Anthropic sign-in and visual dark-theme/tray appearance remain for the owner to confirm visually after reinstalling.
- Approved defaults: Phase 4B uses background `claude-update update` + follow-up notification; Phase 4C uses `dnf5 repoquery` + `podman` Atomic simulation + unit tests.
