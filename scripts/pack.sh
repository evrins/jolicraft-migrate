#!/usr/bin/env bash
# 把 jolicraft/ 打成 dist/jolicraft_<id>.zip。
# id 默认取 dist/ 里已有 jolicraft_*.zip 的最大编号 +1，也可以手动指定。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC="$ROOT/jolicraft"
DEST="$ROOT/dist"

[ -d "$SRC/assets" ] || { echo "缺少 $SRC/assets（原始包解压目录）" >&2; exit 1; }
mkdir -p "$DEST"

if [ $# -ge 1 ]; then
  ID="$1"
else
  ID=1
  for f in "$DEST"/jolicraft_*.zip; do
    [ -e "$f" ] || continue
    n="${f##*/jolicraft_}"; n="${n%.zip}"
    case "$n" in ''|*[!0-9]*) continue ;; esac
    [ "$n" -ge "$ID" ] && ID=$((n + 1))
  done
fi

OUT="$DEST/jolicraft_$ID.zip"
rm -f "$OUT"
cd "$SRC"
zip -q -r -X "$OUT" . \
  -x '.*' -x '*/.*' -x '__MACOSX/*' -x 'Thumbs.db' -x '*/Thumbs.db' -x 'desktop.ini' -x '*/desktop.ini'
cd "$ROOT"
unzip -t "$OUT" >/dev/null && echo "zip 完整性 OK"
echo "$OUT"
echo "大小 $(ls -lh "$OUT" | awk '{print $5}')  文件 $(unzip -l "$OUT" | tail -1 | awk '{print $2}')"
echo "md5 $(md5 -q "$OUT" 2>/dev/null || md5sum "$OUT" | cut -d' ' -f1)"
