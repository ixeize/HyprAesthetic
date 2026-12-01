#!/usr/bin/env python3

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from hypraesthetic.catalog import ThemeCatalog
from hypraesthetic.hypr_integration import (
    appearance_overlay_path,
    render_appearance_overlay,
    stage_appearance_overlay,
)


ROOT = Path(__file__).resolve().parents[1]


class HyprIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.sky = ThemeCatalog(official_root=ROOT / "themes").get("sky")

    def test_overlay_contains_only_theme_appearance_keys(self) -> None:
        text = render_appearance_overlay(self.sky)

        self.assertIn("gaps_in = 12", text)
        self.assertIn("gaps_out = 24", text)
        self.assertIn("border_size = 1", text)
        self.assertIn("rounding = 20", text)
        self.assertIn('active_border = "rgba(4f9cf9ff)"', text)
        self.assertIn('inactive_border = "rgba(24406eff)"', text)
        for forbidden in (
            "hl.bind",
            "hl.on",
            "exec_cmd",
            "window_rule",
            "hl.monitor",
            "hl.env",
            "opacity",
            "blur",
            "animation",
            "wallpaper",
            "zen-browser",
        ):
            self.assertNotIn(forbidden, text)

    def test_stage_refuses_to_write_outside_test_sandbox(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(
                os.environ,
                {"XDG_CONFIG_HOME": str(Path(tmp) / "config")},
                clear=False,
            ):
                os.environ.pop("HYPRAESTHETIC_SANDBOXED", None)
                with self.assertRaises(RuntimeError):
                    stage_appearance_overlay(self.sky)
                self.assertFalse((Path(tmp) / "config").exists())

    def test_stage_writes_one_namespaced_file_inside_sandbox(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "config"
            with patch.dict(
                os.environ,
                {
                    "HYPRAESTHETIC_SANDBOXED": "1",
                    "HYPRAESTHETIC_SANDBOX_ROOT": tmp,
                    "XDG_CONFIG_HOME": str(config),
                },
                clear=False,
            ):
                path = stage_appearance_overlay(self.sky)

            self.assertEqual(path, config / "hypr" / "hypraesthetic-appearance.lua")
            self.assertEqual(path, appearance_overlay_path(config_home=config))
            self.assertEqual(path.read_text(encoding="utf-8"), render_appearance_overlay(self.sky))
            self.assertEqual([item for item in config.rglob("*") if item.is_file()], [path])

    def test_stage_refuses_config_path_outside_declared_sandbox_root(self) -> None:
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as outside:
            config = Path(outside) / "config"
            with patch.dict(
                os.environ,
                {
                    "HYPRAESTHETIC_SANDBOXED": "1",
                    "HYPRAESTHETIC_SANDBOX_ROOT": root,
                    "XDG_CONFIG_HOME": str(config),
                },
                clear=False,
            ):
                with self.assertRaises(RuntimeError):
                    stage_appearance_overlay(self.sky)
            self.assertFalse(config.exists())


if __name__ == "__main__":
    unittest.main()
