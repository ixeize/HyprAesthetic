#!/usr/bin/env bash
set -euo pipefail

if [[ $# -eq 0 ]]; then
    echo "Usage: scripts/test-sandbox.sh <command> [args...]" >&2
    exit 2
fi

runtime_parent="${HYPRAESTHETIC_SANDBOX_PARENT:-/run/user/$(id -u)}"
if [[ ! -d "$runtime_parent" || ! -w "$runtime_parent" ]]; then
    runtime_parent="${TMPDIR:-/tmp}"
fi
sandbox="$(mktemp -d "$runtime_parent/hypraesthetic-tests.XXXXXX")"

cleanup() {
    if [[ -n "${BROADWAY_PID:-}" ]]; then
        kill "$BROADWAY_PID" 2>/dev/null || true
        wait "$BROADWAY_PID" 2>/dev/null || true
    fi
    rm -rf "$sandbox"
}
trap cleanup EXIT INT TERM

mkdir -p \
    "$sandbox/home" \
    "$sandbox/config" \
    "$sandbox/data" \
    "$sandbox/state" \
    "$sandbox/cache" \
    "$sandbox/runtime" \
    "$sandbox/bin"
chmod 700 "$sandbox/runtime"

stub="$sandbox/bin/_desktop-stub"
cat >"$stub" <<'STUB'
#!/usr/bin/env bash
set -euo pipefail
command_name="$(basename "$0")"
printf '%s' "$command_name" >>"$HYPRAESTHETIC_SANDBOX_COMMAND_LOG"
printf ' %q' "$@" >>"$HYPRAESTHETIC_SANDBOX_COMMAND_LOG"
printf '\n' >>"$HYPRAESTHETIC_SANDBOX_COMMAND_LOG"
if [[ "$command_name" == "hyprctl" && "${1:-}" =~ ^(monitors|layers|clients)$ ]]; then
    printf '[]\n'
fi
exit 0
STUB
chmod +x "$stub"

blocked=(
    pkill killall kill
    hyprctl systemctl systemd-run loginctl
    waybar swaync swaync-client dunst
    swww swww-daemon awww awww-daemon hyprpaper linux-wallpaperengine
    eww gsettings
    sudo pacman paru yay
    reboot shutdown poweroff
)
for command_name in "${blocked[@]}"; do
    ln -s _desktop-stub "$sandbox/bin/$command_name"
done

export HYPRAESTHETIC_SANDBOXED=1
export HYPRAESTHETIC_SANDBOX_ROOT="$sandbox"
export HYPRAESTHETIC_SANDBOX_COMMAND_LOG="$sandbox/commands.log"
export HOME="$sandbox/home"
export XDG_CONFIG_HOME="$sandbox/config"
export XDG_DATA_HOME="$sandbox/data"
export XDG_STATE_HOME="$sandbox/state"
export XDG_CACHE_HOME="$sandbox/cache"
export XDG_RUNTIME_DIR="$sandbox/runtime"
export TMPDIR="$sandbox/cache"
export PATH="$sandbox/bin:$PATH"
export PYTHONDONTWRITEBYTECODE=1
unset DISPLAY WAYLAND_DISPLAY HYPRLAND_INSTANCE_SIGNATURE DBUS_SESSION_BUS_ADDRESS

"$@"
