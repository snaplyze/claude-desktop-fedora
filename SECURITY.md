# Security Policy

## Supported versions

Only the latest published release is supported with security updates.

## Reporting a vulnerability

Please do **not** open a public issue for a security problem. Report it privately
through GitHub's [private vulnerability reporting](https://github.com/snaplyze/claude-desktop-fedora/security/advisories/new).

Include:

- A description of the issue and its impact.
- Steps to reproduce, or a proof of concept.
- Affected version (`claude-update --version`).
- Any relevant logs, with secrets and personal paths removed.

The maintainer aims to confirm the report and agree on a disclosure timeline
within seven days.

## Scope

In scope:

- `install.sh`, `uninstall.sh`, and `claude-update`.
- Release assets and the GitHub Actions release workflow.
- Signature and checksum verification, package unpacking and filesystem handling.

Out of scope:

- Vulnerabilities in Claude Desktop itself or in Anthropic's services. Report
  those to Anthropic through their official channels.
- Issues caused by modified local files, unsupported Python versions, or
  unofficial mirrors.
- Social engineering and physical access attacks.
