#!/usr/bin/env bash
# 以 spookyjolicraft/（万圣节版，1.14 时代，pack_format 4）为基础迁移到 26.4 并打包到 dist/。
# 逻辑和 build.sh 一样：反查坐标裁图，不重绘。区别只有旧图集取 1.14.4 原版（vendor/refs/gui1144）——
# 这份包的 icons.png / widgets.png 是 1.14 布局，拿 1.20.1 的坐标去裁会错位。
#
# 依赖：vendor/refs/gui264（目标版本）、vendor/refs/gui1144（旧图集来源）
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BASE="$ROOT/spookyjolicraft"
OUT="$ROOT/dist/spookyjolicraft_26.4.zip"
NEW="$ROOT/vendor/refs/gui264"
OLD="$ROOT/vendor/refs/gui1144"
WORK="$ROOT/build/spooky"
PY="$ROOT/.venv/bin/python"

for p in "$BASE/assets" "$NEW/sprites" "$OLD/icons.png"; do
  [ -e "$p" ] || { echo "缺少 $p（参考资源请先跑 scripts/fetch_refs.sh）" >&2; exit 1; }
done

rm -rf "$WORK"; mkdir -p "$WORK"
rsync -a --exclude='.DS_Store' --exclude='Thumbs.db' --exclude='desktop.ini' "$BASE/" "$WORK/"
cd "$WORK"

GUI=assets/minecraft/textures/gui
SPR="$GUI/sprites"

echo "== 1. pack.mcmeta 升到 26.4"
"$PY" - "$WORK/pack.mcmeta" <<'PY'
import json, sys
path = sys.argv[1]
meta = {
    "pack": {
        "pack_format": 15,
        "supported_formats": [15, 64],
        "min_format": 15,
        "max_format": 104,
        "description": "\u00A76\u00A7lSpooky\u00A7r Jolicraft \u00A78[26.4 PATCH]",
    }
}
with open(path, "w", encoding="utf-8") as f:
    json.dump(meta, f, ensure_ascii=False, indent=2)
    f.write("\n")
PY

echo "== 2. 按分组迁移 sprite（旧图集 = 1.14.4 原版）"
cd "$ROOT"
"$PY" -c "
import sys
sys.argv = ['x','tree',
  '--vanilla-new','$NEW/sprites',
  '--old-gui','$OLD',
  '--pack-gui','$WORK/$GUI',
  '--dest','$WORK/$SPR',
  '--summary']
from jolicraft_migrate import main; main()
" > "$ROOT/build/spooky.log" 2>&1
head -2 "$ROOT/build/spooky.log"
echo "  写入 $(grep -c '^  写入' "$ROOT/build/spooky.log") 个 sprite（明细见 build/spooky.log）"

echo "== 3. 打包"
cd "$WORK"
mkdir -p "$(dirname "$OUT")"
rm -f "$OUT"
zip -q -r -X "$OUT" . -x '.*' -x '*/.*' -x '__MACOSX/*' -x 'Thumbs.db' -x '*/Thumbs.db'
cd "$ROOT"
unzip -t "$OUT" >/dev/null && echo "zip 完整性 OK"
echo "大小 $(ls -lh "$OUT" | awk '{print $5}')  文件 $(unzip -l "$OUT" | tail -1 | awk '{print $2}')  sprite $(unzip -l "$OUT" | grep -c 'gui/sprites/.*\.png')"
echo "md5 $(md5 -q "$OUT" 2>/dev/null || md5sum "$OUT" | cut -d' ' -f1)"
