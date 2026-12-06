"""按分组批量迁移：新版 sprite 树对回旧版 gui 目录里的多张图集。

``gui/sprites/`` 下每个分组的美术，在 1.20 及以前都烤在各自那张 ``<gui>.png`` 里，
例如 ``furnace/lit_progress.png`` 来自 ``container/furnace.png``。这里按分组去
旧目录里找对应图集，而不是像 :mod:`hud` 那样只吃单张图集。
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

from .hud import Match, Report, _Atlas, _alpha_iou, _load, locate

# 分组名 -> 旧版 gui 目录下的候选相对路径，取第一个存在的。
SPECIAL = {
    "creative_inventory": "container/creative_inventory/tabs.png",
    "hud": "icons.png",
    "widget": "widgets.png",
    "toast": "toasts.png",
    "villager": "container/villager2.png",   # 1.20.1 里这个文件叫 villager2
    "boss_bar": "bars.png",
    "advancements": "advancements/widgets.png",
    "statistics": "container/stats_icons.png",
    "spectator": "spectator_widgets.png",
    "server_list": "server_selection.png",
    "world_list": "world_selection.png",
}


def group_of(rel: Path) -> str:
    """``container/furnace/lit_progress.png`` -> ``furnace``；
    ``container/slot.png`` -> ``inventory``（顶层 container sprite 都来自 inventory.png）。"""
    parts = rel.parts
    if parts[0] != "container":
        return parts[0]
    return parts[1] if len(parts) > 2 else "inventory"


# 少数 sprite 的历史位置和同组其它成员不在同一张图集里，按完整路径单独指定。
# 1.20.1 把快捷栏和它的选择框放在 widgets.png 顶部，而不是 icons.png。
SPRITE_ATLAS = {
    "hud/hotbar.png": "widgets.png",
    "hud/hotbar_selection.png": "widgets.png",
    "hud/hotbar_offhand_left.png": "widgets.png",
    "hud/hotbar_offhand_right.png": "widgets.png",
}


def resolve(group: str, old_gui: Path, name: str | None = None) -> Path | None:
    if name is not None and name in SPRITE_ATLAS:
        p = old_gui / SPRITE_ATLAS[name]
        return p if p.exists() else None
    if group in SPECIAL:
        p = old_gui / SPECIAL[group]
        return p if p.exists() else None
    for cand in (old_gui / f"{group}.png", old_gui / "container" / f"{group}.png"):
        if cand.exists():
            return cand
    return None


def migrate_tree(
    *,
    vanilla_new: Path,
    old_gui: Path,
    pack_gui: Path,
    dest: Path,
    bridge_gui: Path | None = None,
    max_w: int = 256,
    max_h: int = 256,
    exclude: frozenset[str] = frozenset(),
    dry_run: bool = False,
) -> Report:
    report = Report()
    atlases: dict[Path, _Atlas] = {}
    packs: dict[Path, np.ndarray] = {}
    no_atlas: list[str] = []

    for png in sorted(vanilla_new.rglob("*.png")):
        rel = png.relative_to(vanilla_new)
        name = rel.as_posix()
        if name in exclude:
            continue

        group = group_of(rel)
        src = resolve(group, old_gui, name)
        pack_src = resolve(group, pack_gui, name)
        if src is None or pack_src is None:
            no_atlas.append(name)
            continue

        sprite = _load(png)
        if sprite.shape[1] > max_w or sprite.shape[0] > max_h:
            continue

        if src not in atlases:
            atlases[src] = _Atlas(_load(src))
        if pack_src not in packs:
            packs[pack_src] = _load(pack_src)
        pack = packs[pack_src]

        m = locate(atlases[src], sprite)
        if m.diff != 0 and bridge_gui is not None:
            # 26.3 重画过的 sprite 在旧图集里找不到原样；改用它上一代拆包
            # （1.20.2 的 gui/sprites）的原图去反查坐标——那份美术与 1.20.1
            # 图集是同一批像素，能精确命中，再回材质包同一格裁剪。
            bridge = bridge_gui / "sprites" / name
            if bridge.exists():
                old_sprite = _load(bridge)
                if old_sprite.shape == sprite.shape:
                    bm = locate(atlases[src], old_sprite)
                    if bm.diff == 0:
                        bm.via_bridge = True
                        m = bm
        m.name = name
        m.group = group
        if m.diff != 0:
            report.unmatched.append(m)
            continue

        cell = pack[m.y:m.y + m.h, m.x:m.x + m.w]
        m.opaque = int((cell[:, :, 3] > 8).sum())
        if m.opaque:
            m.iou = _alpha_iou(cell, sprite)
            report.matched.append(m)
        else:
            report.transparent.append(m)

    if not dry_run:
        for m in report.done:
            out = dest / m.name
            out.parent.mkdir(parents=True, exist_ok=True)
            pack_src = resolve(m.group, pack_gui, m.name)
            Image.fromarray(packs[pack_src][m.y:m.y + m.h, m.x:m.x + m.w]).save(out)

    report.no_atlas = no_atlas
    return report
