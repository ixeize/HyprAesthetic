"""Non-destructive planning for adapting HyprAesthetic to an existing desktop."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class PlanItem:
    """One filesystem or process action in an apply plan."""

    component: str
    action: str
    target: Path
    reason: str


@dataclass
class ApplyPlan:
    """Exact actions allowed by an apply mode."""

    theme: str
    mode: str
    entries: list[PlanItem] = field(default_factory=list)
    external_apps: list[str] = field(default_factory=list)

    @property
    def writes(self) -> list[PlanItem]:
        return [item for item in self.entries if item.action in {"create", "modify"}]

    @property
    def preserved(self) -> list[PlanItem]:
        return [item for item in self.entries if item.action == "preserve"]

    @property
    def proposed(self) -> list[PlanItem]:
        return [item for item in self.entries if item.action == "propose"]

    @property
    def restarts(self) -> list[PlanItem]:
        return [item for item in self.entries if item.action == "restart"]


_INTEGRATION_TARGETS: dict[str, tuple[str, ...]] = {
    "hyprland": (
        ".config/hypr",
    ),
    "waybar": (
        ".config/waybar",
    ),
    "hyprwave": (
        ".config/hyprwave",
    ),
    "eww": (
        ".config/eww",
    ),
    "rofi": (
        ".config/wofi",
        ".config/rofi",
        ".local/bin/hypr-wallpaper-menu",
        ".local/bin/hypr-clipboard-menu",
        ".local/bin/hypr-clipboard-popup.py",
    ),
    "kitty": (
        ".config/kitty/kitty.conf",
        ".config/fish/config.fish",
    ),
    "gtk": (
        ".config/gtk-3.0",
        ".config/gtk-4.0",
        ".config/kdeglobals",
        ".config/kwinrc",
        ".config/plasmarc",
        ".config/qt5ct",
        ".config/qt6ct",
        ".config/Kvantum",
    ),
    "dunst": (
        ".config/dunst",
        ".config/swaync",
    ),
    "nvim": (
        ".config/nvim",
    ),
    "wallpaper": (
        ".config/hypr/hyprpaper.conf",
        ".local/share/wallpaper-engine-hyprland-setter",
    ),
    "browser": (
        ".zen",
    ),
}


def integration_plan(
    theme: str,
    components: list[str],
    *,
    include_wallpaper: bool,
    home: Path | None = None,
) -> ApplyPlan:
    """Plan an integration apply without granting any desktop writes."""

    root = home or Path.home()
    selected = list(components)
    if include_wallpaper:
        selected.append("wallpaper")
    selected.append("browser")

    entries: list[PlanItem] = []
    seen: set[Path] = set()
    for component in selected:
        for relative in _INTEGRATION_TARGETS.get(component, ()):
            target = root / relative
            if target in seen:
                continue
            seen.add(target)
            entries.append(
                PlanItem(
                    component=component,
                    action="preserve",
                    target=target,
                    reason="externally owned by the existing desktop",
                )
            )
    if "hyprland" in components:
        entries.extend(
            [
                PlanItem(
                    component="hyprland",
                    action="propose",
                    target=root / ".config" / "hypr" / "hyprland.lua",
                    reason="append a guarded appearance-module loader after review",
                ),
                PlanItem(
                    component="hyprland",
                    action="propose",
                    target=root / ".config" / "hypr" / "hypraesthetic-appearance.lua",
                    reason="review-only appearance overlay; switch does not write it",
                ),
            ]
        )
    bundle_targets = [
        (
            "waybar",
            "waybar",
            ".config/waybar/hypraesthetic-style.css",
            "review-only wrapper stylesheet; existing style remains unchanged",
        ),
        (
            "waybar",
            "waybar",
            ".config/waybar/hypraesthetic-colors.css",
            "review-only palette override; existing modules remain unchanged",
        ),
        (
            "rofi",
            "wofi",
            ".config/wofi/hypraesthetic-style.css",
            "review-only Wofi stylesheet; existing launcher scripts remain unchanged",
        ),
        (
            "kitty",
            "kitty",
            ".config/kitty/kitty.conf",
            "append a guarded namespaced color include after review",
        ),
        (
            "kitty",
            "kitty",
            ".config/kitty/hypraesthetic-colors.conf",
            "review-only terminal palette sidecar",
        ),
        (
            "dunst",
            "swaync",
            ".config/swaync/hypraesthetic-style.css",
            "review-only SwayNC stylesheet; existing notification behavior remains unchanged",
        ),
    ]
    for selected_component, planned_component, relative, reason in bundle_targets:
        if selected_component not in components:
            continue
        entries.append(
            PlanItem(
                component=planned_component,
                action="propose",
                target=root / relative,
                reason=reason,
            )
        )
    return ApplyPlan(
        theme=theme,
        mode="integration",
        entries=entries,
        external_apps=["browser"],
    )
