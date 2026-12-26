# Contributing

Thanks for taking the time to improve Claude Desktop for Fedora. This project is a small, user-local installer and updater, so changes should stay focused, testable, and easy to review.

## Code of Conduct

By participating, you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md). Be respectful and constructive.

## Requirements

- Python 3.10 or newer.
- `make`, `bash`, `gpg`, `shellcheck`, and the tools listed in the README.
- `ruff` and `PyYAML` from `requirements-dev.txt` (required for `make check`).

## Development setup

```bash
git clone https://github.com/snaplyze/claude-desktop-fedora.git
cd claude-desktop-fedora
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements-dev.txt
```

## Checks

Run the full local gate before opening a pull request:

```bash
make check
```

The individual commands are:

```bash
python3 -m py_compile claude-update
ruff check .
shellcheck -S info install.sh uninstall.sh
bash -n install.sh uninstall.sh
python3 -m unittest discover -s tests -v
```

The test suite is offline. It serves a mock Anthropic repository, signed with a throwaway GPG key, from `127.0.0.1`; `gpg` is required to run it.

## Issue tracker and plans

Open tasks, plans, audits, hypotheses, and status live only in the [GitHub issue tracker](https://github.com/snaplyze/claude-desktop-fedora/issues) and its Milestones. Do not add local plan, audit, TODO, roadmap, matrix, or progress-log files to the repository; completed history stays in Git and closed issues/PRs. Structural, evergreen facts belong in `README*.md`, `AGENTS.md`, `docs/ARCHITECTURE.md`, `docs/UPSTREAM-NOTES.md`, `docs/RELEASING.md`, and this file.

- Use the issue templates and the available issue types (`Task`, `Bug`, `Feature`). Available labels are `accessibility`, `bug`, `documentation`, `duplicate`, `enhancement`, `good first issue`, `help wanted`, `invalid`, `question`, `wontfix`, `dependencies`, `python`, and `github-actions`.
- Dedicated `idea`, `hypothesis`, and priority labels are not configured; do not create or change repository labels without the owner's approval. Mark hypotheses with the `question` label and a `HYP-*` title prefix, and put priority and dependencies (`blocked-by`/`blocking`) in the issue body.
- Record source, evidence, boundaries ("do not touch"), acceptance criteria, dependencies, and status (including `BLOCKED` conditions and PR/SHA) in the issue. Describe dependency links with sub-issues/dependencies when available or explicitly in the body.
- Closing an issue or milestone, or adding/removing labels, does not trigger a release or workflow. CI runs on push/PR/`workflow_dispatch`, CodeQL on push/PR/schedule/`workflow_dispatch`, the upstream smoke test on schedule/manual dispatch, and `release.yml` on schedule (`17 */4 * * *`), `workflow_dispatch`, or pushes to `main` touching runtime release inputs (`claude-update`, `install.sh`, `uninstall.sh`, `.github/scripts/auto-release.py`, or `.github/workflows/release.yml`).

## Commit messages

Use [Conventional Commits](https://www.conventionalcommits.org/):

- `feat:` new user-facing behavior
- `fix:` bug fix
- `docs:` documentation only
- `test:` tests only
- `ci:` workflow or automation changes
- `refactor:` behavior-preserving restructuring
- `chore:` maintenance

Keep the subject imperative and under ~72 characters.

## Pull requests

1. Fork the repository and create a topic branch from `main`.
2. Add or update tests for behavior changes.
3. Keep the diff focused; avoid unrelated formatting churn.
4. Update the README or changelog when user-facing behavior changes.
5. Make sure `make check` passes.
6. Fill in the pull request template and link the related issue (`Closes #N` when the PR completes it).

Small fixes can go straight to a pull request. For larger changes, open an issue or milestone first so the approach can be agreed on. Keep plans and task status in the tracker, not in repository files.

## Releases

Releases are automated from upstream Anthropic Claude Desktop versions via `.github/scripts/auto-release.py` and `.github/workflows/release.yml`. See [docs/RELEASING.md](docs/RELEASING.md) for the versioning and release pipeline.
