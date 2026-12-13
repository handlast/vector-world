# 涩谷站前立面样板与「商铺裙房＋办公窗带」可复用模板

本目录按职责拆分公共立面着色器、基础四角样板配置、单栋限定媒体屏模块，以及可扩展的「商铺裙房＋办公窗带」模板与单栋实例配置。所有模块均保留 `scramble_source_layout.json` 原始白模轮廓与高度，不做真门洞、室内结构或碰撞体，不提交任何街景照片。

## 文件职责一览（模板 vs. 单栋配置）

| 文件 | 职责层级 | 说明 |
| --- | --- | --- |
| `street_commercial_template.js` | **可复用模板（已冻结）** | 扩展既有 `street-commercial`（`style = 2`），定义并校验可配置参数（裙房高度/层高/开间/开窗率、分界腰线高度与配色、上部办公层高/开间/窗宽高比、既有 128 材质槽位、可选入口锚点/招牌带/屋顶女儿墙）。不包含任何单栋坐标或建筑名。 |
| `street_commercial_instances.js` | **单栋实例配置** | 仅存放各栋楼的独立实例参数与 `partFilter`（例如按面积筛选主楼 `Part idx=9`，排除同 `source_key` 副块 `Part idx=10`）。新增同类型建筑只需在此增加一条实例配置，不改着色器、不加专用代码。 |
| `facade_shader_material.js` | **公共立面着色器** | 通用化渲染 `style = 0..3`；当 `profile.streetCommercial` 存在时按模板 uniform 绘制裙房玻璃开间、水平分界线、上部办公窗带、可选入口/招牌带与屋顶女儿墙；`QFRONT`（`style=0`）、`MAGNET`（`style=1`）与 `JR 站房`（`style=3`）逻辑保持不变。 |
| `facade_profiles.js` | **四角基础样板表** | 保留原有 4 个路口四角 `source_key` 与基础配置，兼容既有测试与回退。 |
| `qfront_scramble_arc.js` / `magnet_corner_sw.js` | **单栋限定媒体屏** | QFRONT 与 MAGNET 的折面弧长 `u` 映射与主屏边界规格，不受商铺模板影响。 |
| `facade_corner_normals.js` | **通用转角法线柔化** | 保留原始顶点的纯着色转角法线工具。 |

## 「商铺裙房＋办公窗带」模板参数表

模板复用 `engine/shibuya_materials_128.py` 既有材质槽位（`0..127`），不新建材质：

- **商铺裙房（Podium）**：`podiumHeight`（裙房总高，m）、`podiumPitch`（裙房层高，m）、`podiumBay`（商铺开间宽，m）、`podiumGlassRatio` / `podiumGlassHeightRatio`（横向/竖向玻璃占比）、`podiumWall` / `podiumGlass`（材质 ID）、`podiumColor` / `podiumGlassTint`。
- **裙房/办公分界（Divider）**：`dividerHeight`（水平檐口/腰线厚度，m）、`dividerColor`、`trim`（材质 ID）。
- **上部办公窗带（Upper Office Band）**：`upperPitch`（上部层高，m）、`upperBay`（上部柱距/开间，m）、`windowWidthRatio` / `windowHeightRatio`（窗宽比/窗高比）、`wall` / `glass` / `roof`（材质 ID）、`color` / `accent`。
- **单栋特有覆盖（仅配在 `street_commercial_instances.js`）**：
  - `entryAnchor`：`{ worldPos, widthM, heightM, color, materialId, frontNormalXZ, normalThreshold }`
  - `signageBand`：`{ yRange, color, materialId, frontNormalXZ, normalThreshold }`
  - `roofProfile`：`{ parapetHeight, capColor }`

## 当前两栋实例与副块隔离

1. **打样楼：渋谷駅前ビル 主楼（`shibuya2025:-57.64:33.12`，仅 `Part idx=9`）**
   - 轮廓面积 `962.0 m²`、顶高 `35.1m`（PLATEAU）。
   - 通过 `partFilter: { minAreaM2: 200 }` 仅命中 `Part idx=9`；同 `source_key` 的邻接副块 `Part idx=10`（面积 `59.1 m²`，实为邻近 3 层建筑 `OSM way/155807221`）由 `isExcludedStreetCommercialPart` 显式隔离，保持灰模不串样。
   - 参数依据与近似标记：1F–3F 暖色玻璃商铺裙房（`podiumHeight = 11.5m`，近似，对照调研稿 `EK-W1-GLZ-01` `10.5–12.5m`）、4F–9F 浅灰 RC 办公窗带（`upperPitch = 3.85m`，近似，6 层）、东北转角 1F 入口锚点与招牌带（近似）。
   - 复用材质：`wall=2 (concrete_panel)`、`podiumWall=42 (ceramic_2)`、`podiumGlass=99 (cafe_warm_interior)`、`glass=8 (curtain_glass_a)`、`trim=24 (structural_steel)`、`roof=5 (roof_concrete)`、`entry=23 (lit_storefront)`、`signage=67 (acrylic_lightbox)`。

2. **验证楼：渋谷西村・大盛堂沿街商办楼（`shibuya2025:-55.62:-38.55`，`Part idx=16`，宇田川町22-1/22-2）**
   - **选型理由**：同属「低层沿街商铺（1F 渋谷西村フルーツ / 大盛堂書店、2F フルーツパーラー）＋上部商办/诊所（4F クリニック、5F 事務所等）」类型，但体量宽高比与站前楼差异显著——占地 `31.4 × 33.8 m`（`662.0 m²`）、高 `24.1m`（6 层，扁宽体块 `H/W ≈ 0.77`），对比站前楼主楼的瘦高 9 层转角体块（`35.1m`，`H/W ≈ 1.42`）。
   - **纯配置套用**：模板冻结后仅在 `street_commercial_instances.js` 新增一条实例配置，未修改着色器或增加任何第二栋专用代码。
   - 复用材质：`wall=42 (ceramic_2)`、`podiumWall=24 (structural_steel)`、`podiumGlass=23 (lit_storefront)`、`glass=9 (curtain_glass_b)`、`trim=27 (aluminum_a)`、`roof=5 (roof_concrete)`、`entry=23 (lit_storefront)`、`signage=67 (acrylic_lightbox)`。

## 公开参考来源（仅留链接，不入库照片）

- **PLATEAU 渋谷区 LOD1 轮廓与顶高**：https://docs.plateauview.mlit.go.jp/datasets/3d-tiles/
- **渋谷駅前ビル（`Part idx=9`）**：
  - OpenStreetMap `way/60739635`（9F RC）：https://www.openstreetmap.org/way/60739635
  - L'Occitane SHIBUYA TOKYO 1F–3F 翻新与街景外立面（2024-04-18）：https://prtimes.jp/main/html/rd/p/000000467.000011965.html
  - L'Occitane Shibuya 立面建筑照片参考：https://www.e-architect.com/tokyo/loccitane-shibuya-in-suginami-city-japan
  - 4F–9F 办公层档案：https://www.chintai-jimusho.com/building/46177/
- **渋谷西村總本店（西村ビル）＋大盛堂書店（`Part idx=16`）**：
  - OpenStreetMap `way/136690966`（6F）：https://www.openstreetmap.org/way/136690966
  - 渋谷道玄坂公式サイト（1F–5F 商铺/诊所/事务所楼层，2025-09-30）：https://shibuyadogenzaka.com/?p=504
  - オフィスナビ 渋谷西村總本店（西村）ビル：https://www.office-navi.jp/building/02048697/
  - 大盛堂書店 店舗情報：https://taiseido.co.jp/information.html
