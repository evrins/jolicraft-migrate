#!/usr/bin/env bash
# 以 dist/ 里的成品包为基础，重跑一遍全部迁移步骤并重新打包。
# 流程是幂等的：已经在包里的 sprite 会被同样的坐标重新裁一次，结果不变。
#
# 依赖：vendor/refs/gui263（目标版本）、vendor/refs/gui1201（旧图集来源）
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BASE="$ROOT/dist/Jolicraft-16x-26.3.zip"
NEW="$ROOT/vendor/refs/gui263"
OLD="$ROOT/vendor/refs/gui1201"
WORK="$ROOT/build/work"
PY="$ROOT/.venv/bin/python"

for p in "$BASE" "$NEW" "$OLD"; do
  [ -e "$p" ] || { echo "缺少 $p（参考资源请先跑 scripts/fetch_refs.sh）" >&2; exit 1; }
done

rm -rf "$WORK"; mkdir -p "$WORK"
unzip -q -o "$BASE" -d "$WORK"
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
  '--pack-gui','$WORK/$GUI',
  '--dest','$WORK/$SPR',
  '--exclude','toast/right_click.png',
  '--summary']
from jolicraft_migrate import main; main()
" | head -8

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

echo "== 5. 打包"
cd "$WORK"
rm -f "$BASE"
zip -q -r -X "$BASE" . -x '.*' -x '__MACOSX/*'
cd "$ROOT"
unzip -t "$BASE" >/dev/null && echo "zip 完整性 OK"
echo "大小 $(ls -lh "$BASE" | awk '{print $5}')  文件 $(unzip -l "$BASE" | tail -1 | awk '{print $2}')  sprite $(unzip -l "$BASE" | grep -c 'gui/sprites/.*\.png')"
echo "md5 $(md5 -q "$BASE" 2>/dev/null || md5sum "$BASE" | cut -d' ' -f1)"
