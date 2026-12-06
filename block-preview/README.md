# Jolicraft 方块画廊

静态 three.js 页面，只展示两套 Jolicraft 材质包里的方块，不做原版对比。

## 直接看

双击 `index.html` 即可。页面用 classic `<script>` 加载 `data/*.js`，不依赖本地服务器；
纹理图集打包在数据文件里，也不联网（three.js r128，MIT，已放在 `lib/`）。

- 包：`Jolicraft` / `Spooky Jolicraft`
- 统一使用 Minecraft 26.3 的原版 `blockstates` / `models`，贴图取对应 Jolicraft
- 方块数：Jolicraft 889，Spooky 269
- 左侧搜索、随机、方向键切换；画面拖动旋转、滚轮缩放、可关自动旋转
- 选中方块后自动取景：扁平/细长模型会拉近，门和高草显示完整两格

## 重新生成数据

方块形状来自 26.3 原版客户端 jar，贴图优先取材质包，材质包没有覆盖的方块不会进入画廊。

```bash
# 在仓库根目录
.venv/bin/python block-preview/build.py
```

首次运行会把 26.3 客户端 jar 下载到 `block-preview/.cache/`（zip 直接读取，
不落盘解压），然后生成：

```
data/jolicraft.js    Jolicraft 26.3
data/spooky.js       Spooky Jolicraft 26.3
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
5. 输出每个方块的三角形顶点、图集 UV、每面明暗——前端只负责建 BufferGeometry。

不处理的：流体、方块实体（箱子/告示牌/床/旗帜等没有 JSON 几何的）、
OptiFine CTM、动画帧播放（只取首帧）。`uvlock` 未单独处理；展示状态已优先选无旋转的变体，
门、楼梯、栅栏等大部分情况下纹理方向仍然正确。

## 版权

原材质包 **Jolicraft** 由 **André Jolicoeur** 创作：
<https://jolicraft.andrejolicoeur.com/>。本页面只做迁移/展示，不重绘素材。
