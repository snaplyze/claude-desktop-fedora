# Progress

Last updated: 2026-12-05

## Baseline (verified on this machine)

- Host: Fedora Linux 45 (classic, not Atomic; `dnf5 5.4.8.0`, `rpm-ostree` absent)
- Desktop session: `XDG_CURRENT_DESKTOP=umbriel`, `XDG_SESSION_TYPE=wayland`, `WAYLAND_DISPLAY=wayland-0`
- System Python: `Python 3.15.2`
- Local tools: `uv`, `podman`, `docker`, `gpg`, `ruff`, `shellcheck`, `notify-send 0.8.9`, `gdbus`
- User namespaces: `user.max_user_namespaces = 115113`
- DBus services: `org.freedesktop.Notifications` active, `org.freedesktop.secrets` active
- Existing Claude Desktop install: none found (`rpm`, `flatpak`, `PATH`, `~/.local`, `~/.config`)
- `make check` baseline: `102 tests in 36.806s`, `OK` (`py_compile`, `ruff`, `shellcheck`, `bash -n`, mock GPG repo tests)

## Done

- **Phase 0 — Preparation**:
  - Read `AGENTS.md`, `README.md`, `docs/ARCHITECTURE.md`, `NOTICE.md`, `claude-update`, `tests/support.py`, and test suite.
  - Recorded baseline (`Python 3.15.2`, 102/102 tests in 36.806s, `make check` green).
  - Added `AGENTS.md` and `docs/PROGRESS.md`.

## In progress

- **Phase 1 — Measure real upstream**:
  - Run `claude-update verify-upstream --download` with isolated `HOME=$(mktemp -d)`.
  - Inspect raw `key.asc`, `InRelease`, `Packages`, and `.deb` contents; record facts in `docs/UPSTREAM-NOTES.md`.

## Next

- **Phase 2 — Real install plan**: present concrete installation and acceptance plan for Fedora 45 and wait for owner approval.
- **Phase 3 — Real acceptance on this machine** (after owner approval): install, test all checklist items (noting GNOME Shell UI is unverified on Umbriel), fix issues via TDD.
- **Phase 4 — Backlog** (separate commits after `make check`):
  - 4A: Python 3.10–3.14 compatibility via `uv`/`podman`.
  - 4B: Actionable update notification (`notify-send -A`, background `claude-update update` via transient systemd-run unit + follow-up notification, missing-daemon handling).
  - 4C: Atomic / `cowork` / `dnf5 repoquery` verification (`podman` with `/run/ostree-booted`).
  - 4D: `check --json` and `status --json`.
  - 4E: `README.ru.md`.
  - 4F: Release `0.1.0` dry-run preparation (no tag, no push, no GitHub release).

## Open questions / Rulings

- Desktop session is `umbriel` (Wayland), not GNOME: GNOME Shell Search Provider UI and GNOME AppIndicator extension cannot be verified live here; installed files and DBus `.service` path rewrite will be verified instead.
- Approved defaults: Phase 4B uses background `claude-update update` + follow-up notification; Phase 4C uses `dnf5 repoquery` + `podman` Atomic simulation + unit tests.
