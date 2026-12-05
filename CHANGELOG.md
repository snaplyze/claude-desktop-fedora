# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project follows [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Changed

- Stream `.deb` `data.tar.*` archives (including `.zst` on Python 3.14+ and via
  `zstd` subprocess fallback) directly into the staging root without writing
  intermediate `data.tar.*` or `data.tar` copies to disk.

### Fixed

- Reject negative/non-ASCII `ar` member sizes and truncated `.deb` members,
  enforce `MAX_EXTRACT_BYTES` and `MAX_EXTRACT_FILES` during streaming unpack
  (including `.zst` streams), and report corrupt archive errors cleanly without
  tracebacks.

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
