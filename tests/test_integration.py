#!/usr/bin/env python3

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from hypraesthetic.apply import ApplyEngine
from hypraesthetic.prefs import Prefs
from tests.test_theme import V2_TOML


ALL_COMPONENTS_TOML = V2_TOML
for _component in (
    "hyprland",
    "waybar",
    "hyprwave",
    "eww",
    "rofi",
    "kitty",
    "gtk",
    "dunst",
    "nvim",
):
    ALL_COMPONENTS_TOML = ALL_COMPONENTS_TOML.replace(
        f"{_component} = false", f"{_component} = true"
    )


class IntegrationModeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name) / "home"
        self.home.mkdir()
        self.old_home = os.environ.get("HOME")
        os.environ["HOME"] = str(self.home)
        self.repo = Path(self.tmp.name) / "repo"
        theme = self.repo / "themes" / "sample"
        theme.mkdir(parents=True)
        (theme / "theme.toml").write_text(ALL_COMPONENTS_TOML.lstrip(), encoding="utf-8")
        self.calls: list[list[str]] = []

        def runner(cmd, **_kwargs):
            self.calls.append([str(part) for part in cmd])

            class Result:
                returncode = 0
                stdout = "[]"
                stderr = ""

            return Result()

        self.engine = ApplyEngine(repo_root=self.repo, live=True, runner=runner)

    def tearDown(self) -> None:
        if self.old_home is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = self.old_home
        self.tmp.cleanup()

    def _write(self, relative: str, text: str) -> Path:
        path = self.home / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def _desktop_fixture(self) -> list[Path]:
        files = {
            ".config/hypr/hyprland.lua": "-- existing lua\n",
            ".config/hypr/hyprland.conf": "# existing fallback\n",
            ".config/hypr/hyprlock.conf": "# existing lock\n",
            ".config/hypr/hyprpaper.conf": "# existing static wallpaper\n",
            ".config/waybar/config": "// existing modules\n",
            ".config/waybar/style.css": "/* existing bar */\n",
            ".config/wofi/style.css": "/* existing launcher */\n",
            ".config/kitty/kitty.conf": "# existing terminal\n",
            ".config/fish/config.fish": "# existing shell\n",
            ".config/swaync/config.json": "{}\n",
            ".config/kdeglobals": "[General]\nColorScheme=Existing\n",
            ".config/qt6ct/qt6ct.conf": "[Appearance]\nstyle=existing\n",
            ".local/share/wallpaper-engine-hyprland-setter/background.sh": "#!/bin/sh\n",
            ".local/bin/hypr-wallpaper-menu": "#!/bin/sh\n",
            ".local/bin/hypr-clipboard-menu": "#!/bin/sh\n",
            ".local/bin/hypr-clipboard-popup.py": "# existing clipboard\n",
            ".zen/profiles.ini": "[Profile0]\nName=Existing\n",
        }
        return [self._write(path, body) for path, body in files.items()]

    def test_integration_apply_preserves_existing_desktop_byte_for_byte(self) -> None:
        files = self._desktop_fixture()
        before = {path: path.read_bytes() for path in files}

        result = self.engine.apply("sample", mode="integration")

        self.assertEqual({path: path.read_bytes() for path in files}, before)
        self.assertEqual(self.calls, [])
        self.assertEqual(result.applied, [])
        self.assertEqual(
            set(result.skipped),
            {"hyprland", "waybar", "hyprwave", "eww", "rofi", "kitty", "gtk", "dunst", "nvim"},
        )
        self.assertFalse((self.home / ".config" / "HyprAesthetic").exists())

    def test_integration_plan_lists_exact_preserved_targets_and_no_restarts(self) -> None:
        plan = self.engine.plan("sample", mode="integration")

        preserved = {str(item.target) for item in plan.preserved}
        self.assertIn(str(self.home / ".config" / "hypr"), preserved)
        self.assertIn(str(self.home / ".config" / "waybar"), preserved)
        self.assertIn(str(self.home / ".config" / "wofi"), preserved)
        self.assertIn(str(self.home / ".config" / "kitty" / "kitty.conf"), preserved)
        self.assertIn(str(self.home / ".config" / "fish" / "config.fish"), preserved)
        self.assertIn(str(self.home / ".config" / "swaync"), preserved)
        self.assertIn(str(self.home / ".config" / "kdeglobals"), preserved)
        self.assertIn(str(self.home / ".config" / "qt6ct"), preserved)
        self.assertIn(
            str(self.home / ".local" / "share" / "wallpaper-engine-hyprland-setter"),
            preserved,
        )
        self.assertIn(str(self.home / ".local" / "bin" / "hypr-wallpaper-menu"), preserved)
        self.assertIn(str(self.home / ".local" / "bin" / "hypr-clipboard-menu"), preserved)
        self.assertEqual(plan.writes, [])
        self.assertEqual(
            [item.target for item in plan.proposed],
            [
                self.home / ".config" / "hypr" / "hyprland.lua",
                self.home / ".config" / "hypr" / "hypraesthetic-appearance.lua",
                self.home / ".config" / "waybar" / "hypraesthetic-style.css",
                self.home / ".config" / "waybar" / "hypraesthetic-colors.css",
                self.home / ".config" / "wofi" / "hypraesthetic-style.css",
                self.home / ".config" / "kitty" / "kitty.conf",
                self.home / ".config" / "kitty" / "hypraesthetic-colors.conf",
                self.home / ".config" / "swaync" / "hypraesthetic-style.css",
            ],
        )
        self.assertEqual(plan.restarts, [])
        self.assertEqual(plan.external_apps, ["browser"])

    def test_integration_mode_is_the_default_preference(self) -> None:
        prefs = Prefs.load()
        self.assertEqual(prefs.get("desktop_mode"), "integration")
        self.assertEqual(prefs.get("browser_management"), "external")


if __name__ == "__main__":
    unittest.main()
