"""Unit tests for the pure parts of claude-update: versions, parsing, unpacking."""

from __future__ import annotations

import gzip
import io
import shutil
import stat
import tarfile
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

if __package__:
    from .support import ar_archive, build_data_tar, cli, default_files
else:
    from support import ar_archive, build_data_tar, cli, default_files


class CompareVersionsTests(unittest.TestCase):
    def test_ordering(self) -> None:
        ordered = [
            "1.0~rc1",
            "1.0",
            "1.0-1",
            "1.0-2",
            "1.0.1",
            "1.2",
            "1.10",
            "3.6556.2",
            "3.6556.10",
            "1:0.1",
        ]
        for lower, higher in zip(ordered, ordered[1:], strict=False):
            with self.subTest(lower=lower, higher=higher):
                self.assertEqual(cli.compare_versions(lower, higher), -1)
                self.assertEqual(cli.compare_versions(higher, lower), 1)

    def test_equal(self) -> None:
        self.assertEqual(cli.compare_versions("1.2.3", "1.2.3"), 0)
        self.assertEqual(cli.compare_versions("1.02", "1.2"), 0)


RELEASE = """Origin: Anthropic
Valid-Until: Fri, 01 Jan 2100 00:00:00 UTC
SHA256:
 {h1} 120 main/binary-amd64/Packages
 {h2} 99 main/binary-arm64/Packages
MD5Sum:
 {h3} 1 main/binary-amd64/Packages.gz
"""


class ParseTests(unittest.TestCase):
    def test_release(self) -> None:
        text = RELEASE.format(h1="a" * 64, h2="b" * 64, h3="c" * 32)
        expires, hashes = cli.parse_release(text)
        self.assertEqual(expires.year, 2100)
        self.assertEqual(hashes["main/binary-amd64/Packages"], ("a" * 64, 120))
        self.assertNotIn("main/binary-amd64/Packages.gz", hashes)

    def test_release_without_valid_until_is_rejected(self) -> None:
        with self.assertRaises(cli.UpdateError):
            cli.parse_release("SHA256:\n " + "a" * 64 + " 1 x\n")

    def test_release_with_garbage_date_is_rejected(self) -> None:
        with self.assertRaises(cli.UpdateError):
            cli.parse_release("Valid-Until: not a date\n")

    def stanza(self, version: str, **over: str) -> str:
        fields = {
            "Package": "claude-desktop",
            "Version": version,
            "Architecture": "amd64",
            "Filename": f"pool/main/c/claude-desktop/claude-desktop_{version}_amd64.deb",
            "Size": "10",
            "SHA256": "d" * 64,
        }
        fields.update(over)
        return "".join(f"{k}: {v}\n" for k, v in fields.items())

    def test_select_latest_uses_debian_ordering(self) -> None:
        text = "\n".join(
            [self.stanza("3.6556.2"), self.stanza("3.6556.10"), self.stanza("3.6556.9")]
        )
        pkg = cli.select_latest(cli.parse_packages(text), "amd64")
        self.assertEqual(pkg.version, "3.6556.10")

    def test_other_packages_and_architectures_are_ignored(self) -> None:
        text = "\n".join(
            [
                self.stanza("9.9.9", Package="other"),
                self.stanza("8.8.8", Architecture="arm64"),
                self.stanza("1.0.0"),
            ]
        )
        self.assertEqual(cli.select_latest(cli.parse_packages(text), "amd64").version, "1.0.0")

    def test_missing_package(self) -> None:
        with self.assertRaises(cli.UpdateError):
            cli.select_latest(cli.parse_packages(self.stanza("1.0", Package="other")), "amd64")

    def test_malicious_entries_are_rejected(self) -> None:
        bad = [
            self.stanza("1.0", Filename="pool/main/c/claude-desktop/../../../evil.deb"),
            self.stanza("1.0", Filename="/etc/passwd"),
            self.stanza("1.0", Filename="pool/main/c/claude-desktop/x.deb\n"),
            self.stanza("../1.0"),
            self.stanza("1.0", SHA256="zz"),
            self.stanza("1.0", Size="-1"),
        ]
        for text in bad:
            with self.subTest(text=text), self.assertRaises(cli.UpdateError):
                cli.select_latest(cli.parse_packages(text), "amd64")

    def test_oversized_package_is_rejected(self) -> None:
        with self.assertRaises(cli.UpdateError):
            cli.select_latest(
                cli.parse_packages(self.stanza("1.0", Size=str(cli.MAX_DEB_BYTES + 1))), "amd64"
            )


class DesktopFileTests(unittest.TestCase):
    def test_quote_plain_and_special(self) -> None:
        self.assertEqual(
            cli.desktop_quote("/home/u/.local/bin/claude-desktop"),
            "/home/u/.local/bin/claude-desktop",
        )
        self.assertEqual(cli.desktop_quote("/home/a b/claude"), '"/home/a b/claude"')
        self.assertEqual(cli.desktop_quote('/x/"y"'), '"/x/\\\\"y\\\\""')

    def test_rewrite_exec_keeps_arguments(self) -> None:
        text = (
            "[Desktop Entry]\n"
            "Exec=claude-desktop %U\n"
            "TryExec=claude-desktop\n"
            "Name=Claude\n"
            "Actions=NewChat;NewCode;\n\n"
            "[Desktop Action NewChat]\n"
            "Name=New Chat\n"
            'Exec=claude-desktop "claude://claude.ai/new?surface=chat&source=desktop_action"\n\n'
            "[Desktop Action NewCode]\n"
            "Name=New Claude Code Session\n"
            'Exec=claude-desktop "claude://code/new?source=desktop_action"\n'
        )
        out = cli.rewrite_desktop(text, Path("/home/u/.local/bin/claude-desktop"))
        self.assertIn("Exec=/home/u/.local/bin/claude-desktop %U\n", out)
        self.assertIn("TryExec=/home/u/.local/bin/claude-desktop\n", out)
        self.assertIn("Name=Claude\n", out)
        self.assertIn(
            'Exec=/home/u/.local/bin/claude-desktop "claude://claude.ai/new?surface=chat&source=desktop_action"\n',
            out,
        )
        self.assertIn(
            'Exec=/home/u/.local/bin/claude-desktop "claude://code/new?source=desktop_action"\n',
            out,
        )


class HttpTests(unittest.TestCase):
    def test_plain_http_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(cli.UpdateError):
            cli.http_get("http://example.invalid/x", Path(tmp) / "x", max_bytes=10)

    def test_redirect_to_http_is_refused(self) -> None:
        handler = cli._https_only_redirects(False)
        with self.assertRaises(urllib.error.URLError):
            handler.redirect_request(
                mock.Mock(), mock.Mock(), 302, "Found", {}, "http://evil.invalid/x"
            )


class ExtractTests(unittest.TestCase):
    """Unpacking must stay inside the destination whatever the archive says."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.dest = self.tmp / "root"
        self.dest.mkdir()
        self.err = io.StringIO()
        self.ctx = cli.Ctx(mock.Mock(), cli.Upstream(), io.StringIO(), self.err)

    def extract(self, members, extra=None) -> None:
        archive = self.tmp / "data.tar"
        archive.write_bytes(build_data_tar(members, extra=extra))
        cli.extract_data_archive(self.ctx, archive, self.dest, self.tmp)

    def test_only_wanted_paths_are_unpacked(self) -> None:
        self.extract(
            {
                "usr/lib/claude-desktop/claude-desktop": (b"x", 0o755),
                "usr/bin/other": b"nope",
                "etc/cron.d/evil": b"nope",
            }
        )
        self.assertTrue((self.dest / "usr/lib/claude-desktop/claude-desktop").exists())
        self.assertFalse((self.dest / "usr/bin").exists())
        self.assertFalse((self.dest / "etc").exists())

    def test_dotdot_is_an_error(self) -> None:
        with self.assertRaises(cli.UpdateError):
            self.extract({"usr/lib/claude-desktop/../../../../tmp/evil": b"x"})

    def test_setuid_is_dropped(self) -> None:
        self.extract({"usr/lib/claude-desktop/chrome-sandbox": (b"x", 0o4755)})
        mode = (self.dest / "usr/lib/claude-desktop/chrome-sandbox").stat().st_mode
        self.assertFalse(mode & stat.S_ISUID)
        self.assertTrue(mode & stat.S_IXUSR)

    def test_symlinks_that_escape_are_skipped(self) -> None:
        self.extract(
            {
                "usr/lib/claude-desktop/ok": "claude-desktop",
                "usr/lib/claude-desktop/abs": "/etc/passwd",
                "usr/lib/claude-desktop/up": "../../../../etc",
            }
        )
        self.assertTrue((self.dest / "usr/lib/claude-desktop/ok").is_symlink())
        self.assertFalse((self.dest / "usr/lib/claude-desktop/abs").is_symlink())
        self.assertFalse((self.dest / "usr/lib/claude-desktop/up").is_symlink())
        self.assertIn("skipped symlink", self.err.getvalue())

    def test_write_through_symlink_is_blocked(self) -> None:
        # A symlink to a directory inside the allowed tree is fine, but a file
        # written "through" it must still land inside the destination.
        link = tarfile.TarInfo("./usr/lib/claude-desktop/d")
        link.type = tarfile.SYMTYPE
        link.linkname = "../../share/icons/hicolor"
        self.extract({"usr/lib/claude-desktop/x": b"1"}, extra=[(link, None)])
        resolved = (self.dest / "usr/lib/claude-desktop/d").resolve()
        self.assertTrue(str(resolved).startswith(str(self.dest.resolve())))

    def test_hardlinks_and_devices_are_skipped(self) -> None:
        hard = tarfile.TarInfo("./usr/lib/claude-desktop/hard")
        hard.type = tarfile.LNKTYPE
        hard.linkname = "./usr/lib/claude-desktop/x"
        dev = tarfile.TarInfo("./usr/lib/claude-desktop/dev")
        dev.type = tarfile.CHRTYPE
        self.extract({"usr/lib/claude-desktop/x": b"1"}, extra=[(hard, None), (dev, None)])
        self.assertFalse((self.dest / "usr/lib/claude-desktop/hard").exists())
        self.assertFalse((self.dest / "usr/lib/claude-desktop/dev").exists())

    def test_ar_without_data_member(self) -> None:
        deb = self.tmp / "x.deb"
        deb.write_bytes(b"!<arch>\n")
        with self.assertRaises(cli.UpdateError):
            cli.extract_ar_data_member(deb, self.tmp)

    def test_not_an_ar_archive(self) -> None:
        deb = self.tmp / "x.deb"
        deb.write_bytes(b"<html>404</html>")
        with self.assertRaises(cli.UpdateError):
            cli.extract_ar_data_member(deb, self.tmp)


class ArchiveFormatTests(unittest.TestCase):
    def test_gzip_data_archive(self) -> None:
        # Not every Debian package uses xz.
        tmp = Path(tempfile.mkdtemp(prefix="cu-arfmt-"))
        self.addCleanup(lambda: shutil.rmtree(tmp, ignore_errors=True))
        data = build_data_tar(default_files("1.0.0"))
        deb = ar_archive([("debian-binary", b"2.0\n"), ("data.tar.gz", gzip.compress(data))])
        pkg = tmp / "p.deb"
        pkg.write_bytes(deb)
        member = cli.extract_ar_data_member(pkg, tmp)
        self.assertEqual(member.name, "data.tar.gz")
        with tarfile.open(member) as tf:
            self.assertIn("./usr/lib/claude-desktop/claude-desktop", tf.getnames())


class PathsTests(unittest.TestCase):
    def test_xdg_overrides_must_be_absolute(self) -> None:
        paths = cli.Paths.from_env(
            {"HOME": "/home/u", "XDG_DATA_HOME": "relative/dir", "XDG_CONFIG_HOME": "/cfg"}
        )
        self.assertEqual(paths.data_home, Path("/home/u/.local/share"))
        self.assertEqual(paths.config_home, Path("/cfg"))
        self.assertEqual(paths.app_root, Path("/home/u/.local/share/claude-desktop-fedora"))


class SystemdQuoteTests(unittest.TestCase):
    def test_quote(self) -> None:
        self.assertEqual(
            cli.systemd_quote("/home/u/.local/bin/claude-update"),
            "/home/u/.local/bin/claude-update",
        )
        self.assertEqual(cli.systemd_quote("/home/a b/x"), '"/home/a b/x"')
        self.assertEqual(cli.systemd_quote("/h/50%/x"), "/h/50%%/x")


if __name__ == "__main__":
    unittest.main()
