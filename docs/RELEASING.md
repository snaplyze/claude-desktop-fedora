# Releasing

1. Bump `VERSION` in `claude-update`.
2. Add a `## [X.Y.Z] - YYYY-MM-DD` section at the top of `CHANGELOG.md` (below `## [Unreleased]`) with the release notes.
3. Run `make check`, open a PR, wait for all required checks, and squash-merge into `main`.
4. Pull the squash commit onto local `main` before tagging:
   `git fetch origin main && git switch main && git pull --ff-only origin main`
5. Verify `git log -1` matches the squash commit on `origin/main`, then create and push an annotated tag:
   `git tag -a vX.Y.Z -m "Release vX.Y.Z" && git push origin vX.Y.Z`.
   > Note: `Immutable release tags` forbids deleting or moving `v*.*.*` tags once pushed, GitHub `Immutable releases` locks published release tags and assets, and the release workflow rejects commits that are not ancestors of `origin/main`.

The release workflow splits into three jobs:

- **`validate`:** verifies tag format, `origin/main` ancestry, `VERSION`, and that the newest dated `CHANGELOG.md` section matches `VERSION` (extracting its body as `RELEASE_NOTES.md`), runs `make lint`, stages `claude-update`, `install.sh`, `uninstall.sh`, and `SHA256SUMS` once, and uploads them as a build artifact.
- **`verify`:** runs `make test` across Python `3.10`–`3.15`.
- **`publish`:** downloads the staged artifact, re-verifies `sha256sum -c --strict SHA256SUMS`, creates or idempotently updates a draft release (skipping cleanly if already published with all expected assets), verifies all four assets are uploaded, computes `--latest` by SemVer order against existing published releases, and promotes the draft with `--notes-file`.

`install.sh` and `uninstall.sh` verify `SHA256SUMS` before running a downloaded CLI, and `claude-update self-update` verifies `SHA256SUMS` and Python syntax before replacing `~/.local/bin/claude-update`.
