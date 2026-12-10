"""盘点「新版需要、材质包还没提供」的 GUI 资源。

两路来源：

* **sprite 层** —— 再跑一次 dry-run 迁移，把没写出来的分成
  「旧版无对应图集」「有图集但没命中」「命中但材质包该格全透明」三类
* **整图层** —— 新版 gui 目录里有、材质包没有的文件

产出的是路径清单，方便后续按图索骥去补画或去找。
"""

from __future__ import annotations

from pathlib import Path

from .tree import migrate_tree


def collect(*, new_gui: Path, old_gui: Path, pack_gui: Path,
            atlas_gui: Path | None = None,
            bridge_gui: Path | None = None) -> dict[str, list[str]]:
    """atlas_gui 用「原始未加工」的材质包 gui 目录做匹配分类；
    pack_gui 用「最终成品」判断某个文件是否已经补上——两者可能不同
    （例如 recipe_book.png 被裁过，会导致分类误判）。"""
    atlas_gui = atlas_gui or pack_gui
    out: dict[str, list[str]] = {
        "no_source": [],     # 旧版没有这张图，无从迁移
        "no_match": [],      # 有图集但没找到对应位置（多半是新版重画过）
        "transparent": [],   # 命中了，但材质包那一格是空的（作者故意留白）
        "whole_new": [],     # 整图文件，新版新增
    }

    def already(name: str) -> bool:
        return (pack_gui / "sprites" / name).exists()

    report = migrate_tree(
        vanilla_new=new_gui / "sprites",
        old_gui=old_gui,
        pack_gui=atlas_gui,
        dest=Path("/dev/null"),
        bridge_gui=bridge_gui,
        dry_run=True,
    )

    out["no_source"] = sorted(n for n in report.no_atlas if not already(n))
    out["no_match"] = sorted(m.name for m in report.unmatched if not already(m.name))
    out["transparent"] = sorted(m.name for m in report.transparent if not already(m.name))

    for p in sorted(new_gui.rglob("*.png")):
        rel = p.relative_to(new_gui).as_posix()
        if rel.startswith("sprites/"):
            continue          # sprite 已经按上面的分类处理
        if not (pack_gui / rel).exists():
            out["whole_new"].append(rel)

    return out


HEADER = {
    "no_source": "旧版没有对应图集，无从迁移（新版独有 UI，需要重画）",
    "no_match": "有对应图集但没找到匹配位置（新版重画过，硬套会变形）",
    "transparent": "命中了，但材质包该格全透明（作者的空槽隐形设计）",
    "whole_new": "整图文件，新版新增，材质包没有",
}


def write_txt(groups: dict[str, list[str]], path: Path) -> int:
    """纯路径清单，一行一个，方便脚本处理。"""
    lines = sorted(n for g in groups.values() for n in g)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(lines)


def write_md(groups: dict[str, list[str]], path: Path, extra: str = "") -> None:
    total = sum(len(g) for g in groups.values())
    parts = ["# 26.4 仍缺少的 GUI 资源\n", f"共 {total} 项。\n"]
    if extra:
        parts.append(extra + "\n")
    for key, items in groups.items():
        if not items:
            continue
        parts.append(f"\n## {HEADER[key]}（{len(items)}）\n")
        for n in items:
            parts.append(f"- `{n}`")
        parts.append("")
    path.write_text("\n".join(parts), encoding="utf-8")
