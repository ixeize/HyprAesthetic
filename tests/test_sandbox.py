#!/usr/bin/env python3

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "scripts" / "test-sandbox.sh"


class SandboxRunnerTests(unittest.TestCase):
    def test_runner_isolates_user_state_and_desktop_commands(self) -> None:
        self.assertTrue(RUNNER.is_file(), "sandbox runner is missing")
        with tempfile.TemporaryDirectory() as tmp:
            live_home = Path(tmp) / "live-home"
            marker = live_home / ".config" / "waybar" / "config"
            marker.parent.mkdir(parents=True)
            marker.write_text("live-waybar\n", encoding="utf-8")
            before = marker.read_bytes()
            probe = r'''
import os
import shutil
import subprocess
from pathlib import Path

root = Path(os.environ["HYPRAESTHETIC_SANDBOX_ROOT"])
assert os.environ["HYPRAESTHETIC_SANDBOXED"] == "1"
assert Path.home().is_relative_to(root)
for key in ("HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME", "XDG_RUNTIME_DIR"):
    assert Path(os.environ[key]).is_relative_to(root), (key, os.environ[key], root)
for command in ("pkill", "killall", "hyprctl", "systemctl", "waybar", "swaync", "swww", "hyprpaper", "linux-wallpaperengine", "gsettings", "sudo", "pacman", "paru", "yay"):
    resolved = Path(shutil.which(command) or "")
    assert resolved.parent == root / "bin", (command, resolved)
subprocess.run(["pkill", "-x", "waybar"], check=True)
subprocess.run(["systemctl", "--user", "stop", "waybar.service"], check=True)
subprocess.run(["hyprctl", "reload"], check=True)
(Path.home() / ".config" / "HyprAesthetic" / "probe").parent.mkdir(parents=True)
(Path.home() / ".config" / "HyprAesthetic" / "probe").write_text("sandbox\n")
print("SANDBOX_PROBE_OK")
'''
            env = os.environ.copy()
            env["HOME"] = str(live_home)
            result = subprocess.run(
                [str(RUNNER), "python3", "-c", probe],
                cwd=ROOT,
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("SANDBOX_PROBE_OK", result.stdout)
            self.assertEqual(marker.read_bytes(), before)
            self.assertFalse((live_home / ".config" / "HyprAesthetic").exists())

    def test_ci_runner_enters_sandbox_before_checks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            live_home = Path(tmp) / "live-home"
            marker = live_home / ".config" / "waybar" / "config"
            marker.parent.mkdir(parents=True)
            marker.write_text("live-waybar\n", encoding="utf-8")
            env = os.environ.copy()
            env["HOME"] = str(live_home)

            result = subprocess.run(
                [str(ROOT / "scripts" / "ci" / "run-checks.sh"), "--sandbox-check-only"],
                cwd=ROOT,
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("CI_SANDBOX_OK", result.stdout)
            self.assertEqual(marker.read_text(encoding="utf-8"), "live-waybar\n")
            self.assertFalse((live_home / ".config" / "HyprAesthetic").exists())


if __name__ == "__main__":
    unittest.main()
