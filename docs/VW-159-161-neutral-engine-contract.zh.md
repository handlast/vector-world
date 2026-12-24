# 向量世界 · 独立前端构件输入合同（无美术绑定）

先独立设计，不指定任何建筑风格、色彩、比例或构图。设计稿与引擎可表达数据分开交付；不能表达的部分保留为设计意图，标记 WAIT_INPUT，不要擅自削减细节或填成方块。

**数据合同**

- 米制，右手坐标 Y 向上、XZ 平面。每栋元素分配稳定的 bldg_id、member_id、source_id；保留原角色/颜色/材质声明，不因开关状态重排未变化的格点。
- VW-161 输入顶层：schema_version:"vw-design-import/1"、units:"m"、coord_frame:"y_up_rhs"、bldg_id、cell_size_m、zero_center_m（可选三维格心原点，默认0）、members。每项包含 member_id/source_id/role/shape/material/origin_m/size_m；可选 turns/mirror/wall/door/surface_name/color。不支持的字段不可藏在其他编译字段里。
- origin_m 是旋转后最小占据格点的**世界中心**；size_m 是旋转前的局部长宽高。90°整数 turns 按 XYZ 顺序、布尔镜像。不要另叠未经应用的建筑旋转坐标框架。可选择精确 VEC1 单元尺寸 byte×6/255m，byte∈[1,255]；所有单元同一网格，本预检对尺寸/中心量化使用≤1µm误差上限。现有房间接口另固定 0.4m（字节17）。
- 形状由现有编译器直接表达：beam/panel（非立方长方体）、angle/brace/wedge/frame。brace/wedge 的斜面是离散台阶，不承诺平滑多边形；frame 真实空口，门用 door=true 去下槛，窗用 false 保留下槛，开口方向须保持 +Y。任意曲面、多边形、精细异向薄片和移动门扇需另外保留，不得伪称 VEC1 支持。声明开口与其他占据格不能冲突；封闭/有玻璃开口另行明确，不称可通行。
- material 必须为 bonded 基本类别 glass/steel/concrete/brick；它不是美术材质。另保留实际 surface_name（surface_catalog 非保留名称，127号保留）与可选 24bit RGB 原始元数据。此门禁不验证光照、物理材质、支撑或美术效果。VW-159 目录的语义标签并非实际材质编号。
- 单次格点编译上限 32,768。旧 bonded arcade 上限 48成员/128连接/512格，不能当作所有场景上限。真实当前 Ward 初始化 91,999/92,000槽（仅1空余）；无已验证任意新建筑 owner 注册入口，现有 room profile 只能绑定已有真实 owner。不要挤掉原有建筑、家具或支撑。估算封包不是实际游戏流量。

**交付与验收**

1. 分开提交原始设计、上述 JSON 和不支持项，保持同一稳定 ID；保存模型原预期外表面、开口尺寸，以及实际导出格点和实际碰撞范围。
2. python tools/VW-159-structure-catalog/test_VW-159_structure_catalog.py --report ：构件类别与精确量化诊断。OFFLINE_EXACT 仅为独立尺寸/量化级别，不等于已摆放成功。
3. python tools/VW-161-design-import-preflight.py design.json ：精确位置/形状、实际格点与材质身份、重复/重叠、真实 frame 空口、旧 prefab 预算；OFFLINE_GEOMETRY_PASS 不是可提交实战。--geometry-only-report 仅报告旧 prefab 超量的离线诊断，不能解除真实预算。运行测试 python tests/test_VW-161_design_import_preflight.py。
4. 实战接入另验 /playtest 或 ArenaBridge 的真实 owner、VEC1、角色进入/返回/关门阻挡、碰撞、破坏和卸载复访。未完成就明确 WAIT_INPUT。保留独立设计，不以已有美术参考作为验收答案。
