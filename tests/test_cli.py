#!/usr/bin/env python3

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from hypraesthetic.cli import main
from hypraesthetic.paths import REPO_ROOT


class CliTests(unittest.TestCase):
    def _run3(self, args: list[str]) -> tuple[int, str, str]:
        os.environ["HYPRAESTHETIC_ROOT"] = str(REPO_ROOT)
        from io import StringIO
        import sys

        out_buf = StringIO()
        err_buf = StringIO()
        old_out, old_err = sys.stdout, sys.stderr
        sys.stdout = out_buf
        sys.stderr = err_buf
        try:
            code = main(args)
        finally:
            sys.stdout = old_out
            sys.stderr = old_err
        return code, out_buf.getvalue(), err_buf.getvalue()

    def _run(self, args: list[str]) -> tuple[int, str]:
        code, out, _err = self._run3(args)
        return code, out

    def test_help_exits_zero(self) -> None:
        code, out = self._run(["--help"])
        self.assertEqual(code, 0)
        self.assertIn("ha-theme", out)
        self.assertIn("undo", out)

    def test_list_includes_toji(self) -> None:
        code, out = self._run(["list"])
        self.assertEqual(code, 0)
        self.assertIn("toji", out)

    def test_integration_preview_prints_overlay_without_writing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            old_home = os.environ.get("HOME")
            os.environ["HOME"] = tmp
            try:
                code, out, err = self._run3(["integration-preview", "sky"])
                files = [path for path in Path(tmp).rglob("*") if path.is_file()]
            finally:
                if old_home is None:
                    os.environ.pop("HOME", None)
                else:
                    os.environ["HOME"] = old_home

        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertIn("gaps_in = 12", out)
        self.assertIn('active_border = "rgba(4f9cf9ff)"', out)
        self.assertEqual(files, [])

    def test_adapter_preview_prints_exact_diff_without_writing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            config = home / ".config"
            hypr = config / "hypr"
            hypr.mkdir(parents=True)
            entry = hypr / "hyprland.lua"
            original = b'require("hyprland-gui")\n'
            entry.write_bytes(original)
            old_home = os.environ.get("HOME")
            old_config = os.environ.get("XDG_CONFIG_HOME")
            os.environ["HOME"] = tmp
            os.environ["XDG_CONFIG_HOME"] = str(config)
            try:
                code, out, err = self._run3(["integration-adapter-preview", "sky"])
                entry_after = entry.read_bytes()
                files = [path for path in home.rglob("*") if path.is_file()]
            finally:
                if old_home is None:
                    os.environ.pop("HOME", None)
                else:
                    os.environ["HOME"] = old_home
                if old_config is None:
                    os.environ.pop("XDG_CONFIG_HOME", None)
                else:
                    os.environ["XDG_CONFIG_HOME"] = old_config

        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertIn('+pcall(require, "hypraesthetic-appearance")', out)
        self.assertIn("+        gaps_in = 12,", out)
        self.assertEqual(entry_after, original)
        self.assertEqual(files, [entry])

    def test_visible_bundle_preview_prints_coordinated_diffs_without_writing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            config = home / ".config"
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
                {"HOME": tmp, "XDG_CONFIG_HOME": str(config)},
                clear=False,
            ):
                code, out, err = self._run3(["integration-bundle-preview", "sky"])
                files_after = {
                    path: path.read_bytes()
                    for path in config.rglob("*")
                    if path.is_file()
                }

        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertIn("VISIBLE BUNDLE PREVIEW - no files written", out)
        self.assertIn("hypraesthetic-colors.css", out)
        self.assertIn("hypraesthetic-colors.conf", out)
        self.assertIn("hypraesthetic-style.css", out)
        self.assertEqual(files_after, originals)

    def test_visible_bundle_stage_is_sandbox_only_and_executes_no_activation(self) -> None:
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
            command_log = Path(os.environ["HYPRAESTHETIC_SANDBOX_COMMAND_LOG"])
            commands_before = command_log.read_bytes() if command_log.exists() else b""
            with patch.dict(
                os.environ,
                {
                    "HOME": str(root / "home"),
                    "HYPRAESTHETIC_SANDBOXED": "1",
                    "HYPRAESTHETIC_SANDBOX_ROOT": str(root),
                    "XDG_CONFIG_HOME": str(config),
                    "XDG_STATE_HOME": str(state),
                },
                clear=False,
            ):
                code, out, err = self._run3(["integration-bundle-stage", "sky"])
                manifests = list(state.rglob("manifest.json"))
                commands_after = (
                    command_log.read_bytes() if command_log.exists() else b""
                )

        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertIn("Staged visible bundle:", out)
        self.assertIn("no desktop commands executed", out)
        self.assertEqual(len(manifests), 1)
        self.assertEqual(commands_after, commands_before)

    def test_visible_bundle_stage_outside_sandbox_fails_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, patch.dict(
            os.environ,
            {
                "HOME": tmp,
                "HYPRAESTHETIC_SANDBOXED": "0",
                "HYPRAESTHETIC_SANDBOX_ROOT": tmp,
                "XDG_CONFIG_HOME": str(Path(tmp) / "config"),
                "XDG_STATE_HOME": str(Path(tmp) / "state"),
            },
            clear=False,
        ):
            code, out, err = self._run3(["integration-bundle-stage", "sky"])

        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertIn("sandbox", err.lower())
        self.assertNotIn("Traceback", err)

    def test_adapter_apply_requires_explicit_live_confirmation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            config = home / ".config"
            hypr = config / "hypr"
            hypr.mkdir(parents=True)
            entry = hypr / "hyprland.lua"
            original = b'require("hyprland-gui")\n'
            entry.write_bytes(original)
            with patch.dict(
                os.environ,
                {
                    "HOME": tmp,
                    "XDG_CONFIG_HOME": str(config),
                    "XDG_STATE_HOME": str(home / ".local" / "state"),
                },
                clear=False,
            ):
                code, out, err = self._run3(["integration-adapter-apply", "sky"])
                entry_after = entry.read_bytes()
                files = [path for path in home.rglob("*") if path.is_file()]

        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("--confirm-live", err)
        self.assertEqual(entry_after, original)
        self.assertEqual(files, [entry])

    def test_confirmed_adapter_apply_writes_backup_and_does_not_reload(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            config = home / ".config"
            state = home / ".local" / "state"
            hypr = config / "hypr"
            hypr.mkdir(parents=True)
            entry = hypr / "hyprland.lua"
            entry.write_text('require("hyprland-gui")\n', encoding="utf-8")
            with patch.dict(
                os.environ,
                {
                    "HOME": tmp,
                    "XDG_CONFIG_HOME": str(config),
                    "XDG_STATE_HOME": str(state),
                },
                clear=False,
            ):
                code, out, err = self._run3(
                    ["integration-adapter-apply", "sky", "--confirm-live"]
                )
                entry_after = entry.read_text(encoding="utf-8")
                overlay_after = (hypr / "hypraesthetic-appearance.lua").read_text(
                    encoding="utf-8"
                )
                manifests = list(state.rglob("manifest.json"))
                manifest = (
                    json.loads(manifests[0].read_text(encoding="utf-8"))
                    if manifests
                    else {}
                )

        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertIn("Backup ID:", out)
        self.assertIn("No compositor reload performed.", out)
        self.assertIn('pcall(require, "hypraesthetic-appearance")', entry_after)
        self.assertIn("gaps_in = 12", overlay_after)
        self.assertEqual(len(manifests), 1)
        self.assertEqual(manifest.get("theme"), "sky")

    def test_adapter_rollback_requires_explicit_live_confirmation(self) -> None:
        code, out, err = self._run3(["integration-adapter-rollback", "backup-id"])

        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn(
            "integration-adapter-rollback <backup-id> --confirm-live",
            err,
        )

    def test_confirmed_adapter_rollback_restores_exact_original_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            config = home / ".config"
            state = home / ".local" / "state"
            hypr = config / "hypr"
            hypr.mkdir(parents=True)
            entry = hypr / "hyprland.lua"
            overlay = hypr / "hypraesthetic-appearance.lua"
            original_entry = b'hl.config({ general = { border_size = 3 } })'
            original_overlay = b"-- existing user overlay\n"
            entry.write_bytes(original_entry)
            overlay.write_bytes(original_overlay)
            with patch.dict(
                os.environ,
                {
                    "HOME": tmp,
                    "XDG_CONFIG_HOME": str(config),
                    "XDG_STATE_HOME": str(state),
                },
                clear=False,
            ):
                apply_code, apply_out, apply_err = self._run3(
                    ["integration-adapter-apply", "sky", "--confirm-live"]
                )
                backup_id = apply_out.split("Backup ID: ", 1)[1].splitlines()[0]
                code, out, err = self._run3(
                    ["integration-adapter-rollback", backup_id, "--confirm-live"]
                )
                entry_after = entry.read_bytes()
                overlay_after = overlay.read_bytes()

        self.assertEqual(apply_code, 0)
        self.assertEqual(apply_err, "")
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertIn(f"Restored backup: {backup_id}", out)
        self.assertIn("No compositor reload performed.", out)
        self.assertEqual(entry_after, original_entry)
        self.assertEqual(overlay_after, original_overlay)

    def test_adapter_rollback_rejects_backup_id_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            config = home / ".config"
            hypr = config / "hypr"
            hypr.mkdir(parents=True)
            entry = hypr / "hyprland.lua"
            original = b'require("hyprland-gui")\n'
            entry.write_bytes(original)
            with patch.dict(
                os.environ,
                {
                    "HOME": tmp,
                    "XDG_CONFIG_HOME": str(config),
                    "XDG_STATE_HOME": str(home / ".local" / "state"),
                },
                clear=False,
            ):
                code, out, err = self._run3(
                    ["integration-adapter-rollback", "../outside", "--confirm-live"]
                )
                entry_after = entry.read_bytes()

        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertIn("invalid adapter backup ID", err)
        self.assertEqual(entry_after, original)

    def test_validate_official_themes(self) -> None:
        code, out = self._run(["validate"])
        self.assertEqual(code, 0)
        self.assertIn("toji", out)

    def test_store_refresh_is_what_a_new_store_lists(self) -> None:
        payload = b"""
[[themes]]
name = "from-refresh"
display_name = "From Refresh"
description = "Catalog written by store refresh"
author = "tester"
source = "https://github.com/example/from-refresh.git"
"""

        class Response:
            def read(self) -> bytes:
                return payload

            def __enter__(self):
                return self

            def __exit__(self, *_args) -> bool:
                return False

        from hypraesthetic.store import ThemeStore

        with tempfile.TemporaryDirectory() as tmp:
            old_home = os.environ.get("HOME")
            os.environ["HOME"] = tmp
            try:
                with patch("hypraesthetic.store.urlopen", return_value=Response()):
                    code, _out = self._run(
                        ["store", "refresh", "https://example.invalid/index.toml"]
                    )
                self.assertEqual(code, 0)
                store = ThemeStore()
                self.assertEqual([entry.name for entry in store.list()], ["from-refresh"])
                self.assertEqual(store.search("from-refresh")[0].name, "from-refresh")
            finally:
                if old_home is None:
                    os.environ.pop("HOME", None)
                else:
                    os.environ["HOME"] = old_home

    def test_switch_unknown_theme_says_not_found(self) -> None:
        code, out, err = self._run3(["switch", "does-not-exist"])
        self.assertEqual(code, 1)
        self.assertIn("theme not found", (out + err).lower())
        self.assertNotIn("KeyError", out + err)

    def test_switch_dry_run_defaults_to_detailed_integration_plan(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            old_home = os.environ.get("HOME")
            os.environ["HOME"] = tmp
            try:
                code, out, err = self._run3(["switch", "sky", "--dry-run"])
            finally:
                if old_home is None:
                    os.environ.pop("HOME", None)
                else:
                    os.environ["HOME"] = old_home

        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertIn("INTEGRATION PLAN", out)
        self.assertIn(str(Path(tmp) / ".config" / "hypr"), out)
        self.assertIn(str(Path(tmp) / ".config" / "waybar"), out)
        self.assertIn(str(Path(tmp) / ".config" / "wofi"), out)
        self.assertIn("EXTERNAL browser", out)
        self.assertIn(
            f"PROPOSE hyprland: {Path(tmp) / '.config' / 'hypr' / 'hyprland.lua'}",
            out,
        )
        self.assertIn(
            f"PROPOSE hyprland: {Path(tmp) / '.config' / 'hypr' / 'hypraesthetic-appearance.lua'}",
            out,
        )
        self.assertIn("WRITE none", out)
        self.assertIn("RESTART none", out)

    def test_switch_defaults_to_safe_plan_without_writing_state(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            old_home = os.environ.get("HOME")
            os.environ["HOME"] = tmp
            try:
                code, out, err = self._run3(["switch", "sky"])
                config_exists = (Path(tmp) / ".config").exists()
            finally:
                if old_home is None:
                    os.environ.pop("HOME", None)
                else:
                    os.environ["HOME"] = old_home

        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertFalse(config_exists)
        self.assertIn("No desktop changes applied", out)

    def test_switch_waybar_dry_run_does_not_apply(self) -> None:
        with patch("hypraesthetic.cli.ApplyEngine") as eng:
            inst = eng.return_value
            inst.apply.return_value = SimpleNamespace(applied=["waybar"], errors=[], theme="sky")
            code, out, err = self._run3(["switch-waybar", "sky", "--dry-run"])
        self.assertEqual(code, 0)
        inst.apply.assert_called()
        kwargs = inst.apply.call_args.kwargs
        self.assertTrue(kwargs.get("dry_run") or inst.apply.call_args.args)
        # Prefer kwargs dry_run=True; also accept ApplyEngine(live=False) if that is how dry-run is wired.
        self.assertTrue(
            kwargs.get("dry_run") is True
            or (eng.call_args and eng.call_args.kwargs.get("live") is False)
        )

    def test_switch_component_usage_includes_dry_run(self) -> None:
        code, out, _err = self._run3(["--help"])
        self.assertEqual(code, 0)
        self.assertIn("switch-<component> <theme> [--dry-run] [--restart]", out)

    def test_switch_component_apply_errors_exit_nonzero(self) -> None:
        with patch("hypraesthetic.cli.ApplyEngine") as eng:
            inst = eng.return_value
            inst.apply.return_value = SimpleNamespace(
                applied=[], errors=["waybar: boom"], theme="sky"
            )
            code, out, err = self._run3(["switch-waybar", "sky"])
        self.assertEqual(code, 1)
        self.assertIn("error: waybar: boom", err)
        self.assertIn("1 error", out)
        self.assertNotIn("configured", out)

    def test_restore_without_timestamp_lists_and_exits_zero(self) -> None:
        with patch("hypraesthetic.cli._bash", return_value=0) as bash:
            code, out, err = self._run3(["restore"])
        self.assertEqual(code, 0)
        bash.assert_called_once()
        args = bash.call_args.args
        self.assertEqual(args[0], "backup-configs.sh")
        self.assertEqual(list(args[1]), ["list"])

    def test_undo_without_snapshot_says_nothing_to_undo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            old_home = os.environ.get("HOME")
            os.environ["HOME"] = tmp
            try:
                code, out, err = self._run3(["undo"])
            finally:
                if old_home is None:
                    os.environ.pop("HOME", None)
                else:
                    os.environ["HOME"] = old_home
        self.assertEqual(code, 1)
        self.assertIn("Nothing to undo", err)
        self.assertNotIn("Traceback", err)

    def test_undo_prints_restored_theme(self) -> None:
        with patch(
            "hypraesthetic.undo.undo",
            return_value=SimpleNamespace(theme="sample", errors=[]),
        ) as undo:
            code, out, err = self._run3(["undo"])
        self.assertEqual(code, 0)
        self.assertIn("Restored sample", out)
        self.assertEqual(err, "")
        undo.assert_called_once()

    def test_undo_prints_apply_errors(self) -> None:
        with patch(
            "hypraesthetic.undo.undo",
            return_value=SimpleNamespace(theme="sky", errors=["hyprland: nope"]),
        ):
            code, out, err = self._run3(["undo"])
        self.assertEqual(code, 1)
        self.assertIn("error: hyprland: nope", err)
        self.assertIn("1 error", out)
        self.assertNotIn("Restored", out)

    def test_export_theme_requires_a_name(self) -> None:
        code, _out, err = self._run3(["export-theme"])
        self.assertEqual(code, 2)
        self.assertIn("export-theme <name>", err)

    def test_prefs_get_unknown_is_unset(self) -> None:
        code, out, err = self._run3(["prefs", "get", "no_such_pref"])
        self.assertEqual(code, 0)
        self.assertNotIn("None", out.strip())
        self.assertIn("unset", out.lower())


if __name__ == "__main__":
    unittest.main()
