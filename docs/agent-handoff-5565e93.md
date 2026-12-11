# 向量世界中断恢复交接

> 历史交接。此文记录旧五条悟 VRM 原型时期；测试分支已改用体素骨骼，旧源文件和自动加载不再属于当前入口。

> 本文件是跨会话、跨 Agent 的仓库级交接入口。开始工作前，先核对 `git rev-parse HEAD`、`git status --short --branch`、`git ls-remote --heads origin codex/vectorfix5-wip`，再读本文件。代码和 Git 的当前事实优先于本文中的历史快照；发现差异时，先更新本文，再继续。

## 0. 一页状态

- 恢复日期：2026-12-11。
- 历史基线：分支 `codex/vectorfix5-wip`，提交 `5565e9376da6e4db05815dd2f385abe94a195bb2`。
- 恢复时实际状态：分支与 HEAD 均仍为 `codex/vectorfix5-wip` / `5565e93`；工作树干净；远端同名分支指向同一提交。
- 当前里程碑：M4 进行中；M1/M2 已通过自动键盘验收、待用户亲手确认，M3 技术链已打通、待用户审美与手感确认。世界斩首碰和独立前后双靶球半径穿洞已接通，茈完整墙体洞口和 M5–M6 仍待推进。
- 当前玩家能力：`Shift` 在玩家视角发起踏空/走壁，按住且保持移动会按服务端冷却连续重试；每次重试仍重新检查实际墙面、头顶空间和支撑。玩家视角完整墙跑、固定侧视、墙洞失足与“上楼→四连击→跨街撞墙”均已保存。
- 当前运行入口：从仓库根目录执行 `D:\Python\Python312\python.exe engine\web_bridge.py --port 8799 --no-auto-shutdown`。验收端口固定为 `8799`，`8765` 已停用。
- 恢复时运行状态：`8799` 没有监听。历史日志里曾出现 `python -m engine.web_bridge` 导入失败；这是启动路径错误，不能当作战斗故障。重新启动时必须记录实际命令、工作目录、端口和新错误。
- 当前阻塞：A/D 只剩用户亲手操作验收；B 只剩审美取舍与第一人称手感确认；M4 的独立前后双靶已通过，但茈完整墙体洞口、世界斩两侧错位完整逐帧和用户亲手施法仍未完成。C 已有多组正常键盘与固定侧视回放，但最终 1×/10× 对照尚未完成。
- 下一负责人：主 Agent，单代理继续 M4 的茈固定侧视洞口证据，随后进入 M5；M3 美术反馈不阻塞技术验证。

工单状态只允许使用：`待做`、`进行中`、`待验收`、`已验证`、`受阻`。创建文件、进程启动或 HTTP 200 均不等于行为已验证。

### 0.1 当前执行快照（2026-12-11）

- 执行方式：本轮全程由当前主会话单代理串行执行。禁止创建、恢复、唤醒或委派子代理；下文 A/B/C 与并行说明只作为历史工作范围保留。
- 旧任务状态：`first_punch_combat`、`gojo_character_sample`、`first_punch_replay` 均在启动后被 provider 以 `invalid_request_error` 拒绝，未执行工具、未形成独立工作树或输出。短恢复调用返回 `live agent path not found`；不再重试，主代理从仓库现状接手。
- 仓库现场：分支 `codex/vectorfix5-wip`；M1 实现 `62e3d6c`，M1 交接 `d3418de`，M2 实现 `84d5994`，M2 交接 `88e8312`，M3 技术实现 `fee73b1`，M4 坐标/径向物理第一批 `b76fca3`，M4 世界斩平面首碰与旧墙体兼容 `93cf1d2`，M4 独立双靶穿洞 `7c4406b`；远端同名分支仍停在 `183aa37`。
- 服务现场：PID `15228`，工作目录为仓库根，命令 `D:\Python\Python312\python.exe engine\web_bridge.py --port 8799 --no-auto-shutdown`，HTTP 200；8765 不使用。当前日志为 `tmp/first-punch/arena-8799-20261211-m4-duplex-final.*.log`；更早日志保留不覆盖。浏览器上下文关闭时服务端会记录 `ConnectionResetError WinError 10054`，对应用户页面主动断开；采集页面 `errors=[]`。
- 阶段 0 基线：`tmp/first-punch/baseline-183aa37-r5/`。包含玩家视角/宽侧视截图、同一 WebSocket 战局的 mixed-view WebM 和 `baseline-183aa37-r5.json`。
- 基线输入证据：正常第一视角按四次 `J`，服务端 ack 顺序为 `combo_jab / combo_hook / combo_kick / combo_launch`。
- 基线行为结论：第四拳能扣血并播放 `combo_launch`，但当前 `player_attack` 没有写入持续 `knockback_vel`，因此没有可归因于第四拳的跨街飞行和首次身体撞墙破口；不能标记 A。
- 基线性能：1280×720、1×、Microsoft Edge、NVIDIA RTX 3060 Laptop、ANGLE D3D11；真实 rAF 180 帧中位 `4.2 ms`、p95 `4.3 ms`、p99 `54.2 ms`、max `83.3 ms`，环境向量实例 `19179`。这是本轮本机基线，不外推为目标硬件验收。
- 已知验收工具问题：本版本的 `fixed` 相机模式会保留切换前的第一人称姿态；基线暂时使用 cinematic 宽侧视。实现第一拳同一事件的双机位前需补固定侧视落位。
- A 状态：`待验收`。玩家入口、第四拳持续击飞、连续首碰、破口与挥空负例均已接通；下一步只等用户在新宿正常对局中亲手按同一路线复现。

### 0.2 阶段 1：新宿第一拳（2026-12-11）

- 状态：`待验收`。物理、负例和受控浏览器回放已通过；仍需要用户在正常 AI 对战入口亲手改向复现，之后才能改为 `已验证`。
- 当前服务：PID `4412`；端口 `8799`，工作目录为仓库根，启动日志在 `tmp/first-punch/arena-8799-20261211-m1g.*.log`。当前入口为 `D:\Python\Python312\python.exe engine\web_bridge.py --port 8799 --no-auto-shutdown`。
- 玩家入口修复：`engine/web_bridge.py` 的 `player_attack` 现在要求/消费第一视角 yaw，命中锥为 55°，12 米内允许自动接近，超过可达范围不再跨场拉人；真正接触后才调用 `melee_combos.execute_melee_attack()`。
- 连招修复：被动黑闪只允许在重击段触发，不再由第一/二/三段提前击飞；第四段写入 `HEAVY_LAUNCH_SPEED=104.0`，沿玩家 yaw 方向进入 `_step_knockback_and_wall_slam()`。
- 撞墙修复：高速路径用连续结构扫掠，首碰只接受高大存活建筑；路灯等小物件不会截停或伪装成破墙。接触点由身体最后自由位置加半径计算，首碰后才破坏，若无材料被移除则停下而不穿透。
- 行为隔离：受击/击飞中的双方跳过反重叠分离和 AI 决策，避免第四拳前被推开、飞行中被临近建筑偏转。回放夹具 `set_replay_dummy` 会同时冻结双方 AI 与战斗控制器，只用于确定性物理验收。
- 相机修复：`fixed` 模式现在主动落位为高于新宿楼群的固定宽侧视；此前会保留第一人称姿态。`__ANIME_ARENA__.setPlayerView(yaw, pitch)` 仅作为回放/验收输入接口。
- 受控浏览器证据：
  - 朝墙：`tmp/first-punch/m1-final-wall/`。起点 `[-1.361,0,-9.047]`，出拳方向约 `[0.821,-0.571]`，首碰 `[43.961,3.2,-45.891]`，命中建筑中心 `[56,-56]`，破坏 `24` 个向量，跨过路口 `(0,-20)`，最终约 `59.94m`，HP `1850→1643`。
  - 朝空街：`tmp/first-punch/m1-final-open/`。起点 `[-1.197,0,-8.769]`，向 `+X` 飞行 `73.27m`，跨过路口 `(18,-4)`，无墙、无首碰，落点 `[72.073,0,-8.769]`。
  - 挥空：`tmp/first-punch/m1-final-miss/`。服务端返回 `miss`；目标保持 `1850 HP`，位置 `[-1.728,0,-7.403]`，无击飞、无破口。
- 三组均已保存玩家视角、固定侧视、WebM 和 JSON；`errors=[]`。脚本入口为 `python tools/capture_first_punch.py --scenario wall|open|miss --replay-dummy`。
- 针对性回归：M1 实现提交 `62e3d6c` 上，`test_first_punch.py` 4/4；`test_web_bridge.py` 13/13；`test_boss_ai.py` 10/10（合计 27/27）；前端 `node --check web/anime_arena.js`、`py_compile` 与 `git diff --check` 通过。
- 全量回归现状：`unittest discover -s engine -p "test_*.py"` 共 347 项，失败 55、错误 112；代表性问题包括 `_bonded_assemblies` 缺失、`hud_chants` 序列化缺失、`_start_game(scene_path=...)` 接口过期、`compile_attack_spec` 导入失败等。`node --test web/tests/*.test.mjs` 为 67 pass / 17 fail，集中在域美术、手部/斩击和 VEC1 上传。它们不能作为本轮修复的回归，但在后续阶段仍是未完成项。
- 下一步：进入阶段 2，在同一新宿场景把地面加速、立面踏步、楼沿翻越和屋顶支撑接到玩家移动入口。

### 0.3 阶段 2：跑墙、楼沿与 M1 串联（2026-12-11）

- 状态：`待验收`。自动浏览器中的正常玩家键鼠路径已通过；仍需用户亲手用 `WASD + Shift` 完成一次上楼，并在同一局继续出拳。
- 输入接线：玩家第一视角 `Shift` 调用 `player_traverse`，`Space` 保持瞬步；按住 Shift 且保持移动时，前端每 1.1 秒重发同一公共输入。服务端在每次重发前检查冷却、墙面采购、脚尖支撑和头顶净空。
- 连续支撑：每个垂直 tick 重新查询当前轴向的两层活动立面；墙面被打掉后立即结束 powered ascent、清除水平 drive 并进入重力。接近屋顶时先查询真实屋面支撑，脚掌有限半径可跨过子体素接缝；只有确实存在高于街面的屋顶才执行越沿，否则判定 `support_lost`。
- 支撑同源：`WorldCollision.support_height()` 现在优先读取活动道路/屋顶向量与已沉降碎块，脚底高度和碰撞查询使用同一批位置、激活位和脚印半径；地沟负高度也保留。
- 正常玩家完整墙：`tmp/first-punch/m2-final-full-player-r2/`。从街面走到 `(56.35,0.481,17.164)`，八次 ack、峰值 `61.835m`，屋顶落点 `(57.911,61.835,13.782)`，`landed=roof`，页面错误为空。
- 固定侧视完整墙：`tmp/first-punch/m2-final-full-fixed-r2/`。同一物理路径峰值 `61.835m`，屋顶落点 `(57.762,61.835,17.125)`；含 before/mid/final 截图与 WebM。
- 打洞失足（玩家）：`tmp/first-punch/m2-final-gap-player-r4/`。跑动中通过真实 `scene_destruction` 清除 `4` 个立面向量，峰值停在 `24.989m`，最终回到街面 `y=0.541`。
- 打洞失足（固定侧视）：`tmp/first-punch/m2-final-gap-fixed-r2/`。清除 `8` 个立面向量，`landed=support_lost`，最终回到 `y=0.481`；截图可直接看到同一立面的真实缺口。
- M1 串联：`tmp/first-punch/m2-chain-player-final/`。同一正常键盘 WebM 连续完成上楼、下墙、接近、`J×4`。`combo_jab → combo_hook → combo_kick → combo_launch` 全部 ack；第四段方向 `[-0.805,-0.593]`，跨过路口 `(0,-20)`，首碰 `[-44.637,3.681,-44.701]`，破坏 `23` 个向量，落地 `[-46.236,-3.719,-45.878]`，距离 `59.991m`。该次自然触发了黑闪，所以第四段伤害为 `145`、速度高于无黑闪基线；最终待验收仍以用户实际局为准。
- 性能样本：1280×720、1×、Microsoft Edge/ANGLE 下，完整墙三轮样本 p95 约 `4.3ms`，最慢样本 `4.3–8.3ms`；只作为本机原型测量，不是目标硬件验收。
- 针对性回归：`test_player_wall_run.py` 4/4、`test_web_foot_contact.py` 3/3，并与 M1/桥接/Boss 回归合计 34/34；Python 编译、两份前端 `node --check` 通过。
- 复现入口：`python tools/capture_wall_run.py --out-dir tmp/first-punch/m2-replay --scenario chain --view player`。`full` 为完整墙，`gap` 为跑动中打洞，`fixed` 为固定侧视；`set_replay_dummy` 和 `destroy_replay_facade` 只冻结 AI/构造可重复破坏条件，移动与四段输入走真实 `player_control/player_traverse/player_attack`。
- 剩余问题：玩家第一视角贴墙时镜头多数画面被天空占据，功能可操作，但视觉教学不足；固定侧视能看到角色与立面，后续美术阶段再补镜头构图。用户亲手验收前不改为 `已验证`。

### 0.4 阶段 3：五条角色资产与重拳动作（2026-12-11）

- 状态：`待验收`。技术链已验证，造型、拳型、第一人称遮挡仍待用户审美判断。
- 提交：M3 实现 `fee73b1`；本条记录提交紧随其后。
- 资产：可编辑源文件 `assets/blender/gojo_shinjuku.blend`（956182 bytes）；运行时文件 `web/assets/models/gojo_shinjuku.vrm`；清单 `web/assets/models/gojo_shinjuku.manifest.json`。使用 Blender 4.5.10 LTS 与 VRM Addon 4.10.5 可重复生成，命令为 `blender --background --python tools/create_gojo_blender_asset.py`。
- 骨骼与动作：VRM 1.0，17 根 humanoid 骨骼，1 个 skin；内嵌 `heavy_punch` glTF 动画，0.867 秒、51 条轨道，Blender 接触帧为 12。运行时现有约束继续由 `applyExternalPose()` 的程序化骨骼阶段驱动，内嵌片段作为可编辑动作源保留。
- 替换边界：`web/anime_arena.js` 自动请求 `/assets/models/gojo_shinjuku.vrm`，诊断只列出 `externalActorPresets: ["gojo_satoru"]`；宿傩继续使用原资产。第四段 `_actor_pose()` 已从错误的 `%3 -> combo_0` 改为显式 `combo_launch`，未命中时只播放 `combo_0` 挥空姿态，不扣血、不击飞、不破坏。
- 实际入口：新宿正常对局，第一视角按 `J` 四段。命中组在 `tmp/first-punch/m3-final/gojo-runtime-close.json` 中记录 `combo_jab / combo_hook / combo_kick / combo_launch` 四个 ack；拳峰方向自检 `heavyPunchForwardDot=0.4593`，右手相对肩高度 `-1.2111`，页面 `errors=[]`。
- 回放与同机位材料：`tmp/first-punch/m3-final/` 包含正面、侧面、头部三分之四、第四段正面/侧面、第一人称截图和 WebM；`tmp/first-punch/m3-gojo-wall-r2/` 记录同一外部资产下的跨街首碰破墙；`tmp/first-punch/m3-gojo-miss-final/` 记录正常按键挥空，ack 为 `{ok:false, reason:"miss"}`，宿傩 HP 保持 `1850`、击飞速度和破口均为空。
- 分项状态：测试通过（`test_first_punch + test_web_bridge + test_boss_ai` 共 27/27）；资产文件生成成功；8799 服务运行成功；玩家亲手可玩与审美确认尚未完成。
- 复现入口：`python tools/capture_gojo_asset.py --url http://127.0.0.1:8799/ --out-dir tmp/first-punch/m3-replay`。脚本要求自动 VRM、单角色替换、humanoid 和拳峰前向自检同时成立。
- 剩余问题：样板仍明显是技术原型；额鼻下颌、白发束、肩颈、高领、拳峰、脚底蒙皮和侧视剪影需要美术取舍。主动作是向下偏前的重拳，视觉不够接近正式“崩拳”；第一人称仍是独立手部 rig，自身 VRM 会隐藏，遮挡与手势需要用户实机评价。未取得用户审美确认前不改为 `已验证`。

### 0.5 阶段 4：准星、弹道、苍赫与世界斩首碰（2026-12-11）

- 状态：`进行中`。坐标可信度、苍赫基础物理、世界斩真实结构首碰和独立前后双靶球半径穿洞已通过技术回归与自动浏览器输入；茈完整墙体洞口表现和用户亲手验收仍待完成。
- 提交：坐标/径向物理为 `b76fca3`；世界斩平面首碰、碎块支撑兼容与第一人称遮挡修复为 `93cf1d2`；独立双靶与穿洞回归为 `7c4406b`；固定机位/沉降等待证据入口为 `b53a2c1`。
- 实际入口：`http://127.0.0.1:8799/` 切到“技能破坏测试场”，正常数字键 `1` 苍、`2` 赫、`3` 茈；`G` 切到宿傩后数字键 `6` 世界斩。训练场命令链为 `player_control → skill_result → projectile/projectile_events/director.limitless_orbs`。
- 复现路线：`D:\Python\Python312\python.exe engine\web_bridge.py --port 8799 --no-auto-shutdown`；单次页面施法用 `D:\Python\Python312\python.exe tools\capture_skill_aim.py --skill-key 1 --yaw 0 --pitch 0 --grayscale --out-dir <目录>`，四项遥测用 `scripts\profile_training_destruction.py --output <文件>`。
- 坐标契约：`skill_result` 分开返回命令接受、技能生成、锁定对象和投射物 ID；锁定记录 `ray_origin / ray_direction / impact / first_contact / destruction_center / vector_index / vector_center`。投射物事件记录 `origin / aim / contact / destruction_center / destroyed_units / radius / color`；前端标记消费 `destruction_center`，不再用目标中心冒充命中点。
- 四组遥测：证据在 `tmp/first-punch/m4-telemetry-final/`。完整靶 `full.json` 眼位 `[7.972,2.6,84.665]`，射线表面首碰 `z=40.21`，弹体中心首碰 `z=41.7317`，破坏 82 单元；`hole-wide.json` 先移除 10 个前层单元，随后锁定 `z=27.71`，实际弹体在 `z=29.598` 命中后层并破坏 106 单元；`moving.json` 施法前位置 `[7.9718,84.6649]`、发射位置 `[8.047,84.515]`；`miss.json` 外层命令 `ok:true`、`skill_result.ok:false / training_lock_miss`、无投射物且破坏增量 0。
- 首个坐标分歧：射线报告无半径的表面交点；投射物报告带自身半径的扫掠首次实体接触。完整靶两者相差约 `1.52m`，当前解释为表面与球心口径，尚不等于连续碰撞误差。`7c4406b` 另加 `duplex_front / duplex_back` 两个显式独立靶，不再用同一 100m 标准体内的前后层冒充双靶。
- 苍赫物理：`blue_field.py` 已接投射物释放票据、导演 tick、弯折、借势、续咏、`blue_focus` 和状态序列化；`test_blue_field` 6/6 通过。新增 `test_skill_radial_response.py` 2/2：同场心、同半径下近心响应大于边缘、范围外为零；苍吸引、赫排斥同时作用于角色击飞和已拆离碎块。
- 融合与受击：蓝红导演球融合时不再全图扣血；扩散球按三维半径命中一次、只扣一次。`test_limitless_fusion_balance` 5/5 通过。同名角色在咏唱或收招保持期再次施法返回 `cast_busy`；普通角色硬直现在按 tick 递减并恢复 poise。
- 自动页面证据：`tmp/first-punch/m4-blue-gray-r2/` 与 `tmp/first-punch/m4-red-gray-r1/` 各有玩家第一视角、固定侧视、WebM 和 JSON，灰度整段回放、`errors=[]`；苍眼位/射线与锁定表面一致，事件点分别在同一墙体 `z=42.001` 与 `z=41.568`。`tmp/first-punch/m4-purple-r1/` 和 `tmp/first-punch/m4-world-slash-r2/` 记录正常按键生成实体命中。
- 世界斩结构接触：`93cf1d2` 让 `world_cutting_slash` 的已确认结构接触复用 `SweptBlade / PlanarSlashSystem`，不再落到通用球形 `destroy`；首次实体接触写入 `world_slash_events.hit`。直接引擎 `shred_curve` 仍保留精确扫掠语义，旧墙洞、动态碎块与回滚支撑账本已兼容。
- 世界斩页面证据：`tmp/first-punch/m4-world-slash-r6/` 有第一视角、固定侧视、WebM 和 JSON，`errors=[]`。射线表面 `z=40.21`；投射物实际首碰与破坏中心同为 `[7.982,2.6,42.5256]`，实际破坏 `6` 个向量，固定侧视可见首碰处真实墙块脱离。
- 第一人称遮挡：世界斩手势收束到屏幕边缘，双侧手臂在动作期间缩至 `0.72`，准星不再被袖臂覆盖；仍属于技术手势，正式美术需后续同机位确认。
- 独立双靶证据：`tmp/first-punch/m4-duplex-full-r2/` 是完整前靶施法，锁 `building-3`，弹体首碰 `x=16.097`；`tmp/first-punch/m4-duplex-hole-r6/` 在 `duplex_front` 打开三个重叠训练洞口后锁 `building-4`，射线表面 `x=45.998`，实际弹体首碰 `x=44.067`，后靶只破坏 `1` 个命中单元，前靶完整度保留 `0.20`；两组均有玩家视角、固定侧视、特效消退后固定侧视、WebM 和 JSON，`errors=[]`。
- 无限制茈洞口证据：`tmp/first-punch/m4-unlimited-purple-r6/` 用正常页面数字键 `6`、`pitch=0.2` 打中 100m 中质标准体；射线表面 `[-0.011,11.679,40.21]`，弹体首碰 `[-0.011,11.040,43.362]`，移除 `4` 个 6.12m 中质单元。固定侧视、5 秒沉降帧、玩家帧、WebM 和 JSON 已保存，`errors=[]`；技术命中成立，但周围块网格与残骸使洞口可读性仍需美术判断。
- 分项状态：测试通过（合并 80/80 定向 Python，其中 `test_web_wall_passage` 3/3、世界斩专项 1/1、双靶专项 1/1）；文件生成成功；8799 服务运行成功；自动浏览器按键通过；用户亲手可玩未完成。历史 Node 定向组仍为 13/21，通过项与第一人称 rig 旧接口失败分开记录。
- 剩余问题：独立前后双靶与球半径口径已通过；无限制茈已产生 4 单元技术洞口，但灰阶轮廓不够容易辨认；世界斩已可见首碰块脱离，“切面经过和两侧错开”的完整逐帧美术验收仍待补证。正常玩家亲手施法仍未完成。
- 下次继续：从 `b53a2c1` 的可玩服务进入 M5 命中触发、三重散射、追踪与咒词，同时保留 M4 的茈洞口可读性与世界斩两侧错位为美术待确认项；不要在 M4 尚未通过视觉/亲手项时标 `已验证`。

## 1. 材料来源与可信度

本交接综合了以下材料。原文可访问时沿用原意；无法取得原文、只能从代码或摘要恢复的内容标为“根据现有材料重建”。

- 可访问的持久检查点：`tmp/audit-checkpoint-5565e93.md`。这是历史审计与美术验收契约，仍有效，但它位于被 Git 忽略的 `tmp/`，不能替代本文件作为仓库交接入口。
- 可访问的旧会话记录与用户在本轮补发的主提示词：恢复完整工单、第一批 A/B/C 和后续 D–J。
- 当前源码：用于核实入口、责任边界和当前断点；没有把历史测试结果当成今天的新运行结果。
- “根据现有材料重建”：D–J 的负责人名称、交付边界和状态；A/B/C 中旧会话停点之后的部分。

## 2. 运行链与共享热点

当前需要追通的实际链路：

`玩家输入 → 近战命中判定 → 击飞初速度 → boss_ai 逐 tick 推进 → 首次建筑接触 → 破坏/穿透 → 角色落点 → WebSocket 状态 → Three.js 显示`

必读入口与作用：

- `engine/web_bridge.py`：WebSocket 命令、`player_attack`、共享状态和实际运行服务。
- `engine/boss_ai.py`：已有 `_step_knockback_and_wall_slam()`、建筑碰撞、破坏和速度衰减；应复用，不另建第二套物理。
- `engine/melee_combos.py`：连招定义和已有 `combo_launch` 参数；当前普通玩家入口没有完整消费这条执行路径，接线前先核实全部调用者。
- `engine/test_web_bridge.py`、`engine/test_boss_ai.py`：命令入口和撞墙路径的现有回归。
- `web/anime_arena.js`：鼠标/键盘玩家输入、模型选择、状态显示和缓存版本。
- `web/anime_combat_rig.js`：`combo_launch` 与受击姿态。
- `web/fps_hand_rig.js`：第一人称手势；共享前端改动由主 Agent 统一落地。
- `tools/verify_standalone_browser.py`、`tools/capture_showcase.py` 与已有 Playwright 脚本：实际浏览器检查与截图。
- `.agents/skills/vector-world-proof/SKILL.md`：本仓库的证伪式验收要求。

文件所有权：

- 主 Agent 独占 `engine/web_bridge.py`、`engine/anime_director.py`、`web/anime_arena.js`、`web/anime_combat_rig.js`、`web/anime_fx_director.js`、`web/index.html` 的跨线集成修改，以及最终版本号同步。
- A 可改独立战斗模块与对应测试；需要共享入口改动时提交最小接口说明，由主 Agent 接入。
- B 独占新角色资产及 Blender 生成脚本/资产说明；不直接改共享前端。
- C 独占采样、回放与诊断脚本及其证据目录；不修业务逻辑。
- 后续批次每次最多三个执行 Agent。同一文件同一时间只能有一个写入者。

## 3. 可直接复制的主 Agent 提示词

```text
你接手《向量世界》一次中断的开发会话。先只读仓库中的 docs/agent-handoff-5565e93.md，再核对当前分支、HEAD、工作树和远端；保留断点之后已有的改动。你的职责是恢复工单状态、分批调度 Agent、接入共享文件并在实际服务上最终复现。

当前里程碑只做“新宿第一拳”：从正常玩家普攻第四段进入，拳头接触后才开始击飞；对手沿实际出拳方向移动；第一栋墙在身体实际接触处破开。验证朝墙、朝空街、挥空三种情况，记录起点、速度、首次碰撞点、破墙点、落点和经过距离。只有这一项被实际画面、逐 tick 数据和用户可复现入口共同证明后，才标为“已验证”；其他工单继续保留。

第一批按 1 个主 Agent＋最多 3 个执行 Agent 开工：A 战斗与建筑破坏，B 五条角色与重拳样片，C 回放、诊断和 1× 性能基线。每张工单写清基线提交、必读入口、唯一负责人、允许修改范围、正反验收和交付物。共享文件只由你落改动。先检查 8799；8765 不使用。旧日志中的 ModuleNotFoundError 单独核实，不能误判为战斗故障。

每批开始前列出当前状态；结束时更新 docs/agent-handoff-5565e93.md，写入实际提交、产物路径、验证结果、未验证项、下一位负责人和可直接执行的第一步。每次汇报先回答：现在玩家能亲手做到什么；用什么证据验证；下一张工单由谁从哪里接。不要因第一拳通过而把建筑跑墙、技能计算、技能美术、咒词 UI 或十倍密度破坏标为完成。
```

## 4. 工单总表

| ID | 工单 | 状态 | 唯一负责人 | 前置依赖 | 交给谁接入 |
|---|---|---|---|---|---|
| A | 新宿第四段重拳、方向击飞与首次撞墙破口 | 待验收 | 主 Agent（单代理） | 当前 HEAD；主 Agent 提供共享入口约束 | 用户亲手改向复现 |
| B | 新宿五条悟 `.blend/.vrm` 与一记重拳动作 | 待验收 | 主 Agent（单代理） | `fee73b1` 已交付资产、自动加载与运行时重拳 | 用户审美与第一人称手感确认 |
| C | 固定回放、tick 对齐与 1× 性能基线 | 进行中 | 主 Agent（单代理） | 8799 可启动；场景/输入固定 | 主 Agent 作为验收证据 |
| D | 街面起跑、连续跑墙、越楼沿、屋顶落脚 | 待验收 | 主 Agent（单代理） | A 的接触与破坏边界；B 的动作接口 | 用户亲手 `WASD+Shift` 复现 |
| E | 准星、弹道、首碰与落点可信度 | 进行中 | 战斗 Agent | 同一次玩家施法可回放 | G、主 Agent |
| F | 技能模板、属性、向量结算与触发 | 进行中 | 技能系统 Agent | E 的事件/坐标契约 | G、主 Agent |
| G | 苍/赫及后续茈/世界斩技能美术 | 待做 | 技能美术 Agent（独立于 B） | F 的场心/方向/命中事件；E 的真实落点 | 主 Agent |
| H | 咒词 UI、语音与第一人称手部 | 待做 | 前端/交互 Agent | 运行时 UI 挂载链和既有状态契约 | 主 Agent |
| I | 1×/10× 密度、刚体预算、帧打包与长帧 | 进行中 | 引擎性能 Agent | C 的固定输入和基线；A/E/F 的代表性命中 | 主 Agent |
| J | 美术参考、样板定稿与最终整段验收 | 待做 | 主 Agent 汇总，用户定审美 | B、D、G 和用户参考图 | 主 Agent |

## 5. 第一批：A / B / C 可直接复制提示词

### A｜战斗与建筑破坏

- 基线提交：`5565e93`；开工时先以实际 HEAD 为准并保留已有改动。
- 必读入口：`engine/web_bridge.py` 的 `player_attack`，`engine/boss_ai.py` 的 `_step_knockback_and_wall_slam()`，`engine/melee_combos.py`，`engine/test_web_bridge.py`，`engine/test_boss_ai.py`；实际入口为新宿玩家普攻第四段。
- 唯一负责人：战斗 Agent。可改独立战斗模块与针对性测试；`engine/web_bridge.py`、`engine/anime_director.py` 和共享前端由主 Agent 接入。先搜索所有 `player_attack`、`knockback_vel`、`_step_knockback_and_wall_slam` 调用者。
- 允许范围：只打通玩家第四段重拳到已有击飞/撞楼路径。先确认接触，再写沿实际出拳方向的击飞速度；核实现有“向附近建筑偏转”是否会改变玩家选择的方向。不要重写整套连招、AI 或建筑系统。
- 正反验收：朝墙命中、朝空街命中、挥空、改变 yaw。命中前对手不得先飞；方向应随出拳改变；首处破口必须在身体接触处；空街可测落点；挥空无扣血、无状态、无破坏。
- 交付物：最小后端补丁、针对性回归、起点/速度/首碰/破墙/落点/经过距离记录、需要主 Agent 接入的共享入口 diff 或接口说明。
- 前置与交接：主 Agent 先确认 8799 和共享入口归属；A 完成后交主 Agent 合并并做实际服务复现。

```text
你负责《向量世界》第一批 A：新宿玩家普攻第四段击飞与首次撞墙破口。先只读 docs/agent-handoff-5565e93.md、tmp/audit-checkpoint-5565e93.md 和相关源码，核对当前 HEAD，保留已有改动。从正常玩家输入触发，先确认拳头接触，再把沿实际出拳方向的击飞速度交给现有 _step_knockback_and_wall_slam() 或当前版本对应路径。核实“向附近建筑偏转”的逻辑是否会改变玩家选择的方向。只改独立战斗模块和针对性测试；web_bridge.py、anime_director.py、共享前端由主 Agent 修改。交付朝墙、朝空街、挥空、改变 yaw 的结果，以及起点、速度、首次碰撞点、破墙点、落点和经过距离。不要声称已实机验收，除非附带实际入口记录。
```

### B｜角色建模与人物动作

- 基线提交：`5565e93`；实际模型选择、VRM 骨骼映射和共享前端入口由主 Agent 核对。
- 必读入口：`web/anime_arena.js` 的 `normalizeExternalModel`、`createActorModel`、`applyExternalPose`；`web/anime_combat_rig.js`；`engine/web_bridge.py` 的动作状态；`web/fps_hand_rig.js` 只作为动作节奏对照。
- 唯一负责人：角色美术 Agent，独占新资产与新生成脚本；不直接修改共享前端。
- 允许范围：新宿时期五条悟样板、`.blend`、`.vrm`、一记重拳动作。优先侧脸、白发轮廓、肩颈、拳型、肩肘蒙皮；动作读出后脚支撑、髋带肩、拳峰接触、收拳。
- 正反验收：五条使用新资产而宿傩保持正常；VRM 加载成功和动作播放成功分别验证；命中与挥空两段；同机位侧视和正常玩家视角。缺明确参考的服装/形态细节列暂定。
- 交付物：资产路径、动作说明、四分之三侧脸和战斗距离对照、命中/挥空预览、骨骼与动作接入说明、只在 Blender 或只在游戏的验证边界。
- 前置与交接：主 Agent 负责按角色加载和共享动作接线；A 的接触帧由主 Agent 或 C 提供，用于对齐。

```text
你负责《向量世界》第一批 B：用 Blender 制作新宿时期五条悟可试玩样板，交付可编辑 .blend、可导入 .vrm 和一记重拳动作。先读 docs/agent-handoff-5565e93.md 与 web/anime_arena.js 的 normalizeExternalModel/createActorModel/applyExternalPose；不要把共享前端改成角色专用分支，接入需求交主 Agent。优先侧脸、白发轮廓、肩颈、拳型和肩肘蒙皮；动作要能读出后脚支撑、髋部带肩、拳峰接触和收拳。明确 VRM 成功加载与动作成功播放是两个独立验收。验证五条使用新资产、宿傩正常显示，交付命中和挥空、同机位对照及未在游戏验证的项。
```

### C｜回放、诊断与性能基线

- 基线提交：`5565e93` 的修改前版本；每次录像和测量必须记录实际提交、场景、机位、输入和端口。
- 必读入口：`tools/verify_standalone_browser.py`、`tools/capture_showcase.py`、`scripts/profile_training_destruction.py`、`web/anime_arena.js` 的 `window.__ANIME_ARENA__` 与 WebSocket 状态、`engine/web_bridge.py` 的 tick/公开状态。
- 唯一负责人：验证 Agent，只写采样/回放/诊断脚本与证据目录；禁止修业务逻辑。
- 允许范围：固定新宿场景、站位、输入、机位和随机条件；先录修改前再录修改后；用同一 tick 对齐拳头接触、受击位移、首墙碰撞和破口；保留 1× 基线。
- 正反验收：朝墙、空街、挥空三组可重复；页面/截图超时后的恢复、旧手部 Node 接口失败、服务启动失败分别记录；历史 6/6 回归只作历史信息。
- 交付物：玩家视角和固定侧视回放、逐 tick JSON/CSV、1× p95/p99/最慢 tick 与截图/控制台错误、复现命令。
- 前置与交接：主 Agent 确认 8799；C 不与其他 Agent 抢服务启动或共享文件。

```text
你负责《向量世界》第一批 C：固定新宿场景与输入，为第一拳提供修改前后回放和 1× 性能基线。先读 docs/agent-handoff-5565e93.md；只改取样、回放、诊断脚本和证据目录，不改业务逻辑。复用 Playwright 和已有采样工具，记录实际提交、8799、场景、站位、机位、输入、tick、位置、速度、碰撞/破坏点和帧时间。先录修改前，再录修改后；交付朝墙、朝空街、挥空三组玩家视角与固定侧视，并把截图超时后恢复、旧手部 Node 接口失败、服务启动失败分别报告。历史 6/6 不能替代本次运行证据。
```

## 6. 后续工单 D–J

### D｜建筑奔跑与动作衔接

- 基线提交：A/B 验收后的实际 HEAD。
- 必读入口：`engine/vertical_traversal.py`、`engine/web_movement.py`、`engine/web_bridge.py`、`web/anime_arena.js`、`web/anime_combat_rig.js`、`web/fps_hand_rig.js`；正常运行入口为新宿玩家第一视角。
- 唯一负责人：移动 Agent；动作接口由主 Agent 与 B 协商，同一运行链只保留一个写入者。
- 允许范围：街面加速、贴墙、连续支撑步、楼沿越过、屋顶落地；移动逻辑读取有效支撑面、接触点和法线，动画消费同一信息。区分玩家可控移动、AI 蹬墙与屋顶瞬步。
- 正反验收：完整墙面连续踩墙；打掉下一处支撑后失足或离墙；固定侧视能看见支撑脚和身体转向；玩家可亲手复现。
- 交付物：移动补丁、代表性回归、支撑面/法线/tick 记录、玩家视角与固定侧视回放。
- 前置与交接：依赖 A 的接触/破坏边界和 B 的动作骨骼；交主 Agent 集成。

### E｜准星、弹道与训练场压测可信度

- 基线提交：当前实际 HEAD；旧受控测量来自 `5565e93`。
- 必读入口：`engine/web_bridge.py` 的目标锁定/射线/弹道序列化、`engine/combat_feel.py` 的投射物、`engine/scene_destruction.py`、`web/anime_arena.js` 的项目效果、`web/tests/slash_contact_fx.test.mjs`、训练场压测脚本。
- 唯一负责人：战斗 Agent。
- 允许范围：统一追踪第一人称眼位、射线、发射点、锁定对象、首个实体碰撞、破坏中心和前端特效位置；最小补字段，不做技能美术重写。
- 正反验收：完整靶、透前靶洞瞄后靶、移动施法、瞄空；压测须证明传入真实视角、生成投射物、发生命中；“ok: true”单独不算通过。
- 交付物：字段契约、四组遥测、首次分歧点、前端消费位置、针对训练场和玩家施法的回归。
- 前置与交接：G 只消费 E 的真实事件/坐标；主 Agent 负责共享序列化。

当前已有证据：`b76fca3` 已把真实眼位、存活向量单元首碰、弹体接触/破坏中心和前端标记接到同一事件族；四组遥测、自动页面施法和针对性测试见 §0.5。严格独立前后靶与用户亲手验收仍未完成，状态保持“进行中”。

### F｜技能模板、属性与向量计算

- 基线提交：当前实际 HEAD。
- 必读入口：`engine/skill_composition.py`、`skill_runtime.py`、`skill_effects.py`、`skill_scene_interactions.py`、`vector_rules_100.py`、`combat_feel.py`、`anime_director.py`、`web_bridge.py`；训练场、玩家、AI、导演四条入口都要追。
- 唯一负责人：技能系统 Agent。
- 允许范围：建立 26 个蓝图组件、6 个显式组合和角色专属入口的生效映射；先用苍/赫验证共享径向场，再验证融合茈；随后解、捌、世界斩三维切面、命中触发、三重散射和追踪。
- 正反验收：融合只发生一次；范围外目标响应符合规则；10× 细分后同一物体受力/质量合理；同一散射只有一发命中时附加效果落在该接触点；不把未调用执行器当成玩家实际路径。
- 交付物：技能→几何函数/属性/触发/结算入口映射、四路径覆盖表、针对性测试和可复现遥测。
- 前置与交接：E 的接触/坐标；G 只消费 F 确认的场心、方向、范围和产物。

当前已有证据：`b76fca3` 已接入持久苍锚点、苍赫径向响应和导演融合单次伤害，`test_blue_field` 与 `test_limitless_fusion_balance` 通过。组合执行器、普通投射物对撞仍没有生成同一个茈产物；三入口统一、茈/世界斩后续项状态仍为“进行中”。

### G｜技能美术

- 基线提交：E/F 验收后的实际 HEAD。
- 必读入口：`web/anime_fx_director.js`、`web/anime_arena.js`、`web/anime_combat_rig.js`、`web/world_slash_fx.js`、`web/slash_contact_fx.js`、`web/fps_hand_rig.js`、`engine/anime_director.py`。
- 唯一负责人：技能美术 Agent，独立于 B。
- 允许范围：只做起手、释放、飞行或持续、命中、余波；第一批苍/赫，第二批茈/世界斩；前端可加尘、光带、小碎屑，物理场心、方向和命中点读取 E/F。
- 正反验收：正常速度、灰度同机位、第一人称各一次；去掉名称/颜色仍能辨别吸引与排斥；任意暂停帧可指认传播方向；结束后人物位置与墙面破口对应作用点。
- 交付物：同镜头苍/赫回放、灰度关键帧、第一人称、事件接入说明与未验证项。
- 前置与交接：F 的真实对象/场心、E 的落点；最终风格由用户确认，主 Agent 集成。

### H｜咒词 UI、语音与第一人称手部

- 基线提交：当前实际 HEAD。
- 必读入口：`web/anime_fx_director.js`、`web/chant_hud.js`、`web/chant_hud.css`、`web/fps_hand_rig.js`、`web/fps_gestures.js`、`engine/anime_director.py`、`engine/web_bridge.py`、相关测试。
- 唯一负责人：前端/交互 Agent。
- 允许范围：追踪旧 `.anime-chant-overlay` 与漫画卡 HUD 的创建、挂载、更新、语音、清理；根据运行证据决定文字真源；保留三维蓄力、音效和世界斩消费的状态；手部只修节奏、遮挡和当前失败点。
- 正反验收：单人咏唱、双方同时、中断、重复状态帧，文字/语音次数正确；第一人称手势和施法节奏一致，手部不遮准星；旧手部 Node 接口失败有独立诊断。
- 交付物：实际挂载链、UI 补丁、四种状态回放/日志、手部失败分类。
- 前置与交接：主 Agent 独占共享前端冲突区；技能美术不负责此工单。

### I｜1×/10× 密度、刚体预算与长帧

- 基线提交：C 的固定输入修订后的实际 HEAD。
- 必读入口：`engine/vector_scale.py`、`scene_destruction.py`、`world_game.py`、`web/vector_renderer.js`、`engine/web_bridge.py`、`scripts/run_ablation_study.py`、`scripts/profile_training_destruction.py`、`scripts/run_vector_block_ablation.py`。
- 唯一负责人：引擎性能 Agent。
- 允许范围：场景体积、材料和输入相同的 1×/10× 对照；分别测物理推进、帧打包、WebSocket 数据量、浏览器上传/绘制、p95/p99、最慢 tick、峰值刚体、每刚体单元数和预算淘汰。
- 正反验收：同一堵墙比较洞口、碰撞、残骸和质心运动；软/中/硬与 100×100×100 标准尺寸保留对照；稀疏变化是否触发大范围 GPU 上传要有数据；凭结果再决定聚类/LOD。
- 交付物：分离计时、预算淘汰量、带宽/上传跨度、对照截图和改动建议。
- 前置与交接：C 的固定回放、A/E/F 的代表性命中；不先改物理参数再找证据。

已有数值只作历史线索：生成器确认的三档靶体数量与旧性能拆分不代表当前 HEAD，必须重测。状态为“进行中”。

### J｜美术参考、扩展与最终验收

- 基线提交：A–I 代表结果稳定后的实际 HEAD。
- 必读入口：本文件、`tmp/audit-checkpoint-5565e93.md`、B/D/G 的交付记录与回放。
- 唯一负责人：主 Agent 汇总；用户定角色时期、形态、服装、分镜和最终审美。
- 允许范围：先定五条与苍/赫样板，再扩宿傩、其他角色与技能；只有场景重复制作成为实际瓶颈时才评估 Forma-3D。
- 正反验收：一段可操作连续镜头——街面起跑、上墙、屋顶、出拳跨街、真实接触处破坏、技能与环境同点响应；灰度、第一人称和固定侧视能够解释接触/受力/破口。
- 交付物：用户确认的参考集、最终样片、同提交回放、已完成/未完成清单。
- 前置与交接：依赖 B、D、G 和用户参考；不得用“程序可运行”替代审美验收。

## 7. 第一批通过条件

只在新宿战斗场景验收：

1. 朝有墙方向命中：玩家第四拳接触后，对手沿出拳方向飞行；第一处破口在身体实际接触的墙面处。
2. 朝空街方向命中：玩家改变朝向后，对手飞向另一条街，能测出飞行距离和落点。
3. 挥空：没有扣血、受击状态、击飞或破坏。
4. 证据同源：提交号、正常玩家输入、玩家视角回放、固定侧视回放、逐 tick 起点/速度/首碰/破墙/落点一致。
5. 主 Agent 在合并后的实际 8799 服务上亲自复现。只有用户亲手换方向也能完成，才把 A 标为“已验证”。

## 8. 验证与报告规则

- 修改前先读必要入口和全部调用者；一次只打通一个运行链，不顺手重构技能系统或角色系统。
- 后端先用针对性 unittest；前端改动先做 `node --check`，再在有意义时跑 Node 测试和实际浏览器。
- 任何结论分清：源码事实、本轮测量、未验证假设。缓存版本、HTTP 200 和进程存在都不是玩法成功的证据。
- 一次失败先保留命令、cwd、退出码、完整关键错误；同一失败原样重试不超过一次，之后换证据或降级。
- 实际浏览器截图和回放保存在不覆盖历史证据的新目录；大文件与临时脚本遵守仓库 `.gitignore`。
- 每批结束更新本文件中的 HEAD、状态、产物、证据、未验证项和下一位负责人；然后才进入下一批。

