# CachyOS existing-desktop integration

This fork defaults to **integration mode**. Integration mode treats the current desktop as externally owned and will not deploy HyprAesthetic's replacement dotfiles.

## Safe preview

```bash
./ha-theme switch sky --dry-run
```

The plan reports every protected path, external application, planned write, and process restart. During the safety milestone it intentionally reports:

```text
WRITE none
RESTART none
```

Running a switch without `--dry-run` is also a no-write operation until an integration adapter is implemented and tested:

```bash
./ha-theme switch sky
```

## Protected surfaces

Integration mode preserves:

- Hyprland, Hyprlock, and Hyprpaper configuration
- Waybar configuration and custom modules
- Wofi and local launcher/clipboard helpers
- Kitty and Fish configuration
- SwayNotificationCenter configuration
- GTK, KDE, Qt, and Kvantum settings
- Wallpaper Engine/Hyprpaper state
- Neovim and optional widget configuration
- Zen Browser profiles and browser bindings

The browser is marked `external`; HyprAesthetic does not generate or change a browser binding in this mode.

## Test isolation

Run project checks only through:

```bash
./scripts/ci/run-checks.sh
```

The check runner automatically enters `scripts/test-sandbox.sh`, which replaces `HOME` and all XDG state directories, removes live desktop session variables, and intercepts process-control, compositor, package-manager, bar, notification, and wallpaper commands. GTK tests use Xvfb when available or a sandboxed Broadway display otherwise.

## Legacy managed mode

`--managed` exposes the original full-dotfile apply behavior for development and compatibility testing. It can replace Hyprland, Waybar, Kitty, GTK, Dunst, Rofi, and other configuration. Do not use it on an existing desktop without a reviewed plan and backup.
