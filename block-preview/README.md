# Jolicraft 方块画廊

Vite + 原生 JS 的 three.js 单页，只展示两套 Jolicraft 材质包里的 26.4 方块；不使用 React。

## 开发 / 构建

```bash
cd block-preview
bun install
bun run dev      # http://localhost:8787/，局域网也可直接访问
bun run build    # 输出 dist/
bun run preview  # 本地预览 dist，4173
```

也支持 npm（需 Node）：`npm install` / `npm run dev` / `npm run build`。
three.js 从 npm 安装并由 Vite 打包，不再有 `lib/` 目录。

- 包：`Jolicraft` / `Spooky Jolicraft`
- 统一使用 Minecraft 26.4 的原版 `blockstates` / `models`，贴图取对应 Jolicraft
- 方块数：Jolicraft 891，Spooky 269
- 方块名称支持 10 种语言：简中 / 繁中 / English / 日本語 / 한국어 / Deutsch / Français / Español / Русский / Português (BR)
- 搜索同时匹配当前语言、英文名、所有语言名和方块 ID
- 分类筛选：建筑 / 自然 / 装饰 / 红石 / 运输 / 杂项，可与搜索叠加
- 建筑方块再细分为木质 / 石材 / 彩色 / 金属 / 其他，选中建筑时显示子分类
- 左侧搜索、随机、方向键切换；画面拖动旋转、滚轮缩放、可关自动旋转
- 选中方块后自动取景：扁平/细长模型会拉近，门和高草显示完整两格

## 局域网预览

直接使用 Vite dev：

```bash
cd block-preview
bun run dev
```

Vite 监听 `0.0.0.0:8787`，其他设备打开 `http://<本机局域网 IP>:8787/`。
dev 模式会暴露源码并带 HMR，`.cache/` 已通过 `server.fs.deny` 禁止访问；
正式产物仍用 `bun run build` 生成到 `dist/`。

## Cloudflare Workers

```bash
cd block-preview
bun run deploy
```

`wrangler.jsonc` 把 `dist/` 作为 Workers 静态资源上传，并绑定自定义域名：

- <https://metapod.cc/>
- <https://jolicraft-block-preview.evrins-hu.workers.dev/>

旧的 `jolicraft-block-preview.pages.dev` 项目已删除。

## 重新生成数据

方块形状来自 26.4 原版客户端 jar，贴图优先取材质包，材质包没有覆盖的方块不会进入画廊。

```bash
# 在仓库根目录
.venv/bin/python block-preview/build.py
```

首次运行会把 26.4 客户端 jar 下载到 `block-preview/.cache/`（zip 直接读取，
不落盘解压），并从 Mojang 资源索引下载 9 个语言文件缓存到 `.cache/lang/`。
语言文件下载失败时仍可用 jar 内的 `en_us` 构建。随后生成：

```
public/data/jolicraft.js    Jolicraft 26.4
public/data/spooky.js       Spooky Jolicraft 26.4
```

常用参数：

```bash
# 只重建一个包
.venv/bin/python block-preview/build.py --pack spooky

# 重新下载 jar
.venv/bin/python block-preview/build.py --refresh-jars

# 允许未覆盖的面回退到原版贴图（默认要求整块都有 Jolicraft 贴图）
.venv/bin/python block-preview/build.py --allow-vanilla-textures
```

## 实现

`build.py` 做的事：

1. 读原版 `blockstates/*.json`，选一个展示状态（底台阶、成熟作物、竖直原木、闭合的门、直的栅栏/墙等）；
2. 递归合并 `models/block/*.json` 的 `parent` 链，展开 `elements` 的每个面；
3. 处理 blockstate 的 `x`/`y` 旋转、element 的 `rotation`/`rescale`、face `rotation`、
   自动 UV、`shade_direction_override`、multipart 条件、门/高草的两个半块；
4. 按每面亮度写入顶点色，贴图裁成动画首帧，去重后打进一张图集；
5. 从 26.4 语言资源读取 `block.minecraft.<id>`，把 10 种语言名称写入 `names`；
   默认展示简体中文，前端切换时无需重新构建。
6. 按方块 ID 归入建筑 / 自然 / 装饰 / 红石 / 运输 / 杂项，写入每个方块的 `category`；
   建筑方块再按材质写入 `subcategory`（木质 / 石材 / 彩色 / 金属 / 其他）。
7. 输出每个方块的三角形顶点、图集 UV、每面明暗到 `public/data/`；Vite 负责打包前端，
   并把这些文件原样复制到 `dist/data/`。

扁平方块（铁轨、十字植物、梯子等）的模型常把正反两个面放在同一深度。
构建时会去掉背面，只保留较亮的一面；DoubleSide 仍会渲染两面，避免 z-fighting 闪烁。
正反贴图不同、不能去背面的（如向日葵花盘的 front/back），会沿各自法线各偏移
0.001 模型单位，两面都能看见且不再闪烁。

墙顶这类同平面、同法线的重叠面（post 与侧片顶部、覆盖层）无法靠去背面解决；
构建时会沿法线给同组面 0.001 模型单位的递增偏移，深度顺序稳定且视觉上看不出来。

`bamboo_fence_gate` 的 26.3 模型换了 `template_custom_fence_gate` 的 UV 布局，
和 Jolicraft 按 1.20 布局绘制的贴图不兼容；包内覆盖了 1.20.1 的四个模板模型，
画廊和游戏内都按旧 UV 采样。

不处理的：流体、方块实体（箱子/告示牌/床/旗帜等没有 JSON 几何的）、
OptiFine CTM、动画帧播放（只取首帧）。`uvlock` 未单独处理；展示状态已优先选无旋转的变体，
门、楼梯、栅栏等大部分情况下纹理方向仍然正确。

## 版权

原材质包 **Jolicraft** 由 **André Jolicoeur** 创作：
<https://jolicraft.andrejolicoeur.com/>。本页面只做迁移/展示，不重绘素材。
