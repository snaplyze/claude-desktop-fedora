# Releasing

1. Bump `VERSION` in `claude-update`.
2. Add a `## [X.Y.Z] - YYYY-MM-DD` section to `CHANGELOG.md`.
3. Run `make check`, open a PR, wait for all required checks, and squash-merge into `main`.
4. Pull the squash commit onto local `main` before tagging:
   `git fetch origin main && git switch main && git pull --ff-only origin main`
5. Verify `git log -1` matches the squash commit on `origin/main`, then create and push an annotated tag:
   `git tag -a vX.Y.Z -m "Release vX.Y.Z" && git push origin vX.Y.Z`.
   > Note: `Immutable release tags` forbids deleting or moving `v*.*.*` tags once pushed, and the release workflow rejects commits that are not ancestors of `origin/main`.

The release workflow verifies the tag format, `origin/main` ancestry, `VERSION`, and the
`CHANGELOG.md` entry, re-runs the checks, stages `claude-update`, `install.sh`, and
`SHA256SUMS`, and publishes them as a draft release that is promoted once all assets are
present. `install.sh` and `uninstall.sh` verify `SHA256SUMS` before running a downloaded
CLI, and `claude-update self-update` verifies `SHA256SUMS` and Python syntax before
replacing `~/.local/bin/claude-update`.
