"""Offline checks for the GitHub workflows and the bootstrap shell shims."""

from __future__ import annotations

import os
import re
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Any

import yaml

if __package__:
    from .support import CLI_PATH, ROOT
else:
    from support import CLI_PATH, ROOT

WORKFLOWS = ROOT / ".github" / "workflows"
SHA_RE = re.compile(r"^[^@\s]+@[0-9a-f]{40}(\s+#.*)?$")


def load(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text())
    # YAML 1.1 parses the key `on` as True.
    if True in data:
        data["on"] = data.pop(True)
    return data


class WorkflowTests(unittest.TestCase):
    def test_workflows_exist(self) -> None:
        names = sorted(p.name for p in WORKFLOWS.glob("*.yml"))
        self.assertEqual(names, ["ci.yml", "codeql.yml", "release.yml", "upstream-smoke-test.yml"])

    def test_all_actions_are_pinned_to_a_commit(self) -> None:
        raw = {p.name: p.read_text() for p in WORKFLOWS.glob("*.yml")}
        for name, text in raw.items():
            for line in text.splitlines():
                match = re.match(r"\s*-?\s*uses:\s*(\S.*)$", line)
                if match:
                    with self.subTest(workflow=name, uses=match.group(1)):
                        self.assertRegex(match.group(1).strip(), SHA_RE)

    def test_default_token_permissions_are_empty(self) -> None:
        for path in WORKFLOWS.glob("*.yml"):
            with self.subTest(workflow=path.name):
                self.assertEqual(load(path).get("permissions"), {})

    def test_checkout_does_not_persist_credentials(self) -> None:
        for path in WORKFLOWS.glob("*.yml"):
            wf = load(path)
            for job in wf["jobs"].values():
                for step in job.get("steps", []):
                    if str(step.get("uses", "")).startswith("actions/checkout@"):
                        with self.subTest(workflow=path.name):
                            self.assertIs(step["with"]["persist-credentials"], False)

    def test_release_is_tag_triggered_and_ships_checksums(self) -> None:
        wf = load(WORKFLOWS / "release.yml")
        self.assertEqual(wf["on"]["push"]["tags"], ["v[0-9]+.[0-9]+.[0-9]+"])
        self.assertEqual(sorted(wf["jobs"].keys()), ["publish", "validate", "verify"])
        self.assertEqual(sorted(wf["jobs"]["publish"]["needs"]), ["validate", "verify"])
        self.assertEqual(
            wf["jobs"]["verify"]["strategy"]["matrix"]["python-version"],
            ["3.10", "3.11", "3.12", "3.13", "3.14", "3.15"],
        )
        ci_wf = load(WORKFLOWS / "ci.yml")
        self.assertEqual(
            ci_wf["jobs"]["test"]["strategy"]["matrix"]["python-version"],
            ["3.10", "3.11", "3.12", "3.13", "3.14", "3.15"],
        )
        text = (WORKFLOWS / "release.yml").read_text()
        for needle in (
            "claude-update",
            "install.sh",
            "uninstall.sh",
            "SHA256SUMS",
            "sha256sum -c --strict",
            "--notes-file",
        ):
            self.assertIn(needle, text)
        self.assertNotIn("--generate-notes", text)
        # Single staging point in release.yml.
        self.assertEqual(
            text.count("sha256sum claude-update install.sh uninstall.sh > SHA256SUMS"), 1
        )

    def test_release_checks_version_and_changelog(self) -> None:
        text = (WORKFLOWS / "release.yml").read_text()
        self.assertIn("VERSION", text)
        self.assertIn("CHANGELOG.md", text)

    def test_smoke_test_runs_on_a_schedule_against_the_real_repo(self) -> None:
        wf = load(WORKFLOWS / "upstream-smoke-test.yml")
        self.assertIn("schedule", wf["on"])
        runners = [
            entry["runner"]
            for entry in wf["jobs"]["smoke-test"]["strategy"]["matrix"]["include"]
        ]
        self.assertIn("ubuntu-latest", runners)
        self.assertIn("ubuntu-24.04-arm", runners)
        text = (WORKFLOWS / "upstream-smoke-test.yml").read_text()
        self.assertIn("verify-upstream", text)
        self.assertIn("--download", text)
        self.assertIn("unset XDG_DATA_HOME XDG_CONFIG_HOME XDG_STATE_HOME XDG_CACHE_HOME", text)
        self.assertNotIn("echo '~~~~text'", text)

        # Execute the step summary Python snippet against adversarial tildes and backticks.
        summary_step = next(
            s for s in wf["jobs"]["smoke-test"]["steps"] if s["name"] == "Publish step summary"
        )
        self.assertIn("python3 - <<'PY'", summary_step["run"])
        py_match = re.search(r"<<'PY'\n(.*?)\nPY\s*$", summary_step["run"], re.DOTALL)
        self.assertIsNotNone(py_match)
        assert py_match is not None
        with tempfile.TemporaryDirectory() as tmp:
            import sys

            out_file = Path(tmp) / "smoke-output.txt"
            sum_file = Path(tmp) / "summary.md"
            out_file.write_text("ok\n~~~~~~\n```sh\nevil\n```\n", encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, "-c", py_match.group(1)],
                env={
                    **os.environ,
                    "SMOKE_OUTCOME": "success",
                    "SMOKE_ARCH": "arm64",
                    "SMOKE_OUTPUT": str(out_file),
                    "GITHUB_STEP_SUMMARY": str(sum_file),
                },
                text=True,
                capture_output=True,
                check=True,
            )
            self.assertEqual(proc.returncode, 0)
            summary = sum_file.read_text(encoding="utf-8")
            self.assertIn("~~~~~~~text\n", summary)
            self.assertIn("\n~~~~~~~\n", summary)

    def test_cli_is_executable(self) -> None:
        self.assertTrue(CLI_PATH.stat().st_mode & stat.S_IXUSR)
        if (ROOT / ".git").exists() and shutil.which("git"):
            proc = subprocess.run(
                ["git", "-C", str(ROOT), "ls-files", "-s", "claude-update"],
                text=True,
                capture_output=True,
                check=True,
            )
            self.assertTrue(proc.stdout.startswith("100755 "), proc.stdout)

    def test_bug_report_template_matches_project(self) -> None:
        path = ROOT / ".github" / "ISSUE_TEMPLATE" / "bug_report.yml"
        text = path.read_text(encoding="utf-8")
        self.assertNotIn("app, ide, both", text)
        self.assertIn("Session: (Wayland, X11)", text)
        self.assertIn("claude-update doctor", text)
        data = yaml.safe_load(text)
        self.assertIsInstance(data, dict)
        self.assertEqual(data.get("name"), "Bug report")

    def test_no_leftovers_from_the_template(self) -> None:
        skip_dirs = {".git", "__pycache__", ".ruff_cache", ".venv", ".pytest_cache", "dist", "build"}
        skip_files = {"test_workflows_and_shims.py", "NOTICE.md", "LICENSE"}
        for dirpath, dirnames, filenames in os.walk(ROOT):
            dirnames[:] = [d for d in dirnames if d not in skip_dirs]
            for filename in filenames:
                if filename in skip_files:
                    continue
                path = Path(dirpath) / filename
                rel = str(path.relative_to(ROOT))
                with self.subTest(path=rel):
                    self.assertFalse(
                        "antigravity" in path.read_text(errors="replace").lower(),
                        f"unexpected template reference in {rel}",
                    )

    @staticmethod
    def _newest_changelog_version(changelog_text: str) -> str:
        import datetime

        heading: str | None = None
        for line in changelog_text.splitlines():
            if re.match(r"^## \[", line):
                if line.strip() == "## [Unreleased]":
                    continue
                heading = line
                break
        if heading is None:
            raise ValueError("missing dated release section")
        match = re.match(
            r"^## \[([0-9]+\.[0-9]+\.[0-9]+)\] - ([0-9]{4}-[0-9]{2}-[0-9]{2})\Z", heading
        )
        if not match:
            raise ValueError(f"malformed changelog heading: {heading!r}")
        version, date_str = match.groups()
        datetime.date.fromisoformat(date_str)
        return version

    def test_version_matches_changelog(self) -> None:
        version_match = re.search(r'^VERSION = "([^"]+)"', CLI_PATH.read_text(), re.MULTILINE)
        self.assertIsNotNone(version_match)
        assert version_match is not None
        version = version_match.group(1)
        newest = self._newest_changelog_version((ROOT / "CHANGELOG.md").read_text())
        self.assertEqual(newest, version)

        # Adding a newer section on top without bumping VERSION must mismatch; bad dates must fail.
        newer_top = "## [Unreleased]\n\n## [9.9.9] - 2026-12-06\n\n- x\n\n## [0.1.0] - 2026-12-05\n"
        self.assertNotEqual(self._newest_changelog_version(newer_top), version)
        for bad_changelog in (
            "## [Unreleased]\n\n- pending\n",
            f"## [{version}] - TBD\n\n- x\n",
            f"## [{version}] - 2026-02-30\n\n- x\n",
        ):
            with self.subTest(bad_changelog=bad_changelog), self.assertRaises(ValueError):
                self._newest_changelog_version(bad_changelog)

    def test_release_validate_changelog_script(self) -> None:
        import sys

        wf = load(WORKFLOWS / "release.yml")
        step = next(
            s
            for s in wf["jobs"]["validate"]["steps"]
            if s["name"] == "Validate tag, ancestry, CLI version, and changelog"
        )
        py_match = re.search(r"<<'PY'\n(.*?)\nPY\s*$", step["run"], re.DOTALL)
        self.assertIsNotNone(py_match)
        assert py_match is not None
        script = py_match.group(1)

        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            shutil.copy(CLI_PATH, work / "claude-update")
            version_match = re.search(r'^VERSION = "([^"]+)"', CLI_PATH.read_text(), re.MULTILINE)
            assert version_match is not None
            ver = version_match.group(1)

            # Valid changelog extracts notes cleanly.
            (work / "CHANGELOG.md").write_text(
                f"# Changelog\n\n## [Unreleased]\n\n- wip\n\n## [{ver}] - 2026-12-05\n\n### Added\n\n- Hello\n\n## [0.0.1] - 2026-01-01\n\n- Old\n",
                encoding="utf-8",
            )
            notes = work / "dist/RELEASE_NOTES.md"
            ok = subprocess.run(
                [sys.executable, "-c", script, f"v{ver}", str(notes)],
                cwd=work,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(ok.returncode, 0, ok.stderr)
            self.assertEqual(notes.read_text(encoding="utf-8"), "### Added\n\n- Hello\n")

            # Newer section on top, bad date, and empty release notes must all fail.
            for label, content in (
                (
                    "newer_section_on_top",
                    f"## [9.9.9] - 2026-12-06\n\n- new\n\n## [{ver}] - 2026-12-05\n\n- ok\n",
                ),
                ("bad_date", f"## [{ver}] - 2026-13-45\n\n- ok\n"),
                ("empty_notes", f"## [{ver}] - 2026-12-05\n\n## [0.0.1] - 2026-01-01\n\n- old\n"),
            ):
                with self.subTest(case=label):
                    (work / "CHANGELOG.md").write_text(content, encoding="utf-8")
                    bad = subprocess.run(
                        [sys.executable, "-c", script, f"v{ver}", str(notes)],
                        cwd=work,
                        text=True,
                        capture_output=True,
                        check=False,
                    )
                    self.assertNotEqual(bad.returncode, 0)

    def test_release_publish_script_idempotent_and_semver_latest(self) -> None:
        wf = load(WORKFLOWS / "release.yml")
        step = next(
            s for s in wf["jobs"]["publish"]["steps"] if s["name"] == "Publish GitHub Release"
        )
        publish_script = step["run"]

        fake_gh_code = """#!/usr/bin/env python3
import json, os, sys
from pathlib import Path

state_file = Path(os.environ["MOCK_GH_STATE"])
log_file = Path(os.environ["MOCK_GH_LOG"])
args = sys.argv[1:]
with log_file.open("a", encoding="utf-8") as fh:
    fh.write(json.dumps(args) + "\\n")

state = json.loads(state_file.read_text(encoding="utf-8"))

if args[:2] == ["release", "view"]:
    tag = args[2]
    if state.get("view_error"):
        sys.stderr.write(state["view_error"] + "\\n")
        sys.exit(1)
    rel = state["releases"].get(tag)
    if rel is None:
        sys.stderr.write("release not found\\n")
        sys.exit(1)
    print(json.dumps(rel))
    sys.exit(0)

def collect_assets(rest):
    out = []
    i = 0
    while i < len(rest):
        tok = rest[i]
        if tok in {"--title", "--notes-file"}:
            i += 2
            continue
        if tok.startswith("-"):
            i += 1
            continue
        out.append(tok)
        i += 1
    return out

if args[:2] == ["release", "create"]:
    tag = args[2]
    assets = collect_assets(args[3:])
    state["releases"][tag] = {
        "isDraft": "--draft" in args,
        "assets": [{"name": Path(a).name, "state": "uploaded"} for a in assets],
    }
    state_file.write_text(json.dumps(state), encoding="utf-8")
    sys.exit(0)

if args[:2] == ["release", "upload"]:
    tag = args[2]
    assets = collect_assets(args[3:])
    rel = state["releases"][tag]
    by_name = {a["name"]: a for a in rel["assets"]}
    for a in assets:
        name = Path(a).name
        by_name[name] = {"name": name, "state": "uploaded"}
    rel["assets"] = list(by_name.values())
    state_file.write_text(json.dumps(state), encoding="utf-8")
    sys.exit(0)

if args[:2] == ["release", "edit"]:
    tag = args[2]
    rel = state["releases"][tag]
    if "--draft=false" in args:
        rel["isDraft"] = False
    state_file.write_text(json.dumps(state), encoding="utf-8")
    sys.exit(0)

if args[:1] == ["api"]:
    for t in state["published_tags"]:
        print(t)
    sys.exit(0)

sys.stderr.write(f"unexpected gh args: {args!r}\\n")
sys.exit(2)
"""

        def run_publish(tag: str, initial_state: dict[str, Any]):
            with tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp)
                dist = work / "dist"
                dist.mkdir()
                for name in ("claude-update", "install.sh", "uninstall.sh", "SHA256SUMS"):
                    (dist / name).write_text("dummy\n", encoding="utf-8")
                (dist / "RELEASE_NOTES.md").write_text("### Added\n- notes\n", encoding="utf-8")
                fakebin = work / "bin"
                fakebin.mkdir()
                gh = fakebin / "gh"
                gh.write_text(fake_gh_code, encoding="utf-8")
                gh.chmod(0o755)
                fake_sleep = fakebin / "sleep"
                fake_sleep.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
                fake_sleep.chmod(0o755)
                state_file = work / "state.json"
                log_file = work / "gh.log"
                state_file.write_text(json.dumps(initial_state), encoding="utf-8")
                env = {
                    "PATH": f"{fakebin}:{os.environ['PATH']}",
                    "GH_TOKEN": "test-token",
                    "GH_REPO": "snaplyze/claude-desktop-fedora",
                    "TAG": tag,
                    "MOCK_GH_STATE": str(state_file),
                    "MOCK_GH_LOG": str(log_file),
                }
                proc = subprocess.run(
                    ["bash", "-euo", "pipefail", "-c", publish_script],
                    cwd=work,
                    env=env,
                    text=True,
                    capture_output=True,
                    check=False,
                )
                calls = (
                    [json.loads(line) for line in log_file.read_text(encoding="utf-8").splitlines()]
                    if log_file.exists()
                    else []
                )
                return proc, calls

        import json

        all_assets = [
            {"name": n, "state": "uploaded"}
            for n in ("SHA256SUMS", "claude-update", "install.sh", "uninstall.sh")
        ]

        # 1) Fresh publish of multi-digit SemVer v0.10.0 over v0.9.0 -> --latest=true.
        proc, calls = run_publish(
            "v0.10.0", {"releases": {}, "published_tags": ["v0.9.0", "v99.0.0-rc1", "not-semver"]}
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(any(c[:2] == ["release", "create"] and "--notes-file" in c for c in calls))
        self.assertEqual(
            calls[-1],
            ["release", "edit", "v0.10.0", "--tag", "v0.10.0", "--verify-tag", "--draft=false", "--latest=true"],
        )

        # 2) First release ever (empty published_tags) -> --latest=true.
        proc, calls = run_publish("v0.1.0", {"releases": {}, "published_tags": []})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(
            calls[-1],
            ["release", "edit", "v0.1.0", "--tag", "v0.1.0", "--verify-tag", "--draft=false", "--latest=true"],
        )

        # 3) Idempotent retry over an existing draft -> upload --clobber + edit --notes-file, NO create.
        proc, calls = run_publish(
            "v0.2.0",
            {
                "releases": {"v0.2.0": {"isDraft": True, "assets": all_assets[:2]}},
                "published_tags": ["v0.1.0"],
            },
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertFalse(any(c[:2] == ["release", "create"] for c in calls))
        self.assertTrue(any(c[:2] == ["release", "upload"] and "--clobber" in c for c in calls))
        self.assertTrue(
            any(
                c == ["release", "edit", "v0.2.0", "--title", "v0.2.0", "--notes-file", "dist/RELEASE_NOTES.md"]
                for c in calls
            ),
            calls,
        )
        self.assertEqual(
            calls[-1],
            ["release", "edit", "v0.2.0", "--tag", "v0.2.0", "--verify-tag", "--draft=false", "--latest=true"],
        )

        # 4) Backport release v0.9.0 while v0.10.0 is already published -> --latest=false.
        proc, calls = run_publish(
            "v0.9.0", {"releases": {}, "published_tags": ["v0.1.0", "v0.10.0"]}
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(
            calls[-1],
            ["release", "edit", "v0.9.0", "--tag", "v0.9.0", "--verify-tag", "--draft=false", "--latest=false"],
        )

        # 5) Transient gh release view API error must abort cleanly without creating a duplicate draft.
        proc, calls = run_publish(
            "v0.2.0",
            {"releases": {}, "published_tags": [], "view_error": "HTTP 502: Bad Gateway"},
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("HTTP 502", proc.stderr)
        self.assertFalse(any(c[:2] == ["release", "create"] for c in calls))

        # 6) Already-published release with all assets -> exits 0 with zero mutations.
        proc, calls = run_publish(
            "v0.2.0",
            {
                "releases": {"v0.2.0": {"isDraft": False, "assets": all_assets}},
                "published_tags": ["v0.2.0"],
            },
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual([c[:2] for c in calls], [["release", "view"]])

        # 7) Already-published release missing an asset or with a starter asset -> fails loudly.
        for bad_assets in (
            all_assets[:2],
            [*all_assets, {"name": "stray.bin", "state": "starter"}],
        ):
            proc, _ = run_publish(
                "v0.2.0",
                {
                    "releases": {"v0.2.0": {"isDraft": False, "assets": bad_assets}},
                    "published_tags": ["v0.2.0"],
                },
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("unexpected assets", proc.stderr)

        # 8) Draft with a lingering stray starter asset must NOT be promoted.
        proc, calls = run_publish(
            "v0.2.0",
            {
                "releases": {
                    "v0.2.0": {
                        "isDraft": True,
                        "assets": [*all_assets, {"name": "stray.bin", "state": "starter"}],
                    }
                },
                "published_tags": ["v0.1.0"],
            },
        )
        self.assertEqual(proc.returncode, 1)
        self.assertFalse(any("--draft=false" in c for c in calls))


class ShimTests(unittest.TestCase):
    @staticmethod
    def _clean_host_path() -> str:
        # Exclude host directories that already have claude-update installed (e.g. ~/.local/bin)
        # so shim download tests do not pick up the developer's installed CLI.
        return os.pathsep.join(
            d
            for d in os.environ.get("PATH", "/usr/bin:/bin").split(os.pathsep)
            if d and not (Path(d) / "claude-update").exists()
        )

    def run_sh(
        self, script: str, *args: str, env: dict[str, str] | None = None, cwd: Path | None = None
    ):
        full_env = {"PATH": self._clean_host_path(), **(env or {})}
        return subprocess.run(
            ["bash", str(script), *args],
            env=full_env,
            cwd=cwd,
            text=True,
            capture_output=True,
            check=False,
        )

    def test_help(self) -> None:
        for name in ("install.sh", "uninstall.sh"):
            with self.subTest(script=name):
                proc = self.run_sh(ROOT / name, "--help")
                self.assertEqual(proc.returncode, 0)
                self.assertIn("Claude Desktop", proc.stdout)
                self.assertIn("CLAUDE_UPDATE_RELEASE_REPO", proc.stdout)

    def test_invalid_repo_is_rejected(self) -> None:
        for repo in ("nope", "../x", "a/.."):
            with self.subTest(repo=repo):
                proc = self.run_sh(ROOT / "install.sh", env={"CLAUDE_UPDATE_RELEASE_REPO": repo})
                self.assertEqual(proc.returncode, 1)
                self.assertIn("Invalid CLAUDE_UPDATE_RELEASE_REPO", proc.stderr)

    def test_non_https_base_url_is_rejected(self) -> None:
        proc = self.run_sh(
            ROOT / "install.sh", env={"CLAUDE_UPDATE_RELEASE_BASE_URL": "http://example.invalid/x"}
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("https://", proc.stderr)

    def test_install_from_a_trusted_clone_installs_the_cli_and_passes_args(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            clone = Path(tmp) / "clone"
            clone.mkdir(mode=0o700)
            home = Path(tmp) / "home"
            home.mkdir()
            shutil.copy(ROOT / "install.sh", clone / "install.sh")
            stub = clone / "claude-update"
            stub.write_text('#!/usr/bin/env python3\nimport sys\nprint("stub:", *sys.argv[1:])\n')
            stub.chmod(0o755)
            proc = self.run_sh(
                clone / "install.sh", "--force", "--no-timer", env={"HOME": str(home)}
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout.strip(), "stub: install --force --no-timer")
            installed = home / ".local/bin/claude-update"
            self.assertTrue(installed.is_file())
            self.assertTrue(installed.stat().st_mode & stat.S_IXUSR)

    def test_world_writable_clone_is_not_trusted(self) -> None:
        # The shim must then fall back to downloading; with an unusable base URL it fails
        # instead of running the stub.
        with tempfile.TemporaryDirectory() as tmp:
            clone = Path(tmp) / "clone"
            clone.mkdir()
            clone.chmod(0o777)
            shutil.copy(ROOT / "install.sh", clone / "install.sh")
            stub = clone / "claude-update"
            stub.write_text('#!/usr/bin/env python3\nprint("stub ran")\n')
            stub.chmod(0o755)
            proc = self.run_sh(
                clone / "install.sh",
                env={"HOME": tmp, "CLAUDE_UPDATE_RELEASE_BASE_URL": "https://127.0.0.1:1/x"},
            )
            self.assertNotEqual(proc.returncode, 0)
            self.assertNotIn("stub ran", proc.stdout)

    def _make_fake_curl(
        self,
        bin_dir: Path,
        *,
        effective_url: str,
        cli_bytes: bytes,
        sums_bytes: bytes,
        log_file: Path,
    ) -> None:
        payload_dir = bin_dir / "_payload"
        payload_dir.mkdir(exist_ok=True)
        (payload_dir / "claude-update").write_bytes(cli_bytes)
        (payload_dir / "SHA256SUMS").write_bytes(sums_bytes)
        script = f"""#!/usr/bin/env python3
import shutil, sys
from pathlib import Path

args = sys.argv[1:]
with open({str(log_file)!r}, "a", encoding="utf-8") as fh:
    fh.write(" ".join(args) + "\\n")

# Reject non-HTTPS URLs like real curl --proto '=https' --proto-redir '=https'.
urls = [a for a in args if a.startswith(("http://", "https://"))]
if any(not u.startswith("https://") for u in urls):
    sys.stderr.write("curl: unsupported protocol\\n")
    sys.exit(1)

if "-I" in args or "--head" in args or any(a.endswith("/releases/latest") for a in urls):
    if "-w" in args:
        sys.stdout.write({effective_url!r})
    sys.exit(0)

outs = []
i = 0
while i < len(args):
    if args[i] == "-o" and i + 1 < len(args):
        outs.append(args[i + 1])
        i += 2
    else:
        i += 1

payload = Path({str(payload_dir)!r})
for out_path, url in zip(outs, urls):
    name = url.rsplit("/", 1)[-1]
    src = payload / name
    if not src.exists():
        sys.stderr.write(f"404: {{name}}\\n")
        sys.exit(22)
    shutil.copyfile(src, out_path)
"""
        curl = bin_dir / "curl"
        curl.write_text(script, encoding="utf-8")
        curl.chmod(0o755)

    def test_release_repo_override_bypasses_local_clone_and_uses_head(self) -> None:
        import hashlib

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            clone = root / "clone"
            clone.mkdir(mode=0o700)
            home = root / "home"
            home.mkdir()
            fakebin = root / "fakebin"
            fakebin.mkdir()
            log_file = root / "curl.log"

            shutil.copy(ROOT / "install.sh", clone / "install.sh")
            shutil.copy(ROOT / "uninstall.sh", clone / "uninstall.sh")
            local_stub = b'#!/usr/bin/env python3\nprint("LOCAL STUB RAN")\n'
            (clone / "claude-update").write_bytes(local_stub)
            (clone / "claude-update").chmod(0o755)
            existing = home / ".local/bin/claude-update"
            existing.parent.mkdir(parents=True)
            existing.write_bytes(local_stub)
            existing.chmod(0o755)

            remote_stub = b'#!/usr/bin/env python3\nimport sys\nprint("remote:", *sys.argv[1:])\n'
            sums = f"{hashlib.sha256(remote_stub).hexdigest()}  claude-update\n".encode()
            self._make_fake_curl(
                fakebin,
                effective_url="https://github.com/fork/repo/releases/tag/v9.9.9",
                cli_bytes=remote_stub,
                sums_bytes=sums,
                log_file=log_file,
            )
            env = {
                "HOME": str(home),
                "PATH": f"{fakebin}:{self._clean_host_path()}",
                "CLAUDE_UPDATE_RELEASE_REPO": "fork/repo",
            }
            for script_name, expected_cmd in (
                ("install.sh", "remote: install --no-timer"),
                ("uninstall.sh", "remote: uninstall -y"),
            ):
                log_file.unlink(missing_ok=True)
                existing.write_bytes(local_stub)
                existing.chmod(0o755)
                with self.subTest(script=script_name):
                    extra = "--no-timer" if script_name == "install.sh" else "-y"
                    proc = self.run_sh(clone / script_name, extra, env=env)
                    self.assertEqual(proc.returncode, 0, proc.stderr)
                    self.assertEqual(proc.stdout.strip(), expected_cmd)
                    self.assertNotIn("LOCAL STUB RAN", proc.stdout)
                    calls = log_file.read_text(encoding="utf-8").splitlines()
                    self.assertEqual(len(calls), 2, calls)
                    self.assertIn(" -I ", f" {calls[0]} ")
                    self.assertIn("https://github.com/fork/repo/releases/latest", calls[0])
                    self.assertIn("--proto =https", calls[0])
                    self.assertIn("--proto-redir =https", calls[0])
                    self.assertIn(
                        "https://github.com/fork/repo/releases/download/v9.9.9/claude-update",
                        calls[1],
                    )
                    self.assertIn(
                        "https://github.com/fork/repo/releases/download/v9.9.9/SHA256SUMS",
                        calls[1],
                    )

    def test_shims_reject_corrupt_missing_sums_and_bad_redirects(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / "home"
            home.mkdir()
            fakebin = root / "fakebin"
            fakebin.mkdir()
            log_file = root / "curl.log"
            isolated = root / "isolated"
            isolated.mkdir()
            shutil.copy(ROOT / "install.sh", isolated / "install.sh")
            shutil.copy(ROOT / "uninstall.sh", isolated / "uninstall.sh")

            remote_stub = b'#!/usr/bin/env python3\nprint("SHOULD NOT RUN")\n'
            cases = [
                (
                    "corrupt_sums",
                    "https://github.com/snaplyze/claude-desktop-fedora/releases/tag/v1.0.0",
                    b"0" * 64 + b"  claude-update\n",
                    "SHA-256 verification failed",
                ),
                (
                    "missing_entry",
                    "https://github.com/snaplyze/claude-desktop-fedora/releases/tag/v1.0.0",
                    b"0" * 64 + b"  install.sh\n",
                    "does not contain a valid entry",
                ),
                (
                    "repo_mismatch_redirect",
                    "https://github.com/evil/other/releases/tag/v1.0.0",
                    b"0" * 64 + b"  claude-update\n",
                    "does not match",
                ),
                (
                    "non_https_redirect",
                    "http://github.com/snaplyze/claude-desktop-fedora/releases/tag/v1.0.0",
                    b"0" * 64 + b"  claude-update\n",
                    "Could not resolve latest release tag",
                ),
            ]
            for label, eff_url, sums_bytes, err_needle in cases:
                for script_name in ("install.sh", "uninstall.sh"):
                    with self.subTest(case=label, script=script_name):
                        self._make_fake_curl(
                            fakebin,
                            effective_url=eff_url,
                            cli_bytes=remote_stub,
                            sums_bytes=sums_bytes,
                            log_file=log_file,
                        )
                        proc = self.run_sh(
                            isolated / script_name,
                            env={"HOME": str(home), "PATH": f"{fakebin}:{self._clean_host_path()}"},
                        )
                        self.assertEqual(proc.returncode, 1)
                        self.assertIn(err_needle, proc.stderr)
                        self.assertNotIn("SHOULD NOT RUN", proc.stdout)
                        self.assertFalse((home / ".local/bin/claude-update").exists())

    def test_install_sh_rejects_root_and_preserves_target_cli_on_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            clone = root / "clone"
            clone.mkdir(mode=0o700)
            home = root / "home"
            home.mkdir()
            fakebin = root / "fakebin"
            fakebin.mkdir()

            shutil.copy(ROOT / "install.sh", clone / "install.sh")
            failing_stub = clone / "claude-update"
            failing_stub.write_text("#!/usr/bin/env python3\nimport sys\nsys.exit(1)\n")
            failing_stub.chmod(0o755)

            # 1) Existing ~/.local/bin/claude-update is NOT overwritten when install fails.
            target = home / ".local/bin/claude-update"
            target.parent.mkdir(parents=True)
            target.write_text("#!/usr/bin/env python3\n# keep original\n")
            target.chmod(0o755)
            proc_fail = self.run_sh(clone / "install.sh", env={"HOME": str(home)})
            self.assertEqual(proc_fail.returncode, 1)
            self.assertIn("# keep original", target.read_text())

            # 2) Running as root (simulated via id -u == 0) fails before touching anything.
            fake_id = fakebin / "id"
            fake_id.write_text("#!/bin/sh\necho 0\n")
            fake_id.chmod(0o755)
            proc_root = self.run_sh(
                clone / "install.sh",
                env={"HOME": str(home), "PATH": f"{fakebin}:{self._clean_host_path()}"},
            )
            self.assertEqual(proc_root.returncode, 1)
            self.assertIn("not as root", proc_root.stderr)

            # 3) A failing id -u (empty stdout) must NOT falsely trigger the root check.
            fake_id.write_text("#!/bin/sh\nexit 1\n")
            ok_stub = clone / "claude-update"
            ok_stub.write_text('#!/usr/bin/env python3\nimport sys\nprint("ok:", *sys.argv[1:])\n')
            ok_stub.chmod(0o755)
            proc_bad_id = self.run_sh(
                clone / "install.sh",
                "--dry-run",
                env={"HOME": str(home), "PATH": f"{fakebin}:{self._clean_host_path()}"},
            )
            self.assertEqual(proc_bad_id.returncode, 0, proc_bad_id.stderr)
            self.assertEqual(proc_bad_id.stdout.strip(), "ok: install --dry-run")
            # --dry-run must NOT overwrite TARGET_CLI.
            self.assertIn("# keep original", target.read_text())

            # 4) Symlink TARGET_CLI pointing to SOURCE_CLI is replaced with a real executable file.
            target.unlink()
            os.symlink(ok_stub, target)
            proc_symlink = self.run_sh(clone / "install.sh", env={"HOME": str(home)})
            self.assertEqual(proc_symlink.returncode, 0, proc_symlink.stderr)
            self.assertFalse(target.is_symlink())
            self.assertTrue(target.is_file())
            self.assertTrue(target.stat().st_mode & stat.S_IXUSR)


if __name__ == "__main__":
    unittest.main()
