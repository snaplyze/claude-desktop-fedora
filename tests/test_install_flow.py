"""End-to-end tests of install, update, check, uninstall and friends on a mock signed repo."""

from __future__ import annotations

import json
import os
import subprocess
import tarfile
import unittest
from pathlib import Path
from unittest import mock

if __package__:
    from .support import (
        CLI_PATH,
        CliTestCase,
        GpgKey,
        ar_archive,
        build_data_tar,
        cli,
        default_files,
    )
else:
    from support import (
        CLI_PATH,
        CliTestCase,
        GpgKey,
        ar_archive,
        build_data_tar,
        cli,
        default_files,
    )


class InstallTests(CliTestCase):
    def test_fresh_install(self) -> None:
        self.repo.publish("1.0.0")
        self.assertEqual(self.main("install"), 0, self.err.getvalue())
        p = self.paths

        self.assertEqual(cli.installed_version(p), "1.0.0")
        self.assertTrue(p.current.is_symlink())
        self.assertEqual(os.readlink(p.current), "versions/1.0.0")
        self.assertEqual((p.current / "version.txt").read_text(), "1.0.0")
        self.assertTrue(os.access(p.current / "claude-desktop", os.X_OK))

        launcher = p.launcher.read_text()
        self.assertIn(str(p.current / "claude-desktop"), launcher)
        self.assertTrue(os.access(p.launcher, os.X_OK))
        self.assertTrue(os.access(p.shim_dir / "xdg-open", os.X_OK))

        desktop = p.desktop_file.read_text()
        self.assertIn(f"Exec={p.launcher} %u", desktop)
        self.assertIn("MimeType=x-scheme-handler/claude;", desktop)
        self.assertTrue((p.icons_dir / "256x256/apps/claude-desktop.png").is_file())
        self.assertTrue((p.mime_dir / "packages/com.anthropic.Claude.xml").is_file())
        self.assertTrue(p.search_ini.is_file())
        # The search provider must point at our install, not at /usr.
        self.assertIn(f"Exec={p.current}/search-provider", p.search_service.read_text())
        # The CLI itself is installed for the timer to call.
        self.assertTrue(os.access(p.cli, os.X_OK))
        # Nothing from outside the wanted paths is installed.
        self.assertFalse((p.app_root / "usr").exists())
        self.assertEqual(list(p.app_root.glob(".staging-*")), [])

    def test_install_writes_manifest_of_outside_files(self) -> None:
        self.repo.publish("1.0.0")
        self.main("install")
        manifest = json.loads(self.paths.manifest.read_text())
        self.assertEqual(manifest["version"], "1.0.0")
        files = set(manifest["files"])
        self.assertIn(str(self.paths.desktop_file), files)
        self.assertIn(str(self.paths.launcher), files)
        self.assertIn(str(self.paths.search_service), files)
        for f in files:
            self.assertTrue(Path(f).exists(), f)

    def test_timer_is_enabled_on_first_install_only(self) -> None:
        self.repo.publish("1.0.0")
        self.main("install")
        self.assertTrue(
            self.tools.ran("systemctl", "--user", "enable", "--now", "claude-update.timer")
        )
        service = (self.paths.unit_dir / "claude-update.service").read_text()
        self.assertIn(f"ExecStart={self.paths.cli} background-check", service)
        self.assertIn("SuccessExitStatus=75", service)
        timer = (self.paths.unit_dir / "claude-update.timer").read_text()
        self.assertIn("OnCalendar=daily", timer)
        self.assertIn("Persistent=true", timer)

        self.tools.calls.clear()
        self.repo.publish("1.1.0")
        self.main("update")
        self.assertFalse(self.tools.ran("systemctl", "--user", "enable"))

    def test_no_timer_flag(self) -> None:
        self.repo.publish("1.0.0")
        self.main("install", "--no-timer")
        self.assertFalse(self.tools.ran("systemctl", "--user", "enable"))
        self.assertFalse((self.paths.unit_dir / "claude-update.timer").exists())

    def test_second_install_is_a_noop(self) -> None:
        self.repo.publish("1.0.0")
        self.main("install")
        before = self.paths.manifest.read_text()
        self.out.truncate(0)
        self.out.seek(0)
        self.assertEqual(self.main("install"), 0)
        self.assertIn("already up to date", self.out.getvalue())
        self.assertEqual(self.paths.manifest.read_text(), before)

    def test_upgrade_keeps_previous_and_prunes_older(self) -> None:
        for version in ("1.0.0", "1.1.0", "1.2.0"):
            self.repo.publish(version)
            self.assertEqual(self.main("update" if version != "1.0.0" else "install"), 0)
        versions = sorted(c.name for c in self.paths.versions_dir.iterdir())
        self.assertEqual(versions, ["1.1.0", "1.2.0"])
        self.assertEqual(os.readlink(self.paths.current), "versions/1.2.0")
        self.assertEqual(cli.installed_version(self.paths), "1.2.0")

    def test_update_needs_an_install(self) -> None:
        self.repo.publish("1.0.0")
        self.assertEqual(self.main("update"), 1)
        self.assertIn("not installed", self.err.getvalue())

    def test_downgrade_is_refused_unless_forced(self) -> None:
        self.repo.publish("2.0.0")
        self.main("install")
        self.repo.entries.clear()
        self.repo.publish("1.5.0")
        self.assertEqual(self.main("update"), 1)
        self.assertIn("older than the installed", self.err.getvalue())
        self.assertEqual(cli.installed_version(self.paths), "2.0.0")
        self.assertEqual(self.main("install", "--force"), 0)
        self.assertEqual(cli.installed_version(self.paths), "1.5.0")

    def test_force_reinstalls_same_version(self) -> None:
        self.repo.publish("1.0.0")
        self.main("install")
        (self.paths.current / "version.txt").write_text("damaged")
        self.assertEqual(self.main("install", "--force"), 0)
        self.assertEqual((self.paths.current / "version.txt").read_text(), "1.0.0")
        self.assertEqual([c.name for c in self.paths.versions_dir.iterdir()], ["1.0.0"])

    def test_force_reinstall_keeps_previous_version_dir(self) -> None:
        self.repo.publish("1.0.0")
        self.main("install")
        self.repo.publish("1.1.0")
        self.main("update")
        self.assertEqual(self.main("install", "--force"), 0)
        versions = sorted(c.name for c in self.paths.versions_dir.iterdir())
        self.assertEqual(versions, ["1.0.0", "1.1.0"])
        manifest = json.loads(self.paths.manifest.read_text())
        self.assertEqual(manifest["previous_dir"], "1.0.0")

    def test_prune_never_removes_a_running_version_dir(self) -> None:
        for version in ("1.0.0", "1.1.0"):
            self.repo.publish(version)
            self.main("update" if version != "1.0.0" else "install")
        self.repo.publish("1.2.0")
        with mock.patch.object(cli, "running_version_dirs", return_value={"1.0.0"}):
            self.assertEqual(self.main("update"), 0)
        versions = sorted(c.name for c in self.paths.versions_dir.iterdir())
        self.assertEqual(versions, ["1.0.0", "1.1.0", "1.2.0"])

    def test_dry_run_changes_nothing(self) -> None:
        self.repo.publish("1.0.0")
        self.assertEqual(self.main("install", "--dry-run"), 0)
        self.assertIn("would install Claude Desktop 1.0.0", self.out.getvalue())
        self.assertFalse(self.paths.app_root.exists())
        self.assertFalse(self.paths.launcher.exists())

    def test_refuses_to_run_as_root(self) -> None:
        self.repo.publish("1.0.0")
        with mock.patch.object(cli.os, "geteuid", return_value=0):
            self.assertEqual(self.main("install"), 1)
        self.assertIn("not as root", self.err.getvalue())

    def test_failed_install_keeps_the_old_one(self) -> None:
        self.repo.publish("1.0.0")
        self.main("install")
        self.repo.publish("1.1.0", files={"usr/lib/claude-desktop/readme": b"no executable"})
        self.assertEqual(self.main("update"), 1)
        self.assertIn("layout changed", self.err.getvalue())
        self.assertEqual(cli.installed_version(self.paths), "1.0.0")
        self.assertEqual((self.paths.current / "version.txt").read_text(), "1.0.0")
        self.assertEqual(list(self.paths.app_root.glob(".staging-*")), [])

    def test_dangerous_archive_member_aborts_install(self) -> None:
        self.repo.publish(
            "1.0.0", files={**default_files("1.0.0"), "usr/lib/claude-desktop/../../../x": b"x"}
        )
        self.assertEqual(self.main("install"), 1)
        self.assertIn("unsafe path", self.err.getvalue())
        self.assertFalse(self.paths.launcher.exists())


class VerificationTests(CliTestCase):
    """Every link of the trust chain has to be enforced."""

    def assertRejected(self, message: str) -> None:
        self.assertEqual(self.main("install"), 1, self.out.getvalue())
        self.assertIn(message, self.err.getvalue())
        self.assertFalse(self.paths.launcher.exists())
        self.assertIsNone(cli.installed_version(self.paths))

    def test_index_signed_by_another_key(self) -> None:
        self.repo.publish("1.0.0")
        other = GpgKey(self.tmp, "mallory")
        self.addCleanup(other.close)
        self.repo.signer = other
        self.repo.write_index()
        self.assertRejected("InRelease")

    def test_key_with_unexpected_fingerprint(self) -> None:
        self.repo.publish("1.0.0")
        upstream = self.repo.upstream(key_fingerprint="0" * 40)
        self.assertEqual(self.main("install", upstream=upstream), 1)
        self.assertIn("fingerprint", self.err.getvalue())

    def test_swapped_key_file(self) -> None:
        # An attacker who controls the key URL and signs with their own key.
        self.repo.publish("1.0.0")
        other = GpgKey(self.tmp, "mallory")
        self.addCleanup(other.close)
        self.repo.signer = other
        (self.repo.root / "key.asc").write_text(other.armored)
        self.repo.write_index()
        self.assertRejected("fingerprint")

    def test_second_key_in_key_file(self) -> None:
        # key.asc carries the pinned key *and* the attacker's key. gpg happily
        # verifies a signature by the second one, so only the pinned-primary
        # check stops this.
        self.repo.publish("1.0.0")
        other = GpgKey(self.tmp, "mallory")
        self.addCleanup(other.close)
        (self.repo.root / "key.asc").write_text(self.key.armored + other.armored)
        self.repo.signer = other
        self.repo.write_index()
        self.assertRejected("not signed by Anthropic's key")

    def test_tampered_signed_text(self) -> None:
        self.repo.publish("1.0.0")
        path = self.repo.root / "dists/stable/InRelease"
        path.write_text(path.read_text().replace("Mock", "Evil"))
        self.assertRejected("InRelease")

    def test_expired_index(self) -> None:
        self.repo.valid_until = "Mon, 01 Jan 2024 00:00:00 UTC"
        self.repo.publish("1.0.0")
        self.assertRejected("expired")

    def test_packages_index_checksum(self) -> None:
        self.repo.publish("1.0.0", tamper_packages=True)
        self.assertRejected("Packages index checksum mismatch")

    def test_deb_checksum(self) -> None:
        self.repo.publish("1.0.0", tamper_deb=True)
        self.assertRejected("package checksum mismatch")

    def test_truncated_deb(self) -> None:
        self.repo.publish("1.0.0")
        deb = next((self.repo.root / "pool").rglob("*.deb"))
        deb.write_bytes(deb.read_bytes()[:-10])
        self.assertRejected("expected")

    def test_missing_gpg_is_reported(self) -> None:
        self.repo.publish("1.0.0")
        real = self.tools.real

        def no_gpg(args, **kw):
            if args[0] == "gpg":
                return subprocess.CompletedProcess(args, 127, "", "gpg: not found")
            return real(args, **kw)

        with mock.patch.object(self.tools, "real", no_gpg):
            self.assertRejected("gpg is required")

    def test_detached_release_and_sig_install(self) -> None:
        self.repo.detached_release = True
        self.repo.publish("18.35363.2")
        self.assertFalse((self.repo.root / "dists/stable/InRelease").exists())
        self.assertEqual(self.main("install"), 0, self.err.getvalue())
        self.assertEqual(cli.installed_version(self.paths), "18.35363.2")

    def test_detached_tampered_release_is_rejected(self) -> None:
        self.repo.detached_release = True
        self.repo.publish("1.0.0")
        path = self.repo.root / "dists/stable/Release"
        path.write_text(path.read_text().replace("Mock", "Evil"))
        self.assertRejected("Release.gpg")

    def test_detached_signed_by_another_key_is_rejected(self) -> None:
        self.repo.detached_release = True
        self.repo.publish("1.0.0")
        other = GpgKey(self.tmp, "mallory")
        self.addCleanup(other.close)
        self.repo.signer = other
        self.repo.write_index()
        self.assertRejected("Release.gpg")

    def test_detached_second_key_in_key_file_is_rejected(self) -> None:
        self.repo.detached_release = True
        self.repo.publish("1.0.0")
        other = GpgKey(self.tmp, "mallory")
        self.addCleanup(other.close)
        (self.repo.root / "key.asc").write_text(self.key.armored + other.armored)
        self.repo.signer = other
        self.repo.write_index()
        self.assertRejected("not signed by Anthropic's key")

    def test_detached_clearsigned_blob_as_sig_is_rejected(self) -> None:
        # Release.gpg must be a detached signature over Release, not a
        # clearsigned blob carrying unrelated text.
        self.repo.detached_release = True
        self.repo.publish("1.0.0")
        (self.repo.root / "dists/stable/Release.gpg").write_text(
            self.key.clearsign("Valid-Until: Fri, 01 Jan 2100 00:00:00 UTC\n")
        )
        self.assertRejected("Release.gpg")

    def test_detached_expired_index_is_rejected(self) -> None:
        self.repo.detached_release = True
        self.repo.valid_until = "Mon, 01 Jan 2024 00:00:00 UTC"
        self.repo.publish("1.0.0")
        self.assertRejected("expired")

    def test_bad_inrelease_does_not_fall_back_to_detached(self) -> None:
        # Even if a valid Release + Release.gpg sit alongside a tampered
        # InRelease, a non-404 InRelease failure must abort immediately.
        self.repo.detached_release = True
        self.repo.publish("1.0.0")
        inrelease = self.repo.root / "dists/stable/InRelease"
        inrelease.write_text("tampered inline release\n")
        self.assertRejected("InRelease")


class CheckAndStatusTests(CliTestCase):
    def test_check_exit_codes(self) -> None:
        self.repo.publish("1.0.0")
        self.main("install")
        self.assertEqual(self.main("check"), 0)
        self.repo.publish("1.1.0")
        self.assertEqual(self.main("check"), cli.EXIT_UPDATE_AVAILABLE)
        self.assertIn("update is available", self.out.getvalue())

    def test_check_when_not_installed(self) -> None:
        self.repo.publish("1.0.0")
        self.assertEqual(self.main("check"), 0)
        self.assertIn("not installed", self.out.getvalue())

    def test_network_failure_has_a_distinct_exit_status(self) -> None:
        self.repo.close()
        self.assertEqual(self.main("check"), cli.EXIT_TEMPFAIL)

    def test_status(self) -> None:
        self.repo.publish("1.0.0")
        self.main("install")
        self.out.truncate(0)
        self.out.seek(0)
        self.assertEqual(self.main("status"), 0)
        text = self.out.getvalue()
        self.assertIn("Claude Desktop: 1.0.0", text)
        self.assertIn("Background checks: on (notify only)", text)

    def test_check_json_not_installed_current_and_update_available(self) -> None:
        self.repo.publish("1.0.0")
        self.assertEqual(self.main("check", "--json"), 0, self.err.getvalue())
        data = json.loads(self.out.getvalue())
        self.assertEqual(data["installed"], None)
        self.assertEqual(data["latest"], "1.0.0")
        self.assertIs(data["update_available"], False)
        self.assertEqual(data["arch"], cli.deb_arch())
        self.assertIsInstance(data["size"], int)
        self.assertGreater(data["size"], 0)

        self.main("install")
        self.out.truncate(0)
        self.out.seek(0)
        self.assertEqual(self.main("check", "--json"), 0)
        data = json.loads(self.out.getvalue())
        self.assertEqual(data["installed"], "1.0.0")
        self.assertEqual(data["latest"], "1.0.0")
        self.assertIs(data["update_available"], False)

        self.repo.publish("1.1.0")
        self.out.truncate(0)
        self.out.seek(0)
        self.assertEqual(self.main("check", "--json"), cli.EXIT_UPDATE_AVAILABLE)
        data = json.loads(self.out.getvalue())
        self.assertEqual(data["installed"], "1.0.0")
        self.assertEqual(data["latest"], "1.1.0")
        self.assertIs(data["update_available"], True)

    def test_status_json_installed_and_not_installed(self) -> None:
        self.tools.timer_active = False
        self.assertEqual(self.main("status", "--json"), 0)
        data = json.loads(self.out.getvalue())
        self.assertEqual(
            data,
            {
                "cli_version": cli.VERSION,
                "installed": None,
                "app_path": None,
                "launcher": None,
                "running_pids": [],
                "timer_active": False,
                "auto_update": False,
                "timer_configured": True,
            },
        )

        self.tools.timer_active = True
        self.repo.publish("1.0.0")
        self.main("install")
        self.main("config", "--auto-update", "on")
        self.out.truncate(0)
        self.out.seek(0)
        with mock.patch.object(cli, "running_pids", return_value=[42, 99]):
            self.assertEqual(self.main("status", "--json"), 0)
        data = json.loads(self.out.getvalue())
        self.assertEqual(
            data,
            {
                "cli_version": cli.VERSION,
                "installed": "1.0.0",
                "app_path": str(self.paths.current.resolve()),
                "launcher": str(self.paths.launcher),
                "running_pids": [42, 99],
                "timer_active": True,
                "auto_update": True,
                "timer_configured": True,
            },
        )

    def test_verify_upstream_with_download(self) -> None:
        self.repo.publish("1.0.0")
        self.assertEqual(self.main("verify-upstream", "--download"), 0, self.err.getvalue())
        text = self.out.getvalue()
        self.assertIn("signed index ok: claude-desktop 1.0.0", text)
        self.assertIn("package layout ok", text)
        self.assertIn("GNOME search provider: present", text)
        self.assertFalse(self.paths.launcher.exists())


class BackgroundCheckTests(CliTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.repo.publish("1.0.0")
        self.main("install")
        self.repo.publish("1.1.0")
        self.tools.calls.clear()

    def notifications(self) -> list[list[str]]:
        return [c for c in self.tools.calls if c[0] == "notify-send"]

    def transient_notifies(self) -> list[list[str]]:
        return [c for c in self.tools.calls if c[0] == "systemd-run"]

    def test_notifies_once_per_version(self) -> None:
        with mock.patch.object(cli, "have", return_value=True):
            self.assertEqual(self.main("background-check"), 0)
            self.assertEqual(len(self.transient_notifies()), 1)
            self.assertEqual(self.transient_notifies()[0][-2:], ["_notify-wait", "1.1.0"])
            self.assertEqual(cli.installed_version(self.paths), "1.0.0")
            self.main("background-check")
            self.assertEqual(len(self.transient_notifies()), 1)
            self.repo.publish("1.2.0")
            self.main("background-check")
            self.assertEqual(len(self.transient_notifies()), 2)
            self.assertEqual(self.transient_notifies()[1][-2:], ["_notify-wait", "1.2.0"])

    def test_missing_notification_daemon_skips_notify_and_marker(self) -> None:
        self.tools.notify_daemon = False
        with mock.patch.object(cli, "have", return_value=True):
            self.assertEqual(self.main("background-check"), 0)
        self.assertEqual(self.transient_notifies(), [])
        self.assertEqual(self.notifications(), [])
        self.assertFalse((self.paths.state_dir / "notified").exists())

    def test_missing_notify_send_skips_notify_and_marker(self) -> None:
        with mock.patch.object(cli, "have", side_effect=lambda tool: tool != "notify-send"):
            self.assertEqual(self.main("background-check"), 0)
        self.assertEqual(self.transient_notifies(), [])
        self.assertEqual(self.notifications(), [])
        self.assertFalse((self.paths.state_dir / "notified").exists())

    def test_fallback_to_nonblocking_notify_without_systemd_run(self) -> None:
        with mock.patch.object(cli, "have", side_effect=lambda tool: tool != "systemd-run"):
            self.assertEqual(self.main("background-check"), 0)
        self.assertEqual(self.transient_notifies(), [])
        self.assertEqual(len(self.notifications()), 1)
        self.assertNotIn("-A", self.notifications()[0])
        self.assertIn("1.1.0", self.notifications()[0][-2])
        self.assertEqual((self.paths.state_dir / "notified").read_text().strip(), "1.1.0")

    def test_fallback_to_nonblocking_notify_when_systemd_run_fails(self) -> None:
        self.tools.systemd_run_ok = False
        with mock.patch.object(cli, "have", return_value=True):
            self.assertEqual(self.main("background-check"), 0)
        self.assertEqual(len(self.notifications()), 1)
        self.assertNotIn("-A", self.notifications()[0])

    def test_notify_wait_runs_update_on_action_and_notifies_result(self) -> None:
        self.tools.notify_stdout = "update\n"
        with mock.patch.object(cli, "have", return_value=True):
            self.assertEqual(self.main("_notify-wait", "1.1.0"), 0, self.err.getvalue())
        self.assertEqual(cli.installed_version(self.paths), "1.1.0")
        notifies = self.notifications()
        self.assertEqual(len(notifies), 2)
        self.assertIn("-A", notifies[0])
        self.assertIn("update=Update", notifies[0])
        self.assertIn("updated to 1.1.0", notifies[1][-2])

    def test_notify_wait_does_nothing_when_dismissed_or_timed_out(self) -> None:
        self.tools.notify_stdout = ""
        with mock.patch.object(cli, "have", return_value=True):
            self.assertEqual(self.main("_notify-wait", "1.1.0"), 0)
        self.assertEqual(cli.installed_version(self.paths), "1.0.0")
        self.assertEqual(len(self.notifications()), 1)

        self.tools.calls.clear()
        self.tools.notify_returncode = 124
        with mock.patch.object(cli, "have", return_value=True):
            self.assertEqual(self.main("_notify-wait", "1.1.0"), 0)
        self.assertEqual(cli.installed_version(self.paths), "1.0.0")

    def test_notify_wait_reports_failure_notification(self) -> None:
        self.tools.notify_stdout = "update\n"
        self.repo.close()
        with mock.patch.object(cli, "have", return_value=True):
            rc = self.main("_notify-wait", "1.1.0")
        self.assertEqual(rc, cli.EXIT_TEMPFAIL)
        self.assertIn("update failed", self.notifications()[-1][-2])

    def test_auto_update_installs(self) -> None:
        with mock.patch.object(cli, "have", return_value=True):
            self.assertEqual(self.main("config", "--auto-update", "on"), 0)
            self.assertEqual(self.main("background-check"), 0, self.err.getvalue())
        self.assertEqual(cli.installed_version(self.paths), "1.1.0")
        self.assertIn("updated to 1.1.0", self.notifications()[0][-2])

    def test_nothing_to_do_when_current(self) -> None:
        self.main("install")  # no-op
        self.repo.entries.pop()
        self.repo.write_index()
        self.assertEqual(self.main("background-check"), 0)
        self.assertEqual(self.notifications(), [])

    def test_not_installed_is_quiet(self) -> None:
        self.main("uninstall", "-y")
        self.tools.calls.clear()
        self.assertEqual(self.main("background-check"), 0)
        self.assertEqual(self.notifications(), [])

    def test_network_failure_does_not_fail_the_unit(self) -> None:
        self.repo.close()
        self.assertEqual(self.main("background-check"), cli.EXIT_TEMPFAIL)


class UninstallTests(CliTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.repo.publish("1.0.0")
        self.main("install")
        self.user_data = self.paths.config_home / "Claude"
        self.user_data.mkdir(parents=True)
        (self.user_data / "chat.json").write_text("{}")
        self.unrelated = self.paths.applications_dir / "other.desktop"
        self.unrelated.write_text("[Desktop Entry]\n")

    def test_uninstall_removes_only_what_we_installed(self) -> None:
        manifest = json.loads(self.paths.manifest.read_text())
        self.assertEqual(self.main("uninstall", "-y"), 0, self.err.getvalue())
        for f in manifest["files"]:
            self.assertFalse(Path(f).exists(), f)
        self.assertFalse(self.paths.app_root.exists())
        self.assertFalse(self.paths.config_dir.exists())
        self.assertTrue((self.user_data / "chat.json").exists())
        self.assertTrue(self.unrelated.exists())
        self.assertTrue(
            self.tools.ran("systemctl", "--user", "disable", "--now", "claude-update.timer")
        )
        self.assertTrue(self.paths.cli.exists())

    def test_uninstall_self(self) -> None:
        self.assertEqual(self.main("uninstall", "-y", "--self"), 0)
        self.assertFalse(self.paths.cli.exists())

    def test_purge_is_an_alias_for_self(self) -> None:
        self.assertEqual(self.main("uninstall", "-y", "--purge"), 0)
        self.assertFalse(self.paths.cli.exists())

    def test_refuses_while_running(self) -> None:
        with mock.patch.object(cli, "running_pids", return_value=[123]):
            self.assertEqual(self.main("uninstall", "-y"), 1)
        self.assertIn("is running", self.err.getvalue())
        self.assertTrue(self.paths.app_root.exists())

    def test_dry_run(self) -> None:
        self.assertEqual(self.main("uninstall", "--dry-run"), 0)
        self.assertTrue(self.paths.app_root.exists())

    def test_manifest_paths_outside_home_are_never_removed(self) -> None:
        victim = self.tmp / "outside.txt"
        victim.write_text("keep me")
        manifest = json.loads(self.paths.manifest.read_text())
        manifest["files"].append(str(victim))
        self.paths.manifest.write_text(json.dumps(manifest))
        self.main("uninstall", "-y")
        self.assertTrue(victim.exists())

    def test_without_a_tty_a_prompt_is_an_error(self) -> None:
        with mock.patch.object(cli.sys, "stdin") as stdin:
            stdin.isatty.return_value = False
            self.assertEqual(self.main("uninstall"), 1)
        self.assertIn("pass -y", self.err.getvalue())

    def test_uninstall_when_not_installed(self) -> None:
        self.main("uninstall", "-y")
        self.assertEqual(self.main("uninstall", "-y"), 0)
        self.assertIn("not installed", self.out.getvalue())


class TimerAndConfigTests(CliTestCase):
    def test_timer_disable_and_enable(self) -> None:
        self.assertEqual(self.main("timer", "enable"), 0)
        self.assertTrue((self.paths.unit_dir / "claude-update.timer").exists())
        self.assertEqual(self.main("timer", "disable"), 0)
        self.assertFalse((self.paths.unit_dir / "claude-update.timer").exists())
        self.assertFalse(cli.load_config(self.paths)["timer"])

    def test_disabled_timer_is_not_reenabled_by_install(self) -> None:
        self.main("timer", "disable")
        self.repo.publish("1.0.0")
        self.main("install")
        self.assertFalse(self.tools.ran("systemctl", "--user", "enable"))

    def test_config_roundtrip_and_garbage(self) -> None:
        self.assertEqual(self.main("config"), 0)
        self.assertIn("auto-update: off", self.out.getvalue())
        self.main("config", "--auto-update", "on")
        self.assertTrue(cli.load_config(self.paths)["auto_update"])
        self.paths.config_file.write_text('{"auto_update": "yes", "timer": 5}')
        self.assertEqual(cli.load_config(self.paths), cli.DEFAULT_CONFIG)
        self.paths.config_file.write_text("not json")
        self.assertEqual(cli.load_config(self.paths), cli.DEFAULT_CONFIG)


class CoworkTests(CliTestCase):
    def test_atomic_prints_instructions_and_runs_nothing(self) -> None:
        with (
            mock.patch.object(cli, "is_atomic", return_value=True),
            mock.patch.object(cli.platform, "machine", return_value="x86_64"),
            mock.patch.object(cli.Path, "exists", return_value=True),
            mock.patch.object(cli.subprocess, "run") as run,
        ):
            self.assertEqual(self.main("cowork"), 0)
        run.assert_not_called()
        text = self.out.getvalue()
        self.assertIn("rpm-ostree install qemu-system-x86-core edk2-ovmf virtiofsd", text)
        self.assertIn("reboot", text)

    def test_dry_run_on_classic_fedora(self) -> None:
        with (
            mock.patch.object(cli, "is_atomic", return_value=False),
            mock.patch.object(cli.platform, "machine", return_value="x86_64"),
            mock.patch.object(cli.Path, "exists", return_value=True),
            mock.patch.object(cli.subprocess, "run") as run,
        ):
            self.assertEqual(self.main("cowork", "--dry-run"), 0)
        run.assert_not_called()
        self.assertIn(
            "sudo dnf install -y qemu-system-x86-core edk2-ovmf virtiofsd", self.out.getvalue()
        )

    def test_needs_x86_64(self) -> None:
        with mock.patch.object(cli.platform, "machine", return_value="aarch64"):
            self.assertEqual(self.main("cowork", "--dry-run"), 1)

    def test_cowork_resolves_username_when_user_env_is_unset(self) -> None:
        env = {k: v for k, v in os.environ.items() if k != "USER"}
        with (
            mock.patch.dict(os.environ, env, clear=True),
            mock.patch.object(cli, "is_atomic", return_value=True),
            mock.patch.object(cli.platform, "machine", return_value="x86_64"),
            mock.patch.object(cli.Path, "exists", return_value=True),
        ):
            self.assertEqual(self.main("cowork"), 0)
        text = self.out.getvalue()
        self.assertNotIn("'$USER'", text)
        self.assertIn("sudo usermod -aG kvm ", text)


class SelfUpdateTests(CliTestCase):
    def serve_release(self, source: str, *, sums_ok: bool = True) -> dict[str, str]:
        import hashlib

        (self.repo.root / "claude-update").write_text(source)
        digest = hashlib.sha256(source.encode()).hexdigest() if sums_ok else "0" * 64
        (self.repo.root / "SHA256SUMS").write_text(f"{digest}  claude-update\n")
        return {"CLAUDE_UPDATE_RELEASE_BASE_URL": self.repo.url}

    def test_updates_installed_cli(self) -> None:
        new = CLI_PATH.read_text().replace('VERSION = "0.1.0"', 'VERSION = "9.9.9"')
        env = self.serve_release(new)
        with mock.patch.dict(os.environ, env):
            self.assertEqual(self.main("self-update"), 0, self.err.getvalue())
        self.assertIn('VERSION = "9.9.9"', self.paths.cli.read_text())
        self.assertTrue(os.access(self.paths.cli, os.X_OK))
        self.assertIn("9.9.9", self.out.getvalue())

    def test_checksum_mismatch(self) -> None:
        env = self.serve_release(CLI_PATH.read_text(), sums_ok=False)
        with mock.patch.dict(os.environ, env):
            self.assertEqual(self.main("self-update"), 1)
        self.assertIn("checksum mismatch", self.err.getvalue())
        self.assertFalse(self.paths.cli.exists())

    def test_syntax_error_is_rejected(self) -> None:
        env = self.serve_release("def broken(:\n")
        with mock.patch.dict(os.environ, env):
            self.assertEqual(self.main("self-update"), 1)
        self.assertIn("does not parse", self.err.getvalue())

    def test_invalid_repo_name(self) -> None:
        for repo in ("nope", "../x", "a/..", "a/b/c"):
            with (
                self.subTest(repo=repo),
                mock.patch.dict(os.environ, {"CLAUDE_UPDATE_RELEASE_REPO": repo}),
            ):
                self.assertEqual(self.main("self-update"), 1)


class DoctorTests(CliTestCase):
    def test_doctor_reports_without_crashing(self) -> None:
        self.repo.publish("1.0.0")
        self.main("install")
        self.out.truncate(0)
        self.out.seek(0)
        self.assertEqual(self.main("doctor"), 0)
        text = self.out.getvalue()
        self.assertIn("ok    installed: 1.0.0", text)
        self.assertIn("Cowork", text)

    def test_doctor_before_install(self) -> None:
        self.assertEqual(self.main("doctor"), 0)
        self.assertIn("warn  not installed", self.out.getvalue())


class ArchiveFormatTests(CliTestCase):
    def test_gzip_data_archive(self) -> None:
        # Not every Debian package uses xz.
        import gzip

        data = build_data_tar(default_files("1.0.0"))
        deb = ar_archive([("debian-binary", b"2.0\n"), ("data.tar.gz", gzip.compress(data))])
        tmp = self.tmp / "p.deb"
        tmp.write_bytes(deb)
        member = cli.extract_ar_data_member(tmp, self.tmp)
        self.assertEqual(member.name, "data.tar.gz")
        with tarfile.open(member) as tf:
            self.assertIn("./usr/lib/claude-desktop/claude-desktop", tf.getnames())


if __name__ == "__main__":
    unittest.main()
