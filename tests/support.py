"""Shared helpers: load the CLI, and a mock signed APT repository served over HTTP."""

from __future__ import annotations

import atexit
import functools
import gzip
import hashlib
import importlib.machinery
import importlib.util
import io
import lzma
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import ModuleType
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
CLI_PATH = ROOT / "claude-update"

APP_SCRIPT = """#!/bin/sh
printf 'argc=%d\\n' "$#"
printf 'args='
for a in "$@"; do
    printf '[%s]' "$a"
done
printf '\\n'
printf 'GTK_THEME=%s\\n' "${GTK_THEME:-}"
printf 'CHROME_DESKTOP=%s\\n' "${CHROME_DESKTOP:-}"
printf 'PATH=%s\\n' "$PATH"
"""


def load_cli() -> ModuleType:
    loader = importlib.machinery.SourceFileLoader("claude_update", str(CLI_PATH))
    spec = importlib.util.spec_from_loader("claude_update", loader)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["claude_update"] = module
    loader.exec_module(module)
    return module


cli = load_cli()


def default_files(version: str) -> dict[str, bytes | tuple[bytes, int] | str]:
    """Members of the fake data archive: path -> bytes, (bytes, mode) or symlink target str."""
    return {
        "usr/lib/claude-desktop/claude-desktop": (APP_SCRIPT.encode(), 0o755),
        "usr/lib/claude-desktop/version.txt": version.encode(),
        "usr/lib/claude-desktop/resources/linux-mime/com.anthropic.Claude.xml": b"<mime/>",
        "usr/lib/claude-desktop/resources/gnome-search-provider/"
        "com.anthropic.Claude.search-provider.ini": b"[Shell Search Provider]\n",
        "usr/lib/claude-desktop/resources/gnome-search-provider/"
        "com.anthropic.Claude.SearchProvider.service": (
            b"[D-BUS Service]\nName=com.anthropic.Claude.SearchProvider\n"
            b"Exec=/usr/lib/claude-desktop/search-provider\n"
        ),
        "usr/share/applications/com.anthropic.Claude.desktop": (
            b"[Desktop Entry]\nName=Claude\nExec=claude-desktop %u\nIcon=claude-desktop\n"
            b"MimeType=x-scheme-handler/claude;\n"
        ),
        "usr/share/icons/hicolor/256x256/apps/claude-desktop.png": b"\x89PNG fake",
        "usr/bin/claude-desktop": "../lib/claude-desktop/claude-desktop",
        "usr/share/doc/claude-desktop/copyright": b"ignored",
    }


def build_data_tar(members: dict[str, bytes | tuple[bytes, int] | str], *, extra=None) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tf:
        for name, value in members.items():
            info = tarfile.TarInfo("./" + name)
            if isinstance(value, str):
                info.type = tarfile.SYMTYPE
                info.linkname = value
                tf.addfile(info)
                continue
            data, mode = value if isinstance(value, tuple) else (value, 0o644)
            info.size = len(data)
            info.mode = mode
            tf.addfile(info, io.BytesIO(data))
        for info, data in extra or []:
            tf.addfile(info, io.BytesIO(data) if data is not None else None)
    return buf.getvalue()


def ar_archive(members: list[tuple[str, bytes]]) -> bytes:
    out = b"!<arch>\n"
    for name, data in members:
        header = f"{name:<16}{0:<12}{0:<6}{0:<6}{'100644':<8}{len(data):<10}`\n"
        out += header.encode() + data + (b"\n" if len(data) % 2 else b"")
    return out


def build_deb(data_tar: bytes) -> bytes:
    return ar_archive(
        [
            ("debian-binary", b"2.0\n"),
            ("control.tar.xz", lzma.compress(build_data_tar({"control": b"Package: x\n"}))),
            ("data.tar.xz", lzma.compress(data_tar)),
        ]
    )


def run(args: list[str], **kwargs) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, check=True, text=True, capture_output=True, **kwargs)


class GpgKey:
    """A throwaway signing key in its own GNUPGHOME."""

    def __init__(self, tmp: Path, name: str) -> None:
        self.home = tmp / f"gnupg-{name}"
        self.home.mkdir(mode=0o700)
        run(
            [
                "gpg", "--homedir", str(self.home), "--batch", "--passphrase", "",
                "--quick-generate-key", f"{name} <{name}@example.invalid>", "ed25519", "sign", "never",
            ]
        )  # fmt: skip
        listing = run(
            ["gpg", "--homedir", str(self.home), "--with-colons", "--fingerprint", "--list-keys"]
        ).stdout
        self.fingerprint = next(
            line.split(":")[9] for line in listing.splitlines() if line.startswith("fpr:")
        )
        self.armored = run(["gpg", "--homedir", str(self.home), "--armor", "--export"]).stdout

    def clearsign(self, text: str) -> str:
        proc = subprocess.run(
            ["gpg", "--homedir", str(self.home), "--batch", "--yes", "--clearsign"],
            input=text, check=True, text=True, capture_output=True,
        )  # fmt: skip
        return proc.stdout

    def detach_sign(self, data: bytes) -> bytes:
        proc = subprocess.run(
            ["gpg", "--homedir", str(self.home), "--batch", "--yes", "--armor", "--detach-sign"],
            input=data, check=True, capture_output=True,
        )  # fmt: skip
        return proc.stdout

    def close(self) -> None:
        subprocess.run(
            ["gpgconf", "--homedir", str(self.home), "--kill", "all"],
            check=False,
            capture_output=True,
        )


_GPG_CACHE_DIR: Path | None = None
_GPG_KEY_CACHE: dict[str, GpgKey] = {}


def _cleanup_gpg_cache() -> None:
    for key in _GPG_KEY_CACHE.values():
        key.close()
    _GPG_KEY_CACHE.clear()
    if _GPG_CACHE_DIR is not None:
        shutil.rmtree(_GPG_CACHE_DIR, ignore_errors=True)


atexit.register(_cleanup_gpg_cache)


def cached_gpg_key(name: str) -> GpgKey:
    """Return a process-cached read-only signing key (cleaned up at exit)."""
    global _GPG_CACHE_DIR
    if name not in _GPG_KEY_CACHE:
        if _GPG_CACHE_DIR is None:
            _GPG_CACHE_DIR = Path(tempfile.mkdtemp(prefix="cu-gpgcache-"))
        _GPG_KEY_CACHE[name] = GpgKey(_GPG_CACHE_DIR, name)
    return _GPG_KEY_CACHE[name]


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A002
        pass


class MockRepo:
    """A signed APT repository for claude-desktop, served on 127.0.0.1."""

    def __init__(self, tmp: Path, key: GpgKey) -> None:
        self.root = tmp / "repo"
        self.root.mkdir()
        self.key = key
        self.entries: list[dict[str, str]] = []
        self.valid_until = "Fri, 01 Jan 2100 00:00:00 UTC"
        self.arch = cli.deb_arch()
        self.signer = key
        self.detached_release = False
        self.publish_gz = False
        self.tamper_packages_gz = False
        self.requested_paths: list[str] = []
        self.status_overrides: dict[str, int] = {}
        requested = self.requested_paths
        overrides = self.status_overrides

        class RecordingHandler(_QuietHandler):
            protocol_version = "HTTP/1.1"
            disable_nagle_algorithm = True

            def do_GET(self) -> None:  # noqa: N802
                requested.append(self.path)
                if self.path in overrides:
                    self.send_response(overrides[self.path])
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                super().do_GET()

        class QuietRepoServer(ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, request, client_address) -> None:
                pass

        handler = functools.partial(RecordingHandler, directory=str(self.root))
        self.server = QuietRepoServer(("127.0.0.1", 0), handler)
        self.thread = threading.Thread(
            target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
        )
        self.thread.start()
        (self.root / "key.asc").write_text(key.armored)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def upstream(self, **overrides):
        values = dict(
            repo_url=self.url,
            key_url=f"{self.url}/key.asc",
            key_fingerprint=self.key.fingerprint,
            allow_insecure=True,
        )
        values.update(overrides)
        return cli.Upstream(**values)

    def publish(
        self,
        version: str,
        *,
        files=None,
        extra=None,
        replace: bool = False,
        tamper_deb: bool = False,
        tamper_packages: bool = False,
    ) -> bytes:
        data_tar = build_data_tar(
            files if files is not None else default_files(version), extra=extra
        )
        deb = build_deb(data_tar)
        filename = f"pool/main/c/claude-desktop/claude-desktop_{version}_{self.arch}.deb"
        path = self.root / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        if tamper_deb:
            # Same size, different content: only the checksum can catch this.
            path.write_bytes(deb[:-1] + bytes([deb[-1] ^ 0xFF]))
        else:
            path.write_bytes(deb)
        entry = {
            "Package": "claude-desktop",
            "Version": version,
            "Architecture": self.arch,
            "Filename": filename,
            "Size": str(len(deb)),
            "SHA256": hashlib.sha256(deb).hexdigest(),
        }
        if replace:
            self.entries = [e for e in self.entries if e["Version"] != version]
        self.entries.append(entry)
        self.write_index(tamper_packages=tamper_packages)
        return deb

    def write_index(self, *, tamper_packages: bool = False) -> None:
        packages = "\n".join(
            "".join(f"{k}: {v}\n" for k, v in entry.items()) for entry in self.entries
        )
        pdir = self.root / "dists/stable/main" / f"binary-{self.arch}"
        pdir.mkdir(parents=True, exist_ok=True)
        data = packages.encode()
        if tamper_packages and data:
            # Same size, different content: only the checksum can catch this.
            (pdir / "Packages").write_bytes(data[:-1] + bytes([data[-1] ^ 0xFF]))
        else:
            (pdir / "Packages").write_bytes(data)
        sha_lines = [
            f" {hashlib.sha256(data).hexdigest()} {len(data)} main/binary-{self.arch}/Packages\n"
        ]
        if self.publish_gz:
            gz_data = gzip.compress(data)
            if self.tamper_packages_gz and gz_data:
                (pdir / "Packages.gz").write_bytes(gz_data[:-1] + bytes([gz_data[-1] ^ 0xFF]))
            else:
                (pdir / "Packages.gz").write_bytes(gz_data)
            sha_lines.append(
                f" {hashlib.sha256(gz_data).hexdigest()} {len(gz_data)} "
                f"main/binary-{self.arch}/Packages.gz\n"
            )
        else:
            (pdir / "Packages.gz").unlink(missing_ok=True)
        release = (
            "Origin: Mock\nSuite: stable\n"
            f"Valid-Until: {self.valid_until}\n"
            "SHA256:\n" + "".join(sha_lines)
        )
        dists = self.root / "dists/stable"
        for name in ("InRelease", "Release", "Release.gpg"):
            (dists / name).unlink(missing_ok=True)
        if self.detached_release:
            raw = release.encode()
            (dists / "Release").write_bytes(raw)
            (dists / "Release.gpg").write_bytes(self.signer.detach_sign(raw))
        else:
            (dists / "InRelease").write_text(self.signer.clearsign(release))

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


class FakeTools:
    """Replacement for cli.run_command: real gpg, everything else is recorded and succeeds."""

    def __init__(self) -> None:
        self.real = cli.run_command
        self.calls: list[list[str]] = []
        self.timer_active = True
        self.systemd_available = True
        self.timer_enable_ok = True
        self.notify_daemon = True
        self.busctl_missing = False
        self.systemd_run_ok = True
        self.notify_stdout = ""
        self.notify_returncode = 0
        self.groups_stdout = "wheel kvm\n"
        self.keyring_ok = True
        self.keyring_locked = False
        self.keyring_status_stdout = (
            "Comm=gnome-keyring-d\nExe=/usr/bin/gnome-keyring-daemon\n"
        )
        self.kwallet_service: str | None = None
        self.kwallet_empty = False
        self.gnome_extensions_stdout = "appindicatorsupport@rgcjonas.gmail.com\n"

    def __call__(self, args, **kwargs):
        args = list(args)
        if args[0] in {"gpg", "gpgconf"}:
            return self.real(args, **kwargs)
        self.calls.append(args)
        code = 0
        stdout = ""
        if (
            args[:3] == ["systemctl", "--user", "show-environment"] and not self.systemd_available
        ) or (args[:3] == ["systemctl", "--user", "enable"] and not self.timer_enable_ok):
            code = 1
        elif args[:3] == ["systemctl", "--user", "is-active"] and not self.timer_active:
            code = 3
        elif args[:4] == ["busctl", "--user", "status", "org.freedesktop.Notifications"]:
            if self.busctl_missing:
                code = 127
            elif not self.notify_daemon:
                code = 1
        elif args[:4] == ["busctl", "--user", "status", "org.freedesktop.secrets"]:
            if not self.keyring_ok:
                code = 1
            else:
                stdout = self.keyring_status_stdout
        elif args[:3] == ["busctl", "--user", "status"] and len(args) >= 4 and args[3] in {
            "org.kde.kwalletd6",
            "org.kde.kwalletd5",
        }:
            if self.kwallet_service != args[3].removeprefix("org.kde."):
                code = 1
        elif args[:4] == ["busctl", "--user", "get-property", "org.freedesktop.secrets"]:
            if not self.keyring_ok:
                code = 1
            else:
                stdout = "b true\n" if self.keyring_locked else "b false\n"
        elif args[:3] == ["busctl", "--user", "call"] and len(args) >= 4 and args[3].startswith(
            "org.kde.kwalletd"
        ):
            stdout = "as 0\n" if self.kwallet_empty else 'as 1 "kdewallet"\n'
        elif args[0] == "gdbus":
            stdout = "(true,)\n" if self.notify_daemon else "(false,)\n"
        elif args[0] == "systemd-run" and not self.systemd_run_ok:
            code = 1
        elif args[0] == "notify-send":
            code = self.notify_returncode
            stdout = self.notify_stdout
        elif args == ["id", "-nG"]:
            stdout = self.groups_stdout
        elif args[:2] == ["gnome-extensions", "list"]:
            stdout = self.gnome_extensions_stdout
        elif args[0] == "update-desktop-database" and len(args) > 1 and Path(args[1]).is_dir():
            (Path(args[1]) / "mimeinfo.cache").touch()
        elif args[0] == "update-mime-database" and len(args) > 1 and Path(args[1]).is_dir():
            (Path(args[1]) / "mime.cache").touch()
        elif args[:3] == ["gtk-update-icon-cache", "-f", "-t"] and len(args) > 3 and Path(args[3]).is_dir():
            (Path(args[3]) / "icon-theme.cache").touch()
        return subprocess.CompletedProcess(args, code, stdout, "")

    def ran(self, *prefix: str) -> bool:
        return any(call[: len(prefix)] == list(prefix) for call in self.calls)


class CliBaseTestCase(unittest.TestCase):
    """A temporary HOME, mocked external tools, and a captured-output context."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="cu-test-"))
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))

        home = self.tmp / "home"
        home.mkdir()
        self.paths = cli.Paths(
            home=home,
            data_home=home / ".local/share",
            config_home=home / ".config",
            state_home=home / ".local/state",
        )
        self.tools = FakeTools()
        for patcher in (
            mock.patch.object(cli, "run_command", self.tools),
            mock.patch.object(cli.os, "geteuid", return_value=1000),
            mock.patch.object(cli, "check_free_space"),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.out = io.StringIO()
        self.err = io.StringIO()

    def _default_upstream(self):
        return cli.Upstream()

    def main(self, *argv: str, upstream=None) -> int:
        return cli.main(
            list(argv),
            paths=self.paths,
            upstream=upstream or self._default_upstream(),
            out=self.out,
            err=self.err,
        )


class RepoTestCase(CliBaseTestCase):
    """CliBaseTestCase plus a local mock signed APT repository."""

    def setUp(self) -> None:
        super().setUp()
        self.key = cached_gpg_key("anthropic-mock")
        self.repo = MockRepo(self.tmp, self.key)
        self.addCleanup(self.repo.close)

    def _default_upstream(self):
        return self.repo.upstream()
