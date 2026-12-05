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


def step_uses(workflow: dict[str, Any]) -> list[str]:
    return [
        step["uses"]
        for job in workflow["jobs"].values()
        for step in job.get("steps", [])
        if "uses" in step
    ]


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
        text = (WORKFLOWS / "release.yml").read_text()
        for needle in ("claude-update", "install.sh", "SHA256SUMS", "sha256sum -c --strict"):
            self.assertIn(needle, text)
        self.assertNotIn("antigravity", text.lower())

    def test_release_checks_version_and_changelog(self) -> None:
        text = (WORKFLOWS / "release.yml").read_text()
        self.assertIn("VERSION", text)
        self.assertIn("CHANGELOG.md", text)

    def test_smoke_test_runs_on_a_schedule_against_the_real_repo(self) -> None:
        wf = load(WORKFLOWS / "upstream-smoke-test.yml")
        self.assertIn("schedule", wf["on"])
        text = (WORKFLOWS / "upstream-smoke-test.yml").read_text()
        self.assertIn("verify-upstream", text)
        self.assertIn("--download", text)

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

    def test_version_matches_changelog(self) -> None:
        version = re.search(r'^VERSION = "([^"]+)"', CLI_PATH.read_text(), re.MULTILINE).group(1)
        self.assertRegex(
            (ROOT / "CHANGELOG.md").read_text(), rf"(?m)^## \[{re.escape(version)}\] - "
        )


class ShimTests(unittest.TestCase):
    def run_sh(
        self, script: str, *args: str, env: dict[str, str] | None = None, cwd: Path | None = None
    ):
        full_env = {"PATH": os.environ["PATH"], **(env or {})}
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


if __name__ == "__main__":
    unittest.main()
