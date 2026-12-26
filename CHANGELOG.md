# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project follows [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Changed

- Automate releases from verified upstream Anthropic versions via
  `.github/scripts/auto-release.py` and `.github/workflows/release.yml`
  (`v<X.Y.Z>` and `v<X.Y.Z>.<N>` revision tags, stamped `VERSION` in published
  `claude-update`, single staging with `uninstall.sh` and `SHA256SUMS`,
  4-tuple SemVer `--latest`, and Immutable Releases-compatible draft handling).
- Accept 4-component revision versions (`X.Y.Z.N`) in `CLI_VERSION_RE` for
  `claude-update self-update` log reporting.

### Fixed

- Pass `--disable-features=GlobalShortcutsPortal` on `umbriel` in the generated
  `claude-desktop` launcher (matching GNOME) so Claude Desktop does not trigger
  a pending `GlobalShortcuts.BindShortcuts` prompt with a hex-prefixed shortcut
  ID on every unapproved launch.
- Strictly verify Sequoia/`apt 3.0`-compatible `InRelease` envelopes carrying a
  single OpenPGP v4 binary-document signature (`sigtype=0x00` over LF bytes)
  directly against the pinned `KEY_FINGERPRINT` when `gpg --decrypt` reports
  `BADSIG`, emitting a warning on stderr and never falling back to detached
  `Release` + `Release.gpg`.
- Call `os.fchmod`, `flush()`, and `os.fsync` on the temporary file before
  `os.replace`, and `os.fsync` on the parent directory after `os.replace`, in
  `write_file_atomic` for crash/power-loss durability on `btrfs`.
- Handle `ValueError` raised by `http.client.HTTPResponse.begin()` on Python
  3.14.11+ and 3.15.3+ for oversized `Content-Length` headers (exceeding the
  integer string conversion limit), dropping the connection and raising
  `UpdateError` (exit `1`) without retrying instead of crashing with a
  traceback.

## [0.2.2] - 2026-12-06

### Fixed

- Check actual read/write access on `/dev/kvm` and `/dev/vhost-vsock`
  (`os.access(..., R_OK | W_OK)`) in `claude-update doctor` and
  `claude-update cowork`, avoiding false `not in the kvm group` warnings and
  unnecessary `usermod -aG kvm` steps on Fedora systems where udev already
  grants `/dev/kvm` access (`0666`/`uaccess`).

## [0.2.1] - 2026-12-06

### Fixed

- Pass `--password-store=gnome-libsecret` (or `kwallet6`/`kwallet5` when KWallet
  is active with a wallet) from the `claude-desktop` launcher on desktops and
  standalone Wayland compositors that Chromium's `os_crypt` does not recognize
  automatically (such as Hyprland, Sway, Niri, MATE, LXQt, or custom
  compositors), unless `--password-store` is already passed or
  `CLAUDE_UPDATE_NO_KEYRING_FIX=1` is set.
- Extend `claude-update doctor` to detect locked Secret Service default
  collections, KWallet backends with no created wallet, disabled keyring
  auto-selection (`CLAUDE_UPDATE_NO_KEYRING_FIX=1`), and outdated launchers on
  non-standard `XDG_CURRENT_DESKTOP` sessions.

## [0.2.0] - 2026-12-05

### Changed

- Stream `.deb` `data.tar.*` archives (including `.zst` on Python 3.14+ and via
  `zstd` subprocess fallback) directly into the staging root without writing
  intermediate `data.tar.*` or `data.tar` copies to disk.
- Reuse a single TLS 1.2+ keep-alive `HttpSession` across repository metadata
  and package downloads, prefer signed `Packages.gz` (with streaming
  `MAX_TEXT_BYTES` cap and fallback to `Packages`), and abort downloads early
  when exceeding `min(max_bytes, expected_size)`.
- Match dark-theme output in the `claude-desktop` launcher with POSIX `case`
  (removing the `grep` subprocess) and skip rewriting unchanged integration
  files or rebuilding unchanged desktop/MIME/icon caches on `update`.
- Resolve `/releases/latest` via `HEAD` (`curl -fsSLI` / `HttpSession.resolve_redirect`)
  in `install.sh`, `uninstall.sh`, and `claude-update self-update`, and download
  `SHA256SUMS` first in `self-update` so no-op runs make only a single request.
- Expand CI and Release testing to Python `3.10`–`3.15`, ship `uninstall.sh` in
  release assets and `SHA256SUMS`, build release notes from the newest dated
  `CHANGELOG.md` section, make release publishing idempotent with SemVer-based
  `--latest`, mark `claude-update` executable (`100755`), and add `arm64` +
  isolated `XDG_*` + dynamic summary fencing to the upstream smoke test.

### Fixed

- Classify non-HTTPS redirects and local file write errors as `UpdateError`
  (exit `1`, not `SuccessExitStatus=75`), enforce an overall transfer deadline
  via `read1()`, and add `TimeoutStartSec=30m` to `claude-update.service`.
- Harden Debian version, `Release`, `Packages`, and `Content-Length` parsers
  against non-ASCII digits (`²`), missing `Architecture`, case/tab deb822
  variations, trailing newlines (`\Z`), and naive `Valid-Until` timestamps.
- Reject negative/non-ASCII `ar` member sizes and truncated `.deb` members,
  enforce `MAX_EXTRACT_BYTES` and `MAX_EXTRACT_FILES` during streaming unpack
  (including `.zst` streams), and report corrupt archive errors cleanly without
  tracebacks.
- Canonicalize `app_root` and `versions_dir` when matching `/proc/<pid>/exe` so
  running-process detection works on symlinked home paths such as Fedora
  Atomic's `/home -> /var/home`.
- Roll back `activate()` on any failure (including `os.rename`), preserve a
  running version's directory during `install --force` until the next prune,
  and remove obsolete integration files on upgrade.
- Serialize `uninstall`, `timer`, `config`, and notification marker updates
  under `locked()`, re-check running processes after confirmation, stop
  `claude-update-notify.service` on disable/uninstall, handle corrupt
  `manifest.json`/`config.json` gracefully (preserving unknown config keys),
  allow `uninstall --self` after app removal, and run
  `verify-upstream --download` in an isolated cache directory without creating
  `app_root`.
- Avoid redundant `fetch_latest()` in `background-check` with auto-update
  enabled, clear the `notified` marker on install, and suppress spurious
  "updated" notifications on no-op runs.
- Keep `install --dry-run` completely read-only (no `state_dir/lock`), persist
  `timer: false` on fresh `install --no-timer`, validate `installed_version`
  against `VERSION_RE`, and report running PIDs in `status` even if `current`
  is missing.
- Strip all occurrences of the `xdg-open` shim directory from `PATH` safely
  (preventing infinite `exec` loops, globbing, and empty-`PATH` search) and
  avoid adding a trailing `:` to an empty `PATH` in the launcher.
- Harden desktop integration generation: escape `%` and `\` and reject control
  characters in `.desktop`/`systemd` unit paths, handle spaced `Exec =`/`TryExec =`,
  validate `Name=com.anthropic.Claude.SearchProvider` and shell-quote paths in
  the D-Bus search provider `.service`, render launcher templates in a single
  pass, and escape Pango markup in notification bodies.
- Deduplicate runtime checks in `notify_update`, `install`, `doctor`, and GPG
  helpers; treat Debian-equivalent versions (`compare_versions == 0`) as up to
  date; clean up temporary symlinks on failure; and report missing `sudo` in
  `cowork` cleanly without a traceback.
- Make `install.sh` and `uninstall.sh` respect `CLAUDE_UPDATE_RELEASE_REPO` over
  local clones, reject root early in `install.sh`, and avoid overwriting
  `~/.local/bin/claude-update` before installation succeeds.
- Harden `self-update`: validate `CLAUDE_UPDATE_RELEASE_BASE_URL` (rejecting
  query strings, fragments, whitespace, and credentials), pin the GitHub release
  tag before downloading `SHA256SUMS` and `claude-update`, serialize under
  `locked()`, and write verified raw bytes atomically.

## [0.1.0] - 2026-12-05

### Added

- `claude-update` CLI (single-file Python, standard library only) with
  `install`, `update`, `check [--json]`, `status [--json]`, `doctor`, `timer`,
  `config`, `cowork`, `self-update`, `uninstall` and `verify-upstream`.
- Installs Anthropic's official Claude Desktop into `~/.local` without sudo,
  from Anthropic's signed APT repository. The signing key fingerprint is
  pinned; `InRelease` (with HTTP 404 fallback to `Release` + `Release.gpg`),
  `Valid-Until`, `Packages` and package checksums are all verified, and the
  package is unpacked without `dpkg`.
- Versioned install layout with an atomic `current` symlink swap; the previous
  version and any version still running are kept so a running Claude is not
  pulled out from under itself (including during `--force` reinstalls).
- Manifest-based uninstall that removes only files this tool installed.
- Daily systemd user timer: desktop notification with an **Update** action
  button by default (via transient `systemd-run` unit, with non-blocking
  fallback and missing-daemon handling), or optional automatic updates.
- Fedora Atomic aware `cowork` command (prints `rpm-ostree` steps instead of
  running `dnf`).
- `install.sh` / `uninstall.sh` bootstrap shims with SHA-256 verification,
  English and Russian READMEs (`README.md`, `README.ru.md`), CI, CodeQL,
  release workflow and a weekly upstream smoke test.
