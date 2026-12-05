"""Run the generated launcher and xdg-open shim against a fake app."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

if __package__:
    from .support import APP_SCRIPT, cli
else:
    from support import APP_SCRIPT, cli


class LauncherTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._class_tmp = Path(tempfile.mkdtemp(prefix="cu-launcher-"))
        home = cls._class_tmp / "home"
        home.mkdir()
        cls.paths = cli.Paths(
            home=home,
            data_home=home / ".local/share",
            config_home=home / ".config",
            state_home=home / ".local/state",
        )
        cli.install_launchers(cls.paths)
        ver = cls.paths.versions_dir / "1.0.0"
        ver.mkdir(parents=True)
        binary = ver / "claude-desktop"
        binary.write_text(APP_SCRIPT)
        binary.chmod(0o755)
        os.symlink("versions/1.0.0", cls.paths.current)

    @classmethod
    def tearDownClass(cls) -> None:
        shutil.rmtree(cls._class_tmp, ignore_errors=True)

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="cu-launcher-test-"))
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))
        self.fakebin = self.tmp / "fakebin"
        self.fakebin.mkdir()

    def fake_tool(self, name: str, body: str) -> None:
        path = self.fakebin / name
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(0o755)

    def launch(self, *args: str, **env: str) -> dict[str, str]:
        # Keep PATH restricted to fakebin so host /usr/bin/gsettings never leaks in.
        full_env = {"PATH": str(self.fakebin), "HOME": str(self.paths.home)}
        full_env.update(env)
        proc = subprocess.run(
            [str(self.paths.launcher), *args],
            env=full_env,
            text=True,
            capture_output=True,
            check=True,
        )
        return dict(line.partition("=")[::2] for line in proc.stdout.splitlines())

    def test_arguments_are_passed_through(self) -> None:
        result = self.launch("claude://login?x=1", "two words", "a   b")
        self.assertEqual(result["argc"], "3")
        self.assertEqual(result["args"], "[claude://login?x=1][two words][a   b]")

    def test_dark_gnome_gets_a_dark_gtk_theme(self) -> None:
        self.fake_tool("gsettings", "echo \"'prefer-dark'\"")
        # The launcher must match gsettings output in POSIX sh without spawning grep.
        self.fake_tool("grep", 'echo "unexpected grep invocation" >&2; exit 99')
        self.assertEqual(self.launch()["GTK_THEME"], "Adwaita:dark")

    def test_light_gnome_is_left_alone(self) -> None:
        self.fake_tool("gsettings", "echo \"'default'\"")
        self.assertEqual(self.launch()["GTK_THEME"], "")

    def test_no_gsettings_is_fine(self) -> None:
        self.assertEqual(self.launch()["GTK_THEME"], "")

    def test_user_theme_wins(self) -> None:
        self.fake_tool("gsettings", "echo \"'prefer-dark'\"")
        self.assertEqual(self.launch(GTK_THEME="Mine")["GTK_THEME"], "Mine")

    def test_dark_fix_can_be_disabled(self) -> None:
        self.fake_tool("gsettings", "echo \"'prefer-dark'\"")
        self.assertEqual(self.launch(CLAUDE_UPDATE_NO_DARK_FIX="1")["GTK_THEME"], "")

    def test_gnome_skips_the_global_shortcut_request(self) -> None:
        gnome = self.launch("two words", XDG_CURRENT_DESKTOP="GNOME")
        self.assertEqual(gnome["argc"], "2")
        self.assertEqual(gnome["args"], "[--disable-features=GlobalShortcutsPortal][two words]")
        self.assertEqual(self.launch("two words", XDG_CURRENT_DESKTOP="KDE")["args"], "[two words]")
        self.assertEqual(
            self.launch("two words", XDG_CURRENT_DESKTOP="Hyprland")["args"], "[two words]"
        )

    def test_shim_dir_is_first_on_path(self) -> None:
        self.assertTrue(self.launch()["PATH"].startswith(str(self.paths.shim_dir) + ":"))

    def test_empty_path_has_no_trailing_colon(self) -> None:
        self.assertEqual(self.launch(PATH="")["PATH"], str(self.paths.shim_dir))

    def test_xdg_open_shim_drops_chrome_desktop_and_does_not_recurse(self) -> None:
        self.fake_tool("xdg-open", 'echo "opened:$1 CD=${CHROME_DESKTOP:-} PATH=$PATH"')
        glob_dir = self.tmp / "dir with * ? spaces"
        glob_dir.mkdir()
        shim = str(self.paths.shim_dir)
        cases = [
            ("first", f"{shim}:{self.fakebin}:/usr/bin:/bin"),
            ("middle", f"/other:{shim}:{self.fakebin}:/usr/bin:/bin"),
            ("duplicate", f"{shim}:{shim}:{self.fakebin}:/usr/bin:/bin"),
            ("trailing_slash", f"{shim}/:{self.fakebin}:/usr/bin:/bin"),
            ("double_trailing_slash", f"{shim}//:{self.fakebin}:/usr/bin:/bin"),
            ("spaces_and_globs", f"{glob_dir}:{shim}:{self.fakebin}:/usr/bin:/bin"),
        ]
        for label, path_val in cases:
            with self.subTest(case=label):
                env = {
                    "PATH": path_val,
                    "CHROME_DESKTOP": "com.anthropic.Claude.desktop",
                }
                proc = subprocess.run(
                    [str(self.paths.shim_dir / "xdg-open"), "https://example.invalid"],
                    env=env,
                    text=True,
                    capture_output=True,
                    check=True,
                    timeout=5,
                )
                out = proc.stdout.strip()
                self.assertTrue(out.startswith("opened:https://example.invalid CD= PATH="), out)
                out_path = out.partition("PATH=")[2]
                self.assertTrue(all(p.rstrip("/") != shim for p in out_path.split(":")), out_path)
                if label == "spaces_and_globs":
                    self.assertIn(str(glob_dir), out_path.split(":"))

        # PATH containing only the shim must fail cleanly (127) rather than looping.
        only_shim = subprocess.run(
            [str(self.paths.shim_dir / "xdg-open"), "https://example.invalid"],
            env={"PATH": shim, "CHROME_DESKTOP": "com.anthropic.Claude.desktop"},
            text=True,
            capture_output=True,
            check=False,
            timeout=5,
        )
        self.assertEqual(only_shim.returncode, 127)

    def test_paths_with_spaces(self) -> None:
        spaced = self.tmp / "my home"
        spaced.mkdir()

        paths = cli.Paths(spaced, spaced / "d", spaced / "c", spaced / "s")
        cli.install_launchers(paths)
        (paths.current).parent.mkdir(parents=True, exist_ok=True)
        real = paths.app_root / "versions" / "x"
        real.mkdir(parents=True)
        (real / "claude-desktop").write_text(
            "#!/bin/sh\nprintf 'ok:'\nfor a in \"$@\"; do printf '[%s]' \"$a\"; done\nprintf '\\n'\n"
        )
        (real / "claude-desktop").chmod(0o755)
        os.symlink("versions/x", paths.current)
        proc = subprocess.run(
            [str(paths.launcher), "a b", "c"],
            env={"PATH": str(self.fakebin), "HOME": str(spaced)},
            text=True,
            capture_output=True,
            check=True,
        )
        self.assertEqual(proc.stdout.strip(), "ok:[a b][c]")
        self.assertTrue(Path(paths.shim_dir / "xdg-open").exists())


if __name__ == "__main__":
    unittest.main()
