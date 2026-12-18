# 五条悟｜从四段体术、引斥场到闭合领域的技能向量

**基线**：[handlast/vector-world · main@92984e9](https://github.com/handlast/vector-world/tree/92984e98e42b73cfdd905e75a0184c1a83a187cb)。这是对该快照的审计和迁移设计，不是改过的运行时。下文「现有」指代码；「目标」指项目约定；「建议」是待验证设计，不是原作考据。旧数值采用引擎坐标单位，未校准场景不能直接当米；新规格用 m、s 和明确的伤害单位。

**先拿苍、赫、茈验证一件事：换掉角色名、技能名和特效，结果还成立吗？** 苍留下一个能被利用的地点，赫是穿过空间的真实载体。只要赫擦空、提前被挡或苍已消失，哪怕两招都打中过同一人，也不该合成。反过来，即使没有敌人，命中自己的有效锚点也应合成。这比再堆一层伤害倍率更能检验引擎。

## 1. 找对入口，避免把配置表当战斗结果

| 入口 | 基线事实 | 拆分时保留的边界 |
|---|---|---|
| [注册](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/shinjuku_duel.py#L870-L891) / [AI](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/shinjuku_duel.py#L304-L322) | `gojo_satoru` 基础 HP 1800；AI 配置速度 16.8、偏好距离 18、冷却 3.1、预兆 0.82。选招表有苍、赫、黑闪、无量空处、无限制茈，不能据此判定玩家没有普通茈。 | AI 只产生意图；不再有 AI 专属命中资格。AI 的冷却、预兆、熔断配置不是实际领域实例的持续时间。 |
| [前端键位](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/web/anime_arena.js#L3345-L3444) / [桥接](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/web_bridge.py#L1936-L2024) | 预设 `1 lapse_blue`、`2 reversal_red`、`3 hollow_purple`、`4 black_flash`、`5 unlimited_void`、`6 unlimited_purple`、`7/B falling_blossom_emotion`、`8 shrink_domain`、`R rct_ct_recovery`、`9/f terrain_vault`。LMB/J 普攻。4 隐去图标不等于移除入口。通用 [fallback](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/web_bridge.py#L68-L74) 的 3 指向另一种茈，不能覆盖角色实表。 | 将键位、别名、意图、机制分开；测试真实 preset 和自定义装配。F/V 先被相机/向量开关截获；大写 F 在桥接中未映射为小写 f。「收到命令」不是启动动作的证据。 |
| [手动咏唱](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/anime_director.py#L47-L118) / [释放](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/anime_director.py#L721-L844) | 原生咏唱按节拍计时：苍、赫各 2.24 s，普通茈 3.0 s，无限制茈 3.2 s，无量空处 2.30 s。死亡、受控、冻结、时间锁、术式熔断等可在释放前阻断；已离手载体有自己的寿命。 | `intent → preparing → released / cancelled`；释放票只能消费一次。独立 [cast_skill](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/web_bridge.py#L1827-L1875) 有直开领域或直接发招路径，不能用它证明玩家咏唱和反应窗。 |
| [装配](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/vector_loadout.py#L107-L137) / [命令分发](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/web_bridge.py#L1786-L1815) | LMB、RMB、1–5 可被自定义装配优先消费。单载体，元素占比上限 0.5；五条上述主术式载体中可选苍、赫。`black_hole` 是另一路演示，不是苍的别名。 | 装配与原生输入不应同时生成两颗弹。保留原始输入来源和标准化动作 ID。 |
| [组合目录](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/skill_composition.py#L113-L127) / [组合执行](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/skill_runtime.py#L549-L566) | 另有 `lapse_blue`、`reversal_red`、`hollow_purple`、`unlimited_void`、`limitless_infinity`；`hollow-purple-fusion` 是配方追加动作，不证明场上发生了接触。`limitless_infinity` 的 4.5 s 增益也不是决斗中的常驻被动。[文本别名](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/prompt_rule_compiler.py#L100-L110) 还会把“虚式”或 “hollow purple”归为 `unlimited_purple`。 | 配方只声明可产生什么，结算必须另验空间条件；明确区分飞行与原地生成，未知变体拒绝静默猜测。 |

### 伤害链的关键断点

[创建载体](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/web_bridge.py#L1545-L1605) → [飞行与碰撞](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/combat_feel.py#L892-L975) → [伤害入口](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/boss_ai.py#L528-L589) → [抗性、确认与观察](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/boss_ai.py#L637-L751)。当前还存在近战、持续场、领域、导演和角色钩子直接改 HP 的旁路。**不能宣称所有技能已共用无下限、减伤、适应和死亡处理。**

尤其是 [角色钩子](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/shinjuku_duel.py#L794-L840)：攻守双方预设会各调一次，而五条、宿傩及鄂吐注册了相同函数。于是黑闪回血、减熔断、对鄂吐苍 ×3.2、强化茈溅射均有重复执行风险。不能只按函数名全局去重，防守方的真实被动也需保留。建议显式分 `source_modifier`、`target_filter`、`confirmed_followup`，同一 `(cast_id, impact_id, target, phase, effect_id, owner)` 只提交一次；先裁决后写状态。

## 2. 体术：一拳，一次命中资格

[普攻入口与转换](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/web_bridge.py#L2062-L2133) · [连段及动作](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/melee_combos.py#L26-L70) · [黑闪、结算](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/melee_combos.py#L211-L273) · [附魔](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/melee_combos.py#L353-L441)

| 技能与几何载体 | 现有载荷、状态 | 建议的可复用规则与回执 |
|---|---|---|
| `gojo_infinity_jab` → `gojo_blue_hook` → `gojo_limitless_kick` → `gojo_blue_detonation_palm`；FPS 近身检测距离 3.5 | 四段 26/34/44/58；间隔超过 1.85 s 重置。末段击飞，另有地形爆破半径 7.8。五段视觉动作不等于五次伤害。该路径直接扣血最低留 1 HP，领域维持压力另计。 | 每段一枚 `contact`，由动作碰撞和格挡裁定。位移、地形冲击、维持压力分别消费确认结果；明确是否允许致死。名字带 blue 不自动生成场。 |
| 苍附拳 `lapse_blue` → melee modifier | 未释放咏唱转普攻，释放票失效，打空也消耗。命中向内牵引 0.45 s，速度 18，保留间距 1.6；松散碎块半径 8、冲量 −7.5，不凭空拆楼。 | `radial_inward` + `hold_distance`，中心跟出拳者；每步扫墙、目标失效即停。回执给实移距离、阻挡点和被影响碎块，不把粒子当物理。 |
| 赫附拳 `reversal_red` → melee modifier | 向外击退 +14，另有 3.5 位移；主目标 +18 非致死，附近敌方按 XZ 半径 0.50 处理，即直径 1 m 的设计意图。松散块半径 7.5、冲量 +9.5。 | `outward_impulse` + 一次近身脉冲。给窄范围加竖向判定，隔层不吃伤；主目标不能再作为邻居重复命中。附魔仅苍、赫，**没有茈附拳**。 |
| 黑闪 `black_flash` | [近战概率](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/melee_combos.py#L134-L152) 为 16% 起，加连段 0/0/8/18 个百分点，Zone 再加 18，封顶 65%；发生在确认有效扣血之前。黑闪 ×2.5，12 s Zone，另有熔断缩短。主动 ID 仍有 52 档和回血钩子，`_black_flash_zone` 与近战 `_black_flash_zone_until` 不是一个状态。 | **目标：被动事件，不是第 4 招。** 先验接触、过滤和基础可扣血量 > 0，再按逻辑动作确定性抽一次，最后一次性提交强化结果；空挥、拦截、特效和子爆炸不抽。首发约 1%、Zone 内 10–15% 仅作候选，按每局 0/1/2/3+ 次分布调；恢复反转**输出能力**而非直接回血。 |

## 3. 苍与赫：把弹、场、地形、视觉分开

[角色覆盖表](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/shinjuku_duel.py#L380-L401) · [普通茈底表](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/boss_ai.py#L135-L141) · [实际载体表](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/combat_feel.py#L129-L134) · [场景规则](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/skill_scene_interactions.py#L30-L59)

| 载体 | 基础伤害 / 通道 | 载体半径 / 速度 / 穿越预算 | 角色配置地形半径 → 专用场景路径 |
|---|---|---|---|
| 苍 `lapse_blue` | 34 / gravity | 2 / 48 / 2 | 7.4 → uproot 7.2 |
| 赫 `reversal_red` | 44 / force | 1.8 / 64 / 3 | 7.0 → blast 6.8 |
| 茈 `hollow_purple` | 88 / void | 2.4 / 58 / 5 | 7.5 → 犁地半径 3.5、深 2.4、高度门槛 12.5 |
| 强化茈 `unlimited_purple` | 105 / void | 3.2 / 52 / 6 | 14 → 犁地半径 4.5、深 3.2、高度门槛 15.5 |

以上均不是最终扣血或终爆范围。名为 `PROJECTILE_VISUALS` 的表实际影响[物理生成](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/combat_feel.py#L334-L381)，寿命依距离和速度限制在 1.2–3.2 s。当前先处理地形及部分轨迹，再处理角色；角色扫掠判中过后，表现可能取本步末点而非接触点。**迁移时冻结现有美术，把碰撞体和真实首触坐标从视觉配置剥离。**

### 苍：同一个施法可有两种实体

- **飞行体**沿线牵引，直击反向击退；**有限锚点** `blue_persistent` 属于施法者，寿命 9 s，每人一个。FPS 沿瞄准线放置，最远 9，留出 0.3 壁距；非 FPS 取目标距离的约 65% 且有上限并扫墙。原生释放与装配观察不能重复建锚。[放置](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/anime_director.py#L857-L884) · [所有权](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/blue_field.py#L9-L50) · [装配观察](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/blue_field.py#L224-L239)
- `blue_focus` 用 `stronger / softer / ride` 续咏 0.60 s，冷却 0.55 s。三档核心半径 2.4/2.85/3.3，作用半径 8/13/18，加速度 32/51/74；借势约 0.34 s，受距离、忙碌、控制和障碍约束。失控可断续咏或移动，不应未经判定就抹掉已在场的锚。[调控](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/blue_field.py#L74-L118) · [推进](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/blue_field.py#L145-L221)
- **两套场在生效。** `blue_field` 对可偏转的敌方飞行体施加横向分量后恢复原速，对可达角色及松散物分别处理；[导演](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/anime_director.py#L971-L1021) 还按 `max(14.5, core×5.2)` 在水平面再拉，近核有 22/s 非致死扣血、吞弹和周期性拔起地形。两者视线、所有权字段与频率不完全一致。先统一一张接触清单，再明确外圈偏折、内圈捕获、角色牵引、松散物、承重破坏五个通道；同一通道每步只结算一次。场强不通过放大蓝球隐式改变。
- 建议径向量用 `u = (anchor − point) / distance`，零距离不归一化、不产生随机方向；牵引用 `+u × a(level,d) × dt`，偏折只取垂直于当前速度的分量。轨迹锁定、坐标生效的能力不天然属于可偏转载体。用同一墙面可达性作初筛，实移仍需扫掠。

### 赫：接触不等于周围全部受击

现有直击向外排斥并可使目标撞向建筑，实伤后有硬直；`pressure` 是场景规则键，解析后 `contact` 为 `blast`，不能再按 `contact == "pressure"` 推断某分支必走。破坏周围结构也不证明给所有旁人扣血。[接触与地形](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/skill_scene_interactions.py#L187-L236) · [角色后效](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/boss_ai.py#L706-L751)

建议按 `swept_carrier → first_contact → radial_outward + stagger + material_response` 分发。分别声明伤害、位移、地形的范围和衰减。先接触有效锚点则进入合成仲裁，不能先在同一点打一发独立赫再无条件炸茈。

## 4. 茈：两个形成方式，一个终爆，不是五套威力表

| 容易混淆的现有路径 | 真实触发与结果 |
|---|---|
| [定向发射与犁地](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/skill_scene_interactions.py#L330-L370) | `hollow_purple` 和 `unlimited_purple` 都有实际飞行体，近地留下沟槽。强化版另有围绕命中目标半径 8、其他敌方 125、鄂吐 240 的角色钩子。未见两者飞行结束必然共用 200 m 终爆。 |
| [滞留苍 + FPS 实弹赫](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/anime_director.py#L884-L915) · [命中](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/anime_director.py#L1023-L1095) | `red_homing._carrier_id` 关联真实赫。线段非零、距活锚点最近距离 < 2.35 且通路有效才触发；消耗并在锚点起爆。非 FPS 另建追踪对象，阈值 3.2。导演融合地形 erase 24，球从 5.5 扩至 20，持续 2.8 s；对敌方按目标去重，320 非致死。投射物先于导演推进，若本步先过锚后撞墙而已被销毁，后查存活列表可能漏掉更早的接触。 |
| [两颗飞行体相交](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/combat_feel.py#L737-L865) | 同主苍赫另按端点与相对运动判定，擦除 24、半径 22 即时走 `unlimited_purple` 命中，还会挂导演球。导演球自己的已命中集合不能天然去重前一道伤害。异主相撞另有 [R05](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/vector_rules_100.py#L127-L147)，不能直接等同于同主终爆。 |
| [AI 命中记忆](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/shinjuku_duel.py#L465-L477) · [选招](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/shinjuku_duel.py#L679-L705) | 同目标先苍后赫、8 s 内实伤可给 5 s 机会；另有惩罚窗口、阶段和距离条件。这是决策信号，不是空间合成凭证。 |
| [配方](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/skill_composition.py#L237-L242) | 输入集合能生成组合术式，不能替代飞行轨迹、锚点所有权和墙面裁定。 |

**项目目标。** 飞行茈保留可读球体、沿程犁地，遇到规定的终止原因才在真实终点爆炸；原地茈在赫触及自己的滞留苍时立即形成，不再经历第二段飞行。两者共用一次性终爆，当前设计目标半径 **200 m**，不继承灶开的 300 m 外环。不以长短按决定变体，不给平 A 附茈。取消、切图、失联清理、提前拦截和正常到程必须用不同原因码，不要在通用析构时引爆。双飞行体配方若保留，必须单独显式启用并共用同一终爆出口。

### 建议的无角色名母题：异极触发

| 契约 | 最小可执行含义 |
|---|---|
| Geometry / Carrier | A：定点球，记录 owner、锚 ID、位置、有效区间；B：有区间起止位置和碰撞半径的扫掠体。另设触发半径，明确是中心容差还是球壳接触，不能重复相加。 |
| Payload / Traits | 同一可合成族，A 具有 `attract + persistent + receptive`，B 具有 `repel + trigger`。只满足一正一负还不够，必须由双方配方允许，不能把任意引力与任意冲击拼成大招。 |
| Eligibility | 同场景、同允许来源、在接触时仍存活且未消费、视线和介质符合契约；无敌人也可触发。不能仅因名字、阵营、按键顺序或同一受击者而触发。 |
| Interaction | 对墙、屏障、角色、锚点求本步最早有效接触时刻。球心轨迹 `p(t)=p0+t(p1−p0)`，求首次入球根而非最近点时刻；步首已在球内另判，静止重放不再触发。按时间、同刻优先级、稳定实体 ID 排序；建议同刻先处理阻挡。穿越成功才继续余段。 |
| State / Follow-up | 原子消费 A 与 B，派生单一 `fusion_id`，记录两个父施法及实际触发点。爆心取 A 中心，触点另存。飞行茈则按终止凭证进入同一结算；按 `(terminal_id, target_id, channel)` 去重，持续犁地另有路径采样键。 |
| Receipts / VFX | 发出 consumed / blocked / expired、terminal、contact 和 damage 四类事实，含步号、时间分数、位置、作用半径和来源。客户端用已有白热核、紫壳、双尾流；以真实终爆时间和半径推进，重连只恢复有效实体，不补打伤害。 |

**可证伪例子（建议验收，不是现有测试）**：将轨迹简化为 x 从 0 到 10，锚心 6、中心触发容差 1，则首次入球 t=0.5。实墙在 4 时不得合成，在 8 时应先合成，即使帧末 B 已不存在。把相同步拆为 10 个子步、乱序输入、同时两枚触发体、换角色名和贴图，结果仍只能有一笔终爆；若只改来源授权或把锚点寿命截在接触之前，则必须不合成。

## 5. 无下限、六眼、反转与落花：分清哪一层能改哪一本账

| 能力 | 基线可证实 | 目标及迁移护栏 |
|---|---|---|
| [无下限 U02](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/universal_combat_rules.py#L231-L258) | `spatial_subdivision` 非熔断时按传递方式过滤。普通接近、向量控制、未获穿距资格的融合可乘 0.22，**不是绝对免伤**。坐标切割、领域展延或融合需符合绕过类型及 `pierces_distance` 条件；适应完成当次仍按旧状态，下一次独立暴露才可绕过。挂个 `domain_sure_hit` 名义仍按普通接近处理，真正必中另由领域管理器裁决。 | 在同一命中上下文中一次裁定：是不是需要穿过这段空间？是否确实获得绕过资格？分别回传伤害、控制、位移哪些通道通过，禁止免伤后暗中照常击飞。适应按[现象](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/mahoraga_adaptation.py#L6-L53)而非招式名称：gravity、force、void、domain_void 分账；登记不等于完全反制。 |
| 六眼 / 资源 | [领域预算](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/domain_engine.py#L98-L112) 为 `effective_infinite`，不是所有能量、身体负担和冷却无限。未核到独立可施放的 `six_eyes`。 | 如要表现，建资源效率与感知被动，限定适用账本；不能把资源豁免误写成免熔断、免伤或瞬时反应。 |
| 反转术式：身体恢复 | [领域管理器](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/domain_engine.py#L993-L1011) 有任意领域时给五条 +30/s；[导演](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/anime_director.py#L1198-L1245) 有御厨子再 +16/s，敌人数量和低血量另加。二者不等于持续高功率后的效率衰减。 | 单一治疗账本：有效受压或主动维持 → 消耗输出、疲劳累积 → 实际治疗按剩余伤势封顶；离开压力不凭全图存在领域免费治疗。黑闪抬升可用输出，不直接写 HP。UI 分开显示承伤、治疗、输出及疲劳。 |
| [`rct_ct_recovery`](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/domain_engine.py#L497-L521) | R 是强制恢复熔断术式，不是加血。要求存活、无锁定、无活跃本方领域、正在熔断、资源与 HP 足够；额外负担最多三次，代价 55/90/125 HP。 | 保留 `recover_technique` 与 `heal_body` 两个动作，不让治疗或黑闪自动刷新重开次数。 |
| [`falling_blossom_emotion`](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/domain_engine.py#L481-L495) | 落花时长 8 s、写入冷却 12 s。当前 `endless_slash`、`sword_barrage` 都有 ×0.28 路径；手动激活入口本身没检查已写入的冷却。 | 按项目限定：**只减御厨子未被抵消的必中斩击**。由该样本授权特定 `sure_hit + cut + source_policy`，不要在通用过滤器写人名。普通解捌、灶开、无量空处控制均不减；不治疗、不关闭别人的领域。 |
| 简易领域 / 短时无量空处 | 未在该决斗快照核到独立 `simple_domain` 或可选 0.2 s 展开入口。 | 若以后接入，局部必中抵消区和定时结束参数分开，均不冒充落花，也不与反应窗口混为一谈。 |

## 6. 无量空处：缩的是外壳，还是里面的战场？

[基础规格](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/domain_engine.py#L191-L204) · [形态](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/domain_engine.py#L296-L315) · [开域](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/domain_engine.py#L656-L716) · [压缩](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/domain_engine.py#L736-L763) · [对抗与必中](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/domain_engine.py#L791-L856) · [逐步结算](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/domain_engine.py#L915-L985)

- **现有。** `unlimited_void` 为闭合结界，半径 26、11 s、壳 HP 460、维持 HP 420、精度 98、阶 4，`info_overload` 配置 48/s，默认熔断 16 s。开域中心取施放处抬高 1.5，不跟人跑；有余量且无熔断等禁用条件即可，不需要半血。领域的每秒值不是角色技能表的 44 点直伤。
- **形态。** 标准、内外翻转、紧缩分别为（半径比例，外抗，内抗）= (1,1,1)、(1,1.6,0.55)、(0.55,2.1,0.70)。8 可直接开紧缩或压缩已有闭合领域，半径 14.3，现有逻辑还会把低壳血抬至至少 55%。同一半径参与覆盖判定，所以并没有独立的「外小内大」空间。直接压缩开域也不能默认为已走完 5 键咏唱。
- **拆三层。** 外壳几何负责外部压力、内外方向和破壳；内部空间持有捕获名单、坐标映射与出口；必中层逐点判断是否有资格及是否被抵消。三人相撞也不能由一个渲染球决定全部胜负。缩壳时用测试固定边缘角色的留置或释放语义，不能无代价回血或把角色误踢出去。全局约定：作用于外部的区域固定；仅自体增益可显式声明跟随。
- **控制。** `_void_lock_sources` 是按来源维护的实际锁，重叠抵消时不能伪定身；一方崩解只移除该来源。先手暴露、壳破、维持失败与熔断分别记账，画面冻姿只认控制回执。
- **决策提案，不是当前实现。** [AI 仍有反开路径](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/boss_ai.py#L1247-L1268)。建议敌方即将完成展开前给双方同源、可见的 0.40 s 红光提示，注明服务器结算时刻；它是咏唱末段，不是再加一段锁人时间。玩家按领域键才尝试对开，AI 同样须有反应依据与资源。留出撤离、压迫施法者、预备减伤或承担后果的选项。测边界前后一个 tick、未输入、资源不足、已被控制、双方同刻；禁止用自动反开掩盖失败。

## 7. 机动与表现也要有事实来源

- [`terrain_vault / blue_warp`](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/melee_combos.py#L464-L600)：先尝试借苍，再按距离、屋顶及追击/撤离上下文选路线。持续锚检索与飞行体检索的所有权检查不对称，部分路线允许穿墙。建议借势、瞬移、普通冲刺各列许可，不能把任意蓝色物件当自己的合法目的地。`blue_focus.ride` 是另一项有限场动作。
- [`player_dash`](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/web_bridge.py#L2134-L2193) 与 [Shift](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/vertical_traversal.py#L252-L304)：Space/地面短冲路径可见 11.5，空中 12.5，长按阈值约 0.18 s，空中一次。该键的长短按是机动手势，不代表术式合成。`blue_evasion` 是 [AI 避让](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/boss_ai.py#L1372-L1402)，与[编排开场](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/shinjuku_duel.py#L528-L652)不要重复发同一移动。
- [桥接状态](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/web_bridge.py#L1107-L1191) 与 [导演序列化](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/anime_director.py#L1405-L1418) 已有载体、领域、控制及场的基础信息。保留 [苍赫表现](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/web/limitless_flow_fx.js#L8-L9) 和 [导演特效](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/web/anime_fx_director.js#L626)；新字段先旁路比对。每个回执至少可追到场景代次、施法/父事件、实体、模拟时间、接触坐标、方向、通道、裁定理由与实际增量。预警可以先播，命中、定身、破壳、终爆必须有对应事实。恢复快照不重放瞬时事件。

## 8. 基线证据与下一轮门槛

以下是**旧行为复现，不是新规则已实现**。同 SHA 引擎源码、受控 Python 桥接探针，不是实机录屏：

1. 新建 `ArenaBridge`，五条 HP=1000、熔断 10 s，直接发 `cast_skill / black_flash`，对宿傩得到 **1110 HP、5 s**。与单钩子 +55、−2.5 s 不符，提示先修副作用重复，再谈调概率。未证明所有入口均重复。
2. 新实例双方锚点 (0,−65)、(0,65)，宿傩受玩家控制，开出半径 42 的该场景御厨子；五条 HP=1000。单独推进领域 0.05 s 得 1001.5，再推进导演恢复 0.05 s 得 1002.3。相距 130 仍有两笔，不能把它归功于落花。此处 42 是该探针实值，不是未来 200 m 目标。
3. 手动连发两次 7 都收到成功；大写 F 可收到通用确认而没有目标技能。建议自动化断言真实状态差异，不只检查 `ok`。

从仓库根目录运行：

```sh
PYTHONPATH=engine python -B -m unittest test_gojo_imbued_melee test_blue_field test_limitless_fusion_balance test_fps_domain_reaction test_domain_geometry test_domain_resources test_declarative_combat_rules test_skill_scene_interactions
```

本次 49 项用时 80.388 s，**44 通过，5 失败**：`test_gojo_imbued_melee.py:73` 松散块 0，期望至少 1；`test_blue_field.py:97` 少一个载体、`:112` 封闭立面后坐标仍变化、`:78` 新墙前未按断言止步；`test_limitless_fusion_balance.py:121` 实际 `hit_heavy` 而非 `hit`。这些是基线失败，未逐个归因；[FPS 实弹相交/擦空测试](https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/test_fps_native_chants.py#L62-L83) 可用于扩展，本轮命令不含它。

**迁移顺序建议**：先旁录旧命中与所有写账点，找出重复与漏算；只对一条「留苍 → 赫穿过 → 原地茈」在同输入下并跑纯裁决，不双写；确认遮挡、异主、过期、擦空、换名、跨帧、重连、低帧率与终爆唯一性后再切换。将飞行茈接入同一终爆出口，最后复用到体术、防御和领域。每条旧旁路停用后都应能指出替代回执及证明它的测试，不能只删名称判断、把重复伤害留在导演里。

