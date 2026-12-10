#!/usr/bin/env bash
# 下载四个版本的客户端 jar，抽出迁移需要的 gui 参考资源到 vendor/refs/。
# 只有换游戏版本时才需要跑；平时 build.sh / build_spooky.sh 直接用 vendor/ 里已有的就行。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

NEW_VER="${NEW_VER:-26.4}"          # 目标版本
OLD_VER="${OLD_VER:-1.20.1}"        # Jolicraft 旧图集的来源版本
BRIDGE_VER="${BRIDGE_VER:-1.20.2}"  # 旧图集拆成 sprite 后的第一个版本（基准坐标反查）
SPOOKY_VER="${SPOOKY_VER:-1.14.4}"  # Spooky Jolicraft 旧图集的来源版本

ref_dir() { echo "gui${1//./}"; }
NEW_DIR="$(ref_dir "$NEW_VER")"
OLD_DIR="$(ref_dir "$OLD_VER")"
BRIDGE_DIR="$(ref_dir "$BRIDGE_VER")"
SPOOKY_DIR="$(ref_dir "$SPOOKY_VER")"

fetch_jar() {
  local ver="$1" out="$2"
  echo "== 解析 $ver"
  python3 - "$ver" "$out" <<'PY'
import json, sys, urllib.request
ver, out = sys.argv[1], sys.argv[2]
man = json.load(urllib.request.urlopen(
    "https://launchermeta.mojang.com/mc/game/version_manifest_v2.json"))
entry = next(v for v in man["versions"] if v["id"] == ver)
meta = json.load(urllib.request.urlopen(entry["url"]))
url = meta["downloads"]["client"]["url"]
print(f"   {url}")
urllib.request.urlretrieve(url, out)
PY
}

fetch_jar "$NEW_VER" "$TMP/new.jar"
fetch_jar "$OLD_VER" "$TMP/old.jar"
fetch_jar "$BRIDGE_VER" "$TMP/bridge.jar"
fetch_jar "$SPOOKY_VER" "$TMP/spooky.jar"

echo "== 解包 gui 资源"
for v in new old bridge spooky; do
  unzip -q -o "$TMP/$v.jar" "assets/minecraft/textures/gui/*" -d "$TMP/$v"
done
rm -rf "$ROOT/vendor/refs/$NEW_DIR" "$ROOT/vendor/refs/$OLD_DIR" \
       "$ROOT/vendor/refs/$BRIDGE_DIR" "$ROOT/vendor/refs/$SPOOKY_DIR"
cp -R "$TMP/new/assets/minecraft/textures/gui" "$ROOT/vendor/refs/$NEW_DIR"
cp -R "$TMP/old/assets/minecraft/textures/gui" "$ROOT/vendor/refs/$OLD_DIR"
cp -R "$TMP/bridge/assets/minecraft/textures/gui" "$ROOT/vendor/refs/$BRIDGE_DIR"
cp -R "$TMP/spooky/assets/minecraft/textures/gui" "$ROOT/vendor/refs/$SPOOKY_DIR"

echo "完成："
du -sh "$ROOT/vendor/refs/$NEW_DIR" "$ROOT/vendor/refs/$OLD_DIR" \
      "$ROOT/vendor/refs/$BRIDGE_DIR" "$ROOT/vendor/refs/$SPOOKY_DIR"
