#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/../.." && pwd)"

if [[ "${HYPRAESTHETIC_SANDBOXED:-}" != "1" ]]; then
    exec "$ROOT/scripts/test-sandbox.sh" "$0" "$@"
fi

if [[ "${1:-}" == "--sandbox-check-only" ]]; then
    python3 - <<'PY'
import os
from pathlib import Path

root = Path(os.environ["HYPRAESTHETIC_SANDBOX_ROOT"])
for key in ("HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME", "XDG_RUNTIME_DIR"):
    assert Path(os.environ[key]).is_relative_to(root), (key, os.environ[key], root)
print("CI_SANDBOX_OK")
PY
    exit 0
fi

cd "$ROOT"
export HYPRAESTHETIC_ROOT="$ROOT"
export PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}"

echo "=== Bash syntax ==="
bash -n autoinstall.sh
bash -n uninstall.sh
bash -n ha-theme
bash -n scripts/theme-switcher.sh
bash -n scripts/backup-configs.sh
bash -n scripts/session-start.sh
bash -n scripts/validate-themes.sh
bash -n scripts/validate-rofi-contrast.sh
bash -n scripts/rofi-theme-menu.sh
bash -n scripts/rofi-wallpaper-menu.sh
bash -n scripts/stress-test-themes.sh
for script in scripts/lib/*.sh; do
    bash -n "$script"
done

echo "=== Shellcheck ==="
if command -v shellcheck >/dev/null 2>&1; then
    shellcheck -x -e SC1091 autoinstall.sh uninstall.sh ha-theme
    shellcheck -x -e SC1091 scripts/*.sh
    shellcheck -x -e SC1091 scripts/lib/*.sh
else
    echo "shellcheck not installed — skipping (installed in CI)"
fi

echo "=== Unit tests ==="
if command -v xvfb-run >/dev/null 2>&1; then
    GDK_BACKEND=x11 GSK_RENDERER=cairo \
        xvfb-run -a python3 -m unittest discover -s tests -v
elif command -v gtk4-broadwayd >/dev/null 2>&1; then
    export BROADWAY_DISPLAY=:99
    export GDK_BACKEND=broadway
    gtk4-broadwayd "$BROADWAY_DISPLAY" >"$HYPRAESTHETIC_SANDBOX_ROOT/broadway.log" 2>&1 &
    broadway_pid=$!
    cleanup_broadway() {
        kill "$broadway_pid" 2>/dev/null || true
        wait "$broadway_pid" 2>/dev/null || true
    }
    trap cleanup_broadway EXIT
    sleep 1
    python3 -m unittest discover -s tests -v
    cleanup_broadway
    trap - EXIT
else
    echo "No virtual GTK display available (xvfb-run or gtk4-broadwayd)" >&2
    exit 1
fi

echo "=== Theme validation ==="
python3 -m hypraesthetic validate
bash scripts/validate-themes.sh

echo "=== Rofi contrast validation ==="
mkdir -p "$HOME/.config/HyprAesthetic" "$HOME/.config/rofi"
echo "toji" >"$HOME/.config/HyprAesthetic/current_theme"
rsync -a layouts/default/rofi/ "$HOME/.config/rofi/"
bash scripts/validate-rofi-contrast.sh

echo "=== Template tests ==="
python3 scripts/ci/test_templates.py

echo "=== Project structure ==="
test -f LICENSE
test -f README.md
test -f CONTRIBUTING.md
test -f CODE_OF_CONDUCT.md
test -f SECURITY.md
test -f .gitignore
test -f autoinstall.sh
test -f uninstall.sh
test -f ha-theme
test -f scripts/theme-switcher.sh
test -d themes/_template/hypr
test -d layouts/default/waybar
test -f data/packages.toml
test -f data/store-index.toml
test -d themes/spartan
test -f themes/spartan/theme.toml
test -x autoinstall.sh
test -x uninstall.sh
test -x ha-theme
test -x scripts/theme-switcher.sh

echo "All CI checks passed"
