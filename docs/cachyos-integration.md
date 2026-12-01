# CachyOS existing-desktop integration

This fork defaults to **integration mode**. Integration mode treats the current desktop as externally owned and will not deploy HyprAesthetic's replacement dotfiles.

## Safe preview

```bash
./ha-theme switch sky --dry-run
```

The plan reports every protected path, external application, proposed overlay, planned write, and process restart. It intentionally reports:

```text
WRITE none
RESTART none
```

Running a switch without `--dry-run` is also a no-write operation until a live adapter is separately reviewed and enabled:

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

## Visible bundle preview

The Hyprland-only overlay is intentionally subtle. To preview the coordinated look that makes a theme visually recognizable, use:

```bash
./ha-theme integration-bundle-preview sky
```

This command prints exact unified diffs and performs no writes or process restarts. The preview covers:

- Hyprland's existing reversible appearance sidecar
- Waybar wrapper and palette sidecars, while preserving the current config, modules, scripts, and `style.css`
- A Wofi wrapper stylesheet, while preserving the current launcher and clipboard scripts
- A Kitty palette sidecar plus one removable include line, while preserving `current-theme.conf`
- A SwayNotificationCenter stylesheet sidecar, while preserving notification behavior

Wallpaper Engine/Hyprpaper, Zen Browser, Fish, GTK, KDE/Qt, keybindings, window rules, startup commands, and monitor configuration remain external and unchanged. The preview now lists the exact future activation boundary for every styled surface, but does not launch, stop, reload, or restart anything.

## Sandbox-only bundle transaction

`integration-bundle-stage <theme>` is an internal test command and refuses to run outside `scripts/test-sandbox.sh`. Automated tests provide an isolated desktop fixture, stage all eight approved targets as one transaction, then call `restore_visible_bundle()` to verify exact rollback:

1. `hypr/hyprland.lua`
2. `hypr/hypraesthetic-appearance.lua`
3. `waybar/hypraesthetic-style.css`
4. `waybar/hypraesthetic-colors.css`
5. `wofi/hypraesthetic-style.css`
6. `kitty/kitty.conf`
7. `kitty/hypraesthetic-colors.conf`
8. `swaync/hypraesthetic-style.css`

Backups live under the isolated `$XDG_STATE_HOME/hypraesthetic/bundle-backups/`. Each manifest records byte-exact originals, SHA-256 checksums, file modes, file-existence state, and a non-executing activation plan. Targets are allowlisted, all checksums are validated before the first restore write, mid-write failure restores the entire bundle, and a second identical stage creates no backup.

The modeled activation plan is deliberately inert:

- Hyprland: separately parse and run `hyprctl reload config-only`
- Waybar: controlled restart with the existing config and generated wrapper stylesheet
- Wofi: pass the wrapper stylesheet on the next launch; do not rewrite launcher scripts
- Kitty: manual reload or new windows because remote control is not assumed
- SwayNC: controlled restart with the generated stylesheet
- Wallpaper: external and unchanged

There is no live bundle apply or live bundle rollback command yet. Normal `switch` remains write-free, and the older Hyprland-only live adapter commands do not install this coordinated bundle.

## Hyprland appearance overlay

Preview the generated Lua without writing a file:

```bash
./ha-theme integration-preview sky
```

The proposed module is `~/.config/hypr/hypraesthetic-appearance.lua`. It contains only gaps, border size, border colors, and rounding. It does not contain bindings, rules, startup commands, monitor settings, opacity, blur, animations, wallpaper behavior, or application commands.

`integration-stage` exists for automated validation and refuses to write unless its target resolves inside `HYPRAESTHETIC_SANDBOX_ROOT`. Normal `switch` commands continue to report `WRITE none`; they do not install or load the module.

## Reversible adapter preview

Preview both proposed file changes without writing:

```bash
./ha-theme integration-adapter-preview sky
```

The output is a unified diff for:

1. Appending a guarded `pcall(require, "hypraesthetic-appearance")` loader to the existing `hyprland.lua`.
2. Creating or updating the namespaced appearance module.

The adapter transaction records byte-exact originals, SHA-256 checksums, file modes, and whether each target existed under `$XDG_STATE_HOME/hypraesthetic/adapter-backups/`. Writes are atomic, repeated identical application is a no-op, and restore recreates original files or removes files that did not previously exist.

## Explicit live commands

These commands are deliberately separate from normal `switch` behavior and refuse to write without the exact `--confirm-live` flag:

```bash
./ha-theme integration-adapter-apply sky --confirm-live
./ha-theme integration-adapter-rollback <backup-id> --confirm-live
```

Apply prints the managed backup ID needed for rollback. Rollback accepts only IDs generated under the managed adapter-backup directory; path traversal and arbitrary paths are rejected. Neither command invokes `hyprctl`, reloads Hyprland, or restarts desktop processes. Review with `integration-adapter-preview` before applying, and treat compositor reload/testing as a separate controlled step.

## Legacy managed mode

`--managed` exposes the original full-dotfile apply behavior for development and compatibility testing. It can replace Hyprland, Waybar, Kitty, GTK, Dunst, Rofi, and other configuration. Do not use it on an existing desktop without a reviewed plan and backup.
