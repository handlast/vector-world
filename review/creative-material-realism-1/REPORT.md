# CREATIVE-MATERIAL-REALISM-1 独立验收交付报告

- **任务编号**：`CREATIVE-MATERIAL-REALISM-1`（自由建造工具五材质真实感联合封装，DISPLAY_ONLY / Creative Preview）
- **产品 `main`（严格不动）**：`c24d267347167d932f0bc8b84139ff7ddfd53852`
- **精确基线来源**：`origin/archive/verified-tools:archives/verified-tools/CREATIVE-SELECTED-MOVE-1`（由 `c24d267` 依次应用 17 份已验归档正向补丁逐树复建）
- **精确基线树（A1 / A2）**：`13c53c12c42becc8a759a51393c0c955a0031da3`
- **精确候选树（B1 / B2）**：`5dd4c1943d799a302a314c49ae98295d1d745831`
- **独立交付分支**：`review/creative-material-realism-1`（父提交 `c24d267`，仅含本审查包，未修改 `main`）
- **运行环境声明**：`Node v22.23.5`、`Python 3.12.16`、Playwright + Headless Google Chrome 158（**WebGL 2.0 via ANGLE SwiftShader 软件渲染，非原生硬件 GPU**；原生 GPU、真实手机触屏、复杂交叉玻璃 OIT、正式对局物理碰撞均明确标 **`WAIT`**）。

---

## 1. 前置审计与 Helium 返修非重复边界

严格核查 `handlast/agent-briefs` 中 `0201` 夜间独验、`0550` 假接缝、`0850` 材质锚、`0450` 玻璃排序、`0720` 端面与 `1000` 材质优先简报：

| 前置编号 | 账本状态 / 归属 | 本包处理 | 说明与未完成缺口 |
| --- | --- | --- | --- |
| `VW-635` (`MANUAL-PART-1`) | `PREP_REVIEWED` | **CONSUME** | 直接复用基线内已验轴向缩放与 6 缓冲语义，不重写。 |
| `VW-659` (`MANUAL-MATERIAL-1`) | 静态 R2 已归档；rev3 归 Helium | **CONSUME (R2) / REVISE (rev3 边界归 Helium)** | 复用已验 `createPartWithOptionalDefaults` / `previewMaterialChange` / `previewThicknessChange`，保证材质/工艺变化不改尺寸与厚度；不重复领取 Helium `rev3` 端面/极限坐标返修。 |
| `VW-187 / 393 / 430` | `PARTIAL / REVISE`（Helium 领底层返修；Neon 领联合展示消费） | **CONSUME 合约并在联合消费者闭环** | 保留 `bakeSector` 既有一致性与 legacy 城市零改动；在 `material_local.mjs` + `material_anchor.mjs` 实现规范局部材质锚（移动/旋转 0 UV 漂移、2cm 缩放 0 跳轴）、长度前缀确定性子件种子、旧件单事务复制/单步撤销与原子批量恢复。 |
| `VW-431 / 434 / 671` | `LIMITED_PREP / REVISE` | **联合真实消费闭环（拒绝未验副本与假参数）** | 仅接受真源 5 角色（`wood`/`tile`/`concrete`/`metal`/`glass`，显式拒绝 `brick`/`cement`/`paint`/`999`）；在真实 `CITY_FS` 中实现 `vSem.w >= 0.5` 五材质感与光泽区分，无 null 贴图假材质或无像素影响元数据。 |
| `VW-340 / 341 / 347` | `PARTIAL / REVISE`（`P2` 非交叉受限路径） | **CONSUME (CPU 参考合约) / 有限闭环 / WAIT (交叉 OIT & 折射)** | 在 `glass_sort.mjs` + `CREATIVE_GLASS_VS/FS` 实现单一共享 `ShaderMaterial` + 质心定位独立玻璃片真实前后排序与 Schlick Fresnel 天空/太阳反光；复杂交叉玻璃明确标 `WAIT_INTERSECTING_GLASS_OIT`，不开启 `342–346` 重型 OIT。 |
| `VW-299 / 306`、`0720` 端面、`CREATIVE-SOUND-1` | 归 Helium / Astra | **不重复执行 / 完整保留** | 保留基线既有 `LOOKDEV-1` 预设与 `CREATIVE-SOUND-1` 5 材音效及生长动画；不重写光照管线或端面余量求解器。 |

---

## 2. 核心技术实现（16 文件，+3702 / -50）

不新增建筑样板、不更换引擎、不新增权威账本、不破坏既有 6 属性缓冲（`position`, `normal`, `aCol`, `aUv`, `aSem`, `index`）：

1. **局部材质锚与稳定子件身份**（`web/tw-buildings/city/material_local.mjs`、`web/tw-buildings/city/bake.mjs`、`tools/creative_corner/material_anchor.mjs`、`research/vw_636/manualPartTransaction.mjs`）：
   - `bakeSector` 对无 `part.meta` 的城市建筑构件 100% 保持原路径零字节改动（`aSem.w === 0`）。
   - 对规范手动构件（除非显式 `uvAnchorMode: 'world'`），在纯局部空间通过 `localVertexUV` 投影米制 UV，完全与世界 `origin`/`yaw` 分离，消除大坐标相减误差与 `-0.0` 漂移；彻底移除 `ext(V) > ext(U) * 1.05` 静默 90° 跳轴。
   - 衍生子件（`/derived/`）使用长度前缀 FNV-1a 哈希 `stableSubpartSeed(sourceId, childId, role)` 写入 `aSem.y`，消除分隔符碰撞且跨移动/旋转/缩放/撤销 100% 稳定，绝不每帧抽随机数。
   - `copyPartWithMaterialAnchor` 保证旧件无 `uvAnchorMode` 时单事务复制（revision +1、historyDepth +1），单次 `undo()` 零残留；`restoreMaterialAnchorBatch` 预检全部输入再写入，任一项非法即零写入原子回退。
2. **五材质真实质感与防假缝门禁**（`web/tw-buildings/city/shaders.mjs`、`tools/creative_corner/material_realism.mjs`、`tools/creative_corner/framed_panel_family.mjs`）：
   - 在 `aSem.w`（`flat varying vec4 vSem`）无损编码 `[1, 511]` 精确整数 `surfaceMode`（含 `finishIdx`、`isSubpart`、`solidPattern`、`worldAnchor`）。当 `isSubpart === true` 时，`CITY_FS` 数学禁止绘制整板假砖缝/假木条缝/假预制板网格；整板（`solid`）保留独立合法板纹。
   - **木材**：每根真木杆独立稳定顺纹（年轮、木纤维、轻微色差与确定性微节/刨痕），垂直木栏沿杆向顺纹，整木板为横向拼板木纹并可选自然顺纹/刨光清漆。
   - **陶砖**：真实错缝砖保留实体缝隙、窑变色差、陶土粗粒与微孔微 AO，0 内部假砖缝；整板保留合法本地锚定错缝砖纹与灰浆缝，可选窑变粗陶/细釉陶面。
   - **水泥**：6 种表面工艺（砂粒微孔、预制清水含对拉螺孔、平整抹面、哑光漆、缎光漆、半光漆）+ 独立可控基色/漆色，仅表现微细节，不改实体尺寸与厚度。
   - **金属**：基于 `dFdx/dFdy(wp, uv)` 实时还原表面切线 `T/B`，实现随光线与视角变化的彩色金属 Fresnel 与各向异性拉丝高光；支持顺向拉丝、喷砂哑光、抛光镜面、轧制工业 4 种加工方式，不增加任何额外几何三角。
   - **玻璃**（`tools/creative_corner/glass_sort.mjs` + `CREATIVE_GLASS_VS/FS`）：以**单一共享 `ShaderMaterial`**（`transparent: true, depthWrite: false`，复用 `city.uniforms` 同步晴日/暖暮天空与太阳）配合 `glassGroup` 质心定位独立面片实现真实前后深度排序、清晰区分金属框/玻璃/实体面与视角依赖 Schlick Fresnel 反光（绝不以蓝色实心面冒充）；保留 `manual.geometry === baked.geometry` 保证既有选移/射线/动画完整无损。
3. **编辑器界面集成**（`tools/creative_corner/app.mjs`、`index.html`、`creative_material_consumer.mjs`、`selected_move.mjs`）：
   - 在 `#advanced` 精确面板内新增 `#surface-finish-select`（表面工艺）与 `#surface-color-input`（基色/漆色），不扰动底部工具栏与触控目标布局；完整接入事务、撤销与放置预览。

---

## 3. 完整实测与反例复现证据

### 3.1 单元测试与回归门禁（共 **186 / 186** 通过，0 失败）

| 套件 | 命令 | 用例数（正例 / 反例） | 结果 |
| --- | --- | --- | --- |
| 原有 112 项回归 | `bash replay/node-tests.sh` (`city:63 + material:15 + regression:26 + sound:3 + 597:5`) | 112 | **112 / 112 PASS** |
| 独立包 1：`material_anchor` | `node --test tools/creative_corner/material_anchor.test.mjs` | 20（8 POS + 12 NEG） | **20 / 20 PASS** |
| 独立包 2：`material_realism` | `node --test tools/creative_corner/material_realism.test.mjs` | 20（8 POS + 12 NEG） | **20 / 20 PASS** |
| 独立包 3：`glass_sort` | `node --test tools/creative_corner/glass_sort.test.mjs` | 20（8 POS + 12 NEG） | **20 / 20 PASS** |
| 联合包：`creative_material_realism_joint` | `node --test tools/creative_corner/creative_material_realism_joint.test.mjs` | 14（6 POS + 8 NEG） | **14 / 14 PASS** |
| 原有实机浏览器选移家族回归 | `move.py families`（5 材质真实界面放置/拖移/旋转/倾斜/厚度/暖暮/玻璃像素/撤销） | 5 材质完整闭环 | **PASS (`gl=0`, `plays=5`, A/B/A 像素精确复原)** |

### 3.2 四类历史反例基线复现 → 候选归零对照（真实 Chromium WebGL2）

| 历史反例 | 基线 `13c53c12` 实测复现 | 候选 `5dd4c194` 实测结果 | 证据文件 |
| --- | --- | --- | --- |
| **0550 真实错缝砖假缝** | `dx=0`: `30/32` 砖含假缝（`494/494 px, maxDiff 15`）；`dx=0.13`: `32/32`（`1075/1083 px, maxDiff 21`） | `dx=0`: **`0 px, maxDiff 0`**；`dx=0.13`: **`0 px, maxDiff 0`**（`gl=0`） | `evidence/0550_baseline.json` vs `0550_candidate.json` |
| **0550 真实木条假缝** | `dx=0`: `5/6` 条含假缝（`191/191 px, maxDiff 13`）；`dx=0.13`: `5/6`（`231/231 px, maxDiff 14`） | `dx=0`: **`0 px, maxDiff 0`**；`dx=0.13`: **`0 px, maxDiff 0`**（`gl=0`） | `evidence/0550_baseline.json` vs `0550_candidate.json` |
| **0850 平移漂移 + 2cm 跳轴** | 平移 `(+.173, 0, +.237)`：5 材 `uvChanged = 32/224/1120/32/128`，非光照反照率漂移 `34325/15020/16056/23988/32205 px`；`2.09→2.11m` 木/金属 90° 跳轴 `(1,0)→(0,-1)` | 平移 5 材 **`uvChanged = 0`**、非光照反照率 **`albedo diff = 0 px`**；`2.09→2.11→2.09m` 木/金属/砖全为 **`(1,0,0,1)` 零跳轴**（`gl=0`） | `evidence/0850_baseline.json` vs `0850_candidate.json` |
| **旧锚点复制/撤销 + 批量恢复** | 旧 2 步方案多提交导致单步撤销残留副本；多件恢复无原子性 | `copyPartWithMaterialAnchor` 单步提交 + 单步撤销残留 **`0`** 件；`restoreMaterialAnchorBatch` 含 1 非法项时 0 写入 | `material_anchor.test.mjs` & `e2e_tx` |
| **0450 多片玻璃渲染顺序依赖** | 双片素玻璃正/背交换放置顺序差 **`40,916 px`**；带框双玻璃差 **`19,403 px`** | 候选 `glassGroup` 质心排序：素玻璃正/背差 **`0 px`**，带框双玻璃正/背差 **`0 px`**（`gl=0`） | `evidence/webgl2_acceptance_report.json` |

### 3.3 同机位近/中/远 × 晴日/暖暮、同基础色控制与街景 A/B（Software WebGL2）

- **5 材质近景 A/B/A**（全部 `A1 == A2` 零像素差、`glError = 0`、0 控制台错误）：
  - 木材 `closeup_wood_ab.png`：差异占比 `40.14%`（`maxDiff 48`）
  - 陶砖 `closeup_brick_ab.png`：差异占比 `57.40%`（`maxDiff 72`）
  - 水泥 `closeup_concrete_ab.png`：差异占比 `42.98%`（`maxDiff 90`）
  - 金属 `closeup_metal_ab.png`：差异占比 `45.65%`（`maxDiff 78`）
  - 玻璃 `closeup_glass_ab.png`：差异占比 `24.47%`（`maxDiff 109`）
  - 五材拼板：`evidence/five_materials_closeup_ab.png`
- **近 / 中 / 远 × 晴日 (`neutral_clear_day`) / 暖暮 (`warm_oblique_dusk`) 6 组 A/B/A 矩阵**：`6 / 6` 全部 `A1 == A2` 精确复原、`B != A1`、`glError = 0`、0 错误。
- **同基础色 (`#9E988E`) 四材区分对照**（`evidence/same_color_control_ab.png`）：
  - 晴日均值与纹理方差：水泥 `[33.6, 43.2, 54.9]`（方差 `27.7`）、陶砖 `[43.4, 54.5, 67.8]`（`631.6`）、木材 `[67.0, 76.7, 85.7]`（`1940.7`）、金属 `[88.9, 101.1, 113.3]`（`422.1`）。
  - 暖暮均值与纹理方差：水泥 `[43.7, 39.1, 45.6]`（`18.3`）、陶砖 `[55.9, 49.1, 55.7]`（`487.6`）、木材 `[81.6, 70.5, 70.2]`（`2079.8`）、金属 `[110.3, 80.8, 74.4]`（`357.7`）。
- **街景同机位 A/B**（`evidence/streetscape_same_camera_ab.png`，暖暮，原街角摊位 + 5 材手建 + 东京街区）：差异占比 `24.49%`，`A1 == A2` 精确复原，`glError = 0`。
- **端到端实建链**（`e2e_tx`）：实建 → 移动 (`moveUvMaxDiff = 0`) → 旋转 (`rotUvMaxDiff = 0`) → 调尺寸 → 调厚度 → 改表面工艺 → 复制 → 单步撤销清副本 → 全撤销复原至初始 7 件（`glError = 0`）。

---

## 4. 真实渲染与内存成本对照（街景含 88 子件 + 6 片独立玻璃）

| 指标 | 基线 `13c53c12` | 候选 `5dd4c194` | 增量 |
| --- | ---: | ---: | ---: |
| WebGL Shader Programs | 8 | 8 | **+0**（共享 `CREATIVE_GLASS` 替换旧 `MeshStandardMaterial`） |
| Draw Calls（同街景+带框玻璃） | 29 | 29 | **+0** |
| Triangles | 47,313 | 47,313 | **+0** |
| Textures | 4 | 4 | **+0** |
| 玻璃 Material 对象数 | 1 | **1**（所有独立玻璃片共享同一 `ShaderMaterial`） | **+0**（绝不为每片新建完整材质对象） |
| 独立玻璃质心缓冲内存（6 片） | 0 B | 9,504 B（8,640 B 顶点 + 864 B 索引） | +9.5 KB |
| 单文件便携 HTML 体积 | 1,535,553 B（40 模块） | 1,608,192 B（44 模块） | +72,639 B |

---

## 5. 诚实未验项与后续缺口（`WAIT`）

1. **原生硬件 GPU（`WAIT`）**：本机无物理 GPU（`/dev/dri` 不存在），所有浏览器像素实测均在 Headless Chrome 158 **ANGLE SwiftShader 软件 WebGL2** 下完成，不冒充原生 GPU 帧时或硬件着色表现。
2. **真实移动端硬件与触屏实操（`WAIT`）**：未在真机手机/平板硬件上实测触控与扬声器。
3. **复杂交叉/穿插玻璃与物理折射（`WAIT`）**：当前仅支持非交叉独立玻璃片前后排序与 Schlick Fresnel 反射；`classifyGlassPaneIntersections` 对交叉玻璃显式返回 `WAIT_INTERSECTING_GLASS_OIT`（需后续 `VW-342..346` OIT）。
4. **正式对局物理碰撞、动态建筑阴影接收与端面余量（`WAIT` / 归属 Helium）**：本包为创作预览显示封装，不改生产 `main`、碰撞或权威几何；`0720` 端面余量与 `VW-299/306` 阴影接收由 Helium 既有返修线跟进，不重复实现。

---

## 6. 独立复跑与精确回退命令

假设已从 `archive/verified-tools` 复建精确基线树 `13c53c12c42becc8a759a51393c0c955a0031da3` 至工作目录 `$WORK`，且本交付目录为 `$PKG`：

```bash
# 1. 校验交付文件 SHA256
(cd "$PKG" && sha256sum -c SHA256SUMS)

# 2. 精确正 / 逆 / 再正树闭环验证（A1 -> B1 -> A2 -> B2）
git -C "$WORK" write-tree                                                   # 13c53c12c42becc8a759a51393c0c955a0031da3
git -C "$WORK" apply --check --index "$PKG/CREATIVE-MATERIAL-REALISM-1.forward.patch"
git -C "$WORK" apply --index "$PKG/CREATIVE-MATERIAL-REALISM-1.forward.patch"
git -C "$WORK" write-tree                                                   # 5dd4c1943d799a302a314c49ae98295d1d745831
git -C "$WORK" apply --check --index "$PKG/CREATIVE-MATERIAL-REALISM-1.reverse.patch"
git -C "$WORK" apply --index "$PKG/CREATIVE-MATERIAL-REALISM-1.reverse.patch"
git -C "$WORK" write-tree                                                   # 13c53c12c42becc8a759a51393c0c955a0031da3
git -C "$WORK" apply --index "$PKG/CREATIVE-MATERIAL-REALISM-1.forward.patch"
git -C "$WORK" write-tree                                                   # 5dd4c1943d799a302a314c49ae98295d1d745831

# 3. 跑齐 74 项新增单测/联合测 + 112 项原有回归
for t in material_anchor.test.mjs material_realism.test.mjs glass_sort.test.mjs creative_material_realism_joint.test.mjs; do
  node --test "$WORK/tools/creative_corner/$t"
done
# 原有 112 项（按 CREATIVE-SELECTED-MOVE-1 目录结构在 checkout 上运行 replay/node-tests.sh）

# 4. 重新打包单文件 HTML 并核对字节一致
(cd "$WORK" && O=/tmp/vw-out node --experimental-vm-modules "$PKG/replay/pack.mjs")
cmp /tmp/vw-out/Vector-World-Corner.html "$PKG/Vector-World-Corner.html"

# 5. 复跑真实 Chromium WebGL2 A/B/A 与截图证据
python3 "$PKG/replay/verify_material_realism_webgl2.py" <BASELINE_HTML> "$PKG/Vector-World-Corner.html" /tmp/vw-webgl2 /usr/bin/google-chrome
```

---

## 7. 交付清单（字节与 SHA256）

| 文件 | 字节 | SHA256 |
| --- | ---: | --- |
| `BASE` | 41 | `6f4a42619bf2f5be61d8056645aa8c23026a6aa19d055f023ac02f7eb3a31109` |
| `TREE` | 247 | `d9f6ee94ccad5433ad5fc02f0c5d1fd52601ceb12df5abe2004f5c422e8be40c` |
| `CREATIVE-MATERIAL-REALISM-1.forward.patch` | 191,708 | `c84e7cf1a74f6f28104240cbf554ded4ef693a239f8c868a493626f29b8dc3f0` |
| `CREATIVE-MATERIAL-REALISM-1.reverse.patch` | 191,756 | `cdf6071faa38cf60e0525858a61f297d4a6e80b75255a6c6ccf1d811a70fabf0` |
| `Vector-World-Corner.html` | 1,608,192 | `cb7a6867015e1f80d0ed456b094c3b5b12d8f843aeb2ce594f622e5ab99a4bc7` |
| `evidence/closeup_wood_ab.png` | 247,007 | `3e7095ed977b05f8bb68001bb6bdcbf0dfa16a5c38db9ade8de6be14f40244cb` |
| `evidence/closeup_brick_ab.png` | 219,529 | `29126d1332b465b53d42855477ddd1043819ffdc0f68551aea14acd8d7a0779e` |
| `evidence/closeup_concrete_ab.png` | 169,009 | `b4f156c286b096a4ac72e34d20f339d4c87ee682997639b48b73f331083ab13a` |
| `evidence/closeup_metal_ab.png` | 184,889 | `aa774307bce53721ee30f63d99304b5d2faff95681c1c7bdb66306bef92dfa56` |
| `evidence/closeup_glass_ab.png` | 204,024 | `f34cdd8dde72282adb4686721edc7b06173c7a2af4b552ac53486a723a97ff53` |
| `evidence/five_materials_closeup_ab.png` | 1,029,038 | `d6af3b37b5603daebcce961dd2d705f7ed5c2d9f1a091b8f0cb65b05af92829e` |
| `evidence/same_color_control_ab.png` | 227,121 | `5b0799377ae80dfaf6d773994736cfc5ed959fbd2ddcf10aef915d6e344c1163` |
| `evidence/streetscape_same_camera_ab.png` | 350,606 | `700ec8bfb5445301b35c2f3ca2f3762612f8f3dc77e366479981bf4f1552791f` |
| `evidence/webgl2_acceptance_report.json` | 15,928 | `f08376810859643f0aca9a9f83f90ac95e8adfba33037f7378051d1140e128b5` |
| `evidence/0550_baseline.json` | 4,522 | `c7266f858f937766a891f4c9d803c723bb9fe84145ea934e2a31172c5a3b1963` |
| `evidence/0550_candidate.json` | 4,442 | `467b32551a698df34796b986d5f6e6ce106caca3f8495c7025d6e751354705a8` |
| `evidence/0850_baseline.json` | 5,397 | `14a0cf896b7573e9791ad225eb21a4bdcdeb48ef158d550a2abb52fb2eb188f9` |
| `evidence/0850_candidate.json` | 5,193 | `187e3a6e07710e1268949b4a56e3de69fcc82f8cb0190039d701e85c62e124e8` |
| `evidence/selected_move_families.log` | 67,800 | `8dc14b9ac9a7ba9efb199773dbaf22cacd3d109f0942a49ff8934d337c9b0ce4` |
| `replay/verify_material_realism_webgl2.py` | 34,370 | `67f9a7decb6d9475bc9302a74d59512628f383e085dd971de636a439486d1fad` |
| `replay/pack.mjs` | 1,384 | `d65bba4147a9c0b193c04c15d5b82107787aedd692ad21a82050f568e09a7a6f` |
| `replay/node-tests.sh` | 1,102 | `24a3cebe9b09b46a18b5e2536f5bfe5aac86007c48d691fb9d6eb203cde1b741` |
| `replay/three_hook.mjs` | 282 | `f01334e23fab1656f6d7adae23893860b2c0d51cb17a931eabfa1f75df2b1073` |
