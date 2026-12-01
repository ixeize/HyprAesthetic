#!/usr/bin/env python3

from __future__ import annotations

import importlib
import tempfile
import unittest
from pathlib import Path

from hypraesthetic.catalog import ThemeCatalog


ROOT = Path(__file__).resolve().parents[1]


class VisibleBundlePreviewTests(unittest.TestCase):
    def setUp(self) -> None:
        self.sky = ThemeCatalog(official_root=ROOT / "themes").get("sky")

    def test_preview_covers_visible_apps_with_namespaced_sidecars_and_no_writes(self) -> None:
        visible_bundle = importlib.import_module("hypraesthetic.visible_bundle")
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "config"
            originals = {
                config / "hypr" / "hyprland.lua": b'require("hyprland-gui")\n',
                config / "waybar" / "style.css": b"window#waybar { color: #ffffff; }\n",
                config / "wofi" / "style.css": b"window { background: #111111; }\n",
                config / "kitty" / "kitty.conf": b"include current-theme.conf\n",
            }
            for path, data in originals.items():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)

            preview = visible_bundle.render_visible_bundle_preview(
                self.sky,
                config_home=config,
            )
            files_after = {
                path: path.read_bytes()
                for path in config.rglob("*")
                if path.is_file()
            }

        self.assertIn("VISIBLE BUNDLE PREVIEW - no files written", preview)
        self.assertIn("Waybar: wrapper stylesheet; current config and style preserved", preview)
        self.assertIn("Wofi: launch with --style", preview)
        self.assertIn("Kitty: namespaced color include", preview)
        self.assertIn("SwayNC: launch with --style", preview)
        self.assertIn("Wallpaper: external; unchanged", preview)
        self.assertIn(str(config / "waybar" / "hypraesthetic-style.css"), preview)
        self.assertIn(str(config / "waybar" / "hypraesthetic-colors.css"), preview)
        self.assertIn(str(config / "wofi" / "hypraesthetic-style.css"), preview)
        self.assertIn(str(config / "kitty" / "hypraesthetic-colors.conf"), preview)
        self.assertIn(str(config / "swaync" / "hypraesthetic-style.css"), preview)
        self.assertIn('+include hypraesthetic-colors.conf', preview)
        self.assertIn('+pcall(require, "hypraesthetic-appearance")', preview)
        self.assertIn("#4f9cf9", preview)
        self.assertIn("#0d1526", preview)
        self.assertIn("#e8f0fb", preview)
        self.assertEqual(files_after, originals)


if __name__ == "__main__":
    unittest.main()
