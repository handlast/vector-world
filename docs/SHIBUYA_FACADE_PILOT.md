# 涩谷站前四角立面样板：继续工作从这里开始

**意图**：在既有真实城市底图上试做沿街立面，不扩大本轮成「全城体素化」。源轮廓和高度负责像实景，屋顶、檐口、店面和窗格按美术模板表达，近景确需通行或打碎的构件下一阶段才接权威几何。

## 运行与验收

在仓库根目录运行 `python -m http.server 8765 --directory web`，打开
`http://127.0.0.1:8765/previews/shibuya-scramble/`。四个视角均为静态观察相机；在街区斜视或街面近看点「立面：开／关」，可用同一镜头比较相同几何的白模和上材质版。
柏油、斑马线和人行道始终保留，立面开关只改变入选楼栋的材质。「实体路缘」单独切换 25 段路缘样板和旧平面。10 个横道端点坡口保持低位；高差是设计值，非测绘。「路面近看」下可切换路面凹凸；两边位置、横道宽度及所有表面顶点一致。该网页不连接游戏服务器，无碰撞、实战、可破坏窗户或室内。不要把美术模板误称为业务用途或官方楼层数。

## 文件路径就是上下文

| 职责 | 路径 |
| --- | --- |
| 数据来源、许可、坐标、再生成 | [SHIBUYA_SCRAMBLE_SURVEY.md](SHIBUYA_SCRAMBLE_SURVEY.md)、[build_scramble_layout.py](../scripts/tokyo_survey/build_scramble_layout.py) |
| 来源底图（脚本生成，勿手改） | [scramble_source_layout.json](../web/previews/shibuya-scramble/scramble_source_layout.json) |
| 四处样板的 ID → 模板、楼层节奏与材质 ID | [facade_profiles.js](../web/previews/shibuya-scramble/facades/facade_profiles.js) |
| 转角光照数据（不改楼壳顶点） | [facade_corner_normals.js](../web/previews/shibuya-scramble/facades/facade_corner_normals.js) |
| 窗格、檐口、首层店面、材质粗糙度 | [facade_shader_material.js](../web/previews/shibuya-scramble/facades/facade_shader_material.js) |
| 渲染启停、相机、地面和建筑外壳 | [shibuya_scramble_preview.js](../web/previews/shibuya-scramble/shibuya_scramble_preview.js) |
| 路面沥青、石板、白漆的法线凹凸 | [road_surface_relief_material.js](../web/previews/shibuya-scramble/surfaces/road_surface_relief_material.js) |
| 路缘与设施源资料、许可证、ID | [street-fixtures/README.md](../data/city-surveys/shibuya-scramble/street-fixtures/README.md) |
| 路缘/坡道唯一生成入口 | [build_scramble_curb_preview.py](../scripts/tokyo_survey/build_scramble_curb_preview.py) |
| 数据与规则单测 | [shibuya_facade_profiles.test.mjs](../web/tests/shibuya_facade_profiles.test.mjs)、[转角几何回归](../web/tests/shibuya_facade_corner_normals.test.mjs) |

分清三层后再扩展：**来源数据**存使用权和尺寸，不存美术推断；**地区模板**组织素材而不是给整区贴同一张脸；**实战激活**决定窗能否打碎或穿过，仍要另接和验收。新文件或目录用「位置＋对象＋职责」命名，避免 `new-final-v3` 一类不能说明意图的名字。

## 已做和下一步

- 四种人工映射：媒体商业楼、玻璃楼、街边商业楼、站区长立面。沿用现有 1024 材质表的 PBR 槽位；窗格、首层、檐口是程序化表现，不是测绘图。白模开关不改轮廓、位置、几何或高度。
- 转角光照在每个立面边缘的局部范围过渡，窗口坐标仍使用真实墙面朝向。不要用全楼平滑顶点来掩盖街角，也不要为了视觉倒角更改碰撞外壳。
- 路面复用 32（沥青）、35（石板）、34（标线）槽位，按世界米制 XZ 采样并随像素覆盖范围淡出细节。高度只用于着色法线，不产生真实位移、台阶或碰撞；不要把视觉凹凸塞进导航或碰撞数据。
- 路缘预览由原标注单独烘焙：运行 `python scripts/tokyo_survey/build_scramble_curb_preview.py`（Shapely 2.1+），不要手改生成的 `street_curb_preview_geometry.json`。相邻车道和原有建筑不变；设施标注均不做碰撞。
- 当前来源键用发行期与投影中心度量值，不依赖数组序号；有跨边界裁出的多个代理部件，共用一个键。后续接全量数据优先用原始 GML ID，更换发行版要做 ID 迁移，不能用此坐标键假定永久身份。
- 先给实地数据有明确身份的建筑手工绑定；没有的用幅宽、进深、高度和临街面选候选模板，稳定哈希只在候选里面做美术变化。完成临街入口、首层排布、路沿和设施的同机位验收后，再推进正式场景碰撞及局部可破坏模板。不得把此对照整页当可玩地图。
