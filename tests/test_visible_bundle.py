#!/usr/bin/env python3

from __future__ import annotations

import importlib
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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
        self.assertIn("ACTIVATION PLAN - commands listed, none executed", preview)
        self.assertIn("PLAN hyprland [reload]: hyprctl reload config-only", preview)
        self.assertIn(
            f"PLAN waybar [restart]: waybar -c {config / 'waybar' / 'config'} "
            f"-s {config / 'waybar' / 'hypraesthetic-style.css'}",
            preview,
        )
        self.assertIn("PLAN kitty [manual-reload-or-new-window]: manual", preview)
        self.assertIn("PLAN wallpaper [external]: external", preview)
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

    def test_sandbox_bundle_round_trip_restores_exact_original_state(self) -> None:
        visible_bundle = importlib.import_module("hypraesthetic.visible_bundle")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root / "config"
            state = root / "state"
            originals = {
                config / "hypr" / "hyprland.lua": b'require("hyprland-gui")\n',
                config / "waybar" / "style.css": b"window#waybar { color: #ffffff; }\n",
                config / "wofi" / "style.css": b"window { background: #111111; }\n",
                config / "kitty" / "kitty.conf": b"include current-theme.conf\n",
            }
            for path, data in originals.items():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            with patch.dict(
                os.environ,
                {
                    "HYPRAESTHETIC_SANDBOXED": "1",
                    "HYPRAESTHETIC_SANDBOX_ROOT": str(root),
                    "XDG_CONFIG_HOME": str(config),
                    "XDG_STATE_HOME": str(state),
                },
                clear=False,
            ):
                backup = visible_bundle.stage_visible_bundle(self.sky)
                self.assertIsNotNone(backup)
                manifest = json.loads(
                    (backup / "manifest.json").read_text(encoding="utf-8")
                )
                staged_entry = (config / "hypr" / "hyprland.lua").read_text(
                    encoding="utf-8"
                )
                staged_kitty = (config / "kitty" / "kitty.conf").read_text(
                    encoding="utf-8"
                )
                visible_bundle.restore_visible_bundle(backup)
                files_after = {
                    path: path.read_bytes()
                    for path in config.rglob("*")
                    if path.is_file()
                }

        self.assertEqual(manifest["kind"], "visible-bundle")
        self.assertEqual(manifest["theme"], "sky")
        self.assertEqual(len(manifest["files"]), 8)
        self.assertEqual(
            [step["component"] for step in manifest["activation"]],
            ["hyprland", "waybar", "wofi", "kitty", "swaync", "wallpaper"],
        )
        self.assertTrue(all(not step["executes"] for step in manifest["activation"]))
        self.assertIn('pcall(require, "hypraesthetic-appearance")', staged_entry)
        self.assertIn("include hypraesthetic-colors.conf", staged_kitty)
        self.assertEqual(files_after, originals)

    def test_identical_second_bundle_stage_is_a_noop(self) -> None:
        visible_bundle = importlib.import_module("hypraesthetic.visible_bundle")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root / "config"
            state = root / "state"
            originals = {
                config / "hypr" / "hyprland.lua": b'require("hyprland-gui")\n',
                config / "waybar" / "style.css": b"window#waybar { color: #fff; }\n",
                config / "wofi" / "style.css": b"window { background: #111; }\n",
                config / "kitty" / "kitty.conf": b"include current-theme.conf\n",
            }
            for path, data in originals.items():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            with patch.dict(
                os.environ,
                {
                    "HYPRAESTHETIC_SANDBOXED": "1",
                    "HYPRAESTHETIC_SANDBOX_ROOT": str(root),
                    "XDG_CONFIG_HOME": str(config),
                    "XDG_STATE_HOME": str(state),
                },
                clear=False,
            ):
                first = visible_bundle.stage_visible_bundle(self.sky)
                second = visible_bundle.stage_visible_bundle(self.sky)
                manifests = list(state.rglob("manifest.json"))

        self.assertIsNotNone(first)
        self.assertIsNone(second)
        self.assertEqual(len(manifests), 1)

    def test_corrupt_bundle_backup_cannot_partially_restore_targets(self) -> None:
        visible_bundle = importlib.import_module("hypraesthetic.visible_bundle")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root / "config"
            state = root / "state"
            originals = {
                config / "hypr" / "hyprland.lua": b'require("hyprland-gui")\n',
                config / "waybar" / "style.css": b"window#waybar { color: #fff; }\n",
                config / "wofi" / "style.css": b"window { background: #111; }\n",
                config / "kitty" / "kitty.conf": b"include current-theme.conf\n",
            }
            for path, data in originals.items():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            with patch.dict(
                os.environ,
                {
                    "HYPRAESTHETIC_SANDBOXED": "1",
                    "HYPRAESTHETIC_SANDBOX_ROOT": str(root),
                    "XDG_CONFIG_HOME": str(config),
                    "XDG_STATE_HOME": str(state),
                },
                clear=False,
            ):
                backup = visible_bundle.stage_visible_bundle(self.sky)
                manifest = json.loads(
                    (backup / "manifest.json").read_text(encoding="utf-8")
                )
                staged = {
                    path: path.read_bytes()
                    for path in config.rglob("*")
                    if path.is_file()
                }
                kitty_record = next(
                    record
                    for record in manifest["files"]
                    if record["target"].endswith("kitty/kitty.conf")
                )
                (backup / kitty_record["backup"]).write_bytes(b"corrupt")
                with self.assertRaises(ValueError):
                    visible_bundle.restore_visible_bundle(backup)
                after_failed_restore = {
                    path: path.read_bytes()
                    for path in config.rglob("*")
                    if path.is_file()
                }

        self.assertEqual(after_failed_restore, staged)

    def test_activation_plan_models_commands_without_executing_them(self) -> None:
        visible_bundle = importlib.import_module("hypraesthetic.visible_bundle")
        config = Path("/home/tester/.config")

        steps = visible_bundle.bundle_activation_plan(config_home=config)
        by_component = {step.component: step for step in steps}

        self.assertTrue(all(not step.executes for step in steps))
        self.assertEqual(
            by_component["hyprland"].command,
            ("hyprctl", "reload", "config-only"),
        )
        self.assertEqual(
            by_component["waybar"].command,
            (
                "waybar",
                "-c",
                str(config / "waybar" / "config"),
                "-s",
                str(config / "waybar" / "hypraesthetic-style.css"),
            ),
        )
        self.assertEqual(
            by_component["wofi"].command,
            (
                "wofi",
                "--style",
                str(config / "wofi" / "hypraesthetic-style.css"),
            ),
        )
        self.assertEqual(by_component["kitty"].command, ())
        self.assertEqual(
            by_component["swaync"].command,
            (
                "swaync",
                "--style",
                str(config / "swaync" / "hypraesthetic-style.css"),
            ),
        )
        self.assertEqual(by_component["wallpaper"].action, "external")

    def test_stage_write_failure_restores_every_bundle_target(self) -> None:
        visible_bundle = importlib.import_module("hypraesthetic.visible_bundle")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root / "config"
            state = root / "state"
            originals = {
                config / "hypr" / "hyprland.lua": b'require("hyprland-gui")\n',
                config / "waybar" / "style.css": b"window#waybar { color: #fff; }\n",
                config / "wofi" / "style.css": b"window { background: #111; }\n",
                config / "kitty" / "kitty.conf": b"include current-theme.conf\n",
            }
            for path, data in originals.items():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            real_atomic_write = visible_bundle._atomic_write
            writes = 0

            def fail_once(path, data, *, mode=0o644):
                nonlocal writes
                writes += 1
                if writes == 4:
                    raise OSError("simulated bundle write failure")
                return real_atomic_write(path, data, mode=mode)

            with patch.dict(
                os.environ,
                {
                    "HYPRAESTHETIC_SANDBOXED": "1",
                    "HYPRAESTHETIC_SANDBOX_ROOT": str(root),
                    "XDG_CONFIG_HOME": str(config),
                    "XDG_STATE_HOME": str(state),
                },
                clear=False,
            ), patch.object(visible_bundle, "_atomic_write", side_effect=fail_once):
                with self.assertRaises(OSError):
                    visible_bundle.stage_visible_bundle(self.sky)
                files_after = {
                    path: path.read_bytes()
                    for path in config.rglob("*")
                    if path.is_file()
                }

        self.assertEqual(files_after, originals)

    def test_bundle_stage_refuses_to_run_outside_the_sandbox(self) -> None:
        visible_bundle = importlib.import_module("hypraesthetic.visible_bundle")
        with tempfile.TemporaryDirectory() as tmp, patch.dict(
            os.environ,
            {
                "HYPRAESTHETIC_SANDBOXED": "0",
                "HYPRAESTHETIC_SANDBOX_ROOT": tmp,
                "XDG_CONFIG_HOME": str(Path(tmp) / "config"),
                "XDG_STATE_HOME": str(Path(tmp) / "state"),
            },
            clear=False,
        ):
            with self.assertRaises(RuntimeError):
                visible_bundle.stage_visible_bundle(self.sky)

    def test_bundle_restore_rejects_a_manifest_target_outside_allowlist(self) -> None:
        visible_bundle = importlib.import_module("hypraesthetic.visible_bundle")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root / "config"
            state = root / "state"
            originals = {
                config / "hypr" / "hyprland.lua": b'require("hyprland-gui")\n',
                config / "waybar" / "style.css": b"window#waybar { color: #fff; }\n",
                config / "wofi" / "style.css": b"window { background: #111; }\n",
                config / "kitty" / "kitty.conf": b"include current-theme.conf\n",
            }
            for path, data in originals.items():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            with patch.dict(
                os.environ,
                {
                    "HYPRAESTHETIC_SANDBOXED": "1",
                    "HYPRAESTHETIC_SANDBOX_ROOT": str(root),
                    "XDG_CONFIG_HOME": str(config),
                    "XDG_STATE_HOME": str(state),
                },
                clear=False,
            ):
                backup = visible_bundle.stage_visible_bundle(self.sky)
                manifest_path = backup / "manifest.json"
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                manifest["files"][0]["target"] = "../outside"
                manifest_path.write_text(
                    json.dumps(manifest, indent=2) + "\n",
                    encoding="utf-8",
                )
                staged = {
                    path: path.read_bytes()
                    for path in config.rglob("*")
                    if path.is_file()
                }
                with self.assertRaises(ValueError):
                    visible_bundle.restore_visible_bundle(backup)
                after_failed_restore = {
                    path: path.read_bytes()
                    for path in config.rglob("*")
                    if path.is_file()
                }

        self.assertEqual(after_failed_restore, staged)

    def test_staged_bundle_syntax_parses(self) -> None:
        try:
            import gi

            gi.require_version("Gtk", "4.0")
            from gi.repository import Gtk
        except (ImportError, ValueError):
            self.skipTest("GTK 4 introspection is unavailable")
        visible_bundle = importlib.import_module("hypraesthetic.visible_bundle")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root / "config"
            state = root / "state"
            originals = {
                config / "hypr" / "hyprland.lua": b'require("hyprland-gui")\n',
                config / "waybar" / "style.css": b"window#waybar { color: #fff; }\n",
                config / "wofi" / "style.css": b"window { background: #111; }\n",
                config / "kitty" / "kitty.conf": b"include current-theme.conf\n",
            }
            for path, data in originals.items():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            with patch.dict(
                os.environ,
                {
                    "HYPRAESTHETIC_SANDBOXED": "1",
                    "HYPRAESTHETIC_SANDBOX_ROOT": str(root),
                    "XDG_CONFIG_HOME": str(config),
                    "XDG_STATE_HOME": str(state),
                },
                clear=False,
            ):
                visible_bundle.stage_visible_bundle(self.sky)
            subprocess.run(
                ["luac", "-p", str(config / "hypr" / "hypraesthetic-appearance.lua")],
                check=True,
                capture_output=True,
                text=True,
            )
            for stylesheet in (
                config / "waybar" / "hypraesthetic-style.css",
                config / "wofi" / "hypraesthetic-style.css",
                config / "swaync" / "hypraesthetic-style.css",
            ):
                Gtk.CssProvider().load_from_path(str(stylesheet))


if __name__ == "__main__":
    unittest.main()
