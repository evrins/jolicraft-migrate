#!/usr/bin/env bash
# 以 jolicraft/（1.20 原始包，可编辑工作树）为基础，重跑全部迁移步骤并打包到 dist/。
# 成品包不入库、也不作为下一次的输入：每次都从原始包重建，结果只取决于 jolicraft/ 与 vendor/refs/。
#
# 依赖：vendor/refs/gui263（目标版本）、vendor/refs/gui1201（旧图集来源）、
#       vendor/refs/gui1202（旧版 sprite 拆包，用于反查 26.3 重画过的 sprite）
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BASE="$ROOT/jolicraft"
OUT="$ROOT/dist/Jolicraft-16x-26.3.zip"
NEW="$ROOT/vendor/refs/gui263"
OLD="$ROOT/vendor/refs/gui1201"
BRIDGE="$ROOT/vendor/refs/gui1202"
WORK="$ROOT/build/work"
PY="$ROOT/.venv/bin/python"

for p in "$BASE/assets" "$NEW" "$OLD" "$BRIDGE/sprites"; do
  [ -e "$p" ] || { echo "缺少 $p（参考资源请先跑 scripts/fetch_refs.sh）" >&2; exit 1; }
done

rm -rf "$WORK"; mkdir -p "$WORK"
rsync -a --exclude='.DS_Store' --exclude='Thumbs.db' --exclude='desktop.ini' "$BASE/" "$WORK/"
cd "$WORK"

GUI=assets/minecraft/textures/gui
SPR="$GUI/sprites"

echo "== 1. 村民界面：26.3 把 villager2.png 改名成 villager.png，用 512x256 的正版美术顶掉旧的 256x256"
if [ -f "$GUI/container/villager2.png" ]; then
  cp "$GUI/container/villager2.png" "$GUI/container/villager.png"
fi

echo "== 2. 按分组迁移 sprite"
cd "$ROOT"
"$PY" -c "
import sys
sys.argv = ['x','tree',
  '--vanilla-new','$NEW/sprites',
  '--old-gui','$OLD',
  '--bridge-gui','$BRIDGE',
  '--pack-gui','$WORK/$GUI',
  '--dest','$WORK/$SPR',
  '--exclude','toast/right_click.png',
  '--summary']
from jolicraft_migrate import main; main()
" > "$ROOT/build/tree.log" 2>&1
head -8 "$ROOT/build/tree.log"

echo "== 3. 裁掉新版已不采样的残留像素"
"$PY" -c "
import sys
sys.argv = ['x','trim',
  '--pack-gui','$WORK/$GUI',
  '--new-gui','$NEW',
  '--names','recipe_book.png,advancements/window.png']
from jolicraft_migrate import main; main()
"

echo "== 4. 补画成就边框与标题条"
"$PY" -c "
import sys
sys.argv = ['x','advancements',
  '--atlas','$WORK/$GUI/advancements/widgets.png',
  '--dest','$WORK/$SPR/advancements']
from jolicraft_migrate import main; main()
"

echo "== 5. 盘点仍缺的资源"
"$PY" -c "
import sys
sys.argv = ['x','missing',
  '--new-gui','$NEW',
  '--old-gui','$OLD',
  '--bridge-gui','$BRIDGE',
  '--pack-gui','$WORK/$GUI',
  '--atlas-gui','$ROOT/jolicraft/$GUI',
  '--out-txt','$ROOT/out/missing.txt',
  '--out-md','$ROOT/out/missing.md']
from jolicraft_migrate import main; main()
"

echo "== 6. 打包"
cd "$WORK"
mkdir -p "$(dirname "$OUT")"
rm -f "$OUT"
zip -q -r -X "$OUT" . -x '.*' -x '*/.*' -x '__MACOSX/*' -x 'Thumbs.db' -x '*/Thumbs.db'
cd "$ROOT"
unzip -t "$OUT" >/dev/null && echo "zip 完整性 OK"
echo "大小 $(ls -lh "$OUT" | awk '{print $5}')  文件 $(unzip -l "$OUT" | tail -1 | awk '{print $2}')  sprite $(unzip -l "$OUT" | grep -c 'gui/sprites/.*\.png')"
echo "md5 $(md5 -q "$OUT" 2>/dev/null || md5sum "$OUT" | cut -d' ' -f1)"
