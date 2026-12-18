# 涩谷／新宿混凝土材料证据归档

[材料证据表（CSV）](shibuya_shinjuku_concrete_material_evidence_table.csv) 是收到的原始附件，按字节归档。此页是使用说明，不是原调查报告。资料仅供地图设计核对，本目录不被引擎读取，不改战斗判定、穿透额度、建筑承重或材质参数。

- **当前 `shibuya_scramble` 样板：不新增高强混凝土覆盖。** 表内 6 条涵盖 5 个单列的来源键和 1 条聚合备注，不代表 6 栋楼。QFRONT 的结构形式有出处，混凝土强度仍未知；其他未知项保留默认分档。零覆盖表示无足够证据，并非证明街区实际没有高强混凝土。
- **未来实景扩区：只映射有证据的构件。** [涩谷樱丘 SHIBUYA Side](https://anuht.or.jp/pages/81?detail=1&b_id=2466&r_id=278) 与 [东急歌舞伎町塔](https://anuht.or.jp/pages/81?detail=1&b_id=2466&r_id=283) 资料对应地上 CFT 柱的填充混凝土；[新宿东宝大楼](https://anuht.or.jp/pages/216?detail=1&b_id=140&r_id=1) 对应资料明确提到的低层 CFT 柱；[西新宿塔 60](https://www.nikkenren.com/publication/pdf/281/seisansei_jireisyu_2017.pdf#page=46) 记的是柱的最大设计强度。不得把数值外推至整栋、幕墙或邻楼，不将日本 Fc 自动换算为国内 C 等级。
- **身份匹配：** CSV 的 `source_key_or_gml_id` 是证据备注，不始终是机器键；可包含聚合描述、未知标记或其他地图分支的候选 ID。当前样板的 5 个单列键已与 [白模布局](../../web/previews/shibuya-scramble/scramble_source_layout.json) 核对。站前楼和西村／大盛堂的键各对应两个部件；应按版本化的部件身份核实，不能把证据复制给同键副块。全区 ID 仍须对照对应版本，`shinjuku_ruins` 是程序化地图，不继承现实新宿的建筑材料。
- **证据边界：** 白模只用于定位轮廓和高度，不用于推断材料。必须先核对 `map_scope`、建筑身份、构件类别及原始出处，再决定是否启用任何游戏档位。`recommended_game_material_tier` 是建议，不是现有运行时注册名。
