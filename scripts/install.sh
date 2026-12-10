#!/usr/bin/env bash
# 把 dist/ 里的成品包装进游戏实例。实例路径通过 MC_INSTANCE 覆盖。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC="${1:-$ROOT/dist/Jolicraft-16x-26.4.zip}"
case "$SRC" in /*) ;; *) SRC="$ROOT/$SRC" ;; esac
MC_INSTANCE="${MC_INSTANCE:-$HOME/Library/Application Support/SJMCL/minecraft/versions/Fabulously Optimized}"
DEST="$MC_INSTANCE/resourcepacks"

[ -f "$SRC" ] || { echo "找不到 $SRC，先跑 scripts/build.sh" >&2; exit 1; }
[ -d "$DEST" ] || { echo "资源包目录不存在：$DEST" >&2; exit 1; }

# 先写临时文件再 rename，游戏开着也能替换
cp "$SRC" "$DEST/.jolicraft-new.zip"
mv -f "$DEST/.jolicraft-new.zip" "$DEST/$(basename "$SRC")"
echo "已安装 -> $DEST/$(basename "$SRC")"
echo "md5 $(md5 -q "$DEST/$(basename "$SRC")" 2>/dev/null || md5sum "$DEST/$(basename "$SRC")" | cut -d' ' -f1)"
