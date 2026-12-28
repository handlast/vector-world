# CREATIVE-ABC-CLOSURE-1 · 自由建造工具 A/B/C 联合封装验收报告

> [!IMPORTANT]
> **当前结论：`SELF_CHECK_PASS`（离线候选 + 独立 Chromium 软件 WebGL2 桌面/触屏验证通过；原生硬件 GPU、真机触屏、对局物理碰撞及产品 `main` 接入均严格标记 `WAIT_INPUT`）。**
> 产品 `main`（`c24d267347167d932f0bc8b84139ff7ddfd53852`）未做任何修改、未推送、未新建远端分支。

---

## 1. 精确基线、候选版本与交付件校验（SHA-256）

| 项目 | 精确标识 / 字节数 | SHA-256 / Git Object |
| --- | --- | --- |
| 产品 `main` commit（未改） | `c24d267347167d932f0bc8b84139ff7ddfd53852` | tree `031f1e56c44b5c59385326641c1f3e8a7841e388` |
| 归档来源分支 `archive/verified-tools` | `1f6f55af08bd5383d5239de9108414d951ac9005` | 12 步前置验证链逐级精确重放 |
| 候选基线 `CREATIVE-MATERIAL-EDITOR-1` | 精确 tree（逐级校验通过） | `920122362fa9f41b30566ab04b8d01d2e365eba9` |
| **本次联合候选 `CREATIVE-ABC-CLOSURE-1`** | **精确 tree（13 文件，+4218 / -55 行）** | **`f426a5b6bff7ce5bf567aca2e9d1a4bba565b058`** |
| 正向补丁 `CREATIVE-ABC-CLOSURE-1.forward.patch` | `235,668 B` | `e1592e4aec66822123d45c35285a0e3849d0759e7647bdaa41f7df7570ee5f1b` |
| 逆向补丁 `CREATIVE-ABC-CLOSURE-1.reverse.patch` | `235,704 B` | `d44301fe4fc3e2df96b9a6460da6901fbacc0709b8059dc77167a45fd4b8d036` |
| 可运行离线预览 `Vector-World-Creative-ABC-Preview.html` | `1,660,089 B`（39 内嵌模块，零外联） | `e7907d94b88db4d601bf7ed30b58087a43eff133997e297c5056c00d08188439` |

### 正逆应用实测证明（独立干净 worktree）
在基于 `920122362fa9f41b30566ab04b8d01d2e365eba9` 的全新隔离 worktree 中实跑：
1. `git apply --check --index CREATIVE-ABC-CLOSURE-1.forward.patch && git apply --index CREATIVE-ABC-CLOSURE-1.forward.patch` → `git write-tree` = **`f426a5b6bff7ce5bf567aca2e9d1a4bba565b058`**（完全一致）。
2. `git apply --check --index CREATIVE-ABC-CLOSURE-1.reverse.patch && git apply --index CREATIVE-ABC-CLOSURE-1.reverse.patch` → `git write-tree` = **`920122362fa9f41b30566ab04b8d01d2e365eba9`** 且 `git status --porcelain` 为空。
3. `git apply -R --check --index CREATIVE-ABC-CLOSURE-1.forward.patch && git apply -R --index CREATIVE-ABC-CLOSURE-1.forward.patch` → 同样精确回到 `920122362fa9f41b30566ab04b8d01d2e365eba9`。
4. `git diff --cached --check` 通过（无空白/冲突标记）。

---

## 2. 架构复用与模块清单（不另造引擎、不重复 Helium）

全部复用既有已验模块：`ManualPartTransactionPort`（单一权威账本与撤销链）、`bakeSector`、`WALL-OPENING-1` (`partitionWallRectOpenings`)、`VW-657` (`extractManualWallFrame`, `reanchorOpening`)、`VW-659` (`previewMaterialChange`, `previewThicknessChange`)、`placement_suggestion.mjs`、`manual_tilt.mjs`、`material_panel_family.mjs`、`framed_panel_family.mjs` 及 256/单件、1024/总子件预算。

| 组别 | 新增/改动文件 | 核心能力与边界 |
| --- | --- | --- |
| **A｜智能连接建议与真实拓扑** | `tools/creative_corner/connection_advisor.mjs` | 真实定向 2D 投影提取（兼容局部偏移与倾斜）、AABB 仅粗筛 + 精确 OBB/多边形交叠判别（修复 45° 4×2m 空角 `(2,2)` 与伪宿主历史失败）、墙体直线续接/转角接合/T 形接合 + 迟滞防抖（`HYSTERESIS_DIST_M=0.06m`）、建议可随时关闭/忽略不限制自由重叠、作用域化依赖查找（`findDependentParts`）。 |
| **B｜真正的墙体门窗开洞** | `tools/creative_corner/wall_openings.mjs`<br>`tools/creative_corner/creative_material_consumer.mjs` | 实体墙调用真 `partitionWallRectOpenings`；木条/错缝砌块/预制板/薄肋条/金属框/玻璃框全部真几何截断（零透明假洞）；支持贴地门、居中窗、多洞口、敞口/带框/带框玻璃窗；真实 `THREE.Raycaster` 洞心 0 命中；宿主精确归属防错切重叠墙；改尺寸通过 VW-657 `reanchorOpening` 原子重锚并可撤销。 |
| **C｜可编辑屋顶生成** | `tools/creative_corner/roof_generator.mjs` | 从真实闭合墙体提取轮廓（任意旋转 4 墙矩形 + 6 墙正交 L 形双翼）；编译真实凸棱柱（双坡人字顶含零缝屋脊与真实 3 顶点山墙三角、单坡顶、平顶、L 形十字双坡）；支持坡度/檐口出挑/屋顶升高/屋脊方向/厚度/5 材质自由编辑、关联墙体局部同步（不改旁件）与完全撤销。非正交/多凹角明确返回 `WAIT_INPUT` 诊断码，绝不伪造包围盒屋顶。 |
| **空地建造 + 保存与恢复** | `tools/creative_corner/scene_persistence.mjs`<br>`tools/creative_corner/app.mjs`<br>`tools/creative_corner/index.html`<br>`research/vw_636/manualPartTransaction.mjs` | 保留初始街角摊位以维持全部既有回归，新增「清空为空地」「保存场景」「恢复场景」（`vw-creative-scene-v1` + 校验和 + 完整几何/预算预检原子恢复，拒绝篡改存档且不动原场景）；保留现有旋转、倾斜、5 材质自由厚度与 430×900 触屏交互。 |

---

## 3. 严格自动化测试与历史失败复现（144/144 PASS）

环境：Node `v22.23.5` + 仓内 Three.js `r180`（`--loader ./tools/vw138_three_loader.mjs`）。

```bash
node --no-warnings --loader ./tools/vw138_three_loader.mjs --test \
  tools/creative_corner/connection_advisor.test.mjs \
  tools/creative_corner/wall_openings.test.mjs \
  tools/creative_corner/roof_generator.test.mjs \
  tools/creative_corner/abc_joint_closure.test.mjs
```

| 套件 | 正例 | 代表性反例 | 历史失败 / 故障注入 | 结果 |
| --- | ---: | ---: | --- | --- |
| **A｜`connection_advisor.test.mjs`** | **10** (≥8) | **14** (≥12) | 复现并修复：N-A1 45° 4×2m 空角 `(2,2)` AABB 误命中（Three 射线 0 hit 一致）；N-A2 伪宿主 `version 77`；N-A3 `±1e308` 溢出 | **24/24 PASS** |
| **B｜`wall_openings.test.mjs`** | **10** (≥8) | **14** (≥12) | 5 类材质真裁切 + 0.02m/0.80m 厚度 + 37° 贴地门 + 交叉墙宿主防错切 + 缩墙越界拒 + 超 256 预算拒 | **24/24 PASS** |
| **C｜`roof_generator.test.mjs`** | **10** (≥8) | **14** (≥12) | 旋转 35° 矩形 + 6 墙 L 形双翼 + 非正交/8 墙 C 形/领结自交/开环/高度差明示拒 + 删墙断环保护原屋顶 | **24/24 PASS** |
| **联合｜`abc_joint_closure.test.mjs`** | **7** (≥6) | **10** (≥8) | JP-1 空地全闭环建房→开窗开门→屋顶→改材厚→撤销→存档恢复 6 缓冲逐位相等；JP-7 2 项独立可逆故障注入（洞内注入伪实块被射线拦截、存档篡改 1 位被校验和拦截） | **17/17 PASS** |
| **原有全部回归（13 个既有测试文件）** | — | — | `material_panel_family` / `framed_panel_family` / `creative_material_consumer` / `manualParts` / `vw633-636` / `vw657` / `free_build_closure` / `vw659` / `manual_tilt` / `placement_suggestion` | **55/55 PASS** |
| **合计** | **37 新增正例** | **52 新增反例** | **0 FAIL / 0 SKIP / 0 CANCELLED** | **144/144 PASS** |

---

## 4. 真实独立浏览器软件 WebGL2 与同机位视觉验证

环境：`/usr/bin/google-chrome`（Playwright 无头模式，SwiftShader 软件 WebGL2，`file://` 离线加载打包 HTML，拦截并断言 **0 外部网络请求、0 页面异常、0 WebGL 错误**）。

### 4.1 新增 A/B/C 空地建房端到端验证（`browser_check_abc_closure.py`）
- **桌面 1280×800**：真实点击 `#clear-empty`（空地 0 件）→ 搭 4 面不同材质/厚度闭合墙（错缝砖 + 木竖栏 + 混凝土预制板 + 实体墙）→ UI 点击 `#add-window`（带框真窗洞）与 `#add-door`（敞口贴地门）→ 浏览器内实跑 `THREE.Raycaster` 断言窗心 `0 hit`、门心 `0 hit` → UI 点击 `#generate-roof` 生成人字顶并调坡度 `34°`、檐口 `0.45m`、换金属材质 → `#save-scene` 导出 JSON → `#clear-empty` 清空 → `#restore-scene` 恢复 → 恢复前后整场景 6 缓冲哈希完全相等（`["caaf81f2","ce443185","9afee5b5","ac856ebe","e3817ebd","9b0e3729"]`），篡改 JSON 恢复被拒绝且原场景 5 件完好。
- **触屏模拟 430×900**：验证底部所有核心控件（`#construction-select` / `#finish button` / `#catalog button`）100% 位于 430px 视口内；点击「门窗与屋顶」面板在背板开真窗（射线 0 hit）并一键撤销恢复原状；0 错误、0 外联。

### 4.2 既有桌面 + 触屏 + EXTRA 回归（`browser_check_material_editor.py`）
全套 5 材质（wood/tile/concrete/metal/glass）桌面与 430×900 触屏放置、精确宽度/旋转/倾斜/撤销、点击子件选父件、切换构法与超预算拒绝 **100% PASS**（0 页面异常、0 外联）。

### 4.3 同机位实拍对照（Chromium SwiftShader 软件 WebGL2，非原生硬件 GPU）

![01 空地起点（0 件）](evidence/01_empty_ground.png)

![02 闭合四墙（多材质与自由厚度）](evidence/02_walls_connected.png)

![03 真窗洞与木竖栏贴地真门洞（射线 0 命中）](evidence/03_openings_cut.png)

![04 由闭合墙生成的金属人字屋顶（34° 坡度 / 0.45m 檐口）](evidence/04_roof_generated_edited.png)

![05 清空后从 JSON 存档同机位恢复（6 缓冲哈希一致）](evidence/05_restored_same_camera.png)

![06 触屏模拟 430×900 布局与真窗洞验证](evidence/06_touch_430x900_opening.png)

---

## 5. 未解决的 VW 编号、已知边界与 `WAIT_INPUT` 清单

严格遵循不越界、不重复 Helium 在途工作、不把离线/软件渲染冒充真机/生产的原则，以下事项明确保持未解决或 `WAIT_INPUT`：

1. **硬件 GPU / 真机手机实测（`WAIT_INPUT`）**
   - 本报告浏览器证据全部运行于无头 Chromium + SwiftShader 软件 WebGL2 与 430×900 模拟触屏，**不代表原生硬件 GPU 帧率/显存、Windows 实机或真实触屏设备手感**。
2. **编译器 3D 非挤出几何边界（待底层向量编译器扩展，`WAIT_INPUT`）**
   - **VW-473/474/477–480（L 形 45° 斜向阴角谷线布尔斜切 & 任意非正交/多凹角/带洞多边形直骨架屋顶）**：当前 `bakeSector` 为 2D 凸多边形沿局部 Z 轴挤出，已精确支持任意旋转矩形人字/单坡/平顶及 L 形双翼十字人字屋顶（标记 `CROSS_GABLE_PRISM_ONLY_DIAGONAL_VALLEY_MITER_WAIT`）；45° 斜向谷线三维斜切楔体及任意非正交凹多边形屋顶需底层支持通用 3D 凸多面体/斜切面后接入。
   - **VW-177/653（圆拱门窗洞口 & 路径-墙体自动相交开洞）**：当前支持任意矩形门窗真洞；圆拱洞口与曲线路径带自动相交开洞需待 Helium 路径相交前置及曲线编译器扩展。
   - **第三轴本地翻滚（Roll）**：保持既有契约不变，仍仅支持水平偏航（Yaw）+ 局部纵面倾斜（Tilt）。
3. **不重复 Helium 在途组的编号（留待 Helium 交付与后续合装）**
   - **D 组 UV 锚点单一事实事务返修**：`VW-187 / 393 / 430`（Helium 20:35 在途返修，本包未修改 `bake.mjs` UV 逻辑）。
   - **E 组材质加工微法线/粗糙度与着色器**：`VW-431 / 434 / 671`（Helium 21:02 A 组范围）。
   - **F 组 Variance Shadow Maps 阴影**：`VW-299 / 306`（Helium 21:02 B 组范围）。
   - **G 组大规模局部增量缓存与性能画像**：`VW-497–504 / 563 / 565 / 582`（当前 256/1024 预算下未改生产管线）。
   - **H 组自动性质测试框架与多选组合复制**：`VW-424 / 425 / 472 / 488 / 634 / 639 / 640 / 680`（跨多件原子组事务与双指自由相机 OrbitControls 替换 `VW-680` 待上游独立验收后合装）。
4. **生产运行时 / 死斗碰撞与破坏接入（`WAIT_INPUT`）**
   - 本候选为独立创作编辑器封装，未接入 `/playtest`、WebSocket 权威同步或游戏碰撞/破坏系统，合入产品 `main` 须另行审批。
