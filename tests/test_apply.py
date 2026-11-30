#!/usr/bin/env python3

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from hypraesthetic.apply import ApplyEngine
from hypraesthetic.prefs import Prefs
from tests.test_theme import V2_TOML


class ApplyEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name) / "home"
        self.home.mkdir()
        self.old_home = os.environ.get("HOME")
        os.environ["HOME"] = str(self.home)
        self.repo = Path(self.tmp.name) / "repo"
        theme = self.repo / "themes" / "sample"
        theme.mkdir(parents=True)
        (theme / "theme.toml").write_text(V2_TOML.lstrip(), encoding="utf-8")
        layout = self.repo / "layouts" / "default"
        (layout / "waybar").mkdir(parents=True)
        (layout / "waybar" / "config.jsonc").write_text("{}\n", encoding="utf-8")
        (layout / "eww").mkdir(parents=True)
        (layout / "eww" / "eww.yuck").write_text("(defwindow clock [])\n", encoding="utf-8")
        (layout / "hypr").mkdir(parents=True)
        (layout / "hypr" / "hyprland.lua").write_text('require("appearences")\n', encoding="utf-8")
        (layout / "hypr" / "custom.lua").write_text("-- user overlay\n", encoding="utf-8")
        templates = self.repo / "themes" / "_template"
        (templates / "waybar").mkdir(parents=True)
        (templates / "waybar" / "colors.css.template").write_text(
            "@define-color background {{colors.waybar.background}};\n",
            encoding="utf-8",
        )
        (templates / "eww").mkdir(parents=True)
        (templates / "eww" / "eww.scss.template").write_text(
            "$background: {{colors.eww.background}};\n", encoding="utf-8"
        )
        (templates / "hypr").mkdir(parents=True)
        (templates / "hypr" / "appearences.lua.template").write_text(
            'active_border = "{{colors.hyprland.border_active}}"\n', encoding="utf-8"
        )
        (templates / "hypr" / "autostart.lua").write_text("-- autostart\n", encoding="utf-8")
        (templates / "rofi").mkdir(parents=True)
        (templates / "rofi" / "colors.rasi.template").write_text(
            "* { selected: {{colors.waybar.primary}}; active: {{colors.waybar.primary}}; }\n",
            encoding="utf-8",
        )
        (templates / "rofi" / "wallpaper.rasi.template").write_text(
            '@import "colors/hypraesthetic.rasi"\n',
            encoding="utf-8",
        )
        self.engine = ApplyEngine(repo_root=self.repo, live=False)

    def tearDown(self) -> None:
        if self.old_home is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = self.old_home
        self.tmp.cleanup()

    def test_skips_disabled_components(self) -> None:
        result = self.engine.apply("sample")
        self.assertNotIn("waybar", result.applied)
        self.assertFalse((self.home / ".config" / "waybar").exists())
        self.assertIn("eww", result.applied)
        self.assertTrue((self.home / ".config" / "eww" / "eww.yuck").exists())

    def test_renders_palette_into_eww_scss(self) -> None:
        self.engine.apply("sample")
        scss = (self.home / ".config" / "eww" / "eww.scss").read_text(encoding="utf-8")
        self.assertIn("#0d0d0d", scss)

    def test_does_not_overwrite_existing_hypr_custom(self) -> None:
        custom = self.home / ".config" / "hypr" / "custom.lua"
        custom.parent.mkdir(parents=True)
        custom.write_text("-- mine\n", encoding="utf-8")
        self.engine.apply("sample")
        self.assertEqual(custom.read_text(encoding="utf-8"), "-- mine\n")

    def test_seeds_custom_overlay_on_first_apply(self) -> None:
        self.engine.apply("sample")
        custom = self.home / ".config" / "hypr" / "custom.lua"
        self.assertTrue(custom.is_file())
        self.assertIn("user overlay", custom.read_text(encoding="utf-8"))

    def test_theme_override_wins_over_layout(self) -> None:
        override = self.repo / "themes" / "sample" / "overrides" / "eww"
        override.mkdir(parents=True)
        (override / "eww.yuck").write_text("(defwindow matrix [])\n", encoding="utf-8")
        self.engine.apply("sample")
        yuck = (self.home / ".config" / "eww" / "eww.yuck").read_text(encoding="utf-8")
        self.assertIn("matrix", yuck)

    def test_live_apply_without_running_hyprland_is_not_an_error(self) -> None:
        calls: list[list[str]] = []

        def runner(cmd, **kwargs):
            calls.append([str(part) for part in cmd])

            class Result:
                returncode = 1
                stdout = ""
                stderr = "HYPRLAND_INSTANCE_SIGNATURE not set! (is hyprland running?)"

            return Result()

        def popen(cmd, **kwargs):
            calls.append(["popen", *[str(part) for part in cmd]])

            class Proc:
                pid = 1

            return Proc()

        engine = ApplyEngine(
            repo_root=self.repo,
            live=True,
            runner=runner,
            popen=popen,
            which=lambda name: f"/usr/bin/{name}" if name in {"hyprctl", "eww", "waybar"} else None,
        )
        result = engine.apply("sample")
        self.assertEqual(result.errors, [])
        self.assertIn("hyprland", result.applied)
        self.assertTrue((self.home / ".config" / "hypr" / "hyprland.lua").is_file())
        self.assertFalse(any(cmd[:2] == ["hyprctl", "reload"] for cmd in calls))
        self.assertFalse(any("eww" in cmd and "daemon" in cmd for cmd in calls))

    def test_dry_run_lists_without_writing(self) -> None:
        result = self.engine.apply("sample", dry_run=True)
        self.assertTrue(result.dry_run)
        self.assertFalse((self.home / ".config" / "eww").exists())

    def _live_wallpaper_engine(self) -> tuple[ApplyEngine, list[list[str]], Path]:
        calls: list[list[str]] = []

        def runner(cmd, **kwargs):
            calls.append([str(part) for part in cmd])

            class Result:
                returncode = 0
                stdout = ""
                stderr = ""

            return Result()

        wall = self.home / "Pictures" / "tile.png"
        wall.parent.mkdir(parents=True)
        wall.write_bytes(b"\x89PNG\r\n")
        prefs = Prefs.load()
        prefs.set("wallpaper", str(wall))
        prefs.save()
        engine = ApplyEngine(
            repo_root=self.repo,
            live=True,
            runner=runner,
            which=lambda name: "/usr/bin/swww" if name == "swww" else None,
        )
        return engine, calls, wall

    def test_empty_component_list_does_not_set_wallpaper(self) -> None:
        engine, calls, _wall = self._live_wallpaper_engine()
        engine.apply("sample", components=[])
        self.assertFalse(any(cmd[1:2] == ["img"] for cmd in calls))

    def test_wallpaper_component_sets_wallpaper_without_other_components(self) -> None:
        engine, calls, wall = self._live_wallpaper_engine()
        result = engine.apply("sample", components=["wallpaper"])
        self.assertEqual(result.errors, [])
        self.assertIn("wallpaper", result.applied)
        self.assertNotIn("eww", result.applied)
        self.assertNotIn("hyprland", result.applied)
        self.assertIn(
            ["/usr/bin/swww", "img", str(wall), "--transition-type", "none"],
            calls,
        )

    def test_writes_apps_overlay_from_prefs(self) -> None:
        prefs = Prefs.load()
        prefs.set("file_manager", "thunar")
        prefs.set("terminal", "foot")
        prefs.set("browser", "zen-browser")
        prefs.set("browser_management", "managed")
        prefs.save()
        self.engine.apply("sample")
        apps = (self.home / ".config" / "hypr" / "hypraesthetic-apps.lua").read_text(
            encoding="utf-8"
        )
        self.assertIn("thunar", apps)
        self.assertIn("foot", apps)
        self.assertIn('hl.bind(mainMod .. " + " .. "B", hl.dsp.exec_cmd("zen-browser"))', apps)
        self.assertNotIn("F11", apps)

    def test_external_browser_management_does_not_generate_browser_binding(self) -> None:
        prefs = Prefs.load()
        prefs.set("file_manager", "dolphin")
        prefs.set("terminal", "kitty")
        prefs.set("browser", "zen-browser")
        prefs.set("browser_management", "external")
        prefs.save()

        self.engine.apply("sample")

        apps = (self.home / ".config" / "hypr" / "hypraesthetic-apps.lua").read_text(
            encoding="utf-8"
        )
        self.assertIn("dolphin", apps)
        self.assertIn("kitty", apps)
        self.assertNotIn("zen-browser", apps)
        self.assertNotIn('" + "B"', apps)

    def test_default_keybinds_leave_super_b_to_apps_overlay(self) -> None:
        keybinds = (
            Path(__file__).resolve().parents[1]
            / "layouts"
            / "default"
            / "hypr"
            / "keybinds.lua"
        ).read_text(encoding="utf-8")
        self.assertNotIn("rofi-bluetooth", keybinds)
        self.assertIn(
            "Super+B (browser) is bound in hypraesthetic-apps.lua from user prefs.",
            keybinds,
        )

    def test_layout_owned_waybar_ignores_theme_copy(self) -> None:
        enabled = self.repo / "themes" / "barred"
        enabled.mkdir(parents=True)
        (enabled / "theme.toml").write_text(
            V2_TOML.replace('name = "sample"', 'name = "barred"').replace(
                "waybar = false", "waybar = true"
            ),
            encoding="utf-8",
        )
        (enabled / "waybar").mkdir()
        (enabled / "waybar" / "config.jsonc").write_text("FROM_THEME\n", encoding="utf-8")
        (self.repo / "layouts" / "default" / "waybar" / "config.jsonc").write_text(
            "FROM_LAYOUT\n", encoding="utf-8"
        )
        engine = ApplyEngine(repo_root=self.repo, live=False)
        engine.apply("barred")
        deployed = (self.home / ".config" / "waybar" / "config.jsonc").read_text(
            encoding="utf-8"
        )
        self.assertEqual(deployed, "FROM_LAYOUT\n")
        self.assertNotIn("FROM_THEME", deployed)

    def test_live_apply_starts_waybar_and_opens_eww_on_a_screen(self) -> None:
        enabled = self.repo / "themes" / "barred"
        enabled.mkdir(parents=True)
        (enabled / "theme.toml").write_text(
            V2_TOML.replace('name = "sample"', 'name = "barred"').replace(
                "waybar = false", "waybar = true"
            ),
            encoding="utf-8",
        )
        calls: list[list[str]] = []
        ping_ok = {"value": True}

        def runner(cmd, **kwargs):
            calls.append([str(part) for part in cmd])
            name = [str(part) for part in cmd]

            class Result:
                returncode = 0
                stdout = '[{"id": 0, "focused": true}]'
                stderr = ""

            if name[:2] == ["eww", "kill"] or name[:3] == ["pkill", "-x", "eww"]:
                ping_ok["value"] = False
            if name[:2] == ["eww", "ping"]:
                Result.returncode = 0 if ping_ok["value"] else 1
            return Result()

        def popen(cmd, **kwargs):
            calls.append([str(part) for part in cmd])
            if [str(part) for part in cmd][:2] == ["eww", "daemon"]:
                ping_ok["value"] = True

            class Proc:
                pid = 1

            return Proc()

        engine = ApplyEngine(
            repo_root=self.repo,
            live=True,
            runner=runner,
            popen=popen,
            which=lambda name: f"/usr/bin/{name}",
        )
        result = engine.apply("barred")
        flat = [" ".join(cmd) for cmd in calls]
        self.assertEqual(result.errors, [])
        self.assertIn(["waybar"], calls)
        self.assertFalse(any(cmd[:3] == ["hyprctl", "dispatch", "exec"] for cmd in calls))
        self.assertTrue(
            any(line.startswith("eww open clock") and "--screen" in line for line in flat)
        )
        self.assertFalse(any("eww open system" in line for line in flat))

    def test_live_eww_reloads_after_kill_before_open(self) -> None:
        enabled = self.repo / "themes" / "barred"
        enabled.mkdir(parents=True)
        (enabled / "theme.toml").write_text(
            V2_TOML.replace('name = "sample"', 'name = "barred"').replace(
                "waybar = false", "waybar = true"
            ),
            encoding="utf-8",
        )
        calls: list[list[str]] = []
        ping_ok = {"value": True}

        def runner(cmd, **kwargs):
            calls.append([str(part) for part in cmd])
            name = [str(part) for part in cmd]

            class Result:
                returncode = 0
                stdout = '[{"id": 0, "focused": true}]'
                stderr = ""

            if name[:2] == ["eww", "kill"] or name[:3] == ["pkill", "-x", "eww"]:
                ping_ok["value"] = False
            if name[:2] == ["eww", "ping"]:
                Result.returncode = 0 if ping_ok["value"] else 1
            return Result()

        def popen(cmd, **kwargs):
            calls.append([str(part) for part in cmd])
            if [str(part) for part in cmd][:2] == ["eww", "daemon"]:
                ping_ok["value"] = True

            class Proc:
                pid = 1

            return Proc()

        engine = ApplyEngine(
            repo_root=self.repo,
            live=True,
            runner=runner,
            popen=popen,
            which=lambda name: f"/usr/bin/{name}",
        )
        result = engine.apply("barred", components=["eww"])
        self.assertEqual(result.errors, [])
        flat = [" ".join(cmd) for cmd in calls]
        kill_at = next(i for i, line in enumerate(flat) if line.startswith("eww kill") or line.startswith("pkill -x eww"))
        reload_at = next(i for i, line in enumerate(flat) if line.startswith("eww reload"))
        open_at = next(i for i, line in enumerate(flat) if line.startswith("eww open clock"))
        self.assertLess(kill_at, reload_at)
        self.assertLess(reload_at, open_at)

    def test_replaces_symlink_dest_without_same_file_error(self) -> None:
        gtk_src = self.repo / "themes" / "sample" / "gtk" / "gtk-3.0"
        gtk_src.mkdir(parents=True)
        ini = gtk_src / "settings.ini"
        ini.write_text("gtk-theme-name=Sample\n", encoding="utf-8")
        gtk_dest = self.home / ".config" / "gtk-3.0"
        gtk_dest.mkdir(parents=True)
        (gtk_dest / "settings.ini").symlink_to(ini)

        nvim_src = self.repo / "themes" / "sample" / "nvim" / "lua" / "themes"
        nvim_src.mkdir(parents=True)
        lua = nvim_src / "sample.lua"
        lua.write_text("-- sample\n", encoding="utf-8")
        nvim_dest = self.home / ".config" / "nvim" / "lua" / "themes"
        nvim_dest.mkdir(parents=True)
        (nvim_dest / "current_theme.lua").symlink_to(lua)

        dunst_src = self.repo / "themes" / "sample" / "dunst"
        dunst_src.mkdir()
        original = dunst_src / "dunst.conf"
        original.write_text("ORIGINAL\n", encoding="utf-8")
        dunst_dest = self.home / ".config" / "dunst"
        dunst_dest.mkdir(parents=True)
        (dunst_dest / "dunst.conf").symlink_to(original)
        (self.repo / "themes" / "_template" / "dunst").mkdir(parents=True, exist_ok=True)
        (self.repo / "themes" / "_template" / "dunst" / "dunst.conf.template").write_text(
            "bg={{colors.waybar.background}}\n", encoding="utf-8"
        )

        result = self.engine.apply("sample")
        self.assertEqual(result.errors, [])
        gtk = gtk_dest / "settings.ini"
        self.assertTrue(gtk.is_file())
        self.assertFalse(gtk.is_symlink())
        nvim = nvim_dest / "current_theme.lua"
        self.assertTrue(nvim.is_file())
        self.assertFalse(nvim.is_symlink())
        self.assertEqual(original.read_text(encoding="utf-8"), "ORIGINAL\n")
        self.assertFalse((dunst_dest / "dunst.conf").is_symlink())
        self.assertIn("#0d0d0d", (dunst_dest / "dunst.conf").read_text(encoding="utf-8"))

    def test_bar_style_layout_is_copied(self) -> None:
        enabled = self.repo / "themes" / "barred"
        enabled.mkdir(parents=True)
        (enabled / "theme.toml").write_text(
            V2_TOML.replace('name = "sample"', 'name = "barred"').replace(
                "waybar = false", "waybar = true"
            ),
            encoding="utf-8",
        )
        compact = self.repo / "layouts" / "bars" / "compact"
        compact.mkdir(parents=True)
        (compact / "config.jsonc").write_text('{"id":"compact"}\n', encoding="utf-8")
        prefs = Prefs.load()
        prefs.set("bar_style", "compact")
        prefs.save()
        ApplyEngine(repo_root=self.repo, live=False).apply("barred")
        deployed = (self.home / ".config" / "waybar" / "config.jsonc").read_text(encoding="utf-8")
        self.assertIn("compact", deployed)

    def test_waybar_style_accents_follow_primary(self) -> None:
        enabled = self.repo / "themes" / "barred"
        enabled.mkdir(parents=True)
        (enabled / "theme.toml").write_text(
            V2_TOML.replace('name = "sample"', 'name = "barred"').replace(
                "waybar = false", "waybar = true"
            ),
            encoding="utf-8",
        )
        bar = self.repo / "layouts" / "bars" / "default"
        bar.mkdir(parents=True)
        (bar / "config.jsonc").write_text("{}\n", encoding="utf-8")
        (bar / "style.css").write_text(
            '* { font-family: \'CaskaydiaMono Nerd Font Propo\'; }\n'
            '#workspaces button.active { background-color: #fabd2f; color: #282828; }\n',
            encoding="utf-8",
        )
        prefs = Prefs.load()
        prefs.set("bar_style", "default")
        prefs.save()
        ApplyEngine(repo_root=self.repo, live=False).apply("barred")
        css = (self.home / ".config" / "waybar" / "style.css").read_text(encoding="utf-8")
        self.assertIn("background-color: @primary", css)
        self.assertIn("@import \"colors.css\"", css)
        self.assertIn('font-family: "JetBrainsMono Nerd Font"', css)
        self.assertNotIn("CaskaydiaMono", css)

    def test_theme_bar_style_is_used_on_full_apply(self) -> None:
        enabled = self.repo / "themes" / "barred"
        enabled.mkdir(parents=True)
        body = V2_TOML.replace('name = "sample"', 'name = "barred"').replace(
            "waybar = false", "waybar = true"
        ).replace('bar = "waybar"', 'bar = "waybar"\nbar_style = "compact"')
        (enabled / "theme.toml").write_text(body, encoding="utf-8")
        compact = self.repo / "layouts" / "bars" / "compact"
        compact.mkdir(parents=True)
        (compact / "config.jsonc").write_text('{"id":"theme-compact"}\n', encoding="utf-8")
        ApplyEngine(repo_root=self.repo, live=False).apply("barred")
        deployed = (self.home / ".config" / "waybar" / "config.jsonc").read_text(encoding="utf-8")
        self.assertIn("theme-compact", deployed)

    def test_writes_quotes_and_honors_widget_geometry(self) -> None:
        theme = self.repo / "themes" / "sample"
        text = (theme / "theme.toml").read_text(encoding="utf-8")
        (theme / "theme.toml").write_text(text + '\nquotes = ["Stay hungry."]\n', encoding="utf-8")
        (self.repo / "layouts" / "default" / "eww" / "eww.yuck").write_text(
            '(defwindow toji :geometry (geometry :x "1%" :y "1%" :width 480 :height 50) (toji))\n',
            encoding="utf-8",
        )
        prefs = Prefs.load()
        prefs.set("widget_geometry", {"quote": {"x": '"40%"', "y": '"70%"', "width": "480", "height": "50"}})
        prefs.save()
        self.engine.apply("sample")
        quotes = (self.home / ".config" / "eww" / "quotes").read_text(encoding="utf-8")
        self.assertIn("Stay hungry.", quotes)
        yuck = (self.home / ".config" / "eww" / "eww.yuck").read_text(encoding="utf-8")
        self.assertIn(':x "40%"', yuck)

    def test_saved_layout_drops_a_right_anchor(self) -> None:
        theme = self.repo / "themes" / "sample"
        (theme / "eww").mkdir()
        (theme / "eww" / "eww.yuck").write_text(
            '(defwindow clock :geometry (geometry :x "6%" :y "8%" :width 400 :height 140) (clock))\n'
            '(defwindow matrix :geometry (geometry :x "0px" :y "0%" :width 30 :height "100%" :anchor "top right") (matrix))\n',
            encoding="utf-8",
        )
        prefs = Prefs.load()
        prefs.set_geometry_for(
            "sample",
            {
                "clock": {"x": "10%", "y": "12%", "width": "400", "height": "140"},
                "matrix": {"x": "98.1%", "y": "0%", "width": "30", "height": "100%"},
            },
        )
        prefs.save()
        self.engine.apply("sample", components=["eww"])
        yuck = (self.home / ".config" / "eww" / "eww.yuck").read_text(encoding="utf-8")
        self.assertIn(':x "10%" :y "12%"', yuck)
        self.assertIn(':x "98.1%" :y "0%" :width 30 :height "100%"', yuck)
        self.assertNotIn(":anchor", yuck)
        self.assertEqual(yuck.count("(defwindow"), 2)

    def test_widget_geometry_stays_on_its_theme(self) -> None:
        enabled = self.repo / "themes" / "other"
        enabled.mkdir(parents=True)
        (enabled / "theme.toml").write_text(
            V2_TOML.replace('name = "sample"', 'name = "other"'),
            encoding="utf-8",
        )
        (enabled / "eww").mkdir()
        (enabled / "eww" / "eww.yuck").write_text(
            '(defwindow toji :geometry (geometry :x "90%" :y "90%" :width 480 :height 50) (toji))\n',
            encoding="utf-8",
        )
        (self.repo / "layouts" / "default" / "eww" / "eww.yuck").write_text(
            '(defwindow toji :geometry (geometry :x "1%" :y "1%" :width 480 :height 50) (toji))\n',
            encoding="utf-8",
        )
        prefs = Prefs.load()
        prefs.set_geometry_for(
            "sample",
            {"quote": {"x": "40%", "y": "70%", "width": "480", "height": "50"}},
        )
        prefs.save()
        ApplyEngine(repo_root=self.repo, live=False).apply("other")
        yuck = (self.home / ".config" / "eww" / "eww.yuck").read_text(encoding="utf-8")
        self.assertIn(':x "90%"', yuck)
        self.assertNotIn(':x "40%"', yuck)
        ApplyEngine(repo_root=self.repo, live=False).apply("sample")
        yuck = (self.home / ".config" / "eww" / "eww.yuck").read_text(encoding="utf-8")
        self.assertIn(':x "40%"', yuck)

    def test_clearing_geometry_restores_theme_yuck(self) -> None:
        theme = self.repo / "themes" / "sample"
        (theme / "eww").mkdir()
        (theme / "eww" / "eww.yuck").write_text(
            '(defwindow toji :geometry (geometry :x "22%" :y "22%" :width 480 :height 50) (toji))\n',
            encoding="utf-8",
        )
        prefs = Prefs.load()
        prefs.set_geometry_for(
            "sample",
            {"quote": {"x": "40%", "y": "70%", "width": "480", "height": "50"}},
        )
        prefs.save()
        ApplyEngine(repo_root=self.repo, live=False).apply("sample")
        yuck = (self.home / ".config" / "eww" / "eww.yuck").read_text(encoding="utf-8")
        self.assertIn(':x "40%"', yuck)
        prefs = Prefs.load()
        prefs.clear_geometry_for("sample")
        prefs.save()
        ApplyEngine(repo_root=self.repo, live=False).apply("sample")
        yuck = (self.home / ".config" / "eww" / "eww.yuck").read_text(encoding="utf-8")
        self.assertIn(':x "22%"', yuck)
        self.assertNotIn(':x "40%"', yuck)

    def test_gtk_settings_use_prefs(self) -> None:
        gtk = self.repo / "layouts" / "default" / "gtk" / "gtk-3.0"
        gtk.mkdir(parents=True)
        (gtk / "settings.ini").write_text("[Settings]\ngtk-theme-name=Old\n", encoding="utf-8")
        prefs = Prefs.load()
        prefs.set("gtk_theme", "New-Dark")
        prefs.set("icon_theme", "Papirus")
        prefs.set("fonts.ui", "Adwaita Sans 12")
        prefs.save()
        self.engine.apply("sample")
        text = (self.home / ".config" / "gtk-3.0" / "settings.ini").read_text(encoding="utf-8")
        self.assertIn("gtk-theme-name=New-Dark", text)
        self.assertIn("gtk-icon-theme-name=Papirus", text)
        self.assertIn("gtk-font-name=Adwaita Sans 12", text)

    def test_legacy_eww_yuck_does_not_replace_layout_windows(self) -> None:
        theme = self.repo / "themes" / "sample"
        (theme / "eww").mkdir()
        (theme / "eww" / "eww.yuck").write_text("(defwidget bar [])\n", encoding="utf-8")
        (theme / "eww" / "scripts").mkdir()
        (theme / "eww" / "scripts" / "quote.sh").write_text("echo hi\n", encoding="utf-8")
        self.engine.apply("sample")
        yuck = (self.home / ".config" / "eww" / "eww.yuck").read_text(encoding="utf-8")
        self.assertIn("defwindow clock", yuck)
        self.assertNotIn("defwidget bar", yuck)
        self.assertTrue((self.home / ".config" / "eww" / "scripts" / "quote.sh").is_file())

    def test_theme_eww_yuck_with_windows_is_used(self) -> None:
        theme = self.repo / "themes" / "sample"
        (theme / "eww").mkdir()
        (theme / "eww" / "eww.yuck").write_text(
            '(defwindow clock :geometry (geometry :x "12%" :y "8%" :width 450 :height 155) (clock))\n',
            encoding="utf-8",
        )
        self.engine.apply("sample")
        yuck = (self.home / ".config" / "eww" / "eww.yuck").read_text(encoding="utf-8")
        self.assertIn(':x "12%"', yuck)

    def test_dirty_dest_yuck_is_replaced_by_theme_template(self) -> None:
        theme = self.repo / "themes" / "sample"
        (theme / "eww").mkdir(exist_ok=True)
        (theme / "eww" / "eww.yuck").write_text(
            '(defwindow clock :geometry (geometry :x "12%" :y "8%" :width 450 :height 155) (clock))\n',
            encoding="utf-8",
        )
        dest = self.home / ".config" / "eww"
        dest.mkdir(parents=True)
        (dest / "eww.yuck").write_text(
            '(defwindow clock :geometry (geometry :x "99%" :y "99%" :width 1 :height 1) (clock))\n',
            encoding="utf-8",
        )
        self.engine.apply("sample", components=["eww"])
        yuck = (dest / "eww.yuck").read_text(encoding="utf-8")
        self.assertIn(':x "12%"', yuck)
        self.assertNotIn(':x "99%"', yuck)

    def test_switching_themes_uses_each_theme_clock_not_previous_dest(self) -> None:
        left = self.repo / "themes" / "lefty"
        right = self.repo / "themes" / "righty"
        for name, x in (("lefty", "3%"), ("righty", "62%")):
            root = self.repo / "themes" / name
            root.mkdir(parents=True)
            (root / "theme.toml").write_text(
                V2_TOML.replace('name = "sample"', f'name = "{name}"'),
                encoding="utf-8",
            )
            (root / "eww").mkdir()
            (root / "eww" / "eww.yuck").write_text(
                f'(defwindow clock :geometry (geometry :x "{x}" :y "8%" :width 450 :height 155) (clock))\n',
                encoding="utf-8",
            )
        dest = self.home / ".config" / "eww"
        ApplyEngine(repo_root=self.repo, live=False).apply("lefty", components=["eww"])
        self.assertIn(':x "3%"', (dest / "eww.yuck").read_text(encoding="utf-8"))
        prefs = Prefs.load()
        prefs.set_geometry_for(
            "lefty",
            {"clock": {"x": "11%", "y": "22%", "width": "450", "height": "155"}},
        )
        prefs.save()
        ApplyEngine(repo_root=self.repo, live=False).apply("lefty", components=["eww"])
        self.assertIn(':x "11%"', (dest / "eww.yuck").read_text(encoding="utf-8"))
        ApplyEngine(repo_root=self.repo, live=False).apply("righty", components=["eww"])
        text = (dest / "eww.yuck").read_text(encoding="utf-8")
        self.assertIn(':x "62%"', text)
        self.assertNotIn(':x "11%"', text)
        prefs = Prefs.load()
        prefs.clear_geometry_for("lefty")
        prefs.save()
        ApplyEngine(repo_root=self.repo, live=False).apply("lefty", components=["eww"])
        text = (dest / "eww.yuck").read_text(encoding="utf-8")
        self.assertIn(':x "3%"', text)
        self.assertNotIn(':x "11%"', text)

    def test_apply_uses_the_target_themes_widgets_not_another_themes(self) -> None:
        other = self.repo / "themes" / "other"
        other.mkdir(parents=True)
        (other / "theme.toml").write_text(
            V2_TOML.replace('name = "sample"', 'name = "other"').replace(
                'widgets = ["clock", "system"]',
                'widgets = ["quote"]',
            ),
            encoding="utf-8",
        )
        (self.repo / "layouts" / "default" / "eww" / "eww.yuck").write_text(
            "(defwindow clock [])\n(defwindow toji [])\n",
            encoding="utf-8",
        )
        current = self.home / ".config" / "HyprAesthetic" / "current_theme"
        current.parent.mkdir(parents=True, exist_ok=True)
        current.write_text("sample\n", encoding="utf-8")
        prefs = Prefs.load()
        prefs.set("widgets", ["clock"])
        prefs.set_widgets_for("sample", ["clock"])
        prefs.save()

        calls: list[list[str]] = []
        ping_ok = {"value": True}

        def runner(cmd, **kwargs):
            calls.append([str(part) for part in cmd])
            name = [str(part) for part in cmd]

            class Result:
                returncode = 0
                stdout = '[{"id": 0, "focused": true}]'
                stderr = ""

            if name[:2] == ["eww", "kill"] or name[:3] == ["pkill", "-x", "eww"]:
                ping_ok["value"] = False
            if name[:2] == ["eww", "ping"]:
                Result.returncode = 0 if ping_ok["value"] else 1
            return Result()

        def popen(cmd, **kwargs):
            calls.append([str(part) for part in cmd])
            if [str(part) for part in cmd][:2] == ["eww", "daemon"]:
                ping_ok["value"] = True

            class Proc:
                pid = 1

            return Proc()

        engine = ApplyEngine(
            repo_root=self.repo,
            live=True,
            runner=runner,
            popen=popen,
            which=lambda name: f"/usr/bin/{name}",
        )
        result = engine.apply("other")
        self.assertEqual(result.errors, [])
        loaded = Prefs.load()
        self.assertEqual(loaded.widgets_for("other"), ["quote"])
        self.assertEqual(loaded.widgets_for("sample"), ["clock"])
        self.assertEqual(loaded.get("widgets"), ["quote"])
        flat = [" ".join(cmd) for cmd in calls]
        self.assertTrue(any("eww close-all" in line for line in flat))
        self.assertTrue(any(line.startswith("eww open toji") for line in flat))
        self.assertFalse(any(line.startswith("eww open clock") for line in flat))

    def test_full_apply_resets_widgets_from_theme_toml_not_stale_override(self) -> None:
        tanjiro = self.repo / "themes" / "tanjiro"
        if not (tanjiro / "theme.toml").is_file():
            self.skipTest("tanjiro theme not in repo")
        (self.repo / "layouts" / "default" / "eww" / "eww.yuck").write_text(
            "(defwindow clock [])\n(defwindow matrix [])\n(defwindow toji [])\n",
            encoding="utf-8",
        )
        prefs = Prefs.load()
        prefs.set_widgets_for(
            "tanjiro",
            ["clock", "system", "matrix", "wakatime", "quote", "music", "weather"],
        )
        prefs.save()
        engine = ApplyEngine(repo_root=self.repo, live=False)
        engine.apply("tanjiro")
        loaded = Prefs.load()
        self.assertEqual(
            loaded.widgets_for("tanjiro"),
            ["clock", "quote", "music", "weather", "system"],
        )

    def test_eww_only_apply_adopts_legacy_flat_widgets_onto_current_theme(self) -> None:
        (self.repo / "layouts" / "default" / "eww" / "eww.yuck").write_text(
            "(defwindow clock [])\n(defwindow toji [])\n",
            encoding="utf-8",
        )
        current = self.home / ".config" / "HyprAesthetic" / "current_theme"
        current.parent.mkdir(parents=True, exist_ok=True)
        current.write_text("sample\n", encoding="utf-8")
        prefs = Prefs.load()
        prefs.set("widgets", ["quote"])
        prefs.save()

        calls: list[list[str]] = []
        ping_ok = {"value": True}

        def runner(cmd, **kwargs):
            calls.append([str(part) for part in cmd])
            name = [str(part) for part in cmd]

            class Result:
                returncode = 0
                stdout = '[{"id": 0, "focused": true}]'
                stderr = ""

            if name[:2] == ["eww", "kill"] or name[:3] == ["pkill", "-x", "eww"]:
                ping_ok["value"] = False
            if name[:2] == ["eww", "ping"]:
                Result.returncode = 0 if ping_ok["value"] else 1
            return Result()

        def popen(cmd, **kwargs):
            calls.append([str(part) for part in cmd])
            if [str(part) for part in cmd][:2] == ["eww", "daemon"]:
                ping_ok["value"] = True

            class Proc:
                pid = 1

            return Proc()

        engine = ApplyEngine(
            repo_root=self.repo,
            live=True,
            runner=runner,
            popen=popen,
            which=lambda name: f"/usr/bin/{name}",
        )
        result = engine.apply("sample", components=["eww"])
        self.assertEqual(result.errors, [])
        loaded = Prefs.load()
        self.assertEqual(loaded.widgets_for("sample"), ["quote"])
        self.assertEqual(loaded.get("widgets"), ["quote"])
        flat = [" ".join(cmd) for cmd in calls]
        self.assertTrue(any(line.startswith("eww open toji") for line in flat))
        self.assertFalse(any(line.startswith("eww open clock") for line in flat))

    def test_full_apply_clears_wallpaper_override_for_preset_wallpaper(self) -> None:
        prefs = Prefs.load()
        prefs.set("wallpaper", "/tmp/custom.png")
        prefs.save()
        self.engine.apply("sample")
        self.assertEqual(Prefs.load().get("wallpaper"), "")

    def test_full_apply_uses_theme_wallpaper_after_clearing_override(self) -> None:
        theme_wall = self.repo / "themes" / "sample" / "wallpaper" / "sample.png"
        theme_wall.parent.mkdir(parents=True, exist_ok=True)
        theme_wall.write_bytes(b"theme")
        custom = self.home / "custom.png"
        custom.write_bytes(b"custom")
        prefs = Prefs.load()
        prefs.set("wallpaper", str(custom))
        prefs.save()
        calls: list[list[str]] = []

        def runner(cmd, **kwargs):
            calls.append([str(part) for part in cmd])

            class Result:
                returncode = 0
                stdout = ""
                stderr = ""

            return Result()

        engine = ApplyEngine(
            repo_root=self.repo,
            live=True,
            runner=runner,
            which=lambda name: "/usr/bin/swww" if name == "swww" else None,
        )
        engine.apply("sample")
        img_cmds = [cmd for cmd in calls if len(cmd) >= 3 and cmd[1] == "img"]
        self.assertTrue(img_cmds)
        self.assertIn(str(theme_wall), img_cmds[0])
        self.assertNotIn(str(custom), img_cmds[0])

    def test_eww_card_has_no_box_fill(self) -> None:
        scss = (
            Path(__file__).resolve().parents[1]
            / "themes"
            / "_template"
            / "eww"
            / "eww.scss.template"
        ).read_text(encoding="utf-8")
        self.assertRegex(scss, r"(?m)^\.card\s*\{[^}]*background-color:\s*transparent")
        self.assertRegex(scss, r"(?m)^\.card\s*\{[^}]*border:\s*none")
        self.assertRegex(scss, r"(?m)^\.panel\s*\{[^}]*background-color:\s*transparent")
        self.assertRegex(scss, r"(?m)^\.panel\s*\{[^}]*border:\s*none")

    def test_appearences_template_uses_hypr_look_vars(self) -> None:
        text = (
            Path(__file__).resolve().parents[1]
            / "themes"
            / "_template"
            / "hypr"
            / "appearences.lua.template"
        ).read_text(encoding="utf-8")
        self.assertIn("gaps_in = {{hypr.gaps_in}}", text)
        self.assertIn("gaps_out = {{hypr.gaps_out}}", text)
        self.assertIn("border_size = {{hypr.border_size}}", text)
        self.assertIn("rounding = {{hypr.rounding}}", text)

    def test_hypr_look_prefs_render_into_appearences(self) -> None:
        template = self.repo / "themes" / "_template" / "hypr" / "appearences.lua.template"
        template.write_text(
            "\n".join(
                [
                    "gaps_in = {{hypr.gaps_in}}",
                    "gaps_out = {{hypr.gaps_out}}",
                    "border_size = {{hypr.border_size}}",
                    "rounding = {{hypr.rounding}}",
                    "",
                ]
            ),
            encoding="utf-8",
        )
        prefs = Prefs.load()
        prefs.set("hypr.gaps_in", 0)
        prefs.set("hypr.gaps_out", 18)
        prefs.set("hypr.border_size", 3)
        prefs.set("hypr.rounding", 14)
        prefs.save()
        result = self.engine.apply("sample")
        text = (self.home / ".config" / "hypr" / "appearences.lua").read_text(encoding="utf-8")
        self.assertNotIn("{{", text)
        self.assertNotIn("hypr.gaps_in", " ".join(result.errors))
        self.assertIn("gaps_in = 0", text)
        self.assertIn("gaps_out = 18", text)
        self.assertIn("border_size = 3", text)
        self.assertIn("rounding = 14", text)

    def test_gui_overlay_floats_control_center(self) -> None:
        self.engine.apply("sample")
        gui = (self.home / ".config" / "hypr" / "hypraesthetic-gui.lua").read_text(encoding="utf-8")
        self.assertIn('name = "hypraesthetic-gui"', gui)
        self.assertIn('match = { class = "dev.hypraesthetic.ControlCenter" }', gui)
        self.assertIn("float = true", gui)
        self.assertIn("center = true", gui)
        entry = (self.home / ".config" / "hypr" / "hyprland.lua").read_text(encoding="utf-8")
        apps_at = entry.find("hypraesthetic-apps")
        gui_at = entry.find("hypraesthetic-gui")
        self.assertGreaterEqual(apps_at, 0)
        self.assertGreater(gui_at, apps_at)
        custom = self.home / ".config" / "hypr" / "custom.lua"
        self.assertEqual(custom.read_text(encoding="utf-8"), "-- user overlay\n")

    def test_default_hyprland_requires_gui_overlay_beside_apps(self) -> None:
        text = (
            Path(__file__).resolve().parents[1] / "layouts" / "default" / "hypr" / "hyprland.lua"
        ).read_text(encoding="utf-8")
        apps_at = text.find('pcall(require, "hypraesthetic-apps")')
        gui_at = text.find('pcall(require, "hypraesthetic-gui")')
        self.assertGreaterEqual(apps_at, 0)
        self.assertGreater(gui_at, apps_at)
        self.assertLess(gui_at - apps_at, 80)

    def test_cursor_theme_writes_env_and_gtk_name(self) -> None:
        prefs = Prefs.load()
        prefs.set("cursor_theme", "Bibata-Modern-Classic")
        prefs.save()
        self.engine.apply("sample")
        apps = (self.home / ".config" / "hypr" / "hypraesthetic-apps.lua").read_text(encoding="utf-8")
        self.assertIn('hl.env("XCURSOR_THEME", "Bibata-Modern-Classic")', apps)
        self.assertIn('hl.env("XCURSOR_SIZE", "26")', apps)
        ini = (self.home / ".config" / "gtk-3.0" / "settings.ini").read_text(encoding="utf-8")
        self.assertIn("gtk-cursor-theme-name=Bibata-Modern-Classic", ini)
        prefs = Prefs.load()
        prefs.set("cursor_theme", "")
        prefs.save()
        self.engine.apply("sample")
        apps = (self.home / ".config" / "hypr" / "hypraesthetic-apps.lua").read_text(encoding="utf-8")
        self.assertNotIn("XCURSOR_THEME", apps)
        ini = (self.home / ".config" / "gtk-3.0" / "settings.ini").read_text(encoding="utf-8")
        self.assertNotIn("gtk-cursor-theme-name", ini)

    def _write_identity_sample(self) -> None:
        toml = self.repo / "themes" / "sample" / "theme.toml"
        toml.write_text(
            toml.read_text(encoding="utf-8")
            + "\n[hypr]\ngaps_in = 3\ngaps_out = 6\nborder_size = 2\nrounding = 2\n"
            + "\n[identity]\n"
            + 'font_ui = "Orbitron, Inter"\n'
            + 'font_mono = "Share Tech Mono, Fancy Mono"\n'
            + 'matrix_chars = "/\\\\|Y"\n'
            + "matrix_cols = 2\n",
            encoding="utf-8",
        )
        scripts = self.repo / "themes" / "_template" / "eww" / "scripts"
        scripts.mkdir(parents=True, exist_ok=True)
        (scripts / "matrix.sh.template").write_text(
            'CHARS="{{identity.matrix_chars}}"\nCOLS={{identity.matrix_cols}}\n',
            encoding="utf-8",
        )

    def test_full_apply_writes_identity_fonts_hypr_and_matrix(self) -> None:
        self._write_identity_sample()
        with patch("hypraesthetic.apply.list_font_families", return_value=["Inter", "Cantarell"]):
            self.engine.apply("sample")
        prefs = Prefs.load()
        self.assertTrue(str(prefs.get("fonts.ui")).startswith("Inter"))
        self.assertEqual(int(prefs.get("hypr.gaps_in")), 3)
        self.assertEqual(int(prefs.get("hypr.rounding")), 2)
        script = (self.home / ".config" / "eww" / "scripts" / "matrix.sh").read_text(encoding="utf-8")
        self.assertIn("/\\|Y", script)
        self.assertIn("COLS=2", script)

    def test_identity_font_falls_back_when_missing(self) -> None:
        self._write_identity_sample()
        with patch("hypraesthetic.apply.list_font_families", return_value=["Cantarell"]):
            self.engine.apply("sample")
        prefs = Prefs.load()
        self.assertTrue(str(prefs.get("fonts.ui")).startswith("Inter"))
        self.assertTrue(str(prefs.get("fonts.terminal")).startswith("Fancy Mono"))


if __name__ == "__main__":
    unittest.main()
