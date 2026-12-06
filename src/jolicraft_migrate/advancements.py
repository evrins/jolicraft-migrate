"""补画成就界面的边框与标题条。

26.3 把 ``advancements/widgets.png`` 拆成了独立 sprite：

* 六个 26x26 的进度框（task / challenge / goal × 已获得 / 未获得）
* 三条 200x26 的横条（box_obtained / box_unobtained / title_box）

这些在 1.20.1 的 ``widgets.png`` 里都还是整块烤着的，位置固定。对照关系靠形状确定：
普通方框 = col1、四角带凹口 = col2、切角八边形 = col3；上排金色是已获得，下排灰色是未获得。

新版尺寸比旧版各多 2~6 像素，但内容本身没有放大——26.3 的横条实测是 20 像素高的内容
居中放进 26 行画布。所以这里只做**裁剪 + 居中**，不缩放，像素保持 1:1。
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image

# 目标 sprite -> 旧图集里的取图区域 (x, y, w, h)
FRAME_CELLS = {
    "task_frame_obtained":       (1, 129, 24, 24),
    "task_frame_unobtained":     (1, 155, 24, 24),
    "challenge_frame_obtained":  (27, 128, 25, 26),
    "challenge_frame_unobtained": (27, 154, 25, 26),
    "goal_frame_obtained":       (54, 128, 22, 26),
    "goal_frame_unobtained":     (54, 154, 22, 26),
}

BOX_CELLS = {
    "box_obtained":   (0, 3, 200, 20),
    "box_unobtained": (0, 29, 200, 20),
    "title_box":      (0, 55, 200, 20),
}

FRAME_SIZE = (26, 26)
BOX_SIZE = (200, 26)


def _tight(img: Image.Image) -> Image.Image:
    """裁掉四周全透明的边，返回内容本身。"""
    box = img.getbbox()
    return img.crop(box) if box else img


def _centered(img: Image.Image, size: tuple[int, int]) -> Image.Image:
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    x = (size[0] - img.width) // 2
    y = (size[1] - img.height) // 2
    out.alpha_composite(img, (max(x, 0), max(y, 0)))
    return out


def build(atlas_path: Path, dest: Path) -> list[str]:
    atlas = Image.open(atlas_path).convert("RGBA")
    dest.mkdir(parents=True, exist_ok=True)
    written: list[str] = []

    for name, (x, y, w, h) in FRAME_CELLS.items():
        cell = _tight(atlas.crop((x, y, x + w, y + h)))
        _centered(cell, FRAME_SIZE).save(dest / f"{name}.png")
        written.append(f"{name}.png")

    for name, (x, y, w, h) in BOX_CELLS.items():
        cell = _tight(atlas.crop((x, y, x + w, y + h)))
        _centered(cell, BOX_SIZE).save(dest / f"{name}.png")
        written.append(f"{name}.png")

    return written
