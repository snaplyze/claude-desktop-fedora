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

- **Phase 0 — Preparation** (`bf154b5`):
  - Read `AGENTS.md`, `README.md`, `docs/ARCHITECTURE.md`, `NOTICE.md`, `claude-update`, `tests/support.py`, and test suite.
  - Recorded baseline (`Python 3.15.2`, 102/102 tests in 36.806s, `make check` green).
  - Committed `AGENTS.md` and `docs/PROGRESS.md`.
- **Phase 1 — Measure real upstream**:
  - Measured `downloads.claude.ai/claude-desktop/{key.asc,apt/stable/...}` in isolated temp `HOME`.
  - Recorded full commands and output excerpts in `docs/UPSTREAM-NOTES.md`.
  - Found discrepancy: `dists/stable/InRelease` returns HTTP 404; upstream serves `dists/stable/Release` + detached `dists/stable/Release.gpg` (signed by pinned primary key `31DDDE24DDFAB679F42D7BD2BAA929FF1A7ECACE`, `Valid-Until` present, 75 `Packages` stanzas for `amd64`/`arm64`, `data.tar.xz`, layout matches).
  - Implemented strict HTTP-404-only fallback to `Release` + `Release.gpg` with identical `GOODSIG` + pinned-primary `VALIDSIG` + `Valid-Until` checks, added 6 detached-signature tests + realistic desktop-action test, proved both primary-key pinning and no-fallback-on-bad-InRelease security tests bite via mutation.
  - Verified `HOME="$(mktemp -d)" python3 -u claude-update verify-upstream --download` exits `0` against real Anthropic (`claude-desktop 18.35363.2`, 186.7 MiB, `package layout ok`).

## In progress

- **Phase 2 — Real install plan**:
  - Present concrete installation and acceptance checklist for Fedora 45 and wait for owner approval before touching real `$HOME`.

## Next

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
- Independent official Anthropic key fingerprint page: web search cites `claude.com` repeating `31DD DE24 DDFA B679 F42D 7BD2 BAA9 29FF 1A7E CACE`, and the signed `.deb`'s `DEBIAN/postinst` embeds the same key, but no separate Anthropic security page on an independent host was directly fetched from CLI.
