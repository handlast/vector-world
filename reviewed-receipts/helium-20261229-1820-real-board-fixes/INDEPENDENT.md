# 18:20 独立复核｜1803四补丁（LIMITED_PREP / REVISE）

收件 UTC 2026-12-29 10:16:00.252，已授权来源邮箱认证一致。原件 5/5 字节、4/4 SHA256、总38193B。从真实累计 604d1054fa2711cc04cab4eb7b7995c13bf66b53 在隔离副本逐个 git apply --index，联合树 ec2ddcfa9c07697f48ce0735a590c6fad0acaa2c，逐个逆向 index 精确回原树。Node24 + 真实Three loader，九测试文件126/126 PASS（test.tap）。产品main未动。

实际 probe.mjs 直接执行 ManualPartTransactionPort → bakeCreativeParts：
- G04：四种实际采样2/9/81/161均175子件、2100三角、x[0,8]；回走[0,0]→[8,0]→[1,0]保留远端。PASS 有限真实前置。
- G05：默认真实hostScope正常，已有980+新增245拒，revision4原样、零写入。仍REVISE：L两段提交revision=2，真实全局board.undo()仅撤后段，留下1件。更严重：在L后建立无关木件，再调用undoLastStroke()却错误删除无关木件和第二段、保留第一段，仍宣称STROKE_UNDONE；重建controller再次拖绘复用drag_1_s0报DUPLICATE_INSTANCE_ID。不得把循环调用undo视为真正原子组提交。
- M01/M08：真实shader宏法线Ng量化已写入源码，未接玩家UI，未实际重渲；仅候选前置。
- J01：四格有实际数值计算，但预算off分支仍字面880，cel/filter在CPU辅助函数上运算，未真实禁用各功能直达最终浏览器，不能当作真消融。
- 18:08 已启动同一Astra High Standard，当前另一路实现真实批事务与UI，不盲合本组代码、不重复领任务，等该候选独验。用户18:10明确日系温暖手绘画风，必须同时验肉眼视觉和实际开关，不能以像素变化代替美术。无main合入。

成熟参考：沿既有Godot UndoRedo #132–134；新增 [Qt QUndoStack](https://doc.qt.io/qt-6/qundostack.html) 的单一宏命令历史项、[SQLite原子提交](https://www.sqlite.org/atomiccommit.html) 的全有或全无概念、[Unity Undo.CollapseUndoOperations](https://docs.unity3d.com/ScriptReference/Undo.CollapseUndoOperations.html) 的交互结束合为单撤。只借事务与撤销设计原则，不引库、不改引擎架构。沿现有G05/J01与636/633/613实际入口：单board历史项、单revision增量、预检和一次提交、失败全状态不变、普通undo撤整个stroke、后一无关编辑只撤本身、重启控制器/恢复存档ID不冲突。本批不可直接作为工具推广。
