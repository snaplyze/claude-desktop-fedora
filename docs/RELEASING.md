# Releasing

Releases are automated and driven by upstream Anthropic Claude Desktop versions.
`.github/workflows/release.yml` runs every four hours (`17 */4 * * *`), on
`workflow_dispatch`, and on pushes to `main` touching runtime release inputs
(`claude-update`, `install.sh`, `uninstall.sh`, `.github/scripts/auto-release.py`,
or `.github/workflows/release.yml`). Closing issues or milestones and changing
labels never trigger a release.

## Versioning

Release tags follow the verified upstream Claude Desktop version:

- `v<X.Y.Z>` — first release for an upstream version (for example `v20.3155.1`).
- `v<X.Y.Z>.<N>` — installer revision `N` (`>= 1`) for the same upstream version
  when `claude-update`, `install.sh`, or `uninstall.sh` changes (for example
  `v20.3155.1.1`).

The release title is `Claude Desktop <X.Y.Z>` (with `— revision <N>` for revisions).
The published `claude-update` asset has its `VERSION` constant stamped to the
release tag without the leading `v` so `--version` and `self-update` match the tag.
The in-repo `VERSION` constant and `CHANGELOG.md` stay synchronized for installer
history (`test_version_matches_changelog`); no manual `VERSION` bump, changelog
entry, or tag push is required for upstream-driven releases.

## Workflow pipeline

1. **`plan` (`contents: read`):** runs `.github/scripts/auto-release.py resolve`
   using `claude-update`'s pinned OpenPGP verification (`KEY_FINGERPRINT`) against
   both `amd64` and `arm64`, refusing to release if the two architectures report
   different versions or if `InRelease` fails verification (including strict
   direct verification of Anthropic's `sigtype=0x00` LF `InRelease` without
   falling back to `Release.gpg`; see `docs/UPSTREAM-NOTES.md`). Lists existing
   releases via `gh api --paginate --slurp`,
   computes a SHA-256 fingerprint over the normalized `claude-update` source,
   `install.sh`, `uninstall.sh`, and both upstream versions, and selects the next
   tag (skipping when the highest matching published release already contains the
   matching `<!-- claude-desktop-fedora-fingerprint: ... -->` marker).
2. **`stage` (`contents: read`):** runs `make lint`, stages `claude-update`
   (with stamped `VERSION`), `install.sh`, `uninstall.sh`, `SHA256SUMS`, and
   `RELEASE_NOTES.md` once, verifies `--version` and `sha256sum -c --strict SHA256SUMS`,
   and uploads the build artifact.
3. **`verify` (`contents: read`):** runs `make test` across Python `3.10`–`3.15`.
4. **`publish` (`contents: write`):** downloads and re-verifies the staged artifact
   hashes, exits cleanly if the published release already has all four uploaded
   assets (refusing to overwrite an immutable release), deletes any stale draft for
   that tag, creates a draft targeting `$GITHUB_SHA`, verifies all four assets reach
   `state == "uploaded"`, and promotes with `--draft=false --latest=<true|false>`
   using four-tuple SemVer ordering (`(major, minor, patch, revision)`).

## Release assets and immutability

Each release ships four assets: `claude-update`, `install.sh`, `uninstall.sh`, and
`SHA256SUMS`. `install.sh`, `uninstall.sh`, and `claude-update self-update` verify
`SHA256SUMS` over HTTPS before running or replacing `~/.local/bin/claude-update`.

> Note: `Immutable release tags` (`refs/tags/v*.*.*`) and GitHub `Immutable releases`
> are enabled. Published releases and tags cannot be moved or overwritten; installer
> fixes without a new upstream version produce a new `.N` revision tag instead.

## Retiring pre-upstream releases

Pre-upstream manual releases (`v0.1.0`, `v0.2.0`, `v0.2.1`, `v0.2.2`) must remain
published until the first upstream-driven release is live so
`releases/latest/download/install.sh` never returns HTTP 404. Because `v0.2.0`–`v0.2.2`
are immutable (`isImmutable: true`) and all four tags are protected by the
`Immutable release tags` ruleset, deleting those old releases/tags requires an
explicit owner action in GitHub settings after the first upstream release succeeds.
