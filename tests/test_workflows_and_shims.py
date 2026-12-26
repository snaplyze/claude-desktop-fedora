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
        self.assertEqual(
            names, ["ci.yml", "codeql.yml", "pages.yml", "release.yml", "upstream-smoke-test.yml"]
        )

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

    def test_release_is_upstream_driven_and_ships_checksums(self) -> None:
        wf = load(WORKFLOWS / "release.yml")
        self.assertIn("schedule", wf["on"])
        self.assertIn("workflow_dispatch", wf["on"])
        self.assertEqual(wf["on"]["push"]["branches"], ["main"])
        self.assertIn(".github/scripts/auto-release.py", wf["on"]["push"]["paths"])
        self.assertEqual(wf["concurrency"], {"group": "release", "cancel-in-progress": False})
        self.assertEqual(sorted(wf["jobs"].keys()), ["plan", "publish", "stage", "verify"])
        self.assertEqual(sorted(wf["jobs"]["publish"]["needs"]), ["plan", "stage", "verify"])
        self.assertEqual(wf["jobs"]["stage"]["needs"], "plan")
        self.assertEqual(wf["jobs"]["verify"]["needs"], "plan")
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
            "auto-release.py resolve",
            "auto-release.py plan",
            "auto-release.py stage",
            "auto-release.py notes",
            "claude-update",
            "install.sh",
            "uninstall.sh",
            "SHA256SUMS",
            "sha256sum -c --strict",
            "--notes-file",
            "--target \"$TARGET_SHA\"",
        ):
            self.assertIn(needle, text)
        self.assertNotIn("--generate-notes", text)
        # Single staging point in release.yml.
        self.assertEqual(text.count("auto-release.py stage"), 1)

    def test_auto_release_script_plan_stage_notes_and_resolve(self) -> None:
        import importlib.util
        import json
        import sys

        if __package__:
            from .support import MockRepo, cli
        else:
            from support import MockRepo, cli

        script_path = ROOT / ".github" / "scripts" / "auto-release.py"
        spec = importlib.util.spec_from_file_location("auto_release_test", script_path)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules["auto_release_test"] = mod
        spec.loader.exec_module(mod)

        # 1) Plan: fresh upstream version -> v20.3155.1 (latest over v0.2.2).
        fp = mod.compute_fingerprint(ROOT, "20.3155.1", "20.3155.1")
        self.assertRegex(fp, r"^[0-9a-f]{64}\Z")
        self.assertNotEqual(fp, mod.compute_fingerprint(ROOT, "20.3155.2", "20.3155.2"))
        plan_new = mod.choose_release(
            "20.3155.1",
            "20.3155.1",
            [{"tag_name": "v0.2.2", "draft": False, "prerelease": False, "body": "old"}],
            fp,
        )
        self.assertTrue(plan_new.build)
        self.assertEqual((plan_new.tag, plan_new.revision, plan_new.is_latest), ("v20.3155.1", 0, True))

        # 2) Same fingerprint marker -> skip; changed payload -> .1 revision; draft ignored.
        notes = mod.render_notes(
            amd64_version="20.3155.1",
            arm64_version="20.3155.1",
            tag="v20.3155.1",
            fingerprint=fp,
        )
        self.assertIn(f"<!-- claude-desktop-fedora-fingerprint: {fp} -->", notes)
        self.assertIn("uninstall.sh", notes)
        existing_same = [
            {"tag_name": "v20.3155.1", "draft": False, "prerelease": False, "body": notes},
            {"tag_name": "v20.3155.1.1", "draft": True, "prerelease": False, "body": "draft"},
        ]
        plan_skip = mod.choose_release("20.3155.1", "20.3155.1", existing_same, fp)
        self.assertFalse(plan_skip.build)
        self.assertEqual(plan_skip.tag, "v20.3155.1")

        fp2 = "f" * 64
        plan_rev = mod.choose_release("20.3155.1", "20.3155.1", existing_same, fp2)
        self.assertTrue(plan_rev.build)
        self.assertEqual((plan_rev.tag, plan_rev.revision, plan_rev.is_latest), ("v20.3155.1.1", 1, True))

        # 3) Backport below existing published version -> is_latest=False.
        plan_backport = mod.choose_release(
            "19.9903.1",
            "19.9903.1",
            [{"tag_name": "v20.3155.1.1", "draft": False, "prerelease": False, "body": notes}],
            fp2,
        )
        self.assertTrue(plan_backport.build)
        self.assertFalse(plan_backport.is_latest)

        # 4) Architecture mismatch rejected loudly.
        with self.assertRaises(mod.ReleaseAutomationError):
            mod.choose_release("20.3155.1", "20.3155.2", [], fp)

        # 5) Normalization, duplicate VERSION rejection, JSON validation, and stage integrity.
        import hashlib
        import io
        from contextlib import redirect_stdout
        from unittest import mock

        self.assertEqual(
            mod.normalize_cli_source(b'VERSION = "0.2.2"\n'),
            mod.normalize_cli_source(b'VERSION = "20.3155.1.1"\n'),
        )
        with self.assertRaises(mod.ReleaseAutomationError):
            mod.normalize_cli_source(b'VERSION = "0.2.2"\nVERSION = "0.2.3"\n')
        with self.assertRaises(mod.ReleaseAutomationError):
            mod._flatten_releases({"message": "Not Found"})
        self.assertIsNone(mod.parse_semver_tag("v20.3155.1.0"))
        self.assertIsNotNone(cli.CLI_VERSION_RE.search('VERSION = "0.2.2"'))
        plan_multi = mod.choose_release(
            "20.3155.1",
            "20.3155.1",
            [
                {"tag_name": "v20.3155.1.2", "draft": False, "prerelease": False, "body": "a"},
                {"tag_name": "v20.3155.1.10", "draft": False, "prerelease": False, "body": "b"},
                {"tag_name": "v99.0.0", "draft": False, "prerelease": True, "body": "pre"},
            ],
            fp2,
        )
        self.assertEqual((plan_multi.tag, plan_multi.revision, plan_multi.is_latest), ("v20.3155.1.11", 11, True))

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "dist"
            orig_cli = CLI_PATH.read_bytes()
            mod.stage_release(ROOT, "20.3155.1.1", out_dir)
            self.assertEqual(CLI_PATH.read_bytes(), orig_cli)
            self.assertEqual(
                sorted(p.name for p in out_dir.iterdir()),
                ["SHA256SUMS", "claude-update", "install.sh", "uninstall.sh"],
            )
            for exe_name in ("claude-update", "install.sh", "uninstall.sh"):
                self.assertEqual(stat.S_IMODE((out_dir / exe_name).stat().st_mode), 0o755)
            self.assertEqual(stat.S_IMODE((out_dir / "SHA256SUMS").stat().st_mode), 0o644)
            staged = (out_dir / "claude-update").read_text(encoding="utf-8")
            self.assertIn('VERSION = "20.3155.1.1"', staged)
            self.assertIsNotNone(cli.CLI_VERSION_RE.search(staged))
            proc = subprocess.run(
                [sys.executable, str(out_dir / "claude-update"), "--version"],
                text=True,
                capture_output=True,
                check=True,
            )
            self.assertEqual(proc.stdout.strip(), "claude-update 20.3155.1.1")
            sum_lines = (out_dir / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
            self.assertEqual(
                [line.split()[1] for line in sum_lines],
                ["claude-update", "install.sh", "uninstall.sh"],
            )
            for line in sum_lines:
                digest, fname = line.split()
                self.assertEqual(digest, hashlib.sha256((out_dir / fname).read_bytes()).hexdigest())

            # Duplicate VERSION line must be rejected by stage_release too.
            dup_repo = Path(tmp) / "dup"
            dup_repo.mkdir()
            (dup_repo / "claude-update").write_bytes(orig_cli + b'\nVERSION = "9.9.9"\n')
            shutil.copy2(ROOT / "install.sh", dup_repo / "install.sh")
            shutil.copy2(ROOT / "uninstall.sh", dup_repo / "uninstall.sh")
            with self.assertRaises(mod.ReleaseAutomationError):
                mod.stage_release(dup_repo, "20.3155.1", Path(tmp) / "dup-dist")

            # Invoke `plan` CLI command writing to GITHUB_OUTPUT and falling back to stdout on empty env.
            rel_file = Path(tmp) / "releases.json"
            rel_file.write_text(json.dumps([existing_same]), encoding="utf-8")
            gh_out = Path(tmp) / "gh_output"
            with mock.patch.dict(os.environ, {"GITHUB_OUTPUT": str(gh_out)}):
                self.assertEqual(
                    mod.main(
                        [
                            "plan",
                            "--amd64-version",
                            "20.3155.1",
                            "--arm64-version",
                            "20.3155.1",
                            "--releases",
                            str(rel_file),
                            "--repo-root",
                            str(ROOT),
                        ]
                    ),
                    0,
                )
            self.assertIn("build=false\n", gh_out.read_text(encoding="utf-8"))
            buf = io.StringIO()
            with mock.patch.dict(os.environ, {"GITHUB_OUTPUT": ""}), redirect_stdout(buf):
                self.assertEqual(
                    mod.main(
                        [
                            "plan",
                            "--amd64-version",
                            "20.3155.1",
                            "--arm64-version",
                            "20.3155.1",
                            "--releases",
                            str(rel_file),
                            "--repo-root",
                            str(ROOT),
                        ]
                    ),
                    0,
                )
            self.assertIn("tag=v20.3155.1\n", buf.getvalue())

        # 6) Resolve verifies real signed MockRepo (amd64+arm64) and fails closed on bad InRelease.
        import hashlib

        if __package__:
            from .support import cached_gpg_key
        else:
            from support import cached_gpg_key

        repo_tmp = tempfile.TemporaryDirectory()
        self.addCleanup(repo_tmp.cleanup)
        key = cached_gpg_key("auto-release-signer")
        repo = MockRepo(Path(repo_tmp.name), key)
        self.addCleanup(repo.close)

        def publish_dual(amd64_ver: str, arm64_ver: str, *, bad_inrelease: bool = False) -> None:
            sha_lines = []
            for arch, ver in (("amd64", amd64_ver), ("arm64", arm64_ver)):
                pkg_text = (
                    f"Package: claude-desktop\nVersion: {ver}\nArchitecture: {arch}\n"
                    f"Filename: pool/main/c/claude-desktop/claude-desktop_{ver}_{arch}.deb\n"
                    f"Size: 100\nSHA256: {'0' * 64}\n"
                ).encode()
                pdir = repo.root / f"dists/stable/main/binary-{arch}"
                pdir.mkdir(parents=True, exist_ok=True)
                (pdir / "Packages").write_bytes(pkg_text)
                (pdir / "Packages.gz").unlink(missing_ok=True)
                sha_lines.append(
                    f" {hashlib.sha256(pkg_text).hexdigest()} {len(pkg_text)} "
                    f"main/binary-{arch}/Packages\n"
                )
            release = (
                f"Origin: Mock\nSuite: stable\nValid-Until: {repo.valid_until}\nSHA256:\n"
                + "".join(sha_lines)
            )
            dists = repo.root / "dists/stable"
            raw = release.encode()
            (dists / "Release").write_bytes(raw)
            (dists / "Release.gpg").write_bytes(key.detach_sign(raw))
            signed = key.clearsign(release)
            if bad_inrelease:
                signed = signed.replace("Origin: Mock", "Origin: Evil")
            (dists / "InRelease").write_text(signed, encoding="utf-8")

        upstream = cli.Upstream(
            repo_url=repo.url,
            key_url=f"{repo.url}/key.asc",
            key_fingerprint=key.fingerprint,
            allow_insecure=True,
        )
        publish_dual("20.3155.1", "20.3155.1")
        self.assertEqual(mod.resolve_versions(cli, upstream), ("20.3155.1", "20.3155.1"))

        publish_dual("20.3155.2", "20.3155.1")
        with self.assertRaises(mod.ReleaseAutomationError):
            mod.resolve_versions(cli, upstream)

        # Bad InRelease must fail closed even when valid Release + Release.gpg exist beside it.
        publish_dual("20.3155.1", "20.3155.1", bad_inrelease=True)
        with self.assertRaises(cli.UpdateError):
            mod.resolve_versions(cli, upstream)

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
            hdr_file = Path(tmp) / "release-headers.txt"
            sum_file = Path(tmp) / "summary.md"
            out_file.write_text("ok\n~~~~~~\n```sh\nevil\n```\n", encoding="utf-8")
            hdr_file.write_text("suite: stable\n~~~~~~~\n", encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, "-c", py_match.group(1)],
                env={
                    **os.environ,
                    "SMOKE_OUTCOME": "success",
                    "SMOKE_ARCH": "arm64",
                    "SMOKE_OUTPUT": str(out_file),
                    "RELEASE_HEADERS": str(hdr_file),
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
            self.assertIn("### Verified Release headers", summary)
            self.assertIn("~~~~~~~~text\n", summary)

    def test_pages_workflow_and_build_site_script(self) -> None:
        import importlib.util

        wf = load(WORKFLOWS / "pages.yml")
        self.assertEqual(wf["permissions"], {})
        self.assertIn("workflow_dispatch", wf["on"])
        self.assertIn("workflow_run", wf["on"])
        self.assertEqual(wf["jobs"]["build"]["permissions"], {"contents": "read"})
        self.assertEqual(
            wf["jobs"]["deploy"]["permissions"], {"pages": "write", "id-token": "write"}
        )

        script = ROOT / ".github" / "scripts" / "build-site.py"
        spec = importlib.util.spec_from_file_location("build_site", script)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        # Release metadata parsing + fallback sanitization.
        self.assertEqual(
            mod.parse_release_metadata(
                {"tag_name": "v20.3155.1", "name": "Claude Desktop 20.3155.1"}
            ),
            ("v20.3155.1", "20.3155.1"),
        )
        self.assertEqual(
            mod.parse_release_metadata(
                {"tag_name": "v20.3155.1.2", "name": "Claude Desktop 20.3155.1 — revision 2"}
            ),
            ("v20.3155.1.2", "20.3155.1"),
        )
        self.assertEqual(
            mod.parse_release_metadata({"tag_name": "<script>", "name": "bad"}),
            ("latest", "latest"),
        )

        # Validation rejects invalid repos, non-HTTPS URLs, and symlink out_dir.
        with self.assertRaises(ValueError):
            mod._validate_repo("../evil")
        with self.assertRaises(ValueError):
            mod._validate_pages_url("http://example.com")
        with self.assertRaises(ValueError):
            mod._validate_pages_url("https://user:pass@example.com")

        # Redirect handler blocks HTTP downgrade and strips Authorization cross-origin.
        import urllib.request

        handler = mod._HttpsOnlyRedirectHandler()
        req = urllib.request.Request(
            "https://api.github.com/repos/a/b/releases/latest",
            headers={"Authorization": "Bearer secret-token"},
        )
        with self.assertRaises(ValueError):
            handler.redirect_request(req, None, 302, "Found", {}, "http://evil.example/x")
        cross = handler.redirect_request(req, None, 302, "Found", {}, "https://other.example/x")
        assert cross is not None
        self.assertNotIn("Authorization", cross.headers)

        # End-to-end build leaves zero unreplaced @TOKEN@ placeholders and copies assets.
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / "_site"
            output_html, tag, app_ver = mod.build_site(
                site_dir=ROOT / "site",
                out_dir=out_dir,
                repo="snaplyze/claude-desktop-fedora",
                pages_url="https://snaplyze.github.io/claude-desktop-fedora",
                release_tag="v20.3155.1",
                app_version="20.3155.1",
            )
            self.assertEqual((tag, app_ver), ("v20.3155.1", "20.3155.1"))
            rendered = output_html.read_text(encoding="utf-8")
            self.assertNotRegex(rendered, r"@[A-Z0-9_]+@")
            self.assertIn("v20.3155.1", rendered)
            self.assertIn("Claude Desktop 20.3155.1", rendered)
            # Keep hero install snippets compact enough to avoid desktop horizontal scrollbars.
            for snippet_id in ("cmd-release", "cmd-preview", "cmd-clone"):
                match = re.search(
                    rf'<code id="{snippet_id}">(.*?)</code>', rendered, re.DOTALL
                )
                self.assertIsNotNone(match, snippet_id)
                assert match is not None
                import html as html_mod

                snippet_lines = html_mod.unescape(match.group(1)).splitlines()
                for line in snippet_lines:
                    self.assertLessEqual(
                        len(line), 65, f"{snippet_id} line too wide ({len(line)}): {line!r}"
                    )
            self.assertTrue((out_dir / "styles.css").is_file())
            self.assertTrue((out_dir / "app.js").is_file())
            self.assertTrue((out_dir / "assets" / "favicon.svg").is_file())

            # Unknown placeholder fails closed.
            bad_site = Path(td) / "bad_site"
            bad_site.mkdir()
            (bad_site / "index.html.in").write_text("@UNKNOWN_TOKEN@", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "UNKNOWN_TOKEN"):
                mod.build_site(
                    site_dir=bad_site,
                    out_dir=Path(td) / "out2",
                    repo="snaplyze/claude-desktop-fedora",
                    pages_url="https://snaplyze.github.io/claude-desktop-fedora",
                    release_tag="v20.3155.1",
                    app_version="20.3155.1",
                )

            # Symlink output directory is refused.
            real_target = Path(td) / "real"
            real_target.mkdir()
            sym_out = Path(td) / "sym_out"
            sym_out.symlink_to(real_target)
            with self.assertRaisesRegex(ValueError, "symlink"):
                mod.build_site(
                    site_dir=ROOT / "site",
                    out_dir=sym_out,
                    repo="snaplyze/claude-desktop-fedora",
                    pages_url="https://snaplyze.github.io/claude-desktop-fedora",
                    release_tag="v20.3155.1",
                    app_version="20.3155.1",
                )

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
    if "--jq" in args and args[args.index("--jq") + 1] == ".isDraft":
        print("true" if rel.get("isDraft") else "false")
    else:
        print(json.dumps(rel))
    sys.exit(0)

if args[:3] == ["api", "-X", "DELETE"]:
    target_id = args[3].rsplit("/", 1)[-1]
    for tag_k, rel_v in list(state["releases"].items()):
        if str(rel_v.get("databaseId")) == target_id:
            state["releases"].pop(tag_k, None)
    state_file.write_text(json.dumps(state), encoding="utf-8")
    sys.exit(0)

def collect_assets(rest):
    out = []
    i = 0
    while i < len(rest):
        tok = rest[i]
        if tok in {"--title", "--notes-file", "--target"}:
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
    created = [{"name": Path(a).name, "state": "uploaded"} for a in assets]
    if state.get("create_starter"):
        created.append({"name": "stray.bin", "state": "starter"})
    elif state.get("create_drop_one"):
        created = created[:-1]
    state["releases"][tag] = {
        "databaseId": 4242,
        "isDraft": "--draft" in args,
        "assets": created,
    }
    state_file.write_text(json.dumps(state), encoding="utf-8")
    sys.exit(0)

if args[:2] == ["release", "edit"]:
    tag = args[2]
    rel = state["releases"][tag]
    if "--draft=false" in args:
        rel["isDraft"] = False
    state_file.write_text(json.dumps(state), encoding="utf-8")
    sys.exit(0)

sys.stderr.write(f"unexpected gh args: {args!r}\\n")
sys.exit(2)
"""

        def run_publish(tag: str, initial_state: dict[str, Any], *, is_latest: str = "true"):
            with tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp)
                dist = work / "dist"
                dist.mkdir()
                for name in ("claude-update", "install.sh", "uninstall.sh", "SHA256SUMS"):
                    (dist / name).write_text("dummy\n", encoding="utf-8")
                (dist / "RELEASE_NOTES.md").write_text("notes\n", encoding="utf-8")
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
                    "TITLE": f"Claude Desktop {tag.removeprefix('v')}",
                    "IS_LATEST": is_latest,
                    "TARGET_SHA": "a" * 40,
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

        # 1) Fresh publish passes --draft, --target, --notes-file, then promotes with --latest=true.
        proc, calls = run_publish("v20.3155.1", {"releases": {}}, is_latest="true")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(
            any(
                c[:2] == ["release", "create"]
                and "--target" in c
                and "--notes-file" in c
                for c in calls
            )
        )
        self.assertEqual(
            calls[-2],
            ["release", "edit", "v20.3155.1", "--draft=false", "--latest=true"],
        )

        # 2) Stale draft is deleted by numeric ID before recreating (Immutable releases safe).
        proc, calls = run_publish(
            "v20.3155.1",
            {
                "releases": {
                    "v20.3155.1": {"databaseId": 12345, "isDraft": True, "assets": all_assets[:2]}
                }
            },
            is_latest="true",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(
            ["api", "-X", "DELETE", "repos/snaplyze/claude-desktop-fedora/releases/12345"], calls
        )
        self.assertTrue(any(c[:2] == ["release", "create"] for c in calls))

        # 3) Draft with lingering starter asset or missing file after create must NOT be promoted.
        for bad_flag in ("create_starter", "create_drop_one"):
            proc, calls = run_publish(
                "v20.3155.1", {"releases": {}, bad_flag: True}, is_latest="true"
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("unexpected assets", proc.stderr.lower())
            self.assertFalse(any("--draft=false" in c for c in calls))

        # 4) Backport passes --latest=false.
        proc, calls = run_publish("v19.9903.1", {"releases": {}}, is_latest="false")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(
            calls[-2],
            ["release", "edit", "v19.9903.1", "--draft=false", "--latest=false"],
        )

        # 5) Transient gh release view error aborts without deleting or creating.
        proc, calls = run_publish(
            "v20.3155.1", {"releases": {}, "view_error": "HTTP 502: Bad Gateway"}
        )
        self.assertEqual(proc.returncode, 1)
        self.assertFalse(any(c[:2] in (["release", "create"], ["api", "-X"]) for c in calls))

        # 6) Already-published release with all 4 uploaded assets -> no-op exit 0.
        proc, calls = run_publish(
            "v20.3155.1",
            {"releases": {"v20.3155.1": {"databaseId": 99, "isDraft": False, "assets": all_assets}}},
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual([c[:2] for c in calls], [["release", "view"]])

        # 7) Published release with missing or non-uploaded asset -> fails loudly.
        for bad_assets in (
            all_assets[:2],
            [*all_assets, {"name": "stray.bin", "state": "starter"}],
        ):
            proc, _ = run_publish(
                "v20.3155.1",
                {
                    "releases": {
                        "v20.3155.1": {"databaseId": 99, "isDraft": False, "assets": bad_assets}
                    }
                },
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("unexpected assets", proc.stderr.lower())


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
