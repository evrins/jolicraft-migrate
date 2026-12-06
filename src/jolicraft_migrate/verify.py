"""整图覆盖的健全性检查。

材质包里有大量「整张图直接覆盖」的文件（容器底图、书本、成就窗口…）。
新版如果改过这些图的结构，旧图覆盖上去就会出问题：

* **缺口** —— 新版画了、材质包没画，会透出背后的世界
* **幽灵** —— 材质包画了、新版不采样，可能多出残留图案
* **改色** —— 两边都画但像素不同，通常是新版微调或元素被抽成 sprite

这个模块只做体检，不改任何文件。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image


@dataclass
class FileReport:
    name: str
    state: str            # dead / new / resized / ok / hole / ghost / diff
    hole: int = 0         # 新版有、材质包缺（会透光）
    ghost: int = 0        # 材质包有、新版不用
    diff: int = 0         # 颜色不同
    detail: str = ""


@dataclass
class Audit:
    files: list[FileReport] = field(default_factory=list)

    def by(self, state: str) -> list[FileReport]:
        return [f for f in self.files if f.state == state]


def _rgba(p: Path) -> np.ndarray:
    return np.array(Image.open(p).convert("RGBA"))


def audit(pack_gui: Path, new_gui: Path, old_gui: Path | None = None) -> Audit:
    out = Audit()
    seen: set[str] = set()

    for p in sorted(pack_gui.rglob("*.png")):
        rel = p.relative_to(pack_gui).as_posix()
        if rel.startswith("sprites/"):
            continue
        seen.add(rel)
        target = new_gui / rel
        if not target.exists():
            out.files.append(FileReport(rel, "dead", detail="新版已移除，文件不会生效"))
            continue

        a_img, b_img = Image.open(target), Image.open(p)
        if a_img.size != b_img.size:
            out.files.append(FileReport(rel, "resized",
                                        detail=f"{a_img.size} -> {b_img.size}"))
            continue

        a, b = np.array(a_img.convert("RGBA")), np.array(b_img.convert("RGBA"))
        am, bm = a[:, :, 3] > 8, b[:, :, 3] > 8
        hole = int((am & ~bm).sum())
        ghost = int((~am & bm).sum())
        diff = int((np.abs(a.astype(int) - b.astype(int)).sum(axis=2) > 12).sum())

        if hole > 400:
            state = "hole"
        elif ghost > 400:
            state = "ghost"
        elif diff:
            state = "diff"
        else:
            state = "ok"
        out.files.append(FileReport(rel, state, hole, ghost, diff))

    for p in sorted(new_gui.rglob("*.png")):
        rel = p.relative_to(new_gui).as_posix()
        if rel.startswith("sprites/") or rel in seen:
            continue
        out.files.append(FileReport(rel, "new", detail="新版新增，材质包没有"))

    return out


def trim(pack_gui: Path, new_gui: Path, names: list[str], dry_run: bool = False) -> list[str]:
    """把材质包图里、新版已不再采样的区域清成透明。

    对新版把内容抽成 sprite、只留下空面板的文件（配方书、成就窗口）来说，
    旧图残留的标签/控件会在游戏里形成重影。这些像素新版本来就是透明的，
    裁掉之后：游戏若采样该区域 → 重影消失；若不采样 → 毫无变化。
    """
    done: list[str] = []
    for name in names:
        p, t = pack_gui / name, new_gui / name
        if not p.exists() or not t.exists():
            continue
        a = np.array(Image.open(t).convert("RGBA"))
        b = np.array(Image.open(p).convert("RGBA"))
        if a.shape != b.shape:
            continue
        keep = a[:, :, 3] > 8
        out = b.copy()
        out[~keep, 3] = 0
        if not dry_run:
            Image.fromarray(out).save(p)
        done.append(name)
    return done
