# 涩谷站前四角沿街立面核对（Facade Reference）

本目录收录 `dot/shibuya-facade-pilot`（基线提交 `f55e2df`）中 `facade_profiles.js` 四个 `source_key` 样板楼面向涩谷全向十字路口的 1–2 面沿街立面核对资料。本轮严格限于公开资料核对与线稿整理，不修改 `main`、Shader、模型、碰撞或破坏逻辑，也不将模板层数当作真实层数。

## 坐标与口径规则

- **横向坐标 `u = 0..1`**：站在路口或街面正对立面，从左（`u=0`）向右（`u=1`）归一化；对应世界米制坐标沿用 `scramble_source_layout.json`（`1 单位 = 1 米`，`+X` 东、`−Z` 北）。
- **高度区间 `height_range_m`**：仅在有公开媒体规格、建筑档案或 PLATEAU 顶高支撑时给出区间；无法核实一律写 `null`，不臆造楼板厚度、门洞深度或承重结构。
- **身份核对原则**：每栋建筑均通过 `scramble_source_layout.json` 轮廓与 OpenStreetMap 建筑物多边形面积重合度及公开地址/官方新闻交叉确认。`shibuya2025:-57.64:33.12` 的副块（`Part idx=10`，59.1㎡）实为邻近 3 层建筑（`OSM way/155807221`），本核对仅针对主楼 `Part idx=9`（渋谷駅前ビル），不混同。

## 四栋楼与优先实景还原建议

| `source_key` | 核实建筑名 | 真实层数（非模板） | PLATEAU 顶高 | 核对墙面 | 优先实景还原推荐 |
| --- | --- | --- | --- | --- | --- |
| `shibuya2025:-16.89:-43.19` | QFRONT（宇田川町21-6） | 地上8階・地下3階 | 45.9m（本体41.69m） | `QFRONT-W1-SCRAMBLE-ARC`、`QFRONT-W2-KOENDORI-E` | **第 1 顺位（最适合先做）** |
| `shibuya2025:34.20:-37.54` | MAGNET by SHIBUYA109（神南1-23-10） | 地上7階 + 屋顶 MAG8 | 34.2m | `MAGNET-W1-CORNER-SW`、`MAGNET-W2-SOUTH` | 第 2 顺位（单面切角最简） |
| `shibuya2025:-57.64:33.12` | 渋谷駅前ビル（道玄坂2-3-1） | 地上9階・地下1階（1961年RC） | 35.1m（不含屋顶大屏） | `EKIMAE-W1-CORNER-NE`、`EKIMAE-W2-EAST` | 第 3 顺位（需补屋顶巨屏体块） |
| `shibuya2025:59.46:48.04` | JR 渋谷駅 ハチ公口駅舎（道玄坂2-1-1） | 地上3階 | 11.6m（`exact=True`） | `JRHACHIKO-W1-WEST`、`JRHACHIKO-W2-NORTH` | 暂缓（2025年1月起改札移设与外壁撤去施工中） |

**首选实景还原墙面：`QFRONT-W1-SCRAMBLE-ARC`（`shibuya2025:-16.89:-43.19`）**。原因：（1）处于涩谷全向十字路口所有预览机位的核心视觉焦点；（2）关键立面要素公开尺寸最完整（`Q'S EYE` 幅 13.0m×高 7.3m、顶部 `渋谷コークビジョン` 幅 18.0m×高 9.75m、1F–2F 通透玻璃幕墙、本体高 41.69m / 顶高 45.9m），且无车站那样的 2025 年施工拆改冲突；（3）现有 128 材质表已专门预留 `64 qfront_led_screen`、`65 curved_glass_screen`、`9 curtain_glass_b`、`23 lit_storefront` 等槽位，无需新建材质即可直接做实景对照。

## 核对分级清单

共标注 **38** 条立面记录（`已核实` **16**、`近似` **13**、`无法核实` **9**），每条均可在 `frontage_contact_sheet.svg` 中按 `data-id` 一一查回。

### 1. 已核实（16 条）

| ID | 建筑 / 墙面 | 部件类型 | 说明 | u 范围 | 高度区间(m) | 资料时间 | 来源 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `QF-W1-SGN-02` | QFRONT（キューフロント） / `QFRONT-W1-SCRAMBLE-ARC` | `signage_band` | 屋顶上部「渋谷コークビジョン / ICONICビジョン」（幅18.0m × 高9.75m） | `0.25–0.75` | 36.0–45.9 | 2020-10-26 | [链接](https://www.shibukei.com/headline/15422/) |
| `QF-W1-ROF-01` | QFRONT（キューフロント） / `QFRONT-W1-SCRAMBLE-ARC` | `roof_profile` | 屋顶女儿墙与媒体钢构顶冠轮廓（41.69m本体 / 45.9m含屏顶） | `0.00–1.00` | 41.7–45.9 | 2025 | [链接](https://docs.plateauview.mlit.go.jp/datasets/3d-tiles/) |
| `QF-W2-ENT-01` | QFRONT（キューフロント） / `QFRONT-W2-KOENDORI-E` | `ground_entrance` | 地铁 A6c 出入口（紧贴东侧墙基，距墙 0.28m） | `0.68–0.82` | 0.0–3.5 | 2025-07-03 | [链接](https://www.openstreetmap.org/node/12336505527) |
| `QF-W2-ROF-01` | QFRONT（キューフロント） / `QFRONT-W2-KOENDORI-E` | `roof_profile` | 东侧平屋顶女儿墙檐口线 | `0.00–1.00` | 41.7–45.9 | 2025 | [链接](https://docs.plateauview.mlit.go.jp/datasets/3d-tiles/) |
| `MG-W1-ROF-01` | MAGNET by SHIBUYA109（旧 109MEN'S） / `MAGNET-W1-CORNER-SW` | `roof_profile` | 屋顶展望台「Crossing View & Rooftop Lounge MAG8」护栏轮廓 | `0.00–1.00` | 31.5–34.2 | 2024-12-13 | [链接](https://www.openstreetmap.org/node/12417634001) |
| `MG-W2-ROF-01` | MAGNET by SHIBUYA109（旧 109MEN'S） / `MAGNET-W2-SOUTH` | `roof_profile` | 南侧屋顶女儿墙与 MAG8 展望区边缘 | `0.00–1.00` | 31.5–34.2 | 2025 | [链接](https://docs.plateauview.mlit.go.jp/datasets/3d-tiles/) |
| `EK-W1-ENT-01` | 渋谷駅前ビル（主楼 Part idx=9） / `EKIMAE-W1-CORNER-NE` | `ground_entrance` | 1F「L'Occitane SHIBUYA TOKYO」旗舰店沿街入口 | `0.15–0.85` | 0.0–4.0 | 2024-04-18 | [链接](https://prtimes.jp/main/html/rd/p/000000467.000011965.html) |
| `EK-W1-SGN-01` | 渋谷駅前ビル（主楼 Part idx=9） / `EKIMAE-W1-CORNER-NE` | `signage_band` | 屋顶大型 LED「渋谷駅前ビジョン」（幅20m × 高16m，跨东北转角屋顶） | `0.00–1.00` | 35.1–51.1 | 2018-12-24 | [链接](https://kanbankeiei.com/2018/12/24/181221/) |
| `EK-W1-ROF-01` | 渋谷駅前ビル（主楼 Part idx=9） / `EKIMAE-W1-CORNER-NE` | `roof_profile` | 9F 主体屋顶女儿墙线（35.1m）及上方屋顶广告钢架 | `0.00–1.00` | 33.5–35.1 | 2025 | [链接](https://docs.plateauview.mlit.go.jp/datasets/3d-tiles/) |
| `EK-W2-ROF-01` | 渋谷駅前ビル（主楼 Part idx=9） / `EKIMAE-W2-EAST` | `roof_profile` | 东侧平屋顶女儿墙线（35.1m） | `0.00–1.00` | 33.5–35.1 | 2025 | [链接](https://docs.plateauview.mlit.go.jp/datasets/3d-tiles/) |
| `JR-W1-ENT-01` | JR 渋谷駅 ハチ公口駅舎 / `JRHACHIKO-W1-WEST` | `ground_entrance` | 北侧ハチ公口主出入口（OSM node/6223298623，u=0.234） | `0.16–0.32` | 0.0–4.0 | 2025-07-03 | [链接](https://www.openstreetmap.org/node/6223298623) |
| `JR-W1-ENT-02` | JR 渋谷駅 ハチ公口駅舎 / `JRHACHIKO-W1-WEST` | `ground_entrance` | 南侧ハチ公口出入口（OSM node/8415239586，u=0.829） | `0.76–0.90` | 0.0–4.0 | 2025-09-19 | [链接](https://www.openstreetmap.org/node/8415239586) |
| `JR-W1-GLZ-01` | JR 渋谷駅 ハチ公口駅舎 / `JRHACHIKO-W1-WEST` | `glazing_solid_boundary` | 原外壁陶板壁画「ハチ公ファミリー」实体墙区（2025年1月起撤去并设仮囲い） | `0.35–0.65` | 1.0–5.0 | 2025-01-28 | [链接](https://www.shibukei.com/headline/18930/) |
| `JR-W1-ROF-01` | JR 渋谷駅 ハチ公口駅舎 / `JRHACHIKO-W1-WEST` | `roof_profile` | 低层长站房水平屋顶轮廓（实测高 11.6m，exact=True） | `0.00–1.00` | 10.5–11.6 | 2025 | [链接](https://docs.plateauview.mlit.go.jp/datasets/3d-tiles/) |
| `JR-W2-ENT-01` | JR 渋谷駅 ハチ公口駅舎 / `JRHACHIKO-W2-NORTH` | `ground_entrance` | 右端（西角）毗邻渋谷駅前交番（OSM node/1420789223，u=0.944） | `0.82–1.00` | 0.0–3.5 | 2025-07-03 | [链接](https://www.openstreetmap.org/node/1420789223) |
| `JR-W2-ROF-01` | JR 渋谷駅 ハチ公口駅舎 / `JRHACHIKO-W2-NORTH` | `roof_profile` | 北端墙平顶檐口线（11.6m） | `0.00–1.00` | 10.5–11.6 | 2025 | [链接](https://docs.plateauview.mlit.go.jp/datasets/3d-tiles/) |

### 2. 近似（13 条）

| ID | 建筑 / 墙面 | 部件类型 | 说明 | u 范围 | 高度区间(m) | 资料时间 | 来源 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `MG-W1-SGN-01` | MAGNET by SHIBUYA109（旧 109MEN'S） / `MAGNET-W1-CORNER-SW` | `signage_band` | 109フォーラムビジョン 大型横向 LED 屏（尺寸已核实幅8.64m×高4.80m；横向u与5F–6F安装高度均标近似） | `0.14–0.86` | 17.5–22.3 | 2026-09-15 / 街景复核 | [规格](https://media-radar.jp/contents/meditsubu/columns4-shibuya-ooh/) / [街景](https://thegate12.com/spot/389) |
| `QF-W1-SGN-01` | QFRONT（キューフロント） / `QFRONT-W1-SCRAMBLE-ARC` | `signage_band` | Q'S EYE 大型壁面 LED 屏（公开规格约13.0×7.3m；样板取13.1×7.4m；横向u与安装高度均标近似，居3F窗带之上4F–5F） | `0.40–0.76` | 14.2–21.6 | 2020-10-26 / 2011-09街景复核 | [规格](https://www.shibukei.com/headline/15422/) / [街景](https://commons.wikimedia.org/wiki/File:QFront-Shibuya-01.jpg) |
| `QF-W1-ENT-01` | QFRONT（キューフロント） / `QFRONT-W1-SCRAMBLE-ARC` | `ground_entrance` | 首层 SHIBUYA TSUTAYA / Starbucks 沿街主入口区 | `0.30–0.80` | 0.0–4.5 | 2025-07-09 | [链接](https://www.openstreetmap.org/node/2637854588) |
| `QF-W1-GLZ-01` | QFRONT（キューフロント） / `QFRONT-W1-SCRAMBLE-ARC` | `glazing_solid_boundary` | 1F–2F 通透玻璃幕墙与上部实体媒体背墙分界 | `0.05–0.95` | 0.0–12.0 | 2026-07-19 | [链接](https://www.openstreetmap.org/way/136691386) |
| `QF-W1-WIN-01` | QFRONT（キューフロント） / `QFRONT-W1-SCRAMBLE-ARC` | `repeating_window_grid` | 3F–7F 侧翼及背衬玻璃幕墙分格 | `0.00–0.32` | 12.0–35.0 | 未知 | [链接](https://ja.wikipedia.org/wiki/QFRONT) |
| `MG-W1-ENT-01` | MAGNET by SHIBUYA109（旧 109MEN'S） / `MAGNET-W1-CORNER-SW` | `ground_entrance` | 首层主入口与活动区 MAG's GATE（左端紧邻天津甘栗 u=0.036） | `0.15–0.85` | 0.0–5.0 | 未知 | [链接](https://venue-link.com/s/208/1297/) |
| `MG-W1-GLZ-01` | MAGNET by SHIBUYA109（旧 109MEN'S） / `MAGNET-W1-CORNER-SW` | `glazing_solid_boundary` | 首层通透店面与上部金属板/幕墙立面分界 | `0.00–1.00` | 4.5–6.0 | 2026-07-19 | [链接](https://www.openstreetmap.org/way/116806281) |
| `MG-W2-ENT-01` | MAGNET by SHIBUYA109（旧 109MEN'S） / `MAGNET-W2-SOUTH` | `ground_entrance` | 首层临街商铺面（銀座コージーコーナー u=0.242 / アコム u=0.877） | `0.10–0.95` | 0.0–4.2 | 2026-06-25 | [链接](https://www.openstreetmap.org/node/1657287410) |
| `EK-W1-GLZ-01` | 渋谷駅前ビル（主楼 Part idx=9） / `EKIMAE-W1-CORNER-NE` | `glazing_solid_boundary` | 1F–3F L'Occitane 玻璃/植物装饰裙房与 4F 以上 RC 实墙分界 | `0.00–1.00` | 10.5–12.5 | 2024-04-18 | [链接](https://prtimes.jp/main/html/rd/p/000000467.000011965.html) |
| `EK-W1-WIN-01` | 渋谷駅前ビル（主楼 Part idx=9） / `EKIMAE-W1-CORNER-NE` | `repeating_window_grid` | 4F–9F 1961年 RC 办公楼重复水平窗带（6层） | `0.05–0.95` | 12.0–33.5 | 未知 | [链接](https://www.chintai-jimusho.com/building/46177/) |
| `EK-W2-ENT-01` | 渋谷駅前ビル（主楼 Part idx=9） / `EKIMAE-W2-EAST` | `ground_entrance` | 首层沿街商铺入口带（左端 auショップ u=0.000 至右端 L'Occitane 转角 u=1.000） | `0.00–0.95` | 0.0–4.0 | 2025-05-21 | [链接](https://www.openstreetmap.org/node/1424672608) |
| `EK-W2-WIN-01` | 渋谷駅前ビル（主楼 Part idx=9） / `EKIMAE-W2-EAST` | `repeating_window_grid` | 2F–9F RC 建筑规则窗格立面（含 5F 献血室等） | `0.02–0.98` | 4.5–33.5 | 未知 | [链接](https://www.chintai-jimusho.com/building/46177/) |
| `JR-W1-CNP-01` | JR 渋谷駅 ハチ公口駅舎 / `JRHACHIKO-W1-WEST` | `canopy_or_eave` | 站前连续出入口挑檐/雨棚带 | `0.10–0.92` | 3.5–4.8 | 2025-01-28 | [链接](https://www.shibukei.com/headline/18930/) |

### 3. 无法核实（9 条，保留留空）

| ID | 建筑 / 墙面 | 部件类型 | 说明 | u 范围 | 高度区间(m) | 资料时间 | 来源 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `QF-W1-CNP-01` | QFRONT（キューフロント） / `QFRONT-W1-SCRAMBLE-ARC` | `canopy_or_eave` | 首层沿街入口雨棚/挑檐 | `0.20–0.85` | `null` | 2026-07-19 | [链接](https://www.openstreetmap.org/way/136691386) |
| `QF-W2-GLZ-01` | QFRONT（キューフロント） / `QFRONT-W2-KOENDORI-E` | `glazing_solid_boundary` | 东侧玻璃幕墙与实墙分界 | `0.00–1.00` | `null` | 2026-07-19 | [链接](https://www.openstreetmap.org/way/136691386) |
| `MG-W1-CNP-01` | MAGNET by SHIBUYA109（旧 109MEN'S） / `MAGNET-W1-CORNER-SW` | `canopy_or_eave` | 首层入口上方雨棚/檐口 | `0.10–0.90` | `null` | 2026-07-19 | [链接](https://www.openstreetmap.org/way/116806281) |
| `MG-W1-WIN-01` | MAGNET by SHIBUYA109（旧 109MEN'S） / `MAGNET-W1-CORNER-SW` | `repeating_window_grid` | 2F–7F 金属外墙开窗节奏 | `0.00–1.00` | `null` | 2026-07-19 | [链接](https://www.openstreetmap.org/way/116806281) |
| `MG-W2-SGN-01` | MAGNET by SHIBUYA109（旧 109MEN'S） / `MAGNET-W2-SOUTH` | `signage_band` | 南侧商铺门头及高层外墙招牌带 | `0.05–0.95` | `null` | 2026-07-19 | [链接](https://www.openstreetmap.org/way/116806281) |
| `EK-W1-CNP-01` | 渋谷駅前ビル（主楼 Part idx=9） / `EKIMAE-W1-CORNER-NE` | `canopy_or_eave` | 首层转角雨棚/挑檐 | `0.00–1.00` | `null` | 2026-07-19 | [链接](https://www.openstreetmap.org/way/60739635) |
| `EK-W2-SGN-01` | 渋谷駅前ビル（主楼 Part idx=9） / `EKIMAE-W2-EAST` | `signage_band` | 东侧沿街门头与租户垂挂招牌 | `0.00–1.00` | `null` | 2026-07-19 | [链接](https://www.openstreetmap.org/way/60739635) |
| `JR-W1-SGN-01` | JR 渋谷駅 ハチ公口駅舎 / `JRHACHIKO-W1-WEST` | `signage_band` | 「渋谷駅 / ハチ公口」站名标识与上方广告位 | `0.15–0.90` | `null` | 2025-01-28 | [链接](https://www.shibukei.com/headline/18930/) |
| `JR-W1-WIN-01` | JR 渋谷駅 ハチ公口駅舎 / `JRHACHIKO-W1-WEST` | `repeating_window_grid` | 2F–3F 站房上部开窗/百叶立面 | `0.00–1.00` | `null` | 2026-08-08 | [链接](https://www.openstreetmap.org/way/904652357) |

## 现有材质表建议槽位（复用 `engine/shibuya_materials_128.py`，不新增材质）

| 立面部件类别 | 适用建筑/墙面 | 建议复用槽位（ID + 名称） | 说明 |
| --- | --- | --- | --- |
| 巨型壁面/屋顶 LED 屏 | QFRONT、MAGNET、渋谷駅前ビル | `64 qfront_led_screen`、`65 curved_glass_screen`、`66 pixel_billboard` | QFRONT 弧面屏直接用 `64`/`65`；MAGNET 与駅前ビル大屏用 `66` |
| 商铺灯箱与品牌标志带 | 四栋楼首层与裙房招牌 | `67 acrylic_lightbox`、`69 mall_emissive_logo`、`70 ticker_led_strip` | 避免为单一商户新建贴图或槽位 |
| 幕墙玻璃与通透店面 | QFRONT 1F–2F、L'Occitane 1F–3F、站厅入口 | `9 curtain_glass_b`、`8 curtain_glass_a`、`12 subway_glass`、`23 lit_storefront`、`99 cafe_warm_interior` | 室内透光餐饮区（Starbucks/L'Occitane Café）可配 `99` |
| 金属幕墙与骨架线条 | MAGNET 金属外墙、QFRONT 钢构与窗框 | `27 aluminum_a`、`24 structural_steel`、`88 champagne_anodized_alu`、`89 matte_black_titanium` | 对应 OSM `building:material=metal` 及媒体钢架 |
| RC 实体外墙与陶瓷饰面 | 渋谷駅前ビル 4F–9F、JR 站房实墙 | `2 concrete_panel`、`0 concrete_std`、`42 ceramic_2`、`91 architectural_fairfaced_concrete` | 1961 年 RC 办公墙与站房基墙复用 |
| 绿植/花卉立面装饰 | 渋谷駅前ビル 1F–3F L'Occitane 2024 翻新立面 | `56 foliage_deep` | 仅作裙房植物装饰色块复用，不另建材质 |
| 首层雨棚/挑檐与站前构件 | JR 站房雨棚、各楼入口挑檐 | `87 bus_stop_canopy`、`24 structural_steel`、`73 metro_white_subway_tile` | 站房出入口及地铁口周边复用 |
| 屋顶女儿墙与屋面 | 四栋楼顶面 | `5 roof_concrete`、`94 roof_gravel_membrane` | 统一复用现有屋面槽位 |

## 公开资料与许可

- **MLIT Project PLATEAU（渋谷区 2025 LOD1）**：[3D Tiles 文档](https://docs.plateauview.mlit.go.jp/datasets/3d-tiles/)，CC BY 4.0 / MLIT Site Policy，经仓库既有 `scramble_source_layout.json` 引用。
- **OpenStreetMap API v0.6**：`way/136691386`、`way/116806281`、`way/60739635`、`way/904652357` 及周边出入口/POI 节点，ODbL 1.0。
- **公开新闻与设施规格（仅摘录尺寸/年份/位置事实，未嵌入任何照片）**：Wikipedia `ja:QFRONT`、シブヤ経済新聞（`headline/15422`、`headline/18930`）、メディアレーダー（2026-09-15）、看板経営（2018-12-24）、東急電鉄/ロクシタン PR TIMES、賃貸事務所ドットコム、VENUE LINK。
