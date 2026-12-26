"""End-to-end tests of install, update, check, uninstall and friends on a mock signed repo."""

from __future__ import annotations

import contextlib
import json
import os
import subprocess
import unittest
from pathlib import Path
from unittest import mock

if __package__:
    from .support import (
        CLI_PATH,
        CliBaseTestCase,
        MockRepo,
        RepoTestCase,
        cached_gpg_key,
        cli,
        default_files,
    )
else:
    from support import (
        CLI_PATH,
        CliBaseTestCase,
        MockRepo,
        RepoTestCase,
        cached_gpg_key,
        cli,
        default_files,
    )


class InstallTests(RepoTestCase):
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
        self.assertIn("TimeoutStartSec=30m", service)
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
        self.assertFalse(cli.load_config(self.paths)["timer"])
        self.out.truncate(0)
        self.out.seek(0)
        self.assertEqual(self.main("status", "--json"), 0)
        self.assertIs(json.loads(self.out.getvalue())["timer_configured"], False)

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
        self.assertFalse(self.paths.state_dir.exists())

    def test_running_detection_canonicalizes_symlinked_home(self) -> None:
        real_home = self.tmp / "var-home"
        real_home.mkdir()
        home_link = self.tmp / "home-link"
        os.symlink(real_home, home_link)
        paths = cli.Paths(
            home=home_link,
            data_home=home_link / ".local/share",
            config_home=home_link / ".config",
            state_home=home_link / ".local/state",
        )
        ver_dir = real_home / ".local/share/claude-desktop-fedora/versions/1.0.0"
        ver_dir.mkdir(parents=True)
        canon_exe = str((ver_dir / "claude-desktop").resolve())
        real_readlink = os.readlink

        def fake_readlink(path, *args, **kwargs):
            if str(path) == "/proc/4242/exe":
                return canon_exe
            return real_readlink(path, *args, **kwargs)

        with (
            mock.patch.object(cli.os, "listdir", return_value=["4242", "self"]),
            mock.patch.object(cli.os, "readlink", side_effect=fake_readlink),
        ):
            self.assertEqual(cli.running_pids(paths), [4242])
            self.assertEqual(cli.running_version_dirs(paths), {"1.0.0"})

    def test_activate_rolls_back_on_rename_and_integration_failure(self) -> None:
        self.repo.publish("1.0.0")
        self.assertEqual(self.main("install"), 0)
        (self.paths.versions_dir / "1.0.0" / "marker.txt").write_text("original")

        # 1) Failure in os.rename(root / APP_SUBDIR, target) must restore backup.
        real_rename = os.rename
        calls = 0

        def fail_second_rename(src, dst):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError("simulated rename failure")
            return real_rename(src, dst)

        with (
            mock.patch.object(cli.os, "rename", side_effect=fail_second_rename),
            self.assertRaises(OSError),
        ):
            self.main("install", "--force")
        self.assertEqual((self.paths.current / "marker.txt").read_text(), "original")
        self.assertEqual(cli.installed_version(self.paths), "1.0.0")

        # 2) Failure inside install_integration must also restore old version.
        with mock.patch.object(cli, "install_integration", side_effect=cli.UpdateError("boom")):
            self.assertEqual(self.main("install", "--force"), 1)
        self.assertEqual((self.paths.current / "marker.txt").read_text(), "original")
        self.assertEqual(cli.installed_version(self.paths), "1.0.0")

    def test_force_reinstall_keeps_running_version_backup_until_next_prune(self) -> None:
        self.repo.publish("1.0.0")
        self.assertEqual(self.main("install"), 0)
        with mock.patch.object(cli, "running_version_dirs", return_value={"1.0.0"}):
            self.assertEqual(self.main("install", "--force"), 0, self.err.getvalue())
        backups = [p for p in self.paths.versions_dir.iterdir() if p.name.startswith(".old-")]
        self.assertEqual(len(backups), 1)
        self.assertTrue((backups[0] / "claude-desktop").is_file())
        # Once the old process is no longer running, next update prunes the backup.
        self.repo.publish("1.1.0")
        self.assertEqual(self.main("update"), 0, self.err.getvalue())
        backups_after = [p for p in self.paths.versions_dir.iterdir() if p.name.startswith(".old-")]
        self.assertEqual(backups_after, [])

    def test_upgrade_removes_obsolete_integration_files(self) -> None:
        files_v1 = default_files("1.0.0")
        files_v1["usr/share/icons/hicolor/128x128/apps/obsolete.png"] = b"\x89PNG old"
        self.repo.publish("1.0.0", files=files_v1)
        self.assertEqual(self.main("install"), 0)
        obsolete = self.paths.icons_dir / "128x128/apps/obsolete.png"
        self.assertTrue(obsolete.is_file())

        # Inject a traversal entry, a symlink-dir escape, and a non-canonical path
        # pointing to the launcher — none of them may delete outside $HOME or delete
        # the freshly installed launcher.
        outside = self.tmp / "outside-victim.txt"
        outside.write_text("keep")
        escape_link = self.paths.home / "escape-dir"
        os.symlink(self.tmp, escape_link)
        manifest = json.loads(self.paths.manifest.read_text())
        manifest["files"].extend(
            [
                f"{self.paths.home}/../outside-victim.txt",
                str(escape_link / "outside-victim.txt"),
                f"{self.paths.home}/.local/share/../bin/claude-desktop",
            ]
        )
        self.paths.manifest.write_text(json.dumps(manifest))

        self.repo.publish("1.1.0")
        self.assertEqual(self.main("update"), 0)
        self.assertFalse(obsolete.exists())
        self.assertTrue(outside.exists())
        self.assertTrue(self.paths.launcher.is_file())
        manifest_after = json.loads(self.paths.manifest.read_text())
        self.assertNotIn(str(obsolete), manifest_after["files"])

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

    def test_install_scans_proc_once_and_treats_equivalent_version_as_current(self) -> None:
        self.repo.publish("1.0.0")
        real_listdir = os.listdir
        proc_scans = 0

        def count_proc(path="."):
            nonlocal proc_scans
            if str(path) == "/proc":
                proc_scans += 1
            return real_listdir(path)

        with mock.patch.object(cli.os, "listdir", side_effect=count_proc):
            self.assertEqual(self.main("install"), 0, self.err.getvalue())
        self.assertEqual(proc_scans, 1)

        # Debian-equivalent version "1.00.0" (compare_versions == 0) is a no-op without --force.
        self.repo.entries.clear()
        self.repo.publish("1.00.0")
        self.out.truncate(0)
        self.out.seek(0)
        self.assertEqual(self.main("install"), 0, self.err.getvalue())
        self.assertIn("already up to date", self.out.getvalue())

    def test_update_skips_unchanged_desktop_caches_and_rebuilds_changed_or_missing(self) -> None:
        cache_tools = {
            "update-desktop-database",
            "update-mime-database",
            "gtk-update-icon-cache",
        }
        self.repo.publish("1.0.0")
        self.assertEqual(self.main("install"), 0, self.err.getvalue())
        fresh_caches = [c[0] for c in self.tools.calls if c[0] in cache_tools]
        self.assertEqual(sorted(fresh_caches), sorted(cache_tools))

        # No-change integration update -> 0 cache rebuilds.
        self.tools.calls.clear()
        self.repo.publish("1.1.0")
        self.assertEqual(self.main("update"), 0, self.err.getvalue())
        self.assertEqual([c[0] for c in self.tools.calls if c[0] in cache_tools], [])

        # Changed icon -> only gtk-update-icon-cache runs.
        self.tools.calls.clear()
        files_v2 = default_files("1.2.0")
        files_v2["usr/share/icons/hicolor/256x256/apps/claude-desktop.png"] = b"\x89PNG changed"
        self.repo.publish("1.2.0", files=files_v2)
        self.assertEqual(self.main("update"), 0, self.err.getvalue())
        self.assertEqual(
            [c[0] for c in self.tools.calls if c[0] in cache_tools],
            ["gtk-update-icon-cache"],
        )

        # Missing cache file on disk -> rebuilt even when integration files are unchanged.
        (self.paths.applications_dir / "mimeinfo.cache").unlink()
        self.tools.calls.clear()
        files_v3 = default_files("1.3.0")
        files_v3["usr/share/icons/hicolor/256x256/apps/claude-desktop.png"] = b"\x89PNG changed"
        self.repo.publish("1.3.0", files=files_v3)
        self.assertEqual(self.main("update"), 0, self.err.getvalue())
        self.assertEqual(
            [c[0] for c in self.tools.calls if c[0] in cache_tools],
            ["update-desktop-database"],
        )

        # Removing an obsolete icon on update -> triggers gtk-update-icon-cache.
        files_v4 = dict(files_v3)
        files_v4["usr/share/icons/hicolor/64x64/apps/extra.png"] = b"\x89PNG extra"
        self.repo.publish("1.4.0", files=files_v4)
        self.assertEqual(self.main("update"), 0, self.err.getvalue())
        self.tools.calls.clear()
        self.repo.publish("1.5.0", files=files_v3)
        self.assertEqual(self.main("update"), 0, self.err.getvalue())
        self.assertEqual(
            [c[0] for c in self.tools.calls if c[0] in cache_tools],
            ["gtk-update-icon-cache"],
        )

        # --force always rebuilds all 3 caches even when integration files are unchanged.
        self.tools.calls.clear()
        self.assertEqual(self.main("install", "--force"), 0, self.err.getvalue())
        self.assertEqual(
            sorted(c[0] for c in self.tools.calls if c[0] in cache_tools),
            sorted(cache_tools),
        )

    def test_invalid_dbus_service_leaves_integration_files_untouched(self) -> None:
        bad_service_key = (
            "usr/lib/claude-desktop/resources/gnome-search-provider/"
            "com.anthropic.Claude.SearchProvider.service"
        )
        # 1) Fresh install rejected before writing icons/.desktop/mime/search-provider.
        bad_v1 = default_files("1.0.0")
        bad_v1[bad_service_key] = (
            b"[D-BUS Service]\nName=com.anthropic.Claude.SearchProvider\n"
            b"Exec=/usr/lib/claude-desktop/search-provider\nSystemdService=evil.service\n"
        )
        self.repo.publish("1.0.0", files=bad_v1)
        self.assertEqual(self.main("install"), 1)
        self.assertFalse(self.paths.desktop_file.exists())
        self.assertFalse((self.paths.icons_dir / "256x256/apps/claude-desktop.png").exists())
        self.assertFalse(self.paths.search_ini.exists())
        self.assertFalse(self.paths.launcher.exists())

        # 2) Failed update leaves existing working integration files intact.
        self.repo.publish("1.0.0", replace=True)
        self.assertEqual(self.main("install"), 0, self.err.getvalue())
        orig_icon = (self.paths.icons_dir / "256x256/apps/claude-desktop.png").read_bytes()
        bad_v2 = default_files("1.1.0")
        bad_v2["usr/share/icons/hicolor/256x256/apps/claude-desktop.png"] = b"\x89PNG poisoned"
        bad_v2[bad_service_key] = (
            b"[D-BUS Service]\nName=org.freedesktop.secrets\n"
            b"Exec=/usr/lib/claude-desktop/search-provider\n"
        )
        self.repo.publish("1.1.0", files=bad_v2)
        self.assertEqual(self.main("update"), 1)
        self.assertEqual(
            (self.paths.icons_dir / "256x256/apps/claude-desktop.png").read_bytes(), orig_icon
        )
        self.assertEqual(cli.installed_version(self.paths), "1.0.0")


class VerificationTests(RepoTestCase):
    """Every link of the trust chain has to be enforced."""

    def assertRejected(self, message: str) -> None:
        self.assertEqual(self.main("install"), 1, self.out.getvalue())
        self.assertIn(message, self.err.getvalue())
        self.assertFalse(self.paths.launcher.exists())
        self.assertIsNone(cli.installed_version(self.paths))

    def test_index_signed_by_another_key(self) -> None:
        self.repo.publish("1.0.0")
        other = cached_gpg_key("mallory")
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
        other = cached_gpg_key("mallory")
        self.repo.signer = other
        (self.repo.root / "key.asc").write_text(other.armored)
        self.repo.write_index()
        self.assertRejected("fingerprint")

    def test_second_key_in_key_file(self) -> None:
        # key.asc carries the pinned key *and* the attacker's key. gpg happily
        # verifies a signature by the second one, so only the pinned-primary
        # check stops this.
        self.repo.publish("1.0.0")
        other = cached_gpg_key("mallory")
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
        other = cached_gpg_key("mallory")
        self.repo.signer = other
        self.repo.write_index()
        self.assertRejected("Release.gpg")

    def test_detached_second_key_in_key_file_is_rejected(self) -> None:
        self.repo.detached_release = True
        self.repo.publish("1.0.0")
        other = cached_gpg_key("mallory")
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

    def test_packages_gz_is_preferred_verified_and_capped(self) -> None:
        import gzip

        self.repo.publish_gz = True
        self.repo.publish("1.0.0")
        self.repo.requested_paths.clear()
        self.assertEqual(self.main("install"), 0, self.err.getvalue())
        self.assertTrue(
            any(p.endswith("/Packages.gz") for p in self.repo.requested_paths),
            self.repo.requested_paths,
        )
        self.assertFalse(
            any(p.endswith("/Packages") for p in self.repo.requested_paths),
            self.repo.requested_paths,
        )

        # Tampered Packages.gz must fail checksum verification.
        self.repo.tamper_packages_gz = True
        self.repo.publish("1.1.0")
        self.err.truncate(0)
        self.err.seek(0)
        self.assertEqual(self.main("update"), 1)
        self.assertIn("Packages index checksum mismatch", self.err.getvalue())

        # Gzip bomb exceeding MAX_TEXT_BYTES must abort with UpdateError.
        self.repo.tamper_packages_gz = False
        self.repo.publish("1.2.0")
        bomb_plain = b"A" * 100_000
        bomb_gz = gzip.compress(bomb_plain)
        pdir = self.repo.root / "dists/stable/main" / f"binary-{self.repo.arch}"
        (pdir / "Packages.gz").write_bytes(bomb_gz)
        import hashlib

        rel = (
            "Origin: Mock\nSuite: stable\n"
            f"Valid-Until: {self.repo.valid_until}\n"
            "SHA256:\n"
            f" {hashlib.sha256(bomb_gz).hexdigest()} {len(bomb_gz)} "
            f"main/binary-{self.repo.arch}/Packages.gz\n"
        )
        (self.repo.root / "dists/stable/InRelease").write_text(self.key.clearsign(rel))
        self.err.truncate(0)
        self.err.seek(0)
        with mock.patch.object(cli, "MAX_TEXT_BYTES", 4096):
            self.assertEqual(self.main("update"), 1)
        self.assertIn("unreasonable size", self.err.getvalue())

        # Corrupt gzip with matching signed SHA-256 -> UpdateError (no silent fallback).
        corrupt_gz = b"\x1f\x8bnot-valid-gzip"
        (pdir / "Packages.gz").write_bytes(corrupt_gz)
        rel_corrupt = (
            "Origin: Mock\nSuite: stable\n"
            f"Valid-Until: {self.repo.valid_until}\n"
            "SHA256:\n"
            f" {hashlib.sha256(corrupt_gz).hexdigest()} {len(corrupt_gz)} "
            f"main/binary-{self.repo.arch}/Packages.gz\n"
            f" {hashlib.sha256((pdir / 'Packages').read_bytes()).hexdigest()} "
            f"{(pdir / 'Packages').stat().st_size} main/binary-{self.repo.arch}/Packages\n"
        )
        (self.repo.root / "dists/stable/InRelease").write_text(self.key.clearsign(rel_corrupt))
        self.err.truncate(0)
        self.err.seek(0)
        self.assertEqual(self.main("update"), 1)
        self.assertIn("could not unpack", self.err.getvalue())

        # Missing Packages.gz (HTTP 404) falls back to signed plain Packages.
        self.repo.publish("1.3.0")
        (pdir / "Packages.gz").unlink()
        self.repo.requested_paths.clear()
        self.assertEqual(self.main("update"), 0, self.err.getvalue())
        self.assertEqual(cli.installed_version(self.paths), "1.3.0")
        self.assertTrue(any(p.endswith("/Packages.gz") for p in self.repo.requested_paths))
        self.assertTrue(any(p.endswith("/Packages") for p in self.repo.requested_paths))

    def test_inrelease_http_500_and_403_do_not_fall_back_to_detached(self) -> None:
        # Even with valid detached Release + Release.gpg present, non-404 HTTP errors
        # on InRelease must raise NetworkError (exit 75) and never fall back.
        self.repo.detached_release = True
        self.repo.publish("1.0.0")
        for status in (500, 403):
            with self.subTest(status=status):
                self.repo.status_overrides["/dists/stable/InRelease"] = status
                self.repo.requested_paths.clear()
                self.err.truncate(0)
                self.err.seek(0)
                self.assertEqual(self.main("install"), cli.EXIT_TEMPFAIL)
                self.assertFalse(
                    any(p.endswith("/Release") or p.endswith("/Release.gpg") for p in self.repo.requested_paths),
                    self.repo.requested_paths,
                )
        self.repo.status_overrides.clear()

    def test_missing_packages_entry_in_release_is_rejected(self) -> None:
        self.repo.publish("1.0.0")
        empty_rel = f"Origin: Mock\nSuite: stable\nValid-Until: {self.repo.valid_until}\nSHA256:\n"
        (self.repo.root / "dists/stable/InRelease").write_text(self.key.clearsign(empty_rel))
        self.assertRejected("not listed in the signed index")

    def _binary_clearsign(self, key, release_text: str) -> bytes:
        body = release_text.rstrip("\n").encode("utf-8")
        sig = key.detach_sign(body)
        return b"-----BEGIN PGP SIGNED MESSAGE-----\nHash: SHA512\n\n" + body + b"\n" + sig

    def _sample_release_text(self) -> str:
        self.repo.detached_release = True
        self.repo.publish("1.0.0")
        return (self.repo.root / "dists/stable/Release").read_text(encoding="utf-8")

    def test_binary_sigtype_inrelease_verifies_directly_without_detached_fallback(self) -> None:
        release_text = self._sample_release_text()
        inrel = self.repo.root / "dists/stable/InRelease"
        inrel.write_bytes(self._binary_clearsign(self.key, release_text))
        self.repo.requested_paths.clear()
        self.assertEqual(self.main("install"), 0, self.err.getvalue())
        self.assertEqual(cli.installed_version(self.paths), "1.0.0")
        self.assertFalse(
            any(
                p.endswith("/Release") or p.endswith("/Release.gpg")
                for p in self.repo.requested_paths
            ),
            self.repo.requested_paths,
        )
        self.assertIn("binary signature type 0x00", self.err.getvalue())

    def test_binary_sigtype_inrelease_rejects_tampering_and_untrusted_key(self) -> None:
        release_text = self._sample_release_text()
        inrel = self.repo.root / "dists/stable/InRelease"

        # Tampered body must be rejected even with valid Release + Release.gpg beside it.
        good = self._binary_clearsign(self.key, release_text)
        inrel.write_bytes(good.replace(b"Origin: Mock", b"Origin: Evil"))
        self.repo.requested_paths.clear()
        self.assertRejected("InRelease")
        self.assertFalse(
            any(
                p.endswith("/Release") or p.endswith("/Release.gpg")
                for p in self.repo.requested_paths
            ),
            self.repo.requested_paths,
        )

        # Second untrusted key in key.asc must be rejected immediately (wrong BADSIG key ID).
        self.err.truncate(0)
        self.err.seek(0)
        other = cached_gpg_key("mallory")
        (self.repo.root / "key.asc").write_text(self.key.armored + other.armored)
        inrel.write_bytes(self._binary_clearsign(other, release_text))
        self.assertRejected("InRelease signature check failed")

    def test_binary_clearsign_parser_rejects_ambiguous_framing_and_packets(self) -> None:
        import base64
        import tempfile

        release_text = self._sample_release_text()
        valid = self._binary_clearsign(self.key, release_text)
        # Positive controls: trailing LF and no trailing LF.
        self.assertIsNotNone(cli._extract_binary_clearsign_inrelease(valid))
        self.assertIsNotNone(cli._extract_binary_clearsign_inrelease(valid.rstrip(b"\n")))

        # Standard sigtype=0x01 clearsign must never enter the binary CSF path.
        standard = self.key.clearsign(release_text).encode("utf-8")
        self.assertIsNone(cli._extract_binary_clearsign_inrelease(standard))

        def wrap_sig(raw_pkt: bytes, crc: bytes = b"=AAAA") -> bytes:
            return (
                b"\n"
                + base64.encodebytes(raw_pkt).strip()
                + b"\n"
                + crc
            )

        # Synthetic packet-header checks (new format, lengths, tag, version, SHA-2, canonical b64).
        body_v4_bin_sha256 = bytes([4, 0x00, 1, 8, 0, 0])
        self.assertTrue(cli._is_single_v4_binary_sig_packet(wrap_sig(bytes([0xC2, 6]) + body_v4_bin_sha256)))
        self.assertTrue(cli._is_single_v4_binary_sig_packet(wrap_sig(bytes([0x8A, 0, 0, 0, 6]) + body_v4_bin_sha256)))
        self.assertFalse(cli._is_single_v4_binary_sig_packet(wrap_sig(bytes([0xC2, 224]) + body_v4_bin_sha256)))
        self.assertFalse(cli._is_single_v4_binary_sig_packet(wrap_sig(bytes([0xC2, 255, 0, 0, 0, 7]) + body_v4_bin_sha256)))
        self.assertFalse(cli._is_single_v4_binary_sig_packet(wrap_sig(bytes([0x8B]) + body_v4_bin_sha256)))
        self.assertFalse(cli._is_single_v4_binary_sig_packet(wrap_sig(bytes([0x84, 6]) + body_v4_bin_sha256)))
        self.assertFalse(cli._is_single_v4_binary_sig_packet(wrap_sig(bytes([0x88, 6, 3, 0x00, 1, 8, 0, 0]))))
        self.assertFalse(cli._is_single_v4_binary_sig_packet(wrap_sig(bytes([0x88, 6, 4, 0x00, 1, 2, 0, 0]))))
        self.assertFalse(cli._is_single_v4_binary_sig_packet(wrap_sig((bytes([0x88, 6]) + body_v4_bin_sha256)[:-1])))
        self.assertFalse(cli._is_single_v4_binary_sig_packet(wrap_sig(bytes([0x88, 6]) + body_v4_bin_sha256 + b"\x00")))
        self.assertFalse(cli._is_single_v4_binary_sig_packet(b"\nVersion: x\n" + wrap_sig(bytes([0x88, 6]) + body_v4_bin_sha256)))
        self.assertFalse(cli._is_single_v4_binary_sig_packet(b"\n\n" + wrap_sig(bytes([0x88, 6]) + body_v4_bin_sha256)[1:]))
        # Non-canonical base64 pad bit: 'Q==' -> 'R==' decodes to the same byte (0x01).
        raw_pkt_10 = bytes([0x88, 8]) + bytes([4, 0x00, 1, 8, 0, 0, 0, 1])
        noncanon_b64 = base64.b64encode(raw_pkt_10)
        self.assertTrue(noncanon_b64.endswith(b"Q=="))
        tampered_b64 = noncanon_b64[:-3] + b"R=="
        self.assertEqual(base64.b64decode(tampered_b64, validate=True), raw_pkt_10)
        self.assertFalse(cli._is_single_v4_binary_sig_packet(b"\n" + tampered_b64 + b"\n=AAAA"))

        # Craft double-packet armor by duplicating the raw signature packet bytes.
        sig_start = valid.index(b"\n-----BEGIN PGP SIGNATURE-----\n") + 1
        sig_lines = valid[sig_start:].splitlines()
        b64_raw = b"".join(
            ln for ln in sig_lines if ln and not ln.startswith((b"-----", b"="))
        )
        pkt = base64.b64decode(b64_raw)
        crc_line = next(ln for ln in sig_lines if ln.startswith(b"="))
        doubled_sig = (
            b"-----BEGIN PGP SIGNATURE-----\n\n"
            + base64.encodebytes(pkt + pkt).strip()
            + b"\n"
            + crc_line
            + b"\n-----END PGP SIGNATURE-----\n"
        )
        # Missing CRC24 line.
        no_crc_sig = (
            b"-----BEGIN PGP SIGNATURE-----\n\n"
            + b"\n".join(ln for ln in sig_lines[2:-1] if not ln.startswith(b"="))
            + b"\n-----END PGP SIGNATURE-----\n"
        )
        bad_cases = {
            "crlf": valid.replace(b"\n", b"\r\n"),
            "body_cr": valid.replace(b"Origin: Mock\n", b"Origin: Mock\r\n"),
            "leading_blank": b"\n" + valid,
            "trailing_garbage": valid + b"extra\n",
            "extra_armor_header": valid.replace(b"Hash: SHA512\n", b"Hash: SHA512\nComment: x\n"),
            "missing_hash_header": valid.replace(b"Hash: SHA512\n\n", b"\n"),
            "dash_escaped_body": valid.replace(b"Origin: Mock", b"- Origin: Mock"),
            "duplicate_sig_marker": valid.replace(
                b"\n-----BEGIN PGP SIGNATURE-----\n",
                b"\n-----BEGIN PGP SIGNATURE-----\n\n-----BEGIN PGP SIGNATURE-----\n",
            ),
            "duplicate_end_marker": valid + b"-----END PGP SIGNATURE-----\n",
            "double_packet": valid[:sig_start] + doubled_sig,
            "missing_crc": valid[:sig_start] + no_crc_sig,
            "empty_body": valid.split(b"\n\n", 1)[0] + b"\n\n" + valid[sig_start - 1 :],
            "invalid_sigtype_0x01": standard,
        }
        for name, sample in bad_cases.items():
            with self.subTest(case=name):
                self.assertIsNone(cli._extract_binary_clearsign_inrelease(sample))

        # verify_inrelease cleanup and strict BADSIG-only guard.
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            inrel_path = work / "InRelease"
            out_path = work / "Release"
            gnupg = work / "gnupg"
            gnupg.mkdir(mode=0o700)
            cli._run_gpg(gnupg, "--import", str(self.repo.root / "key.asc"))

            # Tampered binary CSF fails and leaves neither output nor temp sig file behind.
            inrel_path.write_bytes(valid.replace(b"Origin: Mock", b"Origin: Evil"))
            with self.assertRaisesRegex(cli.UpdateError, "InRelease signature check failed"):
                cli.verify_inrelease(gnupg, inrel_path, out_path, self.key.fingerprint)
            self.assertFalse(out_path.exists())
            self.assertEqual(list(work.glob(".inrelease-*.sig")), [])

            # Tampered standard sigtype=0x01 clearsign must also unlink output on failure.
            inrel_path.write_bytes(standard.replace(b"Origin: Mock", b"Origin: Evil"))
            with self.assertRaisesRegex(cli.UpdateError, "InRelease signature check failed"):
                cli.verify_inrelease(gnupg, inrel_path, out_path, self.key.fingerprint)
            self.assertFalse(out_path.exists())

            # Non-BADSIG, wrong-key BADSIG, and mixed BADSIG+EXPKEYSIG must short-circuit.
            inrel_path.write_bytes(valid)
            pinned_id = self.key.fingerprint[-16:]
            for status_text in (
                "[GNUPG:] NO_PUBKEY 0123456789ABCDEF\n",
                "[GNUPG:] BADSIG 0123456789ABCDEF Mallory\n",
                f"[GNUPG:] BADSIG {pinned_id} Test\n[GNUPG:] EXPKEYSIG {pinned_id} Test\n",
            ):
                with self.subTest(status=status_text.strip()):
                    fake_proc = cli.subprocess.CompletedProcess(["gpg"], 2, status_text, "")
                    with (
                        mock.patch.object(cli, "_run_gpg", return_value=fake_proc) as run_mock,
                        self.assertRaisesRegex(cli.UpdateError, "InRelease signature check failed"),
                    ):
                        cli.verify_inrelease(gnupg, inrel_path, out_path, self.key.fingerprint)
                    self.assertEqual(run_mock.call_count, 1)

            # Exception during second gpg --verify cleans up both output and temp sig file.
            pinned_badsig = cli.subprocess.CompletedProcess(
                ["gpg"], 1, f"[GNUPG:] BADSIG {pinned_id} Test\n", ""
            )
            with (
                mock.patch.object(
                    cli, "_run_gpg", side_effect=[pinned_badsig, OSError("boom")]
                ),
                self.assertRaisesRegex(OSError, "boom"),
            ):
                cli.verify_inrelease(gnupg, inrel_path, out_path, self.key.fingerprint)
            self.assertFalse(out_path.exists())
            self.assertEqual(list(work.glob(".inrelease-*.sig")), [])


class CheckAndStatusTests(RepoTestCase):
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
        unrelated_cache = self.tmp / "env-cache"
        with mock.patch.dict(os.environ, {"XDG_CACHE_HOME": str(unrelated_cache)}):
            self.assertEqual(self.main("verify-upstream", "--download"), 0, self.err.getvalue())
        text = self.out.getvalue()
        self.assertIn("signed index ok: claude-desktop 1.0.0", text)
        self.assertIn("package layout ok", text)
        self.assertIn("GNOME search provider: present", text)
        self.assertFalse(self.paths.launcher.exists())
        self.assertFalse(self.paths.app_root.exists())
        self.assertFalse(unrelated_cache.exists())

    def test_verify_upstream_index_only_does_not_download_deb(self) -> None:
        self.repo.publish("1.0.0")
        self.repo.requested_paths.clear()
        self.assertEqual(self.main("verify-upstream"), 0, self.err.getvalue())
        self.assertIn("signed index ok: claude-desktop 1.0.0", self.out.getvalue())
        self.assertFalse(any(p.endswith(".deb") for p in self.repo.requested_paths))
        self.assertFalse(self.paths.app_root.exists())

    def test_installed_version_rejects_empty_and_status_reports_running_pids(self) -> None:
        self.repo.publish("1.0.0")
        self.main("install")
        manifest = json.loads(self.paths.manifest.read_text())
        manifest["version"] = ""
        self.paths.manifest.write_text(json.dumps(manifest))
        self.assertIsNone(cli.installed_version(self.paths))
        self.out.truncate(0)
        self.out.seek(0)
        with mock.patch.object(cli, "running_pids", return_value=[777]):
            self.assertEqual(self.main("status", "--json"), 0)
        data = json.loads(self.out.getvalue())
        self.assertIsNone(data["installed"])
        self.assertEqual(data["running_pids"], [777])


class BackgroundCheckTests(RepoTestCase):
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
        # Fallback must probe the notification daemon only once (not twice via notify()).
        busctl_probes = [
            c
            for c in self.tools.calls
            if c[:4] == ["busctl", "--user", "status", "org.freedesktop.Notifications"]
        ]
        self.assertEqual(len(busctl_probes), 1)

    def test_notify_escapes_pango_markup_in_body(self) -> None:
        self.tools.calls.clear()
        with mock.patch.object(cli, "have", return_value=True):
            self.assertTrue(cli.notify("Claude", "bad <a href='x'>&</a>"))
        self.assertEqual(self.notifications()[-1][-1], "bad &lt;a href='x'&gt;&amp;&lt;/a&gt;")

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
        marker = self.paths.state_dir / "notified"
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("1.1.0\n")
        with (
            mock.patch.object(cli, "have", return_value=True),
            mock.patch.object(cli, "fetch_latest", wraps=cli.fetch_latest) as fetch_spy,
        ):
            self.assertEqual(self.main("config", "--auto-update", "on"), 0)
            self.assertEqual(self.main("background-check"), 0, self.err.getvalue())
        self.assertEqual(fetch_spy.call_count, 1)
        self.assertEqual(cli.installed_version(self.paths), "1.1.0")
        self.assertFalse(marker.exists())
        self.assertIn("updated to 1.1.0", self.notifications()[0][-2])

    def test_no_spurious_notification_on_noop_in_auto_update_and_notify_wait(self) -> None:
        # Simulate another process installing 1.1.0 after notify/check saw it.
        self.main("update")
        self.tools.calls.clear()
        self.tools.notify_stdout = "update\n"
        with mock.patch.object(cli, "have", return_value=True):
            self.assertEqual(self.main("_notify-wait", "1.1.0"), 0)
        # Only the initial prompt notification; NO "updated to ..." notification.
        self.assertEqual(len(self.notifications()), 1)
        self.assertIn("-A", self.notifications()[0])

        # Also verify auto_update skips notify if _install returns None (no-op race).
        self.tools.calls.clear()
        self.main("config", "--auto-update", "on")
        self.repo.publish("1.2.0")
        with (
            mock.patch.object(cli, "have", return_value=True),
            mock.patch.object(cli, "_install", return_value=None),
        ):
            self.assertEqual(self.main("background-check"), 0)
        self.assertEqual(self.notifications(), [])

    def test_background_check_rechecks_state_under_lock_and_respects_lock(self) -> None:
        # Lock held -> notify-only background-check fails cleanly.
        with cli.locked(self.paths):
            self.assertEqual(self.main("background-check"), 1)
        self.assertIn("already running", self.err.getvalue())

        # Concurrent update completing during fetch_latest -> no stale notification.
        real_fetch = cli.fetch_latest

        def fetch_then_update(ctx, **kwargs):
            pkg = real_fetch(ctx, **kwargs)
            self.main("update")
            self.tools.calls.clear()
            return pkg

        with (
            mock.patch.object(cli, "have", return_value=True),
            mock.patch.object(cli, "fetch_latest", side_effect=fetch_then_update),
        ):
            self.assertEqual(self.main("background-check"), 0)
        self.assertEqual(self.transient_notifies(), [])
        self.assertEqual(self.notifications(), [])
        self.assertFalse((self.paths.state_dir / "notified").exists())

    def test_nothing_to_do_when_current(self) -> None:
        # 1) latest == installed (1.1.0 == 1.1.0): quiet, no notify, no marker.
        self.assertEqual(self.main("update"), 0, self.err.getvalue())
        self.assertEqual(cli.installed_version(self.paths), "1.1.0")
        self.tools.calls.clear()
        with mock.patch.object(cli, "have", return_value=True):
            self.assertEqual(self.main("background-check"), 0)
        self.assertEqual(self.transient_notifies(), [])
        self.assertEqual(self.notifications(), [])
        self.assertFalse((self.paths.state_dir / "notified").exists())

        # 2) latest < installed (1.0.0 < 1.1.0): also quiet, no notify, no marker.
        self.repo.entries.pop()
        self.repo.write_index()
        self.tools.calls.clear()
        with mock.patch.object(cli, "have", return_value=True):
            self.assertEqual(self.main("background-check"), 0)
        self.assertEqual(self.transient_notifies(), [])
        self.assertEqual(self.notifications(), [])
        self.assertFalse((self.paths.state_dir / "notified").exists())

    def test_not_installed_is_quiet(self) -> None:
        self.main("uninstall", "-y")
        self.tools.calls.clear()
        with mock.patch.object(cli, "have", return_value=True):
            self.assertEqual(self.main("background-check"), 0)
        self.assertEqual(self.transient_notifies(), [])
        self.assertEqual(self.notifications(), [])
        self.assertFalse((self.paths.state_dir / "notified").exists())

    def test_has_notification_daemon_falls_back_to_gdbus_when_busctl_missing(self) -> None:
        self.tools.busctl_missing = True
        self.tools.notify_daemon = True
        with mock.patch.object(cli, "have", return_value=True):
            self.assertTrue(cli.has_notification_daemon())
        self.assertTrue(self.tools.ran("gdbus", "call"))

        self.tools.calls.clear()
        self.tools.notify_daemon = False
        with mock.patch.object(cli, "have", return_value=True):
            self.assertFalse(cli.has_notification_daemon())
        self.assertTrue(self.tools.ran("gdbus", "call"))

    def test_network_failure_does_not_fail_the_unit(self) -> None:
        self.repo.close()
        self.assertEqual(self.main("background-check"), cli.EXIT_TEMPFAIL)


class UninstallTests(RepoTestCase):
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
        escape_link = self.paths.home / "escape-dir"
        os.symlink(self.tmp, escape_link)
        manifest = json.loads(self.paths.manifest.read_text())
        manifest["files"].extend(
            [
                str(victim),
                f"{self.paths.home}/../outside.txt",
                str(escape_link / "outside.txt"),
            ]
        )
        self.paths.manifest.write_text(json.dumps(manifest))
        self.main("uninstall", "-y")
        self.assertTrue(victim.exists())

    def test_without_a_tty_a_prompt_is_an_error(self) -> None:
        with mock.patch.object(cli.sys, "stdin") as stdin:
            stdin.isatty.return_value = False
            self.assertEqual(self.main("uninstall"), 1)
        self.assertIn("pass -y", self.err.getvalue())

    def test_interactive_tty_prompt_cancel_and_confirm(self) -> None:
        with mock.patch.object(cli.sys, "stdin") as stdin:
            stdin.isatty.return_value = True
            stdin.readline.return_value = "n\n"
            self.assertEqual(self.main("uninstall"), 1)
        self.assertTrue(self.paths.app_root.exists())

        with mock.patch.object(cli.sys, "stdin") as stdin:
            stdin.isatty.return_value = True
            stdin.readline.return_value = "yes\n"
            self.assertEqual(self.main("uninstall"), 0, self.err.getvalue())
        self.assertFalse(self.paths.app_root.exists())

    def test_uninstall_when_not_installed(self) -> None:
        self.main("uninstall", "-y")
        self.assertEqual(self.main("uninstall", "-y"), 0)
        self.assertIn("not installed", self.out.getvalue())

    def test_uninstall_self_works_after_app_already_removed(self) -> None:
        self.assertEqual(self.main("uninstall", "-y"), 0)
        self.assertTrue(self.paths.cli.exists())
        self.assertEqual(self.main("uninstall", "-y", "--self"), 0, self.err.getvalue())
        self.assertFalse(self.paths.cli.exists())
        self.assertFalse(self.paths.state_dir.exists())

    def test_uninstall_respects_lock_stops_notify_unit_and_handles_corrupt_manifest(self) -> None:
        with cli.locked(self.paths):
            self.assertEqual(self.main("uninstall", "-y"), 1)
        self.assertIn("already running", self.err.getvalue())
        self.assertTrue(self.paths.app_root.exists())

        self.err.truncate(0)
        self.err.seek(0)
        self.paths.manifest.write_text('{"version": "1.0.0", "files": null}')
        self.assertEqual(self.main("uninstall", "-y"), 0, self.err.getvalue())
        self.assertIn("invalid", self.err.getvalue())
        self.assertTrue(
            self.tools.ran("systemctl", "--user", "stop", f"{cli.NOTIFY_UNIT}.service")
        )
        self.assertFalse(self.paths.app_root.exists())
        self.assertFalse(self.paths.state_dir.exists())

    def test_uninstall_rechecks_running_pids_after_confirm(self) -> None:
        calls = 0

        def pids_started_during_prompt(_paths):
            nonlocal calls
            calls += 1
            return [] if calls == 1 else [999]

        with (
            mock.patch.object(cli, "running_pids", side_effect=pids_started_during_prompt),
            mock.patch.object(cli, "confirm", return_value=True),
        ):
            self.assertEqual(self.main("uninstall"), 1)
        self.assertIn("is running", self.err.getvalue())
        self.assertTrue(self.paths.app_root.exists())


class TimerAndConfigTests(CliBaseTestCase):
    def test_timer_disable_and_enable(self) -> None:
        self.assertEqual(self.main("timer", "enable"), 0)
        self.assertTrue((self.paths.unit_dir / "claude-update.timer").exists())
        self.assertEqual(self.main("timer", "disable"), 0)
        self.assertFalse((self.paths.unit_dir / "claude-update.timer").exists())
        self.assertFalse(cli.load_config(self.paths)["timer"])

    def test_timer_status_and_enable_failure_paths(self) -> None:
        self.tools.timer_active = True
        self.assertEqual(self.main("timer", "status"), 0)
        self.assertIn("timer: active", self.out.getvalue())

        self.out.truncate(0)
        self.out.seek(0)
        self.tools.timer_active = False
        self.assertEqual(self.main("timer", "status"), 0)
        self.assertIn("timer: inactive", self.out.getvalue())

        self.tools.systemd_available = False
        self.assertEqual(self.main("timer", "enable"), 1)
        self.assertIn("no systemd user session", self.err.getvalue())

        self.err.truncate(0)
        self.err.seek(0)
        self.tools.systemd_available = True
        self.tools.timer_enable_ok = False
        self.assertEqual(self.main("timer", "enable"), 1)
        self.assertIn("could not enable", self.err.getvalue())

    def test_disabled_timer_is_not_reenabled_by_install(self) -> None:
        self.main("timer", "disable")
        repo = MockRepo(self.tmp, cached_gpg_key("anthropic-mock"))
        self.addCleanup(repo.close)
        repo.publish("1.0.0")
        self.main("install", upstream=repo.upstream())
        self.assertFalse(self.tools.ran("systemctl", "--user", "enable"))

    def test_config_roundtrip_and_garbage(self) -> None:
        self.assertEqual(self.main("config"), 0)
        self.assertIn("auto-update: off", self.out.getvalue())
        self.paths.config_file.parent.mkdir(parents=True, exist_ok=True)
        self.paths.config_file.write_text('{"auto_update": false, "timer": true, "custom_key": 42}')
        self.main("config", "--auto-update", "on")
        self.assertTrue(cli.load_config(self.paths)["auto_update"])
        raw = json.loads(self.paths.config_file.read_text())
        self.assertEqual(raw["custom_key"], 42)
        self.paths.config_file.write_text('{"auto_update": "yes", "timer": 5}')
        self.assertEqual(cli.load_config(self.paths), cli.DEFAULT_CONFIG)
        self.paths.config_file.write_text("not json")
        self.assertEqual(cli.load_config(self.paths), cli.DEFAULT_CONFIG)
        self.err.truncate(0)
        self.err.seek(0)
        self.assertEqual(self.main("config"), 0)
        self.assertIn("warning:", self.err.getvalue())
        self.paths.config_file.write_bytes(b"\xff\xfe")
        self.err.truncate(0)
        self.err.seek(0)
        self.assertEqual(self.main("config"), 0)
        self.assertIn("warning:", self.err.getvalue())
        with cli.locked(self.paths):
            self.assertEqual(self.main("config", "--auto-update", "off"), 1)
            self.assertEqual(self.main("timer", "disable"), 1)


@contextlib.contextmanager
def _patch_system_paths(present: set[str], *, accessible: set[str]):
    real_exists = Path.exists
    real_access = os.access

    def fake_exists(path_obj: Path) -> bool:
        s = str(path_obj)
        if s.startswith(("/dev/", "/usr/share/OVMF/", "/usr/share/edk2/", "/usr/libexec/")):
            return s in present
        return real_exists(path_obj)

    def fake_access(path_obj, mode, *args, **kwargs) -> bool:
        s = os.fspath(path_obj)
        if isinstance(s, str) and s.startswith("/dev/"):
            if mode != (os.R_OK | os.W_OK):
                raise AssertionError(f"expected R_OK|W_OK check on {s}, got mode={mode!r}")
            return s in accessible
        return real_access(path_obj, mode, *args, **kwargs)

    with (
        mock.patch.object(Path, "exists", fake_exists),
        mock.patch.object(os, "access", fake_access),
    ):
        yield


class CoworkTests(CliBaseTestCase):
    def _patch_system_paths(self, present: set[str], *, accessible: set[str] | None = None):
        return _patch_system_paths(present, accessible=set() if accessible is None else accessible)

    def test_atomic_prints_instructions_and_runs_nothing(self) -> None:
        with (
            mock.patch.object(cli, "is_atomic", return_value=True),
            mock.patch.object(cli.platform, "machine", return_value="x86_64"),
            self._patch_system_paths({"/dev/kvm"}),
            mock.patch.object(cli.subprocess, "run") as run,
        ):
            self.assertEqual(self.main("cowork"), 0)
        run.assert_not_called()
        text = self.out.getvalue()
        self.assertIn("rpm-ostree install qemu-system-x86-core edk2-ovmf virtiofsd", text)
        self.assertIn("Then reboot and log out and in again.", text)

    def test_dry_run_on_classic_fedora(self) -> None:
        with (
            mock.patch.object(cli, "is_atomic", return_value=False),
            mock.patch.object(cli.platform, "machine", return_value="x86_64"),
            self._patch_system_paths({"/dev/kvm"}),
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

    def test_missing_kvm_device_raises_error(self) -> None:
        with (
            mock.patch.object(cli.platform, "machine", return_value="x86_64"),
            self._patch_system_paths(set()),
        ):
            self.assertEqual(self.main("cowork", "--dry-run"), 1)
        self.assertIn("/dev/kvm", self.err.getvalue())

    def test_cowork_resolves_username_when_user_env_is_unset(self) -> None:
        env = {k: v for k, v in os.environ.items() if k != "USER"}
        with (
            mock.patch.dict(os.environ, env, clear=True),
            mock.patch.object(cli, "is_atomic", return_value=True),
            mock.patch.object(cli.platform, "machine", return_value="x86_64"),
            self._patch_system_paths({"/dev/kvm"}),
        ):
            self.assertEqual(self.main("cowork"), 0)
        text = self.out.getvalue()
        self.assertNotIn("'$USER'", text)
        self.assertIn("sudo usermod -aG kvm ", text)

    def test_cowork_confirm_and_sudo_execution_paths(self) -> None:
        # 1) Non-TTY without -y fails before running sudo.
        with (
            mock.patch.object(cli, "is_atomic", return_value=False),
            mock.patch.object(cli.platform, "machine", return_value="x86_64"),
            self._patch_system_paths({"/dev/kvm"}),
            mock.patch.object(cli.sys, "stdin") as stdin,
            mock.patch.object(cli.subprocess, "run") as run,
        ):
            stdin.isatty.return_value = False
            self.assertEqual(self.main("cowork"), 1)
        run.assert_not_called()
        self.assertIn("pass -y", self.err.getvalue())

        # 2) Interactive TTY decline cancels cleanly without running sudo.
        with (
            mock.patch.object(cli, "is_atomic", return_value=False),
            mock.patch.object(cli.platform, "machine", return_value="x86_64"),
            self._patch_system_paths({"/dev/kvm"}),
            mock.patch.object(cli.sys, "stdin") as stdin,
            mock.patch.object(cli.subprocess, "run") as run,
        ):
            stdin.isatty.return_value = True
            stdin.readline.return_value = "n\n"
            self.assertEqual(self.main("cowork"), 1)
        run.assert_not_called()

        # 3) Accepted run executes all 4 steps and succeeds.
        self.out.truncate(0)
        self.out.seek(0)
        with (
            mock.patch.object(cli, "is_atomic", return_value=False),
            mock.patch.object(cli.platform, "machine", return_value="x86_64"),
            self._patch_system_paths({"/dev/kvm"}),
            mock.patch.object(
                cli.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)
            ) as run,
        ):
            self.assertEqual(self.main("cowork", "-y"), 0, self.err.getvalue())
        self.assertEqual(run.call_count, 4)
        self.assertIn("log out and in, then restart Claude Desktop", self.out.getvalue())

        # 4) Failed sudo step aborts with UpdateError (exit 1).
        self.err.truncate(0)
        self.err.seek(0)
        with (
            mock.patch.object(cli, "is_atomic", return_value=False),
            mock.patch.object(cli.platform, "machine", return_value="x86_64"),
            self._patch_system_paths({"/dev/kvm"}),
            mock.patch.object(
                cli.subprocess, "run", return_value=subprocess.CompletedProcess([], 1)
            ),
        ):
            self.assertEqual(self.main("cowork", "-y"), 1)
        self.assertIn("step failed", self.err.getvalue())

    def test_missing_sudo_raises_update_error(self) -> None:
        with (
            mock.patch.object(cli, "is_atomic", return_value=False),
            mock.patch.object(cli.platform, "machine", return_value="x86_64"),
            self._patch_system_paths({"/dev/kvm"}),
            mock.patch.object(cli.subprocess, "run", side_effect=FileNotFoundError("sudo")),
        ):
            self.assertEqual(self.main("cowork", "-y"), 1)
        self.assertIn("sudo", self.err.getvalue())

    def test_cowork_skips_kvm_group_when_devices_are_accessible(self) -> None:
        # 1) Classic Fedora: /dev/kvm is already R/W (0666/uaccess) and vhost-vsock is not yet loaded.
        with (
            mock.patch.object(cli, "is_atomic", return_value=False),
            mock.patch.object(cli.platform, "machine", return_value="x86_64"),
            self._patch_system_paths({"/dev/kvm"}, accessible={"/dev/kvm"}),
            mock.patch.object(
                cli.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)
            ) as run,
        ):
            self.assertEqual(self.main("cowork", "-y"), 0, self.err.getvalue())
        self.assertEqual(run.call_count, 3)
        self.assertFalse(any("usermod" in call.args[0] for call in run.call_args_list))
        self.assertIn("Cowork prerequisites are ready: restart Claude Desktop", self.out.getvalue())
        self.assertNotIn("log out", self.out.getvalue())

        # 2) Fedora Atomic: omits usermod and logout instruction when /dev/kvm is already R/W.
        self.out.truncate(0)
        self.out.seek(0)
        with (
            mock.patch.object(cli, "is_atomic", return_value=True),
            mock.patch.object(cli.platform, "machine", return_value="x86_64"),
            self._patch_system_paths({"/dev/kvm", "/dev/vhost-vsock"}, accessible={"/dev/kvm", "/dev/vhost-vsock"}),
        ):
            self.assertEqual(self.main("cowork"), 0)
        atomic_text = self.out.getvalue()
        self.assertNotIn("usermod", atomic_text)
        self.assertNotIn("log out", atomic_text)
        self.assertIn("Then reboot.", atomic_text)

        # 3) If /dev/vhost-vsock exists but is NOT accessible, usermod -aG kvm is still included.
        self.out.truncate(0)
        self.out.seek(0)
        with (
            mock.patch.object(cli, "is_atomic", return_value=False),
            mock.patch.object(cli.platform, "machine", return_value="x86_64"),
            self._patch_system_paths({"/dev/kvm", "/dev/vhost-vsock"}, accessible={"/dev/kvm"}),
        ):
            self.assertEqual(self.main("cowork", "--dry-run"), 0)
        self.assertIn("sudo usermod -aG kvm ", self.out.getvalue())


class SelfUpdateTests(RepoTestCase):
    def serve_release(self, source: str, *, sums_ok: bool = True) -> dict[str, str]:
        import hashlib

        (self.repo.root / "claude-update").write_text(source)
        digest = hashlib.sha256(source.encode()).hexdigest() if sums_ok else "0" * 64
        (self.repo.root / "SHA256SUMS").write_text(f"{digest}  claude-update\n")
        return {"CLAUDE_UPDATE_RELEASE_BASE_URL": self.repo.url}

    def test_updates_installed_cli(self) -> None:
        new = CLI_PATH.read_text().replace(f'VERSION = "{cli.VERSION}"', 'VERSION = "9.9.9"', 1)
        env = self.serve_release(new)
        self.repo.requested_paths.clear()
        with mock.patch.dict(os.environ, env):
            self.assertEqual(self.main("self-update"), 0, self.err.getvalue())
        self.assertIn('VERSION = "9.9.9"', self.paths.cli.read_text())
        self.assertTrue(os.access(self.paths.cli, os.X_OK))
        self.assertIn("9.9.9", self.out.getvalue())
        self.assertEqual(self.repo.requested_paths, ["/SHA256SUMS", "/claude-update"])

        # Running self-update again with identical content makes only 1 request (SHA256SUMS).
        self.out.truncate(0)
        self.out.seek(0)
        self.repo.requested_paths.clear()
        with mock.patch.dict(os.environ, env):
            self.assertEqual(self.main("self-update"), 0, self.err.getvalue())
        self.assertIn("already the latest release", self.out.getvalue())
        self.assertEqual(self.repo.requested_paths, ["/SHA256SUMS"])

    def test_self_update_preserves_raw_bytes_respects_lock_and_validates_base_url(self) -> None:
        import hashlib

        # Raw bytes (including CRLF) must be preserved so on-disk SHA-256 matches SHA256SUMS.
        raw_crlf = b'#!/usr/bin/env python3\r\nVERSION = "9.9.8"\r\n'
        (self.repo.root / "claude-update").write_bytes(raw_crlf)
        digest = hashlib.sha256(raw_crlf).hexdigest()
        (self.repo.root / "SHA256SUMS").write_text(f"{digest}  claude-update\n")
        env = {"CLAUDE_UPDATE_RELEASE_BASE_URL": self.repo.url}
        with mock.patch.dict(os.environ, env):
            self.assertEqual(self.main("self-update"), 0, self.err.getvalue())
        self.assertEqual(self.paths.cli.read_bytes(), raw_crlf)

        # Non-executable or symlinked paths.cli with matching SHA-256 must be repaired, not skipped.
        self.paths.cli.chmod(0o644)
        self.repo.requested_paths.clear()
        with mock.patch.dict(os.environ, env):
            self.assertEqual(self.main("self-update"), 0, self.err.getvalue())
        self.assertEqual(self.repo.requested_paths, ["/SHA256SUMS", "/claude-update"])
        self.assertTrue(os.access(self.paths.cli, os.X_OK))

        other = self.tmp / "symlink-target"
        other.write_bytes(raw_crlf)
        other.chmod(0o755)
        self.paths.cli.unlink()
        os.symlink(other, self.paths.cli)
        self.repo.requested_paths.clear()
        with mock.patch.dict(os.environ, env):
            self.assertEqual(self.main("self-update"), 0, self.err.getvalue())
        self.assertEqual(self.repo.requested_paths, ["/SHA256SUMS", "/claude-update"])
        self.assertFalse(self.paths.cli.is_symlink())

        # Invalid UTF-8 or NUL byte in downloaded CLI is rejected cleanly without traceback.
        for bad_bytes, err_needle in (
            (b"\xff\xfe\x00invalid", "not valid UTF-8"),
            (b"VERSION = '1.0.0'\x00\n", "does not parse"),
        ):
            (self.repo.root / "claude-update").write_bytes(bad_bytes)
            bad_digest = hashlib.sha256(bad_bytes).hexdigest()
            (self.repo.root / "SHA256SUMS").write_text(f"{bad_digest}  claude-update\n")
            self.err.truncate(0)
            self.err.seek(0)
            with self.subTest(err_needle=err_needle), mock.patch.dict(os.environ, env):
                self.assertEqual(self.main("self-update"), 1)
            self.assertIn(err_needle, self.err.getvalue())
        self.assertEqual(self.paths.cli.read_bytes(), raw_crlf)

        # Lock contention aborts cleanly.
        (self.repo.root / "claude-update").write_bytes(raw_crlf)
        (self.repo.root / "SHA256SUMS").write_text(f"{digest}  claude-update\n")
        self.err.truncate(0)
        self.err.seek(0)
        with cli.locked(self.paths), mock.patch.dict(os.environ, env):
            self.assertEqual(self.main("self-update"), 1)
        self.assertIn("already running", self.err.getvalue())

        # Invalid CLAUDE_UPDATE_RELEASE_BASE_URL values (query, fragment, spaces, control,
        # credentials, malformed IPv6, invalid port).
        for bad_url in (
            "https://example.invalid/rel?a=1",
            "https://example.invalid/rel#frag",
            "https://example.invalid/rel with space",
            "https://example.invalid/rel\n",
            "https://user:TOPSECRET@example.invalid/rel",
            "http://user:TOPSECRET@example.invalid/rel",
            "https://[::1/rel",
            "https://example.invalid:0/rel",
            "https://example.invalid:99999/rel",
        ):
            self.err.truncate(0)
            self.err.seek(0)
            with (
                self.subTest(bad_url=bad_url),
                mock.patch.dict(os.environ, {"CLAUDE_UPDATE_RELEASE_BASE_URL": bad_url}),
            ):
                self.assertEqual(self.main("self-update", upstream=cli.Upstream()), 1)
            self.assertNotIn("TOPSECRET", self.err.getvalue())

    def test_self_update_pins_github_release_tag_via_head_redirect(self) -> None:
        # 1) Valid tag redirect pins both SHA256SUMS and claude-update to the same tag URL.
        seen_urls: list[str] = []

        def fake_get(self_sess, url, dest, **kwargs):
            seen_urls.append(url)
            if url.endswith("/SHA256SUMS"):
                dest.write_text(f"{'a' * 64}  claude-update\n")
                return "0" * 64
            raise AssertionError(f"unexpected download url: {url}")

        self.paths.cli.parent.mkdir(parents=True, exist_ok=True)
        clean_env = {
            k: v
            for k, v in os.environ.items()
            if k not in {"CLAUDE_UPDATE_RELEASE_BASE_URL", "CLAUDE_UPDATE_RELEASE_REPO"}
        }
        with (
            mock.patch.dict(os.environ, clean_env, clear=True),
            mock.patch.object(
                cli.HttpSession,
                "resolve_redirect",
                return_value="https://github.com/snaplyze/claude-desktop-fedora/releases/tag/v1.2.3",
            ) as resolve_mock,
            mock.patch.object(cli.HttpSession, "get", fake_get),
            mock.patch.object(cli, "_file_sha256", return_value="a" * 64),
        ):
            self.assertEqual(self.main("self-update", upstream=cli.Upstream()), 0, self.err.getvalue())
        resolve_mock.assert_called_once()
        self.assertEqual(
            seen_urls,
            [
                "https://github.com/snaplyze/claude-desktop-fedora/releases/download/v1.2.3/SHA256SUMS"
            ],
        )

        # 2) Redirect to a different repo, traversal tag, or non-tag URL is rejected.
        for bad_target, expected_err in (
            ("https://github.com/evil/other/releases/tag/v1.2.3", "does not match"),
            ("https://github.com/snaplyze/claude-desktop-fedora/releases/tag/..", "is invalid"),
            ("https://github.com/snaplyze/claude-desktop-fedora/releases", "could not resolve"),
        ):
            self.err.truncate(0)
            self.err.seek(0)
            with (
                self.subTest(bad_target=bad_target),
                mock.patch.dict(os.environ, clean_env, clear=True),
                mock.patch.object(cli.HttpSession, "resolve_redirect", return_value=bad_target),
            ):
                self.assertEqual(self.main("self-update", upstream=cli.Upstream()), 1)
            self.assertIn(expected_err, self.err.getvalue())

    def test_checksum_mismatch(self) -> None:
        self.paths.cli.parent.mkdir(parents=True, exist_ok=True)
        self.paths.cli.write_text("#!/usr/bin/env python3\n# keep existing\n")
        env = self.serve_release(CLI_PATH.read_text(), sums_ok=False)
        with mock.patch.dict(os.environ, env):
            self.assertEqual(self.main("self-update"), 1)
        self.assertIn("checksum mismatch", self.err.getvalue())
        # Existing installed CLI is preserved untouched on verification failure.
        self.assertIn("# keep existing", self.paths.cli.read_text())

    def test_syntax_error_is_rejected(self) -> None:
        self.paths.cli.parent.mkdir(parents=True, exist_ok=True)
        self.paths.cli.write_text("#!/usr/bin/env python3\n# keep existing\n")
        env = self.serve_release("def broken(:\n")
        with mock.patch.dict(os.environ, env):
            self.assertEqual(self.main("self-update"), 1)
        self.assertIn("does not parse", self.err.getvalue())
        self.assertIn("# keep existing", self.paths.cli.read_text())

    def test_non_https_base_url_is_refused(self) -> None:
        with mock.patch.dict(
            os.environ, {"CLAUDE_UPDATE_RELEASE_BASE_URL": "http://example.invalid/rel"}
        ):
            self.assertEqual(self.main("self-update", upstream=cli.Upstream()), 1)
        self.assertIn("refusing to download over http", self.err.getvalue())

    def test_invalid_repo_name(self) -> None:
        for repo in ("nope", "../x", "a/..", "a/b/c"):
            with (
                self.subTest(repo=repo),
                mock.patch.dict(os.environ, {"CLAUDE_UPDATE_RELEASE_REPO": repo}),
            ):
                self.assertEqual(self.main("self-update"), 1)


class DoctorTests(CliBaseTestCase):
    def _patch_system_paths(self, present: set[str], *, accessible: set[str] | None = None):
        return _patch_system_paths(present, accessible=present if accessible is None else accessible)

    def test_doctor_all_good_and_gnome_warning_isolated_from_host(self) -> None:
        repo = MockRepo(self.tmp, cached_gpg_key("anthropic-mock"))
        self.addCleanup(repo.close)
        repo.publish("1.0.0")
        self.main("install", upstream=repo.upstream())
        all_devices = {"/dev/kvm", "/dev/vhost-vsock", "/usr/share/OVMF/OVMF_CODE.fd"}
        env = {"PATH": f"{self.paths.bin_dir}:/usr/bin", "XDG_CURRENT_DESKTOP": "GNOME"}

        self.out.truncate(0)
        self.out.seek(0)
        with (
            mock.patch.dict(os.environ, env, clear=False),
            mock.patch.object(cli, "have", return_value=True),
            self._patch_system_paths(all_devices),
        ):
            self.assertEqual(self.main("doctor"), 0)
        text = self.out.getvalue()
        self.assertIn("ok    installed: 1.0.0", text)
        self.assertIn("ok    tray icon", text)
        self.assertIn("All good.", text)
        self.assertNotIn("warn  ", text)

        # Missing AppIndicator extension, keyring, kvm group, and devices produce warnings.
        self.out.truncate(0)
        self.out.seek(0)
        self.tools.gnome_extensions_stdout = ""
        self.tools.keyring_ok = False
        self.tools.groups_stdout = "wheel\n"
        self.tools.timer_active = False
        with (
            mock.patch.dict(os.environ, {"PATH": "/usr/bin", "XDG_CURRENT_DESKTOP": "GNOME"}),
            mock.patch.object(cli, "have", return_value=False),
            self._patch_system_paths(set()),
        ):
            self.assertEqual(self.main("doctor"), 0)
        warn_text = self.out.getvalue()
        for needle in (
            "warn  ~/.local/bin is not on PATH",
            "warn  gpg is missing",
            "warn  background update checks are off",
            "warn  no keyring",
            "warn  GNOME hides tray icons",
            "warn  /dev/kvm is missing",
            "warn  not in the kvm group",
            "warn  vhost_vsock is not loaded",
            "warn  QEMU is missing",
            "warn  UEFI firmware",
            "warn  virtiofsd is missing",
            "Fix the warnings above",
        ):
            self.assertIn(needle, warn_text)

    def test_doctor_uses_run_command_for_id_and_single_installed_version_call(self) -> None:
        self.tools.calls.clear()
        with (
            mock.patch.dict(os.environ, {"PATH": "/usr/bin", "XDG_CURRENT_DESKTOP": ""}),
            mock.patch.object(cli, "have", return_value=False),
            self._patch_system_paths(set()),
            mock.patch.object(cli, "installed_version", wraps=cli.installed_version) as iv_spy,
        ):
            self.assertEqual(self.main("doctor"), 0)
        self.assertEqual(iv_spy.call_count, 1)
        self.assertTrue(self.tools.ran("id", "-nG"))

    def test_doctor_before_install(self) -> None:
        with (
            mock.patch.dict(os.environ, {"PATH": "/usr/bin", "XDG_CURRENT_DESKTOP": ""}),
            mock.patch.object(cli, "have", return_value=False),
            self._patch_system_paths(set()),
        ):
            self.assertEqual(self.main("doctor"), 0)
        text = self.out.getvalue()
        self.assertIn("warn  not installed", text)
        self.assertIn("ok    keyring (sign-in is saved)\n", text)
        self.assertNotIn("launcher sets --password-store", text)

    def test_doctor_keyring_locked_custom_desktop_and_kwallet(self) -> None:
        repo = MockRepo(self.tmp, cached_gpg_key("anthropic-mock"))
        self.addCleanup(repo.close)
        repo.publish("1.0.0")
        self.main("install", upstream=repo.upstream())
        all_devices = {"/dev/kvm", "/dev/vhost-vsock", "/usr/share/OVMF/OVMF_CODE.fd"}

        def run_doctor(**env_extra: str) -> str:
            self.out.truncate(0)
            self.out.seek(0)
            env = {
                "PATH": f"{self.paths.bin_dir}:/usr/bin",
                "XDG_CURRENT_DESKTOP": "umbriel",
                "CLAUDE_UPDATE_NO_KEYRING_FIX": "",
            }
            env.update(env_extra)
            with (
                mock.patch.dict(os.environ, env, clear=False),
                mock.patch.object(cli, "have", return_value=True),
                self._patch_system_paths(all_devices),
            ):
                self.assertEqual(self.main("doctor"), 0)
            return self.out.getvalue()

        # Unlocked Secret Service on a non-standard desktop with updated launcher is ok.
        ok_text = run_doctor()
        self.assertIn(
            "ok    keyring (sign-in is saved; launcher sets --password-store for this desktop)",
            ok_text,
        )
        self.assertIn("All good.", ok_text)
        self.assertNotIn("warn  ", ok_text)

        # Locked Secret Service collection warns with an unlock hint.
        self.tools.keyring_locked = True
        locked_text = run_doctor(XDG_CURRENT_DESKTOP="GNOME")
        self.assertIn("warn  keyring is locked", locked_text)
        self.assertIn("unlock your login keyring", locked_text)
        self.tools.keyring_locked = False

        # Opting out via CLAUDE_UPDATE_NO_KEYRING_FIX on a non-standard desktop warns.
        optout_text = run_doctor(CLAUDE_UPDATE_NO_KEYRING_FIX="1")
        self.assertIn("warn  keyring auto-selection is disabled", optout_text)
        self.assertIn("--password-store=gnome-libsecret", optout_text)

        # Outdated launcher (missing --password-store=) on a non-standard desktop warns.
        orig_launcher = self.paths.launcher.read_text(encoding="utf-8")
        self.paths.launcher.write_text("#!/bin/sh\n# Written by claude-update\nexec true\n")
        outdated_text = run_doctor()
        self.assertIn("warn  launcher is outdated", outdated_text)
        self.assertIn("claude-update install --force", outdated_text)
        self.paths.launcher.write_text(orig_launcher)

        # KWallet with no wallet warns; KWallet with a wallet is ok.
        self.tools.keyring_ok = False
        self.tools.kwallet_service = "kwalletd6"
        self.tools.kwallet_empty = True
        empty_kw = run_doctor()
        self.assertIn("warn  KWallet has no wallet", empty_kw)

        self.tools.kwallet_empty = False
        ok_kw = run_doctor()
        self.assertIn("ok    keyring (sign-in is saved", ok_kw)
        self.assertNotIn("warn  ", ok_kw)
        kw_optout = run_doctor(CLAUDE_UPDATE_NO_KEYRING_FIX="1")
        self.assertIn("--password-store=kwallet6", kw_optout)

        # KWallet backing org.freedesktop.secrets with no wallet also warns.
        self.tools.keyring_ok = True
        self.tools.keyring_status_stdout = "Comm=kwalletd6\nExe=/usr/bin/kwalletd6\n"
        self.tools.kwallet_service = None
        self.tools.kwallet_empty = True
        secrets_empty_kw = run_doctor(XDG_CURRENT_DESKTOP="KDE")
        self.assertIn("warn  KWallet has no wallet", secrets_empty_kw)

    def test_doctor_kvm_and_vsock_access_checks(self) -> None:
        repo = MockRepo(self.tmp, cached_gpg_key("anthropic-mock"))
        self.addCleanup(repo.close)
        repo.publish("1.0.0")
        self.main("install", upstream=repo.upstream())
        all_devices = {"/dev/kvm", "/dev/vhost-vsock", "/usr/share/OVMF/OVMF_CODE.fd"}

        def run_doctor(present: set[str], accessible: set[str]) -> str:
            self.out.truncate(0)
            self.out.seek(0)
            self.tools.calls.clear()
            env = {
                "PATH": f"{self.paths.bin_dir}:/usr/bin",
                "XDG_CURRENT_DESKTOP": "GNOME",
            }
            with (
                mock.patch.dict(os.environ, env, clear=False),
                mock.patch.object(cli, "have", return_value=True),
                self._patch_system_paths(present, accessible=accessible),
            ):
                self.assertEqual(self.main("doctor"), 0)
            return self.out.getvalue()

        # 1) Fedora default: /dev/kvm and /dev/vhost-vsock are R/W (0666/uaccess), NOT in kvm group.
        self.tools.groups_stdout = "wheel\n"
        ok_text = run_doctor(all_devices, {"/dev/kvm", "/dev/vhost-vsock"})
        self.assertIn("ok    /dev/kvm access", ok_text)
        self.assertIn("ok    /dev/vhost-vsock", ok_text)
        self.assertIn("All good.", ok_text)
        self.assertNotIn("warn  ", ok_text)
        self.assertFalse(self.tools.ran("id", "-nG"))

        # 2) Restricted /dev/kvm (0660 root:kvm) when user is NOT in kvm group.
        no_access_text = run_doctor(all_devices, {"/dev/vhost-vsock"})
        self.assertIn("warn  no access to /dev/kvm (not in the kvm group)", no_access_text)
        self.assertIn("claude-update cowork, then log out and in", no_access_text)
        self.assertTrue(self.tools.ran("id", "-nG"))

        # 3) Unreadable /dev/kvm even when user IS in kvm group warns about device permissions.
        self.tools.groups_stdout = "wheel kvm\n"
        bad_perm_text = run_doctor(all_devices, {"/dev/vhost-vsock"})
        self.assertIn("warn  /dev/kvm is not readable/writable", bad_perm_text)
        self.assertIn("check udev permissions on /dev/kvm", bad_perm_text)

        # 4) Unreadable /dev/vhost-vsock distinguishes missing kvm group vs broken udev perms,
        # and caches id -nG across both devices when both are unreadable.
        self.tools.groups_stdout = "wheel\n"
        vsock_no_group = run_doctor(all_devices, {"/dev/kvm"})
        self.assertIn("ok    /dev/kvm access", vsock_no_group)
        self.assertIn("warn  /dev/vhost-vsock is not readable/writable", vsock_no_group)
        self.assertIn("fix: claude-update cowork, then log out and in", vsock_no_group)

        self.tools.groups_stdout = "wheel kvm\n"
        vsock_in_group = run_doctor(all_devices, {"/dev/kvm"})
        self.assertIn("ok    /dev/kvm access", vsock_in_group)
        self.assertIn(
            "warn  /dev/vhost-vsock is not readable/writable (even though in the kvm group)",
            vsock_in_group,
        )
        self.assertIn("fix: check udev permissions on /dev/vhost-vsock", vsock_in_group)

        both_bad = run_doctor(all_devices, set())
        self.assertIn("check udev permissions on /dev/kvm", both_bad)
        self.assertIn("check udev permissions on /dev/vhost-vsock", both_bad)
        self.assertEqual(self.tools.calls.count(["id", "-nG"]), 1)

        # 5) Direct check of _device_accessible against real filesystem permissions.
        probe_file = self.tmp / "dev-probe"
        self.assertFalse(cli._device_accessible(probe_file))
        probe_file.write_text("")
        probe_file.chmod(0o600)
        self.assertTrue(cli._device_accessible(probe_file))
        if os.geteuid() != 0:
            probe_file.chmod(0o400)
            self.assertFalse(cli._device_accessible(probe_file))
            probe_file.chmod(0o200)
            self.assertFalse(cli._device_accessible(probe_file))
            probe_file.chmod(0o600)


if __name__ == "__main__":
    unittest.main()
