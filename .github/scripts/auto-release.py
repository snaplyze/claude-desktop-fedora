#!/usr/bin/env python3
"""Plan, stage, and document automated releases driven by upstream Claude Desktop versions."""

from __future__ import annotations

import argparse
import hashlib
import importlib.machinery
import importlib.util
import json
import os
import re
import sys
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
CLI_PATH = REPO_ROOT / "claude-update"
UPSTREAM_VERSION_RE = re.compile(r"^[0-9]{1,9}\.[0-9]{1,9}\.[0-9]{1,9}\Z")
RELEASE_VERSION_RE = re.compile(r"^[0-9]{1,9}\.[0-9]{1,9}\.[0-9]{1,9}(?:\.[0-9]{1,9})?\Z")
RELEASE_TAG_RE = re.compile(r"^v([0-9]{1,9})\.([0-9]{1,9})\.([0-9]{1,9})(?:\.([0-9]{1,9}))?\Z")
VERSION_LINE_RE = re.compile(rb'(?m)^VERSION = "[0-9]{1,9}(?:\.[0-9]{1,9}){2,3}"$')
FINGERPRINT_MARKER_RE = re.compile(r"<!-- claude-desktop-fedora-fingerprint: ([0-9a-f]{64}) -->")
FINGERPRINT_SCHEMA = b"claude-desktop-fedora-release-v1"
DEFAULT_INSTALL_URL = "https://github.com/snaplyze/claude-desktop-fedora/releases/latest/download"
REQUIRED_ASSETS = ("claude-update", "install.sh", "uninstall.sh")


class ReleaseAutomationError(Exception):
    """Expected release automation failure."""


@dataclass(frozen=True)
class ReleasePlan:
    build: bool
    tag: str
    version: str
    revision: int
    amd64_version: str
    arm64_version: str
    fingerprint: str
    title: str
    is_latest: bool


def load_cli_module(cli_path: Path = CLI_PATH) -> Any:
    module_name = "claude_desktop_release_cli"
    loader = importlib.machinery.SourceFileLoader(module_name, str(cli_path))
    spec = importlib.util.spec_from_loader(module_name, loader)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    loader.exec_module(module)
    return module


def resolve_versions(cli_mod: Any, upstream: Any | None = None) -> tuple[str, str]:
    """Verify Anthropic's signed APT index for amd64 and arm64 and require matching versions."""
    target = upstream if upstream is not None else cli_mod.Upstream()
    with cli_mod.HttpSession() as session, tempfile.TemporaryDirectory() as tmp:
        amd64_dir = Path(tmp) / "amd64"
        arm64_dir = Path(tmp) / "arm64"
        amd64_dir.mkdir()
        arm64_dir.mkdir()
        amd64_pkg = cli_mod.resolve_latest(target, "amd64", amd64_dir, session=session)
        arm64_pkg = cli_mod.resolve_latest(target, "arm64", arm64_dir, session=session)
    if amd64_pkg.version != arm64_pkg.version:
        raise ReleaseAutomationError(
            f"Upstream architecture mismatch: amd64={amd64_pkg.version!r}, "
            f"arm64={arm64_pkg.version!r}; retry later"
        )
    if not UPSTREAM_VERSION_RE.match(amd64_pkg.version):
        raise ReleaseAutomationError(f"Unsupported upstream version: {amd64_pkg.version!r}")
    return amd64_pkg.version, arm64_pkg.version


def normalize_cli_source(source: bytes) -> bytes:
    normalized, count = VERSION_LINE_RE.subn(b'VERSION = "<VERSION>"', source)
    if count != 1:
        raise ReleaseAutomationError(
            'claude-update must contain exactly one VERSION = "X.Y.Z" line'
        )
    return normalized


def compute_fingerprint(repo_root: Path, amd64_version: str, arm64_version: str) -> str:
    if not UPSTREAM_VERSION_RE.match(amd64_version):
        raise ReleaseAutomationError(f"Invalid amd64 version: {amd64_version!r}")
    if not UPSTREAM_VERSION_RE.match(arm64_version):
        raise ReleaseAutomationError(f"Invalid arm64 version: {arm64_version!r}")
    cli_source = (repo_root / "claude-update").read_bytes()
    install_source = (repo_root / "install.sh").read_bytes()
    uninstall_source = (repo_root / "uninstall.sh").read_bytes()
    digest = hashlib.sha256()
    for label, payload in (
        (b"schema", FINGERPRINT_SCHEMA),
        (b"amd64", amd64_version.encode("ascii")),
        (b"arm64", arm64_version.encode("ascii")),
        (b"claude-update", normalize_cli_source(cli_source)),
        (b"install.sh", install_source),
        (b"uninstall.sh", uninstall_source),
    ):
        digest.update(label)
        digest.update(b"\0")
        digest.update(len(payload).to_bytes(8, "big"))
        digest.update(payload)
    return digest.hexdigest()


def _flatten_releases(payload: Any) -> list[Mapping[str, Any]]:
    if not isinstance(payload, list):
        raise ReleaseAutomationError("Releases payload must be a JSON list")
    releases: list[Mapping[str, Any]] = []
    for item in payload:
        if isinstance(item, list):
            releases.extend(_flatten_releases(item))
        elif isinstance(item, dict):
            releases.append(item)
        else:
            raise ReleaseAutomationError("Releases payload entries must be JSON objects")
    return releases


def parse_semver_tag(tag: Any) -> tuple[int, int, int, int] | None:
    if not isinstance(tag, str):
        return None
    match = RELEASE_TAG_RE.match(tag.strip())
    if not match:
        return None
    major, minor, patch, rev = match.groups()
    if rev is not None and int(rev) < 1:
        return None
    return (int(major), int(minor), int(patch), int(rev) if rev is not None else 0)


def _parse_revision(tag: Any, base: str) -> int | None:
    if not isinstance(tag, str):
        return None
    if tag == base:
        return 0
    prefix = f"{base}."
    if not tag.startswith(prefix):
        return None
    suffix = tag[len(prefix) :]
    if not (suffix.isascii() and suffix.isdigit() and 1 <= len(suffix) <= 9):
        return None
    revision = int(suffix)
    return revision if revision >= 1 else None


def choose_release(
    amd64_version: str,
    arm64_version: str,
    releases: Sequence[Mapping[str, Any]],
    fingerprint: str,
) -> ReleasePlan:
    if not UPSTREAM_VERSION_RE.match(amd64_version):
        raise ReleaseAutomationError(f"Invalid amd64 version: {amd64_version!r}")
    if not UPSTREAM_VERSION_RE.match(arm64_version):
        raise ReleaseAutomationError(f"Invalid arm64 version: {arm64_version!r}")
    if amd64_version != arm64_version:
        raise ReleaseAutomationError(
            f"Upstream architecture mismatch: amd64={amd64_version!r}, arm64={arm64_version!r}"
        )
    if not re.fullmatch(r"[0-9a-f]{64}", fingerprint):
        raise ReleaseAutomationError("Invalid payload fingerprint")

    base = f"v{amd64_version}"
    matched: list[tuple[int, Mapping[str, Any]]] = []
    published_semver: list[tuple[int, int, int, int]] = []
    for release in releases:
        if not isinstance(release, Mapping):
            continue
        if release.get("draft") is True:
            continue
        if release.get("prerelease") is not True and (
            ver := parse_semver_tag(release.get("tag_name"))
        ) is not None:
            published_semver.append(ver)
        revision = _parse_revision(release.get("tag_name"), base)
        if revision is not None:
            matched.append((revision, release))

    if not matched:
        build = True
        tag = base
        revision = 0
    else:
        max_revision, latest = max(matched, key=lambda item: item[0])
        body = latest.get("body")
        marker = FINGERPRINT_MARKER_RE.search(body) if isinstance(body, str) else None
        if marker is not None and marker.group(1) == fingerprint:
            build = False
            tag = str(latest.get("tag_name"))
            revision = max_revision
        else:
            build = True
            revision = max_revision + 1
            tag = f"{base}.{revision}"

    target_semver = parse_semver_tag(tag)
    assert target_semver is not None
    is_latest = all(target_semver >= existing for existing in published_semver)
    version = tag.removeprefix("v")
    title = f"Claude Desktop {amd64_version}"
    if revision > 0:
        title = f"{title} — revision {revision}"
    return ReleasePlan(
        build=build,
        tag=tag,
        version=version,
        revision=revision,
        amd64_version=amd64_version,
        arm64_version=arm64_version,
        fingerprint=fingerprint,
        title=title,
        is_latest=is_latest,
    )


def stage_release(repo_root: Path, version: str, out_dir: Path) -> None:
    if not RELEASE_VERSION_RE.match(version):
        raise ReleaseAutomationError(f"Invalid release version: {version!r}")
    cli_source = (repo_root / "claude-update").read_bytes()
    replacement = f'VERSION = "{version}"'.encode("ascii")
    staged_cli, count = VERSION_LINE_RE.subn(replacement, cli_source)
    if count != 1:
        raise ReleaseAutomationError(
            'claude-update must contain exactly one VERSION = "X.Y.Z" line'
        )
    try:
        compile(staged_cli.decode("utf-8"), "dist/claude-update", "exec")
    except (UnicodeDecodeError, SyntaxError, ValueError) as exc:
        raise ReleaseAutomationError(f"Staged claude-update is invalid: {exc}") from exc

    install_source = (repo_root / "install.sh").read_bytes()
    uninstall_source = (repo_root / "uninstall.sh").read_bytes()
    out_dir.mkdir(parents=True, exist_ok=True)
    payloads = (
        ("claude-update", staged_cli),
        ("install.sh", install_source),
        ("uninstall.sh", uninstall_source),
    )
    sum_lines: list[str] = []
    for name, data in payloads:
        dest = out_dir / name
        dest.write_bytes(data)
        os.chmod(dest, 0o755)
        sum_lines.append(f"{hashlib.sha256(data).hexdigest()}  {name}\n")
    sums_dest = out_dir / "SHA256SUMS"
    sums_dest.write_text("".join(sum_lines), encoding="utf-8")
    os.chmod(sums_dest, 0o644)


def render_notes(
    *,
    amd64_version: str,
    arm64_version: str,
    tag: str,
    fingerprint: str,
    install_url: str = DEFAULT_INSTALL_URL,
) -> str:
    if not UPSTREAM_VERSION_RE.match(amd64_version):
        raise ReleaseAutomationError(f"Invalid amd64 version: {amd64_version!r}")
    if not UPSTREAM_VERSION_RE.match(arm64_version):
        raise ReleaseAutomationError(f"Invalid arm64 version: {arm64_version!r}")
    if parse_semver_tag(tag) is None:
        raise ReleaseAutomationError(f"Invalid release tag: {tag!r}")
    if not re.fullmatch(r"[0-9a-f]{64}", fingerprint):
        raise ReleaseAutomationError("Invalid payload fingerprint")
    return (
        f"Claude Desktop {amd64_version} for Fedora (user-local installer).\n\n"
        "Upstream versions verified at release time:\n\n"
        f"- `amd64`: {amd64_version}\n"
        f"- `arm64`: {arm64_version}\n\n"
        f"Release: `{tag}`\n\n"
        "Install:\n\n"
        "```sh\n"
        f"curl -fsSL {install_url}/install.sh | bash\n"
        "```\n\n"
        "Assets: `claude-update`, `install.sh`, `uninstall.sh`, `SHA256SUMS`.\n\n"
        f"<!-- claude-desktop-fedora-fingerprint: {fingerprint} -->\n"
    )


def _write_github_output(path: Path | None, values: Mapping[str, str]) -> None:
    lines = "".join(f"{key}={value}\n" for key, value in values.items())
    if path is None:
        sys.stdout.write(lines)
    else:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(lines)


def _cmd_resolve(_args: argparse.Namespace) -> int:
    cli_mod = load_cli_module()
    try:
        amd64_version, arm64_version = resolve_versions(cli_mod)
    except Exception as exc:
        if isinstance(exc, ReleaseAutomationError):
            raise
        raise ReleaseAutomationError(f"Failed to resolve upstream version: {exc}") from exc
    out_env = os.environ.get("GITHUB_OUTPUT")
    _write_github_output(
        Path(out_env) if out_env else None,
        {"amd64-version": amd64_version, "arm64-version": arm64_version},
    )
    return 0


def _cmd_plan(args: argparse.Namespace) -> int:
    try:
        raw = Path(args.releases).read_text(encoding="utf-8")
        payload = json.loads(raw)
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise ReleaseAutomationError(f"Failed to read releases payload: {exc}") from exc
    releases = _flatten_releases(payload)
    repo_root = Path(args.repo_root)
    fingerprint = compute_fingerprint(repo_root, args.amd64_version, args.arm64_version)
    plan = choose_release(args.amd64_version, args.arm64_version, releases, fingerprint)
    out_env = os.environ.get("GITHUB_OUTPUT")
    _write_github_output(
        Path(out_env) if out_env else None,
        {
            "build": "true" if plan.build else "false",
            "tag": plan.tag,
            "version": plan.version,
            "revision": str(plan.revision),
            "amd64-version": plan.amd64_version,
            "arm64-version": plan.arm64_version,
            "fingerprint": plan.fingerprint,
            "title": plan.title,
            "is-latest": "true" if plan.is_latest else "false",
        },
    )
    return 0


def _cmd_stage(args: argparse.Namespace) -> int:
    stage_release(Path(args.repo_root), args.version, Path(args.out_dir))
    return 0


def _cmd_notes(args: argparse.Namespace) -> int:
    notes = render_notes(
        amd64_version=args.amd64_version,
        arm64_version=args.arm64_version,
        tag=args.tag,
        fingerprint=args.fingerprint,
        install_url=args.install_url,
    )
    try:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(notes, encoding="utf-8")
    except OSError as exc:
        raise ReleaseAutomationError(f"Failed to write release notes: {exc}") from exc
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Automate upstream-version-driven Claude Desktop for Fedora releases."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_resolve = sub.add_parser("resolve", help="Resolve verified upstream amd64/arm64 versions")
    p_resolve.set_defaults(func=_cmd_resolve)

    p_plan = sub.add_parser("plan", help="Choose the next release tag from existing releases")
    p_plan.add_argument("--amd64-version", required=True)
    p_plan.add_argument("--arm64-version", required=True)
    p_plan.add_argument("--releases", required=True)
    p_plan.add_argument("--repo-root", default=str(REPO_ROOT))
    p_plan.set_defaults(func=_cmd_plan)

    p_stage = sub.add_parser("stage", help="Stage release assets with a stamped VERSION")
    p_stage.add_argument("--version", required=True)
    p_stage.add_argument("--out-dir", required=True)
    p_stage.add_argument("--repo-root", default=str(REPO_ROOT))
    p_stage.set_defaults(func=_cmd_stage)

    p_notes = sub.add_parser("notes", help="Render GitHub Release notes")
    p_notes.add_argument("--amd64-version", required=True)
    p_notes.add_argument("--arm64-version", required=True)
    p_notes.add_argument("--tag", required=True)
    p_notes.add_argument("--fingerprint", required=True)
    p_notes.add_argument("--install-url", default=DEFAULT_INSTALL_URL)
    p_notes.add_argument("--out", required=True)
    p_notes.set_defaults(func=_cmd_notes)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except ReleaseAutomationError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
