# Vector World — 现代东京都市视觉表现升级与 A/B/A 验收报告

> [!IMPORTANT]
> **范围与红线声明**：本次候选变更仅作用于**显示衍生着色器层**与对应前端回归测试，共修改 4 个文件；**不修改后端、不修改权威几何/碰撞/破坏逻辑、不增删顶点/索引/构件 ID、不新增纹理或 Draw Call、不直接推送 `main`**。所有离线预验收、显示预览（SwiftShader 软件 WebGL）与实战运行/原生 GPU 均分列记录，未测项明确标为 **`WAIT_INPUT`**。

---

## 1. 基线、候选与交付标识

| 项目 | 值 |
| :--- | :--- |
| 仓库与基线 (`main`) | `handlast/vector-world` @ `10a9fb36c11c9680e0d15a9a3065eeae7227d437`（tree `77e8153db50ebd29e1e8df15560552b031bc1dcd`） |
| 独立工作区与分支 | `/home/antigravity/vw-art`（分支 `art/urban-material-depth`） |
| 候选 Commit SHA | `d55e2bbcd92f75ee9b01c2f457c76e53d32a94cb` |
| 精确候选 Tree SHA | `bf4368a523e037a6dcd4705089a50d4dea8721e5` |
| 独立补丁文件 | [vw-urban-material-depth.patch](./vw-urban-material-depth.patch)（45,516 B，`sha256: a85140c13555a77a153b5827cfe334ef5644e058c88b1c6c71452f1d0ca0fa40`，已在干净基线通过 `git apply --check`） |
| 修改文件清单（仅 4 项） | [`web/tw-buildings/city/shaders.mjs`](../../web/tw-buildings/city/shaders.mjs)、[`web/tw_live_material_bridge.js`](../../web/tw_live_material_bridge.js)、[`web/tests/tw-city.test.mjs`](../../web/tests/tw-city.test.mjs)、[`web/tests/tw_live_material_bridge.test.mjs`](../../web/tests/tw_live_material_bridge.test.mjs) |

---

## 2. 独立审美方向与基线诊断

### 2.1 目标审美（现代东京都市可破坏战场）
以真实东京核心区（丸之内写字楼幕墙、青山/表参道清水与预制混凝土、涩谷道玄坂杂居商业楼、惠比寿/目黑陶砖公寓）为建筑语言，服务死斗与可破坏玩法的高速可读性：
- **尺度统一与克制**：大面体块用紧致色阶与细腻施工缝建立真实建筑重量，远看剪影干净、近看材质可触摸；绝不把墙面做成高反差噪点拼贴。
- **材质强区分**：混凝土（哑光矿物）、陶砖/石材（半釉方向性水平缝）、阳极氧化铝（拉丝金属高光）、Low-E 玻璃（天际线反射 + 真实 3D 视差室内层次）、压克力灯箱与 LED 视觉屏（平面构成 + 亮面罩反射）、木格栅/沥青/防水屋面各具清晰粗糙度与菲涅尔响应。
- **昼夜光影层次**：白天去除生硬的纯蓝死阴影与沙粒状硬阴影边，补足街道峡谷暖反弹；夜间去除塑料粉红泛光与卡通圆点星空，塑造街面暖冷光池、湿滑沥青反射与立面深邃剪影对比。

### 2.2 基线（`10a9fb3`）核心视觉痛点
1. **Minecraft 方块感（`claddingMat` / `concreteMat` / `sidewalkMat`）**：`claddingMat` 逐砖 ±13% 亮度抖动（`.86+.26*rnd`）配 `0.68` 粗黑灰缝，使写字楼与公寓呈石砖方块感；`concreteMat` 2.4×1.2m 网格有 18% 随机棋盘明暗；人行道 0.6m 方块有 22% 灰阶抖动。
2. **熔岩/迷彩噪声招牌（`signEmisMat`）**：用低频 `vn(uv*3.6)` 乘 `sin(uv.y*9.5)`，白天像橘红迷彩污渍，夜晚像发光岩浆块。
3. **扁平死灰/乳白横纹窗户（`glassMat`）**：白天无天空与城市反射，呈死板灰块；夜晚呈平面乳白条纹墙纸，缺乏窗内三维空间纵深。
4. **阴影颗粒与纯蓝冷影（`sunShadow` / `shadeUrban`）**：6-tap 二值 `step()` 配大半径 `tx*2.4` 在建筑立面形成明显沙粒噪边；白天背光面被高饱和蓝天光染成卡通天蓝。
5. **金属发闷、夜空大圆点星、低层泛光过平**：阳极氧化铝缺乏地平线反射带；夜空 `d*140` 形成巨大白点星；`urbanLightField` 高度衰减过慢使低层墙面发粉发白。

---

## 3. 同机位昼夜及近远 A/B/A 对照截图（DISPLAY_ONLY · `/tw-buildings/city/`）

所有截图均在同一设备、同一视口 `1280×720`、`count=30`、`seed=11`、`t=2.5`、`animate=0` 下抓取（左：**A 基线 `10a9fb3`**，右：**B 候选 `d55e2bb`**）。

### 3.1 十字路口主视角（昼 / 暮 / 夜）

![Hero Day A/B](./ab_hero_day.png)

![Hero Dusk A/B](./ab_hero_dusk.png)

![Hero Night A/B](./ab_hero_night.png)

### 3.2 近景材质与窗内层次（写字楼 / 住宅公寓 / 临街商铺 / 街角招牌）

![Office Closeup Day A/B](./ab_office_day.png)

![Office Closeup Night A/B](./ab_office_night.png)

![Mansion Closeup Day A/B](./ab_mansion_day.png)

![Shopfront Closeup Night A/B](./ab_shop_night.png)

![Street Corner Day A/B](./ab_corner_day.png)

### 3.3 远景 LOD 轮廓、主干道纵深与运行时回退（A'）

![Aerial Far LOD Day A/B](./ab_aerial_day.png)

![Aerial Far LOD Night A/B](./ab_aerial_night.png)

![Avenue Night A/B](./ab_avenue_night.png)

![Runtime Rollback off=mat,detail](./cand_hero_night_off_mat.png)

---

## 4. 实际材质与光照变化清单

| 语义材质 / 通道 | 作用文件 | 基线 (`10a9fb3`) | 候选 (`d55e2bb`) | 构件身份与 LOD 约束 |
| :--- | :--- | :--- | :--- | :--- |
| **混凝土 (`CONCRETE`, sem 0)** | `city/shaders.mjs`, `tw_live_material_bridge.js` | 2.4×1.2m 棋盘明暗（±9%），粗暗缝 0.82，高噪 bump | 3.6×1.65m 东京清水/预制大模数，紧致色差 ±3%，水平施工缝为主 + 近景 P-cone 拉杆孔（远距平滑淡出），轻微雨水垂渍与踢脚微暗，粗糙度 0.76–0.94 随矿物肌理变化；Live 桥仅加连续大尺度色韵与微颗粒，绝不叠第二套网格 | 仅读 `aUv`/`position`/`normal` |
| **陶砖与石材 (`CLADDING`, sem 1)** | `city/shaders.mjs`, `tw_live_material_bridge.js` | 0.48×0.22m ±13% 逐砖跳色 + 0.68 粗黑缝（方块感根源） | 0.58×0.24m 三分错缝，色差收敛至 ±4.5%，水平主缝 0.80 / 竖向微缝，微弧砖面斜率法线 + 半釉陶瓷粗糙度 0.36–0.64；Live 桥区分 `mIdx 40..47` 釉面陶砖 (`rough 0.46`) 与 `48..51` 哑光烧结砖 (`rough 0.80`) | 像素足迹 `fp` 自动 LOD 淡出 |
| **金属 (`METAL`, sem 2)** | `city/shaders.mjs`, `tw_live_material_bridge.js` | `metal 0.62`, `rough 0.36`，平面天空反射发闷 | 沿真实烘焙 `LONG_AXIS` (`aUv.x`) 细拉丝各向异性，`metal 0.78`, `rough 0.20–0.44`, `spec 0.42`，配合 $C^1$ 连续城市天际线 IBL 反射 | 复用 `bake.mjs` 长轴 UV |
| **幕墙与窗玻璃 (`GLASS`, sem 3)** | `city/shaders.mjs`, `tw_live_material_bridge.js` | 死灰单色窗；夜间用 `sin(uv.y*24)` 乳白横条 | Low-E 玻璃微枕曲热弯法线 + 逐窗轻微反射倾角 + **无跨窗折返的解析 3D 视差室内映射**（仰视见天花格栅灯/暖筒灯，平视见背墙与隔断纵深，俯视见地面），白天低角度透出暗部层次、掠射见云与天际线反射 | 零额外纹理/几何 |
| **层间玻璃/阳台护板 (`SPANDREL`, sem 4)** | `city/shaders.mjs` | 哑光灰板无分缝 | 2.4m 细腻幕墙板缝 + `rough 0.16` 柔和玻璃反射 | 保留原 `aCol` |
| **招牌与媒体屏 (`SIGN_EMIS`, sem 10)** | `city/shaders.mjs` | 低频 Perlin 噪声云 + 正弦横纹（橘红/绿熔岩感） | 世界米制大画幅（5.6×7.2m）现代东京平面构成（极简白底品牌徽章 / 深曜石 LED 视觉屏 / 饱和压克力色块），依托真实 3D `frame` 构件作外框，表层保留 `rough 0.14` 压克力镜面反光，远距平滑 LOD 退化 | 不修改招牌几何或外框 |
| **沥青 / 人行道 / 标线 (`sem 5..8`)** | `city/shaders.mjs`, `tw_live_material_bridge.js` | 路面积水粗噪；人行道 ±11% 方块棋盘 | 沥青加入车道胎痕抛光与锐利湿润积水反射；人行道收敛为 ±4.5% 细腻花岗岩铺装；标线加入微磨损肌理贴合路面 | 零额外纹理 |
| **屋面 / 木饰 / 树皮 / 车漆 (`sem 9,12..15`)** | `city/shaders.mjs`, `tw_live_material_bridge.js` | 屋面 0.5m 硬条纹；木板硬黑条；车体塑料感 | 屋面 2.4m 弹性体防水卷材微缝；日本杉木 `0.18m` 企口板温润木纹（Live 桥保留 `slot 52` 原格栅、实体木不画假条）；车漆 `rough 0.14 / metal 0.42` 清漆反射；树皮纵向裂纹法线；雨棚织物纹理与微褶法线 | 保留原有所有语义槽 |
| **阴影、接触 AO、假光与天空** | `city/shaders.mjs`, `tw_live_material_bridge.js` | 6-tap 二值硬阴影噪边；纯蓝背光；粉红泛光；大圆点夜星 | 8-tap 旋转 Vogel 软 PCF 消除沙粒噪边；新增**建筑底面/挑檐/阳台底板接触遮蔽 (`soffit`)**；白天街谷暖反弹修正冷蓝死影；夜间 `urbanLightField` 收紧立面高度衰减保留建筑剪影张力；GGX 规范化高光；夜空高空微星与东京都市光污染地平辉光 | 不改 `light.mjs` 预设值，完全兼容 `VW-160` |

---

## 5. 单一事实源校验、测试与性能开销分列

### 5.1 单一事实源与离线回归校验（OFFLINE_PREP · PASS）
- **几何、构件 ID 与 LOD 逐比特一致（`seed=11, count=30`）**：
  - `position + normal + aUv + aCol + aSem + index` SHA-256：`2631f3520845210f3dc0ab2e492e97795a6293aee53b6a5bb8b6415be09ea4ef`（A == B）
  - 全部 **12,641** 构件 `(id, tier, start, end, sem)` 列表 SHA-256：`6bb46beac52532d42f706d263e4e00bb31841d503836afb2da3f7a21a9e4be72`（A == B）
- **自动化测试**：
  - JS 全套回归（11 个测试文件，含新增反回归门禁）：**79 / 79 PASS**
  - `tools/chc_offline/source.sha256`（13 个固定源码哈希）：**13 / 13 OK**，`test_chc_offline.py`（10/10）与 `test_extrusion_prep.py`（3/3）均 **PASS**
  - 正式 `tw_live_material_bridge.js` 真实 Chromium WebGL2 编译与像素验证：**PASS**（`glError: 0`，`rollbackExact: true`，`cutGuardExact: true`，`waterNativeExact: true`，`soffitDarkerThanWall: true`）

### 5.2 CPU / GPU / 资源开销分列（`/tw-buildings/city/`, `count=30, seed=11, 1280×720, hero_night`）

| 指标维度 | A 基线 (`10a9fb3`) | B 候选 (`d55e2bb`) | 变化 / 状态 |
| :--- | :---: | :---: | :--- |
| 渲染后端 | Headless Chrome 158 / ANGLE SwiftShader (软件 WebGL2) | 同左 | **非原生硬件 GPU** |
| Draw Calls (`hero_night`) | `16` | `16` | **+0** |
| Triangles (`hero_night`) | `170,157` | `170,157` | **+0** |
| Three.js Geometries / Textures | `16` / `3` | `16` / `3` | **+0 / +0** |
| GL Live (`buffers/tex/prog/vao`) | `97 / 7 / 4 / 16` | `97 / 7 / 4 / 16` | **+0 / +0 / +0 / +0** |
| 冷启动 CPU→GPU 上传字节 / 调用 | `25,068,116 B` (`100` calls) | `25,068,116 B` (`100` calls) | **+0 B / +0 calls** |
| 稳态每帧上传字节 | `0 B` | `0 B` | **+0 B** |
| 场景构建 CPU 耗时 (`build_ms`) | `1177.8 ms` | `1065.5 ms` | 同量级（未改构建逻辑） |
| 稳态 JS 提交 CPU 耗时 (`cpu_render_ms`, n=2) | `p50 0.8 ms` (`mean 1.75 ms`) | `p50 1.0 ms` (`mean 1.45 ms`) | 同量级（JS 提交开销无增加） |
| 软件渲染首帧编译+提交墙钟 (`first_render_cpu_wall_ms`) | `16,189.5 ms` | `19,808.6 ms` | SwiftShader 仅反映片元 ALU 增量，不代表硬件 GPU |
| **原生硬件 GPU timer-query (`gpu_ms`)** | — | — | **`WAIT_INPUT`**（需在原生独显/集显 Windows Edge 跑 `tools/verify_tw_city_edge.py`） |
| **正式 Ward 实战浏览器联调与破坏验收** | — | — | **`WAIT_INPUT`**（当前 Linux VM 缺 `numpy`/`numba`/`scipy`/`websockets`，无法启动 `engine/web_bridge.py` 进行实时 WebSocket 实战与破坏复测） |
| **A/B/A 像素哈希回退确定性 (`aba_return_exact`)** | `true` (`162f7bdcf51b74e4`) | `true` (`f758071b267a6f53`) | **PASS**（切换 `off=mat,detail` 后还原 100% 比特一致） |

---

## 6. 可切换回退与复跑指令

### 6.1 回退路径
1. **正式 Ward 实战运行时回退（零代码改动）**：URL 参数 `twFinish=0`（不载入桥接）或运行时 `window.__arena.twFinishComparison(false)`（`uTwFinishBlend = 0.0` 立即直出原始 `baseLit`）。
2. **`/tw-buildings/city/` 预览运行时回退**：URL `?off=mat,detail` 或 UI 下拉菜单取消勾选「语义材质 / 细节凹凸 / 窗内层次 / 接触遮蔽 / 夜间光源」（零顶点重传）。
3. **Git 补丁一键回退**：`git apply -R vw-urban-material-depth.patch` 或 `git checkout 10a9fb36c11c9680e0d15a9a3065eeae7227d437 -- web/tw-buildings/city/shaders.mjs web/tw_live_material_bridge.js`。

### 6.2 复跑指令
```bash
# 1. 在独立 worktree 应用补丁并核对 tree SHA
git worktree add -b review/urban-art ../vw-urban-art 10a9fb36c11c9680e0d15a9a3065eeae7227d437
cd ../vw-urban-art
git apply /path/to/vw-urban-material-depth.patch
# 期望 tree SHA: bf4368a523e037a6dcd4705089a50d4dea8721e5

# 2. 运行全部前端/契约/反回归测试（应 79/79 PASS）
node --test web/tests/tw-form.test.mjs web/tests/tw-finish.test.mjs web/tests/tw-city.test.mjs web/tests/tw-city-perf.test.mjs web/tests/tw_live_material_bridge.test.mjs web/tests/playtest_modes.test.mjs tests/VW-160-style-profile.test.mjs tools/tests/VW-162-art-acceptance.test.mjs tools/vw138143_city_adapter.test.mjs tools/vw138_independent_qa.test.mjs tools/vw143_independent_qa.test.mjs

# 3. 核对离线研究工具固定哈希未漂移
sha256sum -c tools/chc_offline/source.sha256
python3 -B tests/test_extrusion_prep.py
python3 -B -m unittest discover -s tests -p test_chc_offline.py

# 4. 本地启动都市预览检查昼夜与近远机位（DISPLAY_ONLY）
python3 -m http.server 8901 --bind 127.0.0.1 --directory web
# 浏览器打开: http://127.0.0.1:8901/tw-buildings/city/?count=30&seed=11&preset=night&cam=hero

# 5. Windows 原生 GPU 硬件验收（解除 gpu_ms 的 WAIT_INPUT）
python tools/verify_tw_city_edge.py --out tmp/vw-city-art-ab

# 6. 正式涩谷 Ward 实战 A/B/A 验收（解除实战入口 WAIT_INPUT）
# 启动 engine/web_bridge.py 后对比:
#   A: http://127.0.0.1:8767/?scene=shibuya_ward_2025&fighter=gojo&play=1&twFinish=0
#   B: http://127.0.0.1:8767/?scene=shibuya_ward_2025&fighter=gojo&play=1&twFinish=1&twPreset=night
```
