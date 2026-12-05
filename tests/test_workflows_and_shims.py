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
        text = (WORKFLOWS / "release.yml").read_text()
        for needle in ("claude-update", "install.sh", "SHA256SUMS", "sha256sum -c --strict"):
            self.assertIn(needle, text)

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
                "PATH": f"{fakebin}:{os.environ['PATH']}",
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
                            env={"HOME": str(home), "PATH": f"{fakebin}:{os.environ['PATH']}"},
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
                env={"HOME": str(home), "PATH": f"{fakebin}:{os.environ['PATH']}"},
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
                env={"HOME": str(home), "PATH": f"{fakebin}:{os.environ['PATH']}"},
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
