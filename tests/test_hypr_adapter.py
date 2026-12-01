#!/usr/bin/env python3

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from hypraesthetic import hypr_integration
from hypraesthetic.catalog import ThemeCatalog


ROOT = Path(__file__).resolve().parents[1]


class HyprAdapterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.sky = ThemeCatalog(official_root=ROOT / "themes").get("sky")

    def test_preview_shows_entry_and_overlay_diffs_without_writing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "config"
            hypr = config / "hypr"
            hypr.mkdir(parents=True)
            entry = hypr / "hyprland.lua"
            original = b'hl.config({})\nrequire("hyprland-gui")\n'
            entry.write_bytes(original)

            preview = hypr_integration.render_adapter_preview(
                self.sky,
                config_home=config,
            )

            self.assertIn(f"--- {entry}", preview)
            self.assertIn(f"+++ {entry} (proposed)", preview)
            self.assertIn('+pcall(require, "hypraesthetic-appearance")', preview)
            self.assertIn("--- /dev/null", preview)
            self.assertIn(
                f"+++ {hypr / 'hypraesthetic-appearance.lua'} (proposed)",
                preview,
            )
            self.assertIn('+        gaps_in = 12,', preview)
            self.assertEqual(entry.read_bytes(), original)
            self.assertFalse((hypr / "hypraesthetic-appearance.lua").exists())
            self.assertEqual([path for path in config.rglob("*") if path.is_file()], [entry])

    def test_commented_module_name_does_not_hide_proposed_loader(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "config"
            hypr = config / "hypr"
            hypr.mkdir(parents=True)
            entry = hypr / "hyprland.lua"
            entry.write_text(
                '-- pcall(require, "hypraesthetic-appearance") is disabled\n',
                encoding="utf-8",
            )

            preview = hypr_integration.render_adapter_preview(
                self.sky,
                config_home=config,
            )

            self.assertIn('+pcall(require, "hypraesthetic-appearance")', preview)

    def test_sandbox_stage_backs_up_and_restores_original_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root / "config"
            state = root / "state"
            hypr = config / "hypr"
            hypr.mkdir(parents=True)
            entry = hypr / "hyprland.lua"
            overlay = hypr / "hypraesthetic-appearance.lua"
            original = b'hl.config({ general = { border_size = 3 } })'
            entry.write_bytes(original)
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
                backup = hypr_integration.stage_reversible_adapter(self.sky)
                staged_entry = entry.read_text(encoding="utf-8")
                staged_overlay = overlay.read_text(encoding="utf-8")
                manifest = json.loads((backup / "manifest.json").read_text(encoding="utf-8"))
                hypr_integration.restore_reversible_adapter(backup)

            self.assertIn('-- HyprAesthetic appearance overlay (reversible)', staged_entry)
            self.assertIn('pcall(require, "hypraesthetic-appearance")', staged_entry)
            self.assertEqual(staged_overlay, hypr_integration.render_appearance_overlay(self.sky))
            self.assertEqual((backup / "hyprland.lua").read_bytes(), original)
            self.assertEqual(manifest["version"], 1)
            self.assertEqual(manifest["theme"], "sky")
            self.assertEqual(
                manifest["files"][0]["sha256"],
                hashlib.sha256(original).hexdigest(),
            )
            self.assertEqual(entry.read_bytes(), original)
            self.assertFalse(overlay.exists())

    def test_second_identical_stage_is_a_noop_without_another_backup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root / "config"
            state = root / "state"
            hypr = config / "hypr"
            hypr.mkdir(parents=True)
            entry = hypr / "hyprland.lua"
            overlay = hypr / "hypraesthetic-appearance.lua"
            entry.write_text('require("hyprland-gui")\n', encoding="utf-8")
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
                first = hypr_integration.stage_reversible_adapter(self.sky)
                entry_after_first = entry.read_bytes()
                overlay_after_first = overlay.read_bytes()
                backups_before = sorted(first.parent.iterdir())
                second = hypr_integration.stage_reversible_adapter(self.sky)
                backups_after = sorted(first.parent.iterdir())

            self.assertIsNone(second)
            self.assertEqual(entry.read_bytes(), entry_after_first)
            self.assertEqual(overlay.read_bytes(), overlay_after_first)
            self.assertEqual(backups_after, backups_before)

    def test_restore_rejects_manifest_target_outside_hypr_adapter_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root / "config"
            state = root / "state"
            hypr = config / "hypr"
            hypr.mkdir(parents=True)
            entry = hypr / "hyprland.lua"
            entry.write_text('require("hyprland-gui")\n', encoding="utf-8")
            protected = root / "protected.txt"
            protected.write_bytes(b"do-not-change")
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
                backup = hypr_integration.stage_reversible_adapter(self.sky)
                manifest_path = backup / "manifest.json"
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                manifest["files"][0]["target"] = "protected.txt"
                manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
                with self.assertRaises(ValueError):
                    hypr_integration.restore_reversible_adapter(backup)

            self.assertEqual(protected.read_bytes(), b"do-not-change")

    def test_restore_checksum_failure_leaves_all_staged_targets_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root / "config"
            state = root / "state"
            hypr = config / "hypr"
            hypr.mkdir(parents=True)
            entry = hypr / "hyprland.lua"
            overlay = hypr / "hypraesthetic-appearance.lua"
            entry.write_text('require("hyprland-gui")\n', encoding="utf-8")
            overlay.write_text("-- original overlay\n", encoding="utf-8")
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
                backup = hypr_integration.stage_reversible_adapter(self.sky)
                staged_entry = entry.read_bytes()
                staged_overlay = overlay.read_bytes()
                (backup / "hypraesthetic-appearance.lua").write_bytes(b"corrupt")
                with self.assertRaises(ValueError):
                    hypr_integration.restore_reversible_adapter(backup)

            self.assertEqual(entry.read_bytes(), staged_entry)
            self.assertEqual(overlay.read_bytes(), staged_overlay)


if __name__ == "__main__":
    unittest.main()
