# H11｜旧ABC屋顶和当前真实账本/墙高衔接的边界（04:20 北京时间）
当前可玩真实精确树754fd43538a82a850921c900cc053cf67258cbfd，产品main c24d267347167d932f0bc8b84139ff7ddfd53852 未动。只读旧[ABC原正向补丁](https://github.com/handlast/vector-world/blob/a0f48e31fb5c84320e33ef7245248b0691fb2915/review/creative-abc-closure-1/CREATIVE-ABC-CLOSURE-1.forward.patch)中的新增文件，提取后 git hash-object 核对 roof_generator.mjs ea13bf96f65cc5640abb8f9a233df8ede59921c7、connection_advisor.mjs 6bf1f49e89fb135182dc2ff1a5b06a6b445461bc，分别匹配原patch的短SHA。其余模块使用当前754fd真实代码。旧模块并不是现有UI已接入口，且本次不是再跑旧旋转/檐口反例。
## 实际几何证据
四块真实当前ManualPartTransactionPort墙，4×3m矩形、.2m厚、2.4m高、地面.18m。唯一变化南墙降低0/.4/.84/.86m。旧真实detectClosedWallLoops能识别前三个循环且eaveY固定2.58m，最后.86m拒WALL_TOP_ELEVATION_MISMATCH。旧buildRoofSpecFromLoop直接交当前board.previewCreateBatch三次均真拒UNKNOWN_FIELD:roof。这是源模型迁移边界，不是现有平面创作的玩家bug。
为区分轮廓与实体贴合，后续在隔离探针内仅为诊断构造带旧roof元数据的parent（没有提交，也不视为当前支持），由旧deriveRoofParts和当前真实bakeSector编译平屋顶12tri；现有四墙真实bakeCreativeParts 48tri。对每个墙中点从下向上取屋底、从上向下取墙顶：0m平齐四点全0；南墙降.4/.84分别测得真实.4/.84m屋墙间隙，其余三面均0；.86m无loop不再伪造屋顶。每笔原账本均保持版本、historyHead、4条记录不变。该间隙可以是玩家需要的通风窗/亭子效果，不能假设为普遍禁止，也不证明结构安全。实际当前浏览器、屋顶 UI、所有斜屋顶及原生设备仍WAIT。
## 原 H11 VW-473/474/477/479/480/176；H12 VW-637/638 与 H14 VW-636/569/612
先区分平面封闭轮廓与真实接合确认；生成建议显示实际屋墙间隙/所用源和接触边。玩家选择“保留现有墙高/自由屋顶”则保现有开口；选择“墙顶随屋顶”才生成可预览可确认的局部填充或裁切/有效关系。不能直接把墙全拉到最高檐口，不得偷偷封门窗、把木栏/砖布/玻璃架填实，不用2D闭环替代真实多层宿主、不能另造第二本事务账本。独立验证真实支持数据与关系/身份、旧墙不丢材质/饰面/厚度、父源移动、自动跟随关闭、错误关系/异层/空隙、修改/取消/撤销/保存复开与实际可拾取；旧矩形和L形旋转/檐口失败按原门禁保留。当前源显式拒roof字段，不能偷偷绕过源验证在renderer外挂旧派生屋顶；统一方案必须经既有真实源事务和预算合同验收，缺三维几何支持如实WAIT，不另领、不增编号。
- [Autodesk Revit 2025 Attach Walls to Other Elements](https://help.autodesk.com/cloudhelp/2025/ENU/Revit-ArchDesign/files/GUID-ED60CE62-B955-45E9-9D7D-00F1552D858C.htm)：明确选择附着/解除附着后才变高度；借鉴可选择的墙顶贴合关系，而非引入BIM或强制玩家。
- [Blender 4.5 LTS Raycast Node](https://docs.blender.org/manual/en/4.5/modeling/geometry_nodes/geometry/sample/raycast.html)：针对真实目标网格输出命中点、法向、距离；借鉴几何采样确认实际接触区域。真实射线抽样不等于完整三维交叠证明。
- 复用原[CGAL 6.2.1 Straight Skeleton](https://doc.cgal.org/latest/Straight_skeleton_2/index.html)轮廓偏移及屋顶剖面，不将2D轮廓本身误作屋墙三维贴合，不迁引擎。
两项官方参考近期README/TODO/批次未命中，CGAL已有，未全库去重不增来源数量。原≥8正/12反、联合≥6正/8反，真消费者/消融、实际GPU/人手另验。
## 复跑
从精确当前checkout按原patch新增文件段把两旧模块放入隔离目录tools/creative_corner（核上述blob），其余相对import指向真实当前checkout的web/research/manual_tilt.mjs/placement_suggestion.mjs，放入probe.mjs；从精确checkout运行 node --import <既有three模块hook> <隔离目录>/probe.mjs。result.json是实际读回。当前玩家候选不改，旧屋顶适配器不晋升。
