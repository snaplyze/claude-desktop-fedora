# Releasing

1. Bump `VERSION` in `claude-update`.
2. Add a `## [X.Y.Z] - YYYY-MM-DD` section to `CHANGELOG.md`.
3. Run `make check`, merge to `main`.
4. Tag the merge commit: `git tag vX.Y.Z && git push origin vX.Y.Z`.

The release workflow verifies the tag against `VERSION` and the changelog,
re-runs the checks, stages `claude-update`, `install.sh` and `SHA256SUMS`, and
publishes them as a draft release that is promoted once all assets are present.
`install.sh` and `claude-update self-update` verify `SHA256SUMS` before running
anything they download.
