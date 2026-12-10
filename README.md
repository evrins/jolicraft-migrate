# jolicraft-migrate

> **原材质包 Jolicraft** 由 **André Jolicoeur** 创作，官网：<https://jolicraft.andrejolicoeur.com/#>
>
> 感谢作者多年来对这套美术的绘制与维护。本仓库只做版本迁移（裁剪、重排），
> 不重绘任何素材，全部材质版权归原作者所有。

把 Jolicraft 资源包（最后更新到 MC 1.20）迁移到 26.4。核心思路是**反查坐标**：
拿新版原版的 sprite 去旧版原版的图集里做像素级精确匹配，命中位置就是它在旧图集里的格子，
再用同一个坐标去裁材质包的图集——纯裁剪，不重绘、不缩放。

新版重画过的 sprite 直接匹配不上了，就换它上一代拆包（1.20.2 的 `gui/sprites/`）的原图
去反查坐标：那份美术与 1.20.1 图集是同一批像素，能精确命中，再回材质包同一格裁剪。

## 目录

```
src/jolicraft_migrate/   迁移逻辑（hud / tree / verify / trim / missing / advancements）
jolicraft/               原始包（1.20）解压后的可编辑工作树，改动先落这里再打包
spookyjolicraft/         万圣节版（1.14 时代，pack_format 4）的可编辑工作树
block-preview/           Vite + three.js 方块画廊（26.4），dev 端口 8787
scripts/pack.sh          把 jolicraft/ 打成 dist/jolicraft_<id>.zip
scripts/build_spooky.sh  以 spookyjolicraft/ 为基础迁移到 26.4，打包到 dist/
scripts/fetch_refs.sh    下载四版客户端，抽出 vendor/refs 参考资源（换版本时才需要）
scripts/build.sh         以 jolicraft/ 为基础重跑全部迁移步骤，打包到 dist/
scripts/install.sh       把 dist/ 的包装进游戏实例
dist/                    成品 zip（gitignore）
out/                     missing.txt / missing.md 与各阶段验收图（gitignore）
vendor/refs/             gui264（目标版本）、gui1201 / gui1144（旧图集来源）、
                         gui1202（sprite 拆包基准，用于反查重画过的 sprite）（gitignore）
build/work/              构建中间目录（gitignore）
```

## 常用命令

```bash
# 改完 jolicraft/ 后打包
scripts/pack.sh                         # 自动取下一个编号
scripts/pack.sh 12                      # 指定编号

# 全量重建（读 jolicraft/ 做基础，幂等；成品包每次重生成）
scripts/build.sh

# 万圣节版迁移到 26.4 → dist/spookyjolicraft_26.4.zip
scripts/build_spooky.sh

# 装进游戏
scripts/install.sh                      # 默认装 Jolicraft 成品
scripts/install.sh dist/spookyjolicraft_26.4.zip   # 指定成品包
MC_INSTANCE="/path/to/instance" scripts/install.sh

# 换目标版本时刷新参考资源
NEW_VER=26.4 OLD_VER=1.20.1 BRIDGE_VER=1.20.2 scripts/fetch_refs.sh

# 重新生成方块画廊数据（可选；首次会下载 26.4 客户端 jar 与语言文件）
.venv/bin/python block-preview/build.py

# 前端依赖与构建（Bun；有 Node 时也可用 npm）
(cd block-preview && bun install && bun run build)

# 局域网预览（Vite dev，监听 0.0.0.0:8787）
(cd block-preview && bun run dev)

# Cloudflare Workers 部署（先构建 dist）
(cd block-preview && bun run deploy)
```

工具本身可以直接调用（`uv sync` 已装上入口脚本）：

```bash
.venv/bin/jolicraft-migrate tree --help
.venv/bin/python -m jolicraft_migrate missing --help
```

子命令：`sprites`（单图集迁移）、`tree`（按分组多图集迁移）、`verify`（整图覆盖体检）、
`trim`（裁掉残留像素）、`missing`（盘点还缺什么）、`advancements`（补画成就边框）。
`tree` / `missing` 的 `--bridge-gui` 指向旧版拆包目录（如 `vendor/refs/gui1202`）。

## 已知限制

- **成就标签 24 个没做**：26.4 的 `tab_*` 是真重画过的，24 个里只有 1 个能和旧图集精确对上，
  旋转/裁剪生成的版本会错位，所以留原版。
- 1.20.2 桥接补上了 46 个：冰冻/载具心、准星攻击指示器、服务器/存档列表按钮、
  附魔等级、酿造燃料、社交背景、木板 toast、副手槽等。桥接要求旧版 sprite 与 1.20.1 图集
  逐像素相同、且尺寸与新 sprite 一致，否则跳过。
- 仍有 86 个 sprite 没迁（`text_field`、`slider_handle`、`tab`、`checkbox`、准星/服务器 ping、
  成就标签等）：1.20.2 已经重画过一批，旧图集坐标无从反查，硬套会错位，保留原版。
  26.4 新增的 `friends/profile*`、`recipe_book/slot_highlight_*`、`widget/loading` 同样没有旧图集可反查。
- 另有 28 个命中位置在材质包里是全透明，属作者“空槽隐形”设计，不写 sprite（例如 `armor_empty`、
  整套狂暴条 `boss_bar/notched_*`、配方书熔炉覆盖层）。
- 菜单背景无法迁移：26.4 的 `menu_background.png` 是纯黑半透明遮罩（LA，alpha 64），
  已经改成“模糊 + 压暗”，没有可替换的纹理。
- 容器底图普遍存在 1 像素 alpha 边框差，属发丝级，未处理。
- **Spooky 版只迁了 HUD 与控件**：1.14 的包没有 `container/`、`toasts.png`、`bars.png`、
  `advancements/widgets.png`，可反查的旧图集只有 `icons.png` 与 `widgets.png`，
  所以 64 个 sprite 落地，其余分组保持原版。
- Spooky 的十字准星是作者画的圆环（不是原版十字），`food_empty` 几乎是空的：
  迁移正确，但和原版 alpha 重合度为 0 / 0.12，属作者美术差异。
