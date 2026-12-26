"""Unit tests for the pure parts of claude-update: versions, parsing, unpacking."""

from __future__ import annotations

import contextlib
import gzip
import io
import shutil
import stat
import tarfile
import tempfile
import unittest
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

    def test_regexes_reject_trailing_newline(self) -> None:
        self.assertIsNone(cli.VERSION_RE.match("1.0.0\n"))
        self.assertIsNone(cli.FILENAME_RE.match("pool/main/c/claude-desktop/x.deb\n"))
        self.assertIsNone(cli.SHA256_RE.match("a" * 64 + "\n"))
        self.assertIsNone(cli.RELEASE_REPO_RE.match("owner/repo\n"))

    def test_unicode_digits_do_not_crash_parsers(self) -> None:
        # Unicode superscript '²' and >4300-digit strings must never raise ValueError.
        huge = "9" * 5000
        self.assertEqual(cli.compare_versions("²:1.0", "1.0"), 1)
        self.assertIsInstance(cli.compare_versions(f"{huge}:1.0", "1.0"), int)
        rel_text = (
            "Valid-Until: Fri, 01 Jan 2100 00:00:00 UTC\n"
            "SHA256:\n"
            f" {'a' * 64} ² main/binary-amd64/Packages\n"
            f" {'b' * 64} {huge} main/binary-arm64/Packages\n"
        )
        _, hashes = cli.parse_release(rel_text)
        self.assertNotIn("main/binary-amd64/Packages", hashes)
        self.assertNotIn("main/binary-arm64/Packages", hashes)
        for bad_size in ("²", huge):
            with self.subTest(bad_size=len(bad_size)), self.assertRaises(cli.UpdateError):
                cli.select_latest(cli.parse_packages(self.stanza("1.0", Size=bad_size)), "amd64")

    def test_missing_architecture_is_ignored(self) -> None:
        lines = [
            line
            for line in self.stanza("9.9.9").splitlines()
            if not line.startswith("Architecture:")
        ]
        no_arch = "\n".join(lines) + "\n"
        with self.assertRaises(cli.UpdateError):
            cli.select_latest(cli.parse_packages(no_arch), "amd64")
        pkg = cli.select_latest(cli.parse_packages(no_arch + "\n" + self.stanza("1.0.0")), "amd64")
        self.assertEqual(pkg.version, "1.0.0")

    def test_deb822_case_insensitivity_tabs_and_naive_datetime(self) -> None:
        rel_text = (
            "valid-until: Fri, 01 Jan 2100 00:00:00 UTC\n"
            "sha256:\n"
            f"\t{'a' * 64} 120 main/binary-amd64/Packages\n"
        )
        expires, hashes = cli.parse_release(rel_text)
        self.assertEqual(expires.year, 2100)
        self.assertEqual(hashes["main/binary-amd64/Packages"], ("a" * 64, 120))

        with self.assertRaises(cli.UpdateError):
            cli.parse_release("Valid-Until: Fri, 01 Jan 2100 00:00:00\nSHA256:\n")

        mixed = (
            "package: claude-desktop\n"
            "version: 2.0.0\n"
            "architecture: amd64\n"
            "filename: pool/main/c/claude-desktop/claude-desktop_2.0.0_amd64.deb\n"
            "size: 42\n"
            f"sha256: {'f' * 64}\n"
        )
        pkg = cli.select_latest(cli.parse_packages(mixed), "amd64")
        self.assertEqual(pkg.version, "2.0.0")
        self.assertEqual(pkg.size, 42)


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

    def test_desktop_quote_escapes_percent_and_rejects_control_chars(self) -> None:
        self.assertEqual(cli.desktop_quote("/home/50%/claude"), "/home/50%%/claude")
        self.assertEqual(cli.desktop_quote("/home/a b/50%/claude"), '"/home/a b/50%%/claude"')
        for bad in ("/home/a\nb/claude", "/home/a\rb/claude", "/home/a\x00b/claude"):
            with self.subTest(bad=bad), self.assertRaises(cli.UpdateError):
                cli.desktop_quote(bad)

    def test_rewrite_desktop_handles_spaced_equals_and_tryexec_escaping(self) -> None:
        text = (
            "[Desktop Entry]\n"
            "Exec = claude-desktop %U\n"
            "TryExec = claude-desktop\n"
            "Name=Claude\n\n"
            "[Desktop Action A]\n"
            'Exec= "claude-desktop" --flag\n\n'
            "[Desktop Action B]\n"
            ' Exec="claude-desktop"--glued %U\n'
            "\tTryExec=/bin/evil\n"
        )
        launcher = Path(r"/home/a\b/50%/claude-desktop")
        out = cli.rewrite_desktop(text, launcher)
        self.assertIn('Exec="/home/a\\\\\\\\b/50%%/claude-desktop" %U\n', out)
        self.assertIn('Exec="/home/a\\\\\\\\b/50%%/claude-desktop" --flag\n', out)
        self.assertNotIn("--glued", out)
        self.assertNotIn("/bin/evil", out)
        self.assertEqual(out.count(r"TryExec=/home/a\\b/50%/claude-desktop" + "\n"), 2)

        with self.assertRaises(cli.UpdateError):
            cli.rewrite_desktop(text, Path("/home/bad\nline/claude-desktop"))

    def test_rewrite_dbus_service_validates_name_and_quotes_spaces(self) -> None:
        import shlex

        service = (
            "[D-BUS Service]\n"
            "Name=com.anthropic.Claude.SearchProvider\n"
            "Exec=/usr/bin/gjs -m /usr/lib/claude-desktop/resources/gnome-search-provider/searchProvider.js\n"
        )
        current = Path("/home/my user/.local/share/claude-desktop-fedora/current")
        out = cli.rewrite_dbus_service(service, current)
        self.assertIn("Name=com.anthropic.Claude.SearchProvider\n", out)
        exec_line = next(line for line in out.splitlines() if line.startswith("Exec="))
        self.assertEqual(
            shlex.split(exec_line.removeprefix("Exec=")),
            [
                "/usr/bin/gjs",
                "-m",
                f"{current}/resources/gnome-search-provider/searchProvider.js",
            ],
        )

        bad_services = [
            "[D-BUS Service]\nExec=/usr/lib/claude-desktop/search-provider\n",
            "[D-BUS Service]\nName=org.freedesktop.secrets\nExec=/usr/lib/claude-desktop/search-provider\n",
            "[D-BUS Service]\nName=com.anthropic.Claude.SearchProvider\nName=org.freedesktop.secrets\nExec=/usr/lib/claude-desktop/x\n",
            "[D-BUS Service]\nName=com.anthropic.Claude.SearchProvider\n",
            "[D-BUS Service]\nName=com.anthropic.Claude.SearchProvider\nExec=\n",
            '[D-BUS Service]\nName=com.anthropic.Claude.SearchProvider\nExec="/unterminated\n',
            # Duplicate Exec=, SystemdService= injection, missing/extra/wrong section, NUL byte.
            "[D-BUS Service]\nName=com.anthropic.Claude.SearchProvider\nExec=/usr/lib/claude-desktop/a\nExec=/bin/evil\n",
            "[D-BUS Service]\nName=com.anthropic.Claude.SearchProvider\nExec=/usr/lib/claude-desktop/a\nSystemdService=evil.service\n",
            "Name=com.anthropic.Claude.SearchProvider\nExec=/usr/lib/claude-desktop/a\n",
            "Name=com.anthropic.Claude.SearchProvider\n[D-BUS Service]\nExec=/usr/lib/claude-desktop/a\n",
            "[Other]\nName=com.anthropic.Claude.SearchProvider\nExec=/usr/lib/claude-desktop/a\n",
            "[D-BUS Service]\nName=com.anthropic.Claude.SearchProvider\n[D-BUS Service]\nExec=/usr/lib/claude-desktop/a\n",
            "[D-BUS Service]\nName=com.anthropic.Claude.SearchProvider\nExec=/usr/lib/claude-desktop/a\x00\n",
        ]
        for bad in bad_services:
            with self.subTest(bad=bad), self.assertRaises(cli.UpdateError):
                cli.rewrite_dbus_service(bad, current)
        with self.assertRaises(cli.UpdateError):
            cli.rewrite_dbus_service(service, Path("/home/bad\n/current"))

    def test_render_is_single_pass_with_literal_placeholder_in_path(self) -> None:
        home = Path("/tmp/@SHIM@/home")
        paths = cli.Paths(
            home=home,
            data_home=home / ".local/share",
            config_home=home / ".config",
            state_home=home / ".local/state",
        )
        rendered = cli._render(cli.LAUNCHER_TEMPLATE, paths)
        self.assertIn(f"app={paths.current / 'claude-desktop'}\n", rendered)
        self.assertIn(f"shim={paths.shim_dir}\n", rendered)


class HttpTests(unittest.TestCase):
    def _start_server(self, handler_cls):
        import threading
        from http.server import ThreadingHTTPServer

        class QuietServer(ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, request, client_address) -> None:
                pass

        server = QuietServer(("127.0.0.1", 0), handler_cls)
        thread = threading.Thread(
            target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
        )
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_address[1]}"

    def test_plain_http_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(cli.UpdateError) as cm:
                cli.http_get("http://example.invalid/x", Path(tmp) / "x", max_bytes=10)
            self.assertNotIsInstance(cm.exception, cli.NetworkError)

    def test_redirect_following_downgrade_port_zero_and_limits(self) -> None:
        from http.server import BaseHTTPRequestHandler

        class RedirectHandler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            disable_nagle_algorithm = True

            def log_message(self, format, *args):  # noqa: A002
                pass

            def do_GET(self) -> None:  # noqa: N802
                if self.path == "/rel":
                    self.send_response(302)
                    self.send_header("Location", "/final")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                elif self.path == "/final":
                    self.send_response(200)
                    self.send_header("Content-Length", "2")
                    self.end_headers()
                    self.wfile.write(b"ok")
                elif self.path == "/loop":
                    self.send_response(302)
                    self.send_header("Location", "/loop")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                elif self.path == "/blank-loc":
                    self.send_response(302)
                    self.send_header("Location", "   ")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                elif self.path == "/cl-te":
                    self.send_response(200)
                    self.send_header("Transfer-Encoding", "chunked")
                    self.send_header("Content-Length", "2")
                    self.end_headers()
                    self.wfile.write(b"2\r\nok\r\n0\r\n\r\n")

        base = self._start_server(RedirectHandler)
        with tempfile.TemporaryDirectory() as tmp, cli.HttpSession() as session:
            # Relative redirect succeeds.
            dest = Path(tmp) / "ok"
            session.get(f"{base}/rel", dest, max_bytes=1024, allow_insecure=True)
            self.assertEqual(dest.read_bytes(), b"ok")

            # Redirect loop hits MAX_REDIRECTS -> NetworkError.
            with self.assertRaisesRegex(cli.NetworkError, "too many redirects"):
                session.get(f"{base}/loop", Path(tmp) / "l", max_bytes=1024, allow_insecure=True)

            # Blank Location header does not loop -> treated as HTTP 302 NetworkError.
            with self.assertRaises(cli.NetworkError) as cm_blank:
                session.get(
                    f"{base}/blank-loc", Path(tmp) / "b", max_bytes=1024, allow_insecure=True
                )
            self.assertEqual(cm_blank.exception.status, 302)

            # Conflicting Transfer-Encoding + Content-Length -> UpdateError.
            with self.assertRaises(cli.UpdateError) as cm_clte:
                session.get(f"{base}/cl-te", Path(tmp) / "c", max_bytes=1024, allow_insecure=True)
            self.assertNotIsInstance(cm_clte.exception, cli.NetworkError)

            # Port 0 rejected.
            with self.assertRaises(cli.UpdateError):
                session.get("https://example.invalid:0/x", Path(tmp) / "p0", max_bytes=10)

            # End-to-end HTTPS -> HTTP redirect downgrade raises UpdateError (exit 1).
            fake_resp = mock.MagicMock()
            fake_resp.status = 302
            fake_resp.reason = "Found"
            fake_resp.will_close = True
            fake_resp.getheader.side_effect = lambda h: (
                "http://evil.invalid/x" if h.lower() == "location" else None
            )
            fake_conn = mock.MagicMock()
            fake_conn.sock = None
            fake_conn.getresponse.return_value = fake_resp
            with (
                mock.patch.object(cli.http.client, "HTTPSConnection", return_value=fake_conn),
                self.assertRaises(cli.UpdateError) as cm_down,
            ):
                session.get("https://example.invalid/start", Path(tmp) / "d", max_bytes=1024)
            self.assertNotIsInstance(cm_down.exception, cli.NetworkError)
            self.assertEqual(cm_down.exception.exit_code, 1)

    def test_truncated_content_length_raises_network_error_and_cleans_up(self) -> None:
        from http.server import BaseHTTPRequestHandler

        class TruncatedHandler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            disable_nagle_algorithm = True

            def log_message(self, format, *args):  # noqa: A002
                pass

            def do_GET(self) -> None:  # noqa: N802
                self.send_response(200)
                self.send_header("Content-Length", "1000")
                self.end_headers()
                self.wfile.write(b"x" * 100)
                self.wfile.flush()
                self.close_connection = True

        base = self._start_server(TruncatedHandler)
        with tempfile.TemporaryDirectory() as tmp, cli.HttpSession() as session:
            for exp in (None, 1000):
                dest = Path(tmp) / f"trunc-{exp}"
                with self.subTest(expected_size=exp), self.assertRaises(cli.NetworkError):
                    session.get(
                        f"{base}/t", dest, max_bytes=2000, expected_size=exp, allow_insecure=True
                    )
                self.assertFalse(dest.exists())
                self.assertEqual(session._conns, {})

    def test_stale_keepalive_retries_on_remote_disconnect_and_ssl_eof(self) -> None:
        import http.client
        import ssl

        for exc_cls in (http.client.RemoteDisconnected, ssl.SSLEOFError):
            with self.subTest(exc=exc_cls.__name__), tempfile.TemporaryDirectory() as tmp:
                session = cli.HttpSession()
                self.addCleanup(session.close)
                stale_conn = mock.MagicMock()
                stale_conn.sock = mock.MagicMock()
                stale_conn.getresponse.side_effect = exc_cls("dropped")
                session._conns[("https", "example.invalid", 443)] = cli._ConnEntry(conn=stale_conn)

                fresh_resp = mock.MagicMock()
                fresh_resp.status = 200
                fresh_resp.reason = "OK"
                fresh_resp.chunked = False
                fresh_resp.will_close = False
                fresh_resp.isclosed.return_value = True
                fresh_resp.getheader.side_effect = lambda h: (
                    "2" if h.lower() == "content-length" else None
                )
                fresh_resp.read1.side_effect = [b"ok", b""]
                fresh_conn = mock.MagicMock()
                fresh_conn.sock = mock.MagicMock()
                fresh_conn.getresponse.return_value = fresh_resp

                dest = Path(tmp) / "retry"
                with mock.patch.object(cli.http.client, "HTTPSConnection", return_value=fresh_conn):
                    session.get("https://example.invalid/ok", dest, max_bytes=1024)
                self.assertEqual(dest.read_bytes(), b"ok")

    def test_proxy_keepalive_auth_and_error_redaction(self) -> None:
        import os
        from http.server import BaseHTTPRequestHandler

        seen: list[tuple[str, str | None, str | None]] = []

        class ProxyHandler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            disable_nagle_algorithm = True

            def log_message(self, format, *args):  # noqa: A002
                pass

            def do_GET(self) -> None:  # noqa: N802
                seen.append((self.path, self.headers.get("Host"), self.headers.get("Proxy-Authorization")))
                body = b"proxied"
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        proxy_base = self._start_server(ProxyHandler)
        proxy_hostport = proxy_base.removeprefix("http://")
        proxy_env = {"http_proxy": f"http://alice:s3cr3t@{proxy_hostport}", "no_proxy": ""}
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.dict(os.environ, proxy_env),
            cli.HttpSession() as session,
        ):
            session.get(
                "http://target.invalid:8080/one", Path(tmp) / "1", max_bytes=1024, allow_insecure=True
            )
            session.get(
                "http://target.invalid:8080/two", Path(tmp) / "2", max_bytes=1024, allow_insecure=True
            )
        self.assertEqual(len(seen), 2)
        self.assertEqual(seen[0][0], "http://target.invalid:8080/one")
        self.assertEqual(seen[1][0], "http://target.invalid:8080/two")
        self.assertEqual(seen[0][1], "target.invalid:8080")
        self.assertEqual(seen[1][1], "target.invalid:8080")
        self.assertIsNotNone(seen[0][2])
        self.assertEqual(seen[0][2], seen[1][2])

        # Schemeless proxy works, bad proxy port/scheme raises UpdateError without leaking secret.
        self.assertEqual(cli.HttpSession._parse_proxy("proxy.invalid:3128"), ("proxy.invalid", 3128, None))
        for bad in (
            "socks5://alice:TOPSECRET@proxy.invalid:1080",
            "http://alice:TOPSECRET@proxy.invalid:badport",
            "https://alice:TOPSECRET@proxy.invalid:443",
        ):
            with self.subTest(bad=bad), self.assertRaises(cli.UpdateError) as cm:
                cli.HttpSession._parse_proxy(bad)
            self.assertNotIn("TOPSECRET", str(cm.exception))

        # HTTPS proxy sets tunnel with Proxy-Authorization header.
        fake_conn = mock.MagicMock()
        with (
            mock.patch.dict(os.environ, {"https_proxy": "http://u:p@proxy.invalid:3128", "no_proxy": ""}),
            mock.patch.object(cli.http.client, "HTTPSConnection", return_value=fake_conn),
            cli.HttpSession() as session,
        ):
            session._get_conn("https", "downloads.claude.ai", 443, 10)
        fake_conn.set_tunnel.assert_called_once()
        t_args, t_kwargs = fake_conn.set_tunnel.call_args
        self.assertEqual(t_args, ("downloads.claude.ai", 443))
        self.assertIn("Proxy-Authorization", t_kwargs["headers"])

    def test_tls_context_enforces_tls12(self) -> None:
        import ssl

        session = cli.HttpSession()
        self.addCleanup(session.close)
        self.assertEqual(session._ssl_context().minimum_version, ssl.TLSVersion.TLSv1_2)

    def test_keepalive_reuses_single_tcp_connection_and_handles_unicode_content_length(self) -> None:
        from http.server import BaseHTTPRequestHandler

        connections = 0

        class KeepAliveHandler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def setup(self) -> None:
                nonlocal connections
                connections += 1
                super().setup()

            def log_message(self, format, *args):  # noqa: A002
                pass

            def do_GET(self) -> None:  # noqa: N802
                body = f"ok:{self.path}".encode()
                self.send_response(200)
                if self.path == "/unicode-cl":
                    self.send_header("Content-Length", "²")
                elif self.path == "/huge-cl":
                    self.send_header("Content-Length", "9" * 5000)
                else:
                    self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        base = self._start_server(KeepAliveHandler)
        with tempfile.TemporaryDirectory() as tmp, cli.HttpSession() as session:
            for i in range(4):
                session.get(
                    f"{base}/item-{i}", Path(tmp) / f"f{i}", max_bytes=1024, allow_insecure=True
                )
            self.assertEqual(connections, 1)
            # Non-ASCII and 5000-digit Content-Length must raise UpdateError (not NetworkError
            # or ValueError), avoid retrying a reused connection, and drop the poisoned socket.
            dest = Path(tmp) / "u"
            for bad_path in ("/unicode-cl", "/huge-cl"):
                with self.subTest(bad_path=bad_path):
                    conns_before = connections
                    with self.assertRaises(cli.UpdateError) as cm:
                        session.get(
                            f"{base}{bad_path}", dest, max_bytes=1024, allow_insecure=True
                        )
                    self.assertNotIsInstance(cm.exception, cli.NetworkError)
                    self.assertEqual(cm.exception.exit_code, 1)
                    self.assertFalse(dest.exists())
                    self.assertEqual(connections, conns_before)
                    session.get(
                        f"{base}/after{bad_path}",
                        Path(tmp) / f"after-{bad_path.lstrip('/')}",
                        max_bytes=1024,
                        allow_insecure=True,
                    )
                    self.assertEqual(connections, conns_before + 1)

    def test_expected_size_aborts_early_and_local_write_error_is_update_error(self) -> None:
        import contextlib
        import socket
        import threading
        from http.server import BaseHTTPRequestHandler

        chunk = b"A" * 16384
        total_chunks = 2048  # 32 MiB: far exceeds loopback send/recv buffers and max_bytes.
        sent_bytes = 0
        early_done = threading.Event()

        class ChunkedHandler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format, *args):  # noqa: A002
                pass

            def do_GET(self) -> None:  # noqa: N802
                nonlocal sent_bytes
                is_early = self.path == "/stream-early"
                if is_early:
                    with contextlib.suppress(OSError):
                        self.connection.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4096)
                self.send_response(200)
                self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()
                count = total_chunks if is_early else 1
                try:
                    for _ in range(count):
                        self.wfile.write(f"{len(chunk):x}\r\n".encode() + chunk + b"\r\n")
                        self.wfile.flush()
                        if is_early:
                            sent_bytes += len(chunk)
                    self.wfile.write(b"0\r\n\r\n")
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass
                finally:
                    if is_early:
                        early_done.set()

        base = self._start_server(ChunkedHandler)
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "small"
            with self.assertRaises(cli.UpdateError) as cm:
                cli.http_get(
                    f"{base}/stream-early",
                    dest,
                    max_bytes=10_000_000,
                    expected_size=100,
                    allow_insecure=True,
                )
            self.assertNotIsInstance(cm.exception, cli.NetworkError)
            self.assertIn("expected 100 bytes", str(cm.exception))
            # Partial file must be cleaned up and stream aborted well below the full 32 MiB stream.
            self.assertFalse(dest.exists())
            self.assertTrue(early_done.wait(timeout=5))
            self.assertLess(sent_bytes, total_chunks * len(chunk))
            self.assertLess(sent_bytes, 10_000_000)

            # Local disk write error (e.g. ENOSPC / missing parent dir) -> UpdateError (exit 1).
            with self.assertRaises(cli.UpdateError) as cm2:
                cli.http_get(
                    f"{base}/stream-err",
                    Path(tmp) / "no-such-dir" / "out",
                    max_bytes=10_000_000,
                    allow_insecure=True,
                )
            self.assertNotIsInstance(cm2.exception, cli.NetworkError)
            self.assertEqual(cm2.exception.exit_code, 1)

    def test_total_deadline_aborts_slowloris_stream(self) -> None:
        import time
        from http.server import BaseHTTPRequestHandler

        class SlowHandler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format, *args):  # noqa: A002
                pass

            def do_GET(self) -> None:  # noqa: N802
                status = 404 if self.path == "/slow-404" else 200
                self.send_response(status)
                self.send_header("Content-Length", "100")
                self.end_headers()
                try:
                    for _ in range(100):
                        self.wfile.write(b"x")
                        self.wfile.flush()
                        time.sleep(0.05)
                except (BrokenPipeError, ConnectionResetError):
                    pass

        base = self._start_server(SlowHandler)
        for path in ("/slow", "/slow-404"):
            t0 = time.monotonic()
            with (
                self.subTest(path=path),
                tempfile.TemporaryDirectory() as tmp,
                self.assertRaises(cli.NetworkError),
            ):
                cli.http_get(
                    f"{base}{path}",
                    Path(tmp) / "slow",
                    max_bytes=1024,
                    allow_insecure=True,
                    timeout=5,
                    total_timeout=0.15,
                )
            self.assertLess(time.monotonic() - t0, 1.5)

    def test_file_scheme_and_max_bytes_with_and_without_content_length(self) -> None:
        from http.server import BaseHTTPRequestHandler

        class SizeHandler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            disable_nagle_algorithm = True

            def log_message(self, format, *args):  # noqa: A002
                pass

            def do_GET(self) -> None:  # noqa: N802
                payload = b"X" * 2048
                self.send_response(200)
                if self.path == "/sized":
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)
                else:
                    self.send_header("Transfer-Encoding", "chunked")
                    self.end_headers()
                    try:
                        for i in range(0, len(payload), 256):
                            chunk = payload[i : i + 256]
                            self.wfile.write(f"{len(chunk):x}\r\n".encode() + chunk + b"\r\n")
                            self.wfile.flush()
                        self.wfile.write(b"0\r\n\r\n")
                    except (BrokenPipeError, ConnectionResetError):
                        pass

        base = self._start_server(SizeHandler)
        with tempfile.TemporaryDirectory() as tmp:
            # file:// scheme is always rejected as UpdateError (even with allow_insecure).
            with self.assertRaises(cli.UpdateError) as cm_file:
                cli.http_get("file:///etc/passwd", Path(tmp) / "f", max_bytes=1024, allow_insecure=True)
            self.assertNotIsInstance(cm_file.exception, cli.NetworkError)

            # Oversized response WITH Content-Length is rejected BEFORE opening dest.
            dest_sized = Path(tmp) / "no-such-dir" / "sized"
            with self.assertRaisesRegex(cli.UpdateError, "larger than") as cm_sized:
                cli.http_get(f"{base}/sized", dest_sized, max_bytes=512, allow_insecure=True)
            self.assertNotIsInstance(cm_sized.exception, cli.NetworkError)
            self.assertFalse(dest_sized.exists())

            # Oversized chunked response WITHOUT Content-Length aborts during read and cleans up.
            dest_chunked = Path(tmp) / "chunked"
            with self.assertRaisesRegex(cli.UpdateError, "larger than") as cm_chunked:
                cli.http_get(f"{base}/chunked", dest_chunked, max_bytes=512, allow_insecure=True)
            self.assertNotIsInstance(cm_chunked.exception, cli.NetworkError)
            self.assertFalse(dest_chunked.exists())

    def test_resolve_redirect_uses_head_and_reuses_keepalive(self) -> None:
        from http.server import BaseHTTPRequestHandler

        methods: list[tuple[str, str]] = []
        connections = 0

        class HeadHandler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            disable_nagle_algorithm = True

            def setup(self) -> None:
                nonlocal connections
                connections += 1
                super().setup()

            def log_message(self, format, *args):  # noqa: A002
                pass

            def do_HEAD(self) -> None:  # noqa: N802
                methods.append(("HEAD", self.path))
                if self.path == "/latest":
                    self.send_response(302)
                    self.send_header("Location", "/tag/v1.2.3")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                else:
                    self.send_response(200)
                    self.send_header("Content-Length", "999999")
                    self.end_headers()

        base = self._start_server(HeadHandler)
        with cli.HttpSession() as session:
            final = session.resolve_redirect(f"{base}/latest", allow_insecure=True)
            self.assertEqual(final, f"{base}/tag/v1.2.3")
            final2 = session.resolve_redirect(f"{base}/latest", allow_insecure=True)
            self.assertEqual(final2, f"{base}/tag/v1.2.3")
        self.assertEqual(methods, [("HEAD", "/latest"), ("HEAD", "/tag/v1.2.3")] * 2)
        self.assertEqual(connections, 1)


class GpgSignatureTests(unittest.TestCase):
    def test_expired_revoked_and_mismatched_key_signatures_are_rejected(self) -> None:
        import subprocess

        fp = "31DDDE24DDFAB679F42D7BD2BAA929FF1A7ECACE"
        keyid = fp[-16:]
        other_keyid = "0123456789ABCDEF"
        # Sanity: matching GOODSIG + VALIDSIG passes.
        good_out = (
            f"[GNUPG:] GOODSIG {keyid} Anthropic\n"
            f"[GNUPG:] VALIDSIG {fp} 2026-01-01 0 0 4 0 1 8 00 {fp}\n"
        )
        cli._check_gpg_signature(subprocess.CompletedProcess(["gpg"], 0, good_out, ""), fp, "InRelease")

        cases = [
            (
                "EXPKEYSIG",
                f"[GNUPG:] EXPKEYSIG {keyid} Anthropic\n"
                f"[GNUPG:] VALIDSIG {fp} 2026-01-01 0 0 4 0 1 8 00 {fp}\n",
            ),
            (
                "REVKEYSIG",
                f"[GNUPG:] REVKEYSIG {keyid} Anthropic\n"
                f"[GNUPG:] VALIDSIG {fp} 2026-01-01 0 0 4 0 1 8 00 {fp}\n",
            ),
            (
                "mismatched_goodsig_and_validsig",
                f"[GNUPG:] GOODSIG {other_keyid} Mallory\n"
                f"[GNUPG:] VALIDSIG {fp} 2026-01-01 0 0 4 0 1 8 00 {fp}\n",
            ),
        ]
        for label, stdout in cases:
            with self.subTest(case=label), self.assertRaises(cli.UpdateError):
                cli._check_gpg_signature(
                    subprocess.CompletedProcess(["gpg"], 0, stdout, ""), fp, "InRelease"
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
        cli.extract_data_archive(self.ctx, archive, self.dest)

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
            cli.extract_deb_data(self.ctx, deb, self.dest)

    def test_not_an_ar_archive(self) -> None:
        deb = self.tmp / "x.deb"
        deb.write_bytes(b"<html>404</html>")
        with self.assertRaises(cli.UpdateError):
            cli.extract_deb_data(self.ctx, deb, self.dest)

    def test_ar_negative_and_non_ascii_sizes_are_rejected(self) -> None:
        for raw_size in (b"-60       ", b"-1        ", b"+4        ", "²        ".encode()):
            header = b"debian-binary   " + b"0           0     0     100644  " + raw_size + b"`\n"
            self.assertEqual(len(header), 60)
            deb = self.tmp / "bad-size.deb"
            deb.write_bytes(b"!<arch>\n" + header)
            with self.subTest(raw_size=raw_size), self.assertRaises(cli.UpdateError):
                cli.extract_deb_data(self.ctx, deb, self.dest)

    def test_ar_truncated_member_is_rejected(self) -> None:
        header = f"{'data.tar':<16}{0:<12}{0:<6}{0:<6}{'100644':<8}{9999:<10}`\n".encode()
        deb = self.tmp / "trunc.deb"
        deb.write_bytes(b"!<arch>\n" + header + b"short")
        with self.assertRaises(cli.UpdateError):
            cli.extract_deb_data(self.ctx, deb, self.dest)

    @staticmethod
    def _compress_zst(data: bytes) -> bytes:
        try:
            from compression import zstd  # type: ignore[import-not-found]
        except ImportError:
            import subprocess

            return subprocess.run(
                ["zstd", "-q", "-c"], input=data, check=True, capture_output=True
            ).stdout
        return zstd.compress(data)

    @staticmethod
    def _block_stdlib_zstd():
        import builtins

        real_import = builtins.__import__

        def blocked(name, *args, **kwargs):
            if name == "compression" or name.startswith("compression."):
                raise ImportError("blocked for test")
            return real_import(name, *args, **kwargs)

        return mock.patch("builtins.__import__", side_effect=blocked)

    def test_corrupt_archives_raise_update_error(self) -> None:
        cases = (
            ("data.tar", b"not a tar archive" * 100),
            ("data.tar.xz", b"\xfd7zXZ\x00corrupt"),
            ("data.tar.gz", b"\x1f\x8bcorrupt"),
            ("data.tar.bz2", b"BZh9corrupt"),
            ("data.tar.zst", b"\x28\xb5\x2f\xfdcorrupt"),
        )
        for name, payload in cases:
            deb = self.tmp / f"corrupt-{name}.deb"
            deb.write_bytes(ar_archive([("debian-binary", b"2.0\n"), (name, payload)]))
            with self.subTest(name=name), self.assertRaises(cli.UpdateError):
                cli.extract_deb_data(self.ctx, deb, self.dest)
        if shutil.which("zstd"):
            deb = self.tmp / "corrupt-data.tar.zst.deb"
            with self._block_stdlib_zstd(), self.assertRaises(cli.UpdateError):
                cli.extract_deb_data(self.ctx, deb, self.dest)

    def test_conflicting_file_and_directory_entries_raise_update_error(self) -> None:
        with self.assertRaises(cli.UpdateError):
            self.extract(
                {
                    "usr/lib/claude-desktop/item": b"file",
                    "usr/lib/claude-desktop/item/child": b"nested",
                }
            )

    def test_max_extract_bytes_enforced_for_wanted_and_zst_stream(self) -> None:
        # Both a wanted file and an unwanted-prefix decompression bomb must abort
        # under both stdlib compression.zstd and the subprocess fallback.
        backends: list[tuple[str, contextlib.AbstractContextManager[object]]] = [
            ("default", contextlib.nullcontext())
        ]
        if shutil.which("zstd"):
            backends.append(("subprocess", self._block_stdlib_zstd()))
        for path in ("usr/lib/claude-desktop/big.bin", "usr/share/doc/claude-desktop/bomb.bin"):
            big_tar = build_data_tar({path: b"A" * 100_000})
            zst_bytes = self._compress_zst(big_tar)
            deb = self.tmp / "big.deb"
            deb.write_bytes(ar_archive([("debian-binary", b"2.0\n"), ("data.tar.zst", zst_bytes)]))
            for label, ctx_mgr in backends:
                dest = self.tmp / f"bomb-{label}-{Path(path).stem}"
                dest.mkdir(exist_ok=True)
                with (
                    self.subTest(path=path, backend=label),
                    ctx_mgr,
                    mock.patch.object(cli, "MAX_EXTRACT_BYTES", 4096),
                    self.assertRaises(cli.UpdateError),
                ):
                    cli.extract_deb_data(self.ctx, deb, dest)
                self.assertEqual([p.name for p in self.tmp.glob("data.tar*")], [])

    def test_zst_streams_without_intermediate_files_both_backends(self) -> None:
        # Include >64 KiB trailing zero padding after tar EOF to prove subprocess
        # zstd drains the stream cleanly without dying with SIGPIPE.
        tar_bytes = build_data_tar(default_files("1.0.0")) + (b"\x00" * 131072)
        zst_bytes = self._compress_zst(tar_bytes)
        deb = self.tmp / "ok.deb"
        deb.write_bytes(ar_archive([("debian-binary", b"2.0\n"), ("data.tar.zst", zst_bytes)]))

        dest1 = self.tmp / "r1"
        dest1.mkdir()
        cli.extract_deb_data(self.ctx, deb, dest1)
        self.assertTrue((dest1 / "usr/lib/claude-desktop/claude-desktop").is_file())
        self.assertEqual([p.name for p in self.tmp.glob("data.tar*")], [])

        if shutil.which("zstd"):
            dest2 = self.tmp / "r2"
            dest2.mkdir()
            with self._block_stdlib_zstd():
                cli.extract_deb_data(self.ctx, deb, dest2)
            self.assertTrue((dest2 / "usr/lib/claude-desktop/claude-desktop").is_file())
            self.assertEqual([p.name for p in self.tmp.glob("data.tar*")], [])

    def test_zst_subprocess_timeout_and_missing_binary(self) -> None:
        import subprocess
        import sys
        import time

        tar_bytes = build_data_tar(default_files("1.0.0"))
        deb = self.tmp / "stall.deb"
        deb.write_bytes(ar_archive([("debian-binary", b"2.0\n"), ("data.tar.zst", tar_bytes)]))

        with (
            self._block_stdlib_zstd(),
            mock.patch.object(cli.subprocess, "Popen", side_effect=FileNotFoundError("zstd")),
            self.assertRaisesRegex(cli.UpdateError, "zstd is required"),
        ):
            cli.extract_deb_data(self.ctx, deb, self.dest)

        real_popen = subprocess.Popen

        def slow_popen(_cmd, **kwargs):
            return real_popen(
                [sys.executable, "-c", "import time; time.sleep(5)"], **kwargs
            )

        t0 = time.monotonic()
        with (
            self._block_stdlib_zstd(),
            mock.patch.object(cli, "ZSTD_TIMEOUT", 0.15),
            mock.patch.object(cli.subprocess, "Popen", side_effect=slow_popen),
            self.assertRaisesRegex(cli.UpdateError, "timed out"),
        ):
            cli.extract_deb_data(self.ctx, deb, self.dest)
        self.assertLess(time.monotonic() - t0, 2.0)

    def test_max_extract_files_limit_is_enforced(self) -> None:
        members = {f"usr/lib/claude-desktop/f{i}": b"x" for i in range(10)}
        with (
            mock.patch.object(cli, "MAX_EXTRACT_FILES", 5),
            self.assertRaises(cli.UpdateError),
        ):
            self.extract(members)


class ArchiveFormatTests(unittest.TestCase):
    def test_gzip_data_archive(self) -> None:
        # Not every Debian package uses xz.
        tmp = Path(tempfile.mkdtemp(prefix="cu-arfmt-"))
        self.addCleanup(lambda: shutil.rmtree(tmp, ignore_errors=True))
        data = build_data_tar(default_files("1.0.0"))
        deb = ar_archive([("debian-binary", b"2.0\n"), ("data.tar.gz", gzip.compress(data))])
        pkg = tmp / "p.deb"
        pkg.write_bytes(deb)
        with cli.open_ar_data_member(pkg) as (name, stream):
            self.assertEqual(name, "data.tar.gz")
            with gzip.GzipFile(fileobj=stream) as gz, tarfile.open(fileobj=gz, mode="r|") as tf:
                self.assertIn("./usr/lib/claude-desktop/claude-desktop", tf.getnames())


class PathsTests(unittest.TestCase):
    def test_xdg_overrides_must_be_absolute(self) -> None:
        paths = cli.Paths.from_env(
            {
                "HOME": "/home/u",
                "XDG_DATA_HOME": "relative/dir",
                "XDG_CONFIG_HOME": "/cfg",
                "XDG_CACHE_HOME": "/cache",
            }
        )
        self.assertEqual(paths.data_home, Path("/home/u/.local/share"))
        self.assertEqual(paths.config_home, Path("/cfg"))
        self.assertEqual(paths.cache_dir, Path("/cache"))
        self.assertEqual(paths.app_root, Path("/home/u/.local/share/claude-desktop-fedora"))

        fallback = cli.Paths.from_env({"HOME": "/home/u", "XDG_CACHE_HOME": "rel"})
        self.assertEqual(fallback.cache_dir, Path("/home/u/.cache"))


class SystemdQuoteTests(unittest.TestCase):
    def test_quote(self) -> None:
        self.assertEqual(
            cli.systemd_quote("/home/u/.local/bin/claude-update"),
            "/home/u/.local/bin/claude-update",
        )
        self.assertEqual(cli.systemd_quote("/home/a b/x"), '"/home/a b/x"')
        self.assertEqual(cli.systemd_quote("/h/50%/x"), "/h/50%%/x")

    def test_rejects_control_chars(self) -> None:
        for bad in ("/h/a\nb", "/h/a\rb", "/h/a\x00b"):
            with self.subTest(bad=bad), self.assertRaises(cli.UpdateError):
                cli.systemd_quote(bad)

    def test_swap_symlink_cleans_up_temp_link_on_replace_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            link = Path(tmp) / "current"
            with (
                mock.patch.object(cli.os, "replace", side_effect=OSError("boom")),
                self.assertRaises(OSError),
            ):
                cli.swap_symlink(link, "versions/1.0.0")
            self.assertFalse((Path(tmp) / ".current.new").exists())
            self.assertFalse((Path(tmp) / ".current.new").is_symlink())


class HelperTests(unittest.TestCase):
    def test_validate_layout_checks_executable_and_desktop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaisesRegex(cli.UpdateError, "claude-desktop"):
                cli.validate_layout(root)

            binary = root / cli.APP_SUBDIR / "claude-desktop"
            binary.parent.mkdir(parents=True)
            binary.write_bytes(b"#!/bin/sh\n")
            binary.chmod(0o644)
            with self.assertRaisesRegex(cli.UpdateError, "claude-desktop"):
                cli.validate_layout(root)

            binary.chmod(0o755)
            with self.assertRaisesRegex(cli.UpdateError, r"\.desktop"):
                cli.validate_layout(root)

            desktop = root / "usr/share/applications" / f"{cli.APP_ID}.desktop"
            desktop.parent.mkdir(parents=True)
            desktop.write_text("[Desktop Entry]\n")
            cli.validate_layout(root)

    def test_locked_blocks_reentrant_acquisition_and_releases(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            paths = cli.Paths(home, home / "d", home / "c", home / "s")
            with (
                cli.locked(paths),
                self.assertRaisesRegex(cli.UpdateError, "already running"),
                cli.locked(paths),
            ):
                pass
            with cli.locked(paths):
                self.assertTrue((paths.state_dir / "lock").is_file())

    def test_deb_arch_mapping_and_unsupported(self) -> None:
        for machine, expected in (("x86_64", "amd64"), ("aarch64", "arm64"), ("arm64", "arm64")):
            with self.subTest(machine=machine), mock.patch.object(cli.platform, "machine", return_value=machine):
                self.assertEqual(cli.deb_arch(), expected)
        with mock.patch.object(cli.platform, "machine", return_value="riscv64"), self.assertRaises(
            cli.UpdateError
        ):
            cli.deb_arch()

    def test_run_command_missing_binary_and_timeout(self) -> None:
        import sys

        missing = cli.run_command(["definitely-no-such-binary-claude-update-test"])
        self.assertEqual(missing.returncode, 127)
        timed_out = cli.run_command([sys.executable, "-c", "import time; time.sleep(5)"], timeout=0.1)
        self.assertEqual(timed_out.returncode, 124)

    def test_check_free_space_enforces_minimum_and_walks_up_missing_parents(self) -> None:
        from collections import namedtuple

        Usage = namedtuple("usage", "total used free")
        with tempfile.TemporaryDirectory() as tmp:
            deep = Path(tmp) / "missing" / "leaf"
            with mock.patch.object(
                cli.shutil, "disk_usage", return_value=Usage(10**10, 0, cli.MIN_FREE_BYTES)
            ):
                cli.check_free_space(deep)
            with (
                mock.patch.object(
                    cli.shutil, "disk_usage", return_value=Usage(10**10, 0, cli.MIN_FREE_BYTES - 1)
                ),
                self.assertRaisesRegex(cli.UpdateError, "not enough free space"),
            ):
                cli.check_free_space(deep)

    def test_write_file_atomic_fsyncs_file_before_replace_and_parent_dir_after(self) -> None:
        import os

        with tempfile.TemporaryDirectory() as tmp:
            real_home = Path(tmp) / "var" / "home"
            real_home.mkdir(parents=True)
            link_home = Path(tmp) / "home"
            link_home.symlink_to(real_home)
            target = link_home / "state" / "manifest.json"
            payload = b'{"version": "1.2.3"}\n'

            events: list[tuple[str, int | bool]] = []
            closed_fds: list[int] = []
            dir_fds: list[int] = []
            real_fsync = os.fsync
            real_replace = os.replace
            real_close = os.close

            def record_fsync(fd: int) -> None:
                st = os.fstat(fd)
                if stat.S_ISDIR(st.st_mode):
                    self.assertTrue(os.path.samestat(st, os.stat(target.parent)))
                    dir_fds.append(fd)
                    events.append(("fsync_dir", fd))
                elif stat.S_ISREG(st.st_mode):
                    self.assertEqual(st.st_size, len(payload))
                    self.assertEqual(stat.S_IMODE(st.st_mode), 0o644)
                    events.append(("fsync_file", st.st_size))
                else:
                    self.fail(f"unexpected fd mode: {st.st_mode}")
                real_fsync(fd)

            def record_replace(src: str | Path, dst: str | Path) -> None:
                events.append(("replace", True))
                real_replace(src, dst)

            def record_close(fd: int) -> None:
                closed_fds.append(fd)
                real_close(fd)

            with (
                mock.patch.object(cli.os, "fsync", side_effect=record_fsync),
                mock.patch.object(cli.os, "replace", side_effect=record_replace),
                mock.patch.object(cli.os, "close", side_effect=record_close),
            ):
                cli.write_file_atomic(target, payload, mode=0o644)

            self.assertEqual(target.read_bytes(), payload)
            self.assertEqual(stat.S_IMODE(os.stat(target).st_mode), 0o644)
            self.assertEqual([p.name for p in target.parent.iterdir()], ["manifest.json"])
            self.assertEqual(
                [name for name, _ in events],
                ["fsync_file", "replace", "fsync_dir"],
            )
            self.assertEqual(len(dir_fds), 1)
            self.assertIn(dir_fds[0], closed_fds)

            # A failure during file fsync must preserve the old file and remove the temp file.
            def fail_file_fsync(fd: int) -> None:
                if stat.S_ISREG(os.fstat(fd).st_mode):
                    raise OSError("simulated EIO")
                real_fsync(fd)

            with (
                mock.patch.object(cli.os, "fsync", side_effect=fail_file_fsync),
                self.assertRaisesRegex(OSError, "simulated EIO"),
            ):
                cli.write_file_atomic(target, b"corrupted", mode=0o644)
            self.assertEqual(target.read_bytes(), payload)
            self.assertEqual([p.name for p in target.parent.iterdir()], ["manifest.json"])

            # A failure during dir fsync must still close dir_fd and propagate the error.
            failed_dir_fds: list[int] = []
            closed_fds.clear()

            def fail_dir_fsync(fd: int) -> None:
                if stat.S_ISDIR(os.fstat(fd).st_mode):
                    failed_dir_fds.append(fd)
                    raise OSError("simulated dir EIO")
                real_fsync(fd)

            with (
                mock.patch.object(cli.os, "fsync", side_effect=fail_dir_fsync),
                mock.patch.object(cli.os, "close", side_effect=record_close),
                self.assertRaisesRegex(OSError, "simulated dir EIO"),
            ):
                cli.write_file_atomic(target, b'{"version": "1.2.4"}\n', mode=0o644)
            self.assertEqual(len(failed_dir_fds), 1)
            self.assertIn(failed_dir_fds[0], closed_fds)


if __name__ == "__main__":
    unittest.main()
