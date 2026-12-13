# 涩谷站前十字路口街道设施标注

本目录仅存放米制街道设施标注数据、叠加俯视图与来源说明，**不修改引擎、Shader、碰撞、破坏逻辑或正式地图**。

## 1. 坐标与范围规则

- **基线**：`dot/shibuya-facade-pilot` @ `f55e2df`
- **底图**：`web/previews/shibuya-scramble/scramble_source_layout.json`（不改道路与楼体轮廓）
- **投影与原点**：沿用底图 WGS84 局部切平面投影，锚点 `[139.70055, 35.6595]`，`1 单位 = 1 米`，`+X 东`、`−Z 北`
- **有效范围**：`bounds = [-76, -72, 79, 76]`（全部记录均严格落在范围内）

## 2. 公开资料来源与许可

| 来源 | 链接 | 资料时间 | 许可 | 用途 |
| --- | --- | --- | --- | --- |
| 国土交通省 Project PLATEAU（涩谷） | https://docs.plateauview.mlit.go.jp/datasets/3d-tiles/ | 2025 年度 | CC BY 4.0 / MLIT PLATEAU Site Policy | 道路、人行道转角边界与建筑底图 |
| 国土地理院・地理院地図（全国最新写真） | https://maps.gsi.go.jp/development/ichiran.html | 拍摄日期未标明 | 国土地理院コンテンツ利用規約 | 底图五条横道十个落点参考（仅引用底图坐标，不提交原图） |
| OpenStreetMap API v0.6 | https://www.openstreetmap.org/ | 2020-10-14 至 2026-10-15（逐条标注） | ODbL 1.0 (© OpenStreetMap contributors) | 过街坡道/齐平口、盲道、信号控制点、阻车柱/金属护栏、树干与临街出入口 |

> 注：未提交任何原始航拍、街景截图或许可不清的数据；航拍与开放数据无法读取实测高差时，`height_m` 统一填 `null`。

## 3. 标注数量统计

| 文件 | 类别 | 数量 | 置信度分布 |
| --- | --- | --- | --- |
| `curb_segments.json` | 过街坡道 (`curb_ramp`) | 9 | 已核实 3 / 近似 6 |
| `curb_segments.json` | 齐平入口/过渡 (`flush_entry`) | 3 | 已核实 1 / 近似 2 |
| `curb_segments.json` | 正常路坎 (`normal_curb`) | 13 | 已核实 1 / 近似 12 |
| `street_fixtures.json` | 信号灯道路控制点 (`traffic_signal_pole`) | 4 | 近似 4（精确人行道杆位待确认） |
| `street_fixtures.json` | 阻车柱/金属护栏段 (`guardrail_segment`) | 2 | 已核实 2 |
| `street_fixtures.json` | 树干 (`tree_trunk`) | 11 | 近似 11（2020–2021 年数据） |
| `street_fixtures.json` | 临街地铁/站口/店面入口 (`storefront_entrance`) | 10 | 已核实 8 / 近似 2 |
| `street_fixtures.json` | 待确认汇总 (`needs_verification`) | 6 项 | 待确认 6 |

五条人行横道 **10 个落点**全部已有独立坡道/齐平记录：`CURB-CW0-NW (C01)`、`CURB-CW0-SE (C22)`、`CURB-CW1-W (C03)`、`CURB-CW1-E (C10)`、`CURB-CW2-N (C12)`、`CURB-CW2-S (C24)`、`CURB-CW3-W (C17)`、`CURB-CW3-E (C20)`、`CURB-CW4-N (C06)`、`CURB-CW4-S (C15)`，无高路坎挡道。

## 4. 待确认项（严禁臆测补齐）

1. **`PENDING-SIG-POLES-4CORNERS`**：四角人行道信号灯杆与行人灯柱的精确基座 `[x, z]`（OSM 仅含车道进口节点，航拍受阴影/树冠遮挡）。
2. **`PENDING-GRD-NE-SW-SE`**：东北角、西南角及八公广场北缘白色行人护栏的精确起止线段（公开矢量缺失且航拍遮挡）。
3. **`PENDING-CURB-HEIGHTS`**：全部 25 段路缘/坡道的实测高度（目前一律填 `null`）。
4. **`PENDING-TACTILE-CW1-CW2`**：北侧横道与东侧横道南端的盲道标注在 OSM 不同节点间存在年份冲突（`tactile_paving=no` vs `yes`）。
5. **`PENDING-TREES-HACHIKO-2026`**：八公广场与公园通 11 棵树干为 2020–2021 年记录，涩谷站前施工改造后需复核现状。
6. **`PENDING-STOREFRONT-DOOR-SEGMENTS`**：四角立面试点楼栋首层临街玻璃门洞的精确起止线段与门槛。

## 5. 现有材质复用对应表（不新增材质）

全部复用 `engine/shibuya_materials_128.py`（0..127 槽位）已有材质：

| 物件类别 | 复用材质槽位 ID | 现有材质名 | 说明 |
| --- | --- | --- | --- |
| 路缘 / 坡道缘石 | `38`（备选 `36`） | `dark_curb` / `granite_ashlar` | 深色缘石与花岗岩路缘 |
| 过街盲道砖 | `72` | `tactile_yellow_tile` | 过街坡道与地铁口黄色盲道 |
| 人行道 / 广场石板 | `35`、`39` | `sidewalk_paver`、`plaza_stone` | 常规人行道与八公广场铺装 |
| 护栏 / 钢杆 / 门框 | `83`、`24`、`26` | `white_guardrail`、`structural_steel`、`lamp_gantry` | 涩谷白色行人护栏、钢构、灯杆悬臂 |
| 临街玻璃 / 店面照明 | `8`、`9`、`12`、`23` | `curtain_glass_a`、`curtain_glass_b`、`subway_glass`、`lit_storefront` | 商铺橱窗、地铁口玻璃与内透门头 |
| 信号灯头 | `20` | `traffic_signal` | 自发光信号灯头（杆身配 `26 lamp_gantry`） |
| 树干 | `59` | `tree_trunk` | 行道树与广场树干 |
| 树冠叶片 | `56`（季节备选 `57`/`58`） | `foliage_deep`（`foliage_sakura`/`foliage_autumn`） | 常绿与季节树叶 |

## 6. 数据再利用与预览边界

此目录是与游戏代码分离的地理数据包。包含 © OpenStreetMap contributors 的派生标注，按 [OpenStreetMap 版权及 ODbL 说明](https://www.openstreetmap.org/copyright) 和 [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/) 提供；修改包括米制重投影、筛选、类型整理及路口底图上近似描线。PLATEAU 和国土地理院资料继续按上面的各自条款署名。本说明不改变仓库其他文件的许可。

渲染验收只用 25 段路缘的平面位置与类型，源记录中无实测高差。样板使用 0.11 米台面和 1.8 米坡面作为美术设计值，保留 10 个横道落点齐平；生成几何不参加玩家碰撞或导航。27 条设施和 6 条待确认保留在数据包，尚未实例化。车道信号控制点不是灯杆坐标，旧树位不是现状证明，已核实入口点也不是可通行门洞。
