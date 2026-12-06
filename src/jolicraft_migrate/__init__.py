"""Jolicraft 资源包跨版本迁移工具。

目前实现：
  * ``hud`` —— 把旧 icons.png 图集里的 HUD 图标迁到 1.21.9+ / 26.x 的 gui/sprites 体系。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .hud import migrate
from .tree import migrate_tree
from .advancements import build as build_adv
from .missing import collect, write_md, write_txt
from .verify import audit, trim


def _render_audit(a) -> None:
    from collections import Counter

    print("整图覆盖体检：")
    for state, label in [("ok", "完全一致"), ("diff", "颜色微调"), ("hole", "有缺口（会透光）"),
                         ("ghost", "有多余内容"), ("resized", "尺寸变了"),
                         ("dead", "新版已移除"), ("new", "新版新增")]:
        items = a.by(state)
        if items:
            print(f"  {label:<16}{len(items)}")

    risky = [f for f in a.files if f.state in ("hole", "ghost", "resized")]
    if risky:
        print("\n需要人工确认：")
        for f in sorted(risky, key=lambda x: -(x.hole + x.ghost)):
            print(f"  {f.name:<46}{f.state:<8} 缺口{f.hole:>6} 多余{f.ghost:>6} {f.detail}")

    dead = a.by("dead")
    if dead:
        print(f"\n已失效的覆盖（共 {len(dead)}，留着无害，会让 1.20 仍可用）：")
        for f in dead[:12]:
            print(f"  {f.name}")
        if len(dead) > 12:
            print(f"  … 另有 {len(dead) - 12} 个")

    new = a.by("new")
    if new:
        c = Counter(f.name.split("/")[0] for f in new)
        print(f"\n新版新增、材质包未提供（共 {len(new)}）：")
        for k, v in sorted(c.items(), key=lambda x: -x[1]):
            print(f"  {k:<28}{v}")


def _render(report, summary: bool = False) -> None:
    done = report.done
    bridged = sum(1 for m in done if m.via_bridge)
    bridge_note = f"（其中经旧版 sprite 桥接 {bridged} 个）" if bridged else ""
    print(f"精确匹配 {len(report.matched) + len(report.transparent)} 个，"
          f"其中已写入 {len(done)} 个{bridge_note}")
    if report.no_atlas:
        print(f"无对应旧图集、直接跳过 {len(report.no_atlas)} 个")
    if summary:
        for m in done:
            print(f"  写入 {m.name:<44} <- ({m.x},{m.y})")
        return
    if report.transparent:
        print("\n跳过（材质包该格全透明，属作者的「空槽隐形」设计）：")
        for m in report.transparent:
            print(f"  {m.name:<44} ({m.x},{m.y})")
    if report.unmatched:
        print(f"\n未匹配（新版有、旧版没有，保留原版美术）{len(report.unmatched)} 个：")
        for m in report.unmatched:
            print(f"  {m.name:<44} diff={m.diff}")
    low = [m for m in done if m.iou < 0.35]
    if low:
        print(f"\nalpha 重合度偏低（<0.35，可能是形状差异，也可能是错位，需人工看一眼）：")
        for m in low:
            print(f"  {m.name:<44} iou={m.iou} 不透明px={m.opaque}")
    dup = [m for m in done if m.candidates > 1]
    if dup:
        print(f"\n图集内有重复美术、按左上优先取值 {len(dup)} 个：")
        for m in dup:
            print(f"  {m.name:<44} 命中 {m.candidates} 处 -> ({m.x},{m.y})")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="jolicraft-migrate")
    sub = ap.add_subparsers(dest="cmd", required=True)

    h = sub.add_parser("sprites", aliases=["hud"], help="把旧图集里的 sprite 迁到 gui/sprites 体系")
    h.add_argument("--vanilla-old", type=Path, required=True,
                   help="旧版原版图集，如 assets/minecraft/textures/gui/widgets.png")
    h.add_argument("--vanilla-new", type=Path, required=True,
                   help="新版原版 sprite 目录，如 assets/minecraft/textures/gui/sprites/widget/")
    h.add_argument("--pack-atlas", type=Path, required=True, help="材质包对应的旧图集")
    h.add_argument("--dest", type=Path, required=True,
                   help="写入目录：材质包的 assets/minecraft/textures/gui/sprites/<组>/")
    h.add_argument("--max-w", type=int, default=60, help="跳过宽度超过该值的 sprite")
    h.add_argument("--max-h", type=int, default=40, help="跳过高度超过该值的 sprite")
    h.add_argument("--dry-run", action="store_true")
    h.add_argument("--summary", action="store_true", help="只列出写入结果，不打印未匹配明细")
    h.add_argument("--exclude", default="",
                   help="跳过的 sprite 名，逗号分隔（如作者遗留的品红占位图）")
    t = sub.add_parser("tree", help="按分组批量迁移整棵 sprite 树（每组用各自的旧图集）")
    t.add_argument("--vanilla-new", type=Path, required=True, help="新版原版 gui/sprites 目录")
    t.add_argument("--old-gui", type=Path, required=True,
                   help="旧版原版 assets/minecraft/textures/gui 目录")
    t.add_argument("--pack-gui", type=Path, required=True,
                   help="材质包的 assets/minecraft/textures/gui 目录")
    t.add_argument("--dest", type=Path, required=True,
                   help="写入目录：材质包的 assets/minecraft/textures/gui/sprites")
    t.add_argument("--bridge-gui", type=Path, default=None,
                   help="旧版拆包后的 gui 目录（如 1.20.2，含 sprites/），"
                        "用于反查新版重画过的 sprite")
    t.add_argument("--max-w", type=int, default=256)
    t.add_argument("--max-h", type=int, default=256)
    t.add_argument("--exclude", default="", help="跳过的 sprite，逗号分隔（相对 sprite 根目录）")
    t.add_argument("--summary", action="store_true")
    t.add_argument("--dry-run", action="store_true")

    v = sub.add_parser("verify", help="检查整图覆盖在新版下是否还成立")
    v.add_argument("--pack-gui", type=Path, required=True, help="材质包的 textures/gui")
    v.add_argument("--new-gui", type=Path, required=True, help="新版原版的 textures/gui")

    tr = sub.add_parser("trim", help="清掉新版已不采样的残留像素")
    tr.add_argument("--pack-gui", type=Path, required=True)
    tr.add_argument("--new-gui", type=Path, required=True)
    tr.add_argument("--names", required=True, help="逗号分隔的相对路径")

    mi = sub.add_parser("missing", help="盘点新版需要、材质包还没提供的 GUI 资源")
    mi.add_argument("--new-gui", type=Path, required=True)
    mi.add_argument("--old-gui", type=Path, required=True)
    mi.add_argument("--pack-gui", type=Path, required=True, help="最终成品包的 textures/gui")
    mi.add_argument("--atlas-gui", type=Path, default=None,
                    help="原始未加工的材质包 textures/gui（用于分类，默认同 --pack-gui）")
    mi.add_argument("--bridge-gui", type=Path, default=None,
                    help="旧版拆包后的 gui 目录（含 sprites/），与 tree 的同名参数一致")
    mi.add_argument("--out-txt", type=Path, default=None)
    mi.add_argument("--out-md", type=Path, default=None)

    ad = sub.add_parser("advancements", help="补画成就界面的边框与标题条")
    ad.add_argument("--atlas", type=Path, required=True,
                    help="材质包的 advancements/widgets.png")
    ad.add_argument("--dest", type=Path, required=True,
                    help="写入目录：.../gui/sprites/advancements")

    args = ap.parse_args(argv)

    if args.cmd == "advancements":
        for n in build_adv(args.atlas, args.dest):
            print(f"  生成 {n}")
    elif args.cmd == "missing":
        groups = collect(new_gui=args.new_gui, old_gui=args.old_gui,
                         pack_gui=args.pack_gui, atlas_gui=args.atlas_gui,
                         bridge_gui=args.bridge_gui)
        total = sum(len(g) for g in groups.values())
        for k, v in groups.items():
            print(f"  {k:<14}{len(v)}")
        print(f"  合计          {total}")
        if args.out_txt:
            n = write_txt(groups, args.out_txt)
            print(f"已写入 {args.out_txt}（{n} 行）")
        if args.out_md:
            write_md(groups, args.out_md)
            print(f"已写入 {args.out_md}")
    elif args.cmd == "trim":
        names = [x.strip() for x in args.names.split(",") if x.strip()]
        for n in trim(args.pack_gui, args.new_gui, names):
            print(f"已裁剪 {n}")
    elif args.cmd == "verify":
        _render_audit(audit(args.pack_gui, args.new_gui))
    elif args.cmd == "tree":
        report = migrate_tree(
            vanilla_new=args.vanilla_new,
            old_gui=args.old_gui,
            pack_gui=args.pack_gui,
            dest=args.dest,
            bridge_gui=args.bridge_gui,
            max_w=args.max_w,
            max_h=args.max_h,
            exclude=frozenset(x.strip() for x in args.exclude.split(",") if x.strip()),
            dry_run=args.dry_run,
        )
        _render(report, args.summary)
    elif args.cmd in ("sprites", "hud"):
        report = migrate(
            vanilla_old=args.vanilla_old,
            vanilla_new=args.vanilla_new,
            pack_atlas=args.pack_atlas,
            dest=args.dest,
            max_w=args.max_w,
            max_h=args.max_h,
            exclude=frozenset(x.strip() for x in args.exclude.split(",") if x.strip()),
            dry_run=args.dry_run,
        )
        _render(report, args.summary)


if __name__ == "__main__":
    sys.exit(main())
