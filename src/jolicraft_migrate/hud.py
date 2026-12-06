"""HUD 图标迁移：把 1.20 及以前的 icons.png 图集里的 HUD 图标，
搬到 1.21.9+ / 26.x 的 gui/sprites 体系。

原理
----
旧版 ``icons.png`` 是一张 256x256 的图集，游戏按固定坐标从里面取 9x9 / 15x15 的小图。
1.20.2 起 Mojang 把它拆成一张张独立 PNG，放在
``assets/minecraft/textures/gui/sprites/hud/`` 下。

两张图的美术本身没变，所以只要知道某个新 sprite 在旧图集里的坐标，就能把材质包里
对应位置的像素原样搬过去——纯裁剪，零缩放、零重绘，不会糊。

坐标靠反查得到：拿**新版原版**的 sprite 去**旧版原版**的 icons.png 里做精确匹配，
命中的位置就是它在旧图集里的格子；再用同样的坐标去裁材质包的 icons.png。
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image

# 经验条、快捷栏、定位条这类长条 sprite 走的是另一套绘制逻辑，默认跳过。
# 迁移 widgets 时按钮是 200x20，需要用 CLI 的 --max-w/--max-h 放宽。
MAX_W = 60
MAX_H = 40


@dataclass
class Match:
    name: str = ""          # 相对 sprite 根目录的路径，如 "heart/full.png"
    group: str = ""         # 所属分组，决定去哪张旧图集里找
    x: int = 0              # 在旧图集中的坐标
    y: int = 0
    w: int = 0
    h: int = 0
    diff: int = -1          # 与原版旧图集的像素差，0 表示精确命中
    candidates: int = 0     # 精确命中的位置数，>1 表示图集里有重复美术
    opaque: int = -1        # 材质包对应位置的不透明像素数
    iou: float = 0.0        # 材质包图标与原版图标的 alpha 重合度，仅供人工核对
    via_bridge: bool = False  # 新版重画过，坐标来自旧版 sprite 桥接

    @property
    def written(self) -> bool:
        return self.diff == 0 and self.opaque > 0


@dataclass
class Report:
    matched: list[Match] = field(default_factory=list)
    unmatched: list[Match] = field(default_factory=list)
    transparent: list[Match] = field(default_factory=list)
    no_atlas: list[str] = field(default_factory=list)  # 找不到对应旧图集，直接跳过

    @property
    def done(self) -> list[Match]:
        return [m for m in self.matched if m.written]


def _load(path: Path) -> np.ndarray:
    return np.array(Image.open(path).convert("RGBA"))


class _Atlas:
    """旧图集 + 按尺寸缓存的窗口索引。"""

    def __init__(self, rgba: np.ndarray):
        self.rgba = rgba
        self._cache: dict[tuple[int, int], dict[bytes, list[tuple[int, int]]]] = {}

    def windows(self, w: int, h: int) -> dict[bytes, list[tuple[int, int]]]:
        key = (w, h)
        if key not in self._cache:
            win = np.lib.stride_tricks.sliding_window_view(self.rgba, (h, w), axis=(0, 1))
            win = win.transpose(0, 1, 3, 4, 2).reshape(-1, h, w, 4)
            cols = self.rgba.shape[1] - w + 1
            index: dict[bytes, list[tuple[int, int]]] = defaultdict(list)
            for i, row in enumerate(win.reshape(len(win), -1)):
                y, x = divmod(i, cols)
                index[row.tobytes()].append((x, y))
            self._cache[key] = dict(index)
        return self._cache[key]


def locate(atlas: _Atlas, sprite: np.ndarray) -> Match:
    """在旧图集中定位一个新版 sprite。

    精确命中优先；否则退化为全图最小差异，用于美术被轻微调整过的情况（diff > 0）。
    """
    h, w = sprite.shape[:2]
    hits = atlas.windows(w, h).get(sprite.tobytes(), [])
    if hits:
        # 图集里有重复美术时取最靠左上的一处。这些位置在原版里本就是同一张图，
        # 例如 heart/container 与 heart/container_hardcore 在 26.3 里像素完全一致。
        x, y = min(hits, key=lambda p: (p[1], p[0]))
        return Match(x=x, y=y, w=w, h=h, diff=0, candidates=len(hits))

    best = (10**9, 0, 0)
    src = atlas.rgba
    for y in range(src.shape[0] - h + 1):
        for x in range(src.shape[1] - w + 1):
            d = int(np.abs(src[y:y + h, x:x + w].astype(np.int16) - sprite.astype(np.int16)).sum())
            if d < best[0]:
                best = (d, x, y)
    return Match(x=best[1], y=best[2], w=w, h=h, diff=best[0])


def _alpha_iou(a: np.ndarray, b: np.ndarray) -> float:
    ma, mb = a[:, :, 3] > 8, b[:, :, 3] > 8
    union = int((ma | mb).sum())
    return round(float((ma & mb).sum()) / union, 3) if union else 1.0


def migrate(
    *,
    vanilla_old: Path,
    vanilla_new: Path,
    pack_atlas: Path,
    dest: Path,
    max_w: int = MAX_W,
    max_h: int = MAX_H,
    exclude: frozenset[str] = frozenset(),
    dry_run: bool = False,
) -> Report:
    """vanilla_old: 旧版原版图集；vanilla_new: 新版原版 sprite 目录；
    pack_atlas: 材质包的旧图集；dest: 要写入的新 sprite 目录。
    exclude: 需要跳过的 sprite 名（相对 vanilla_new），如作者留下的品红占位图。"""
    atlas = _Atlas(_load(vanilla_old))
    pack = _load(pack_atlas)
    report = Report()

    for png in sorted(vanilla_new.rglob("*.png")):
        name = png.relative_to(vanilla_new).as_posix()
        if name in exclude:
            continue
        sprite = _load(png)
        if sprite.shape[1] > max_w or sprite.shape[0] > max_h:
            continue

        m = locate(atlas, sprite)
        m.name = name
        if m.diff != 0:
            report.unmatched.append(m)
            continue

        cell = pack[m.y:m.y + m.h, m.x:m.x + m.w]
        m.opaque = int((cell[:, :, 3] > 8).sum())
        if m.opaque:
            m.iou = _alpha_iou(cell, sprite)
            report.matched.append(m)
        else:
            # 材质包在这个格子上什么都没画（作者有意让空槽隐形），搬过去只会更糟
            report.transparent.append(m)

    if not dry_run:
        for m in report.done:
            out = dest / m.name
            out.parent.mkdir(parents=True, exist_ok=True)
            Image.fromarray(pack[m.y:m.y + m.h, m.x:m.x + m.w]).save(out)

    return report
