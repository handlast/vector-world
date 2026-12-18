# 宿傩技能拆解：从一刀命中，到一座城成为下一招的条件

**结论：伏魔御厨子值得保留的不是一招“大范围持续伤害”，而是三条互相约束的规则。** 它在固定空间内按暴露时间处理角色；按独立节拍切割真实结构；只把已粉碎、能归属的材料变成下一次施术的资源。换一座城，同一招就有不同的最优释放时机。空地能逼退对手，不该凭空替施术者攒满灶。

基线为 [main 快照 92984e9][base] 的新宿双人决斗与 Web 桥。**现状**指这份代码，**提案**指准备替换的规则，表中参数是游戏调校而非作品或现实物理数据。只讨论玩法与记录格式，不重画已认可的神龛、斩击风暴和火焰。场景以米制图为例；旧图的场景单位不得直接标成米。所有例子都不把注册名、技能栏文案或演出视作结算证据。

## 一、先把入口对齐

[决斗注册表][roster]给宿傩 9 项 AI 技能；[局内按键][keys]、[蓄力入口][charge]和[显式施术命令][commands]不是同一张表。尤其是：

- 第一人称默认 1 解、2 捌、3 灶、5 御厨子、6 世界斩，9 借楼，R 修复熔断；F 固定镜头，N 重开战局。1/2 可走按下、松开、取消的服务器计时通道。**4 没画在[宿傩快捷栏][bar]，但[键盘处理][input]和后端仍接受主动黑闪**。领域展延和召唤没有同等的默认快捷槽；显式命令不代表正常玩家能在同等约束下使用。自定义配装可能先接管槽位。
- [AI][decision]会选展延、两种普通斩击、黑闪、两种召唤、火焰或世界斩；[领域有独立决策][counter]。普通攻击连段、蓄解、蜘蛛之丝不是这个 AI 技能池的独立按钮。玩家按 3 和 AI 满尘点燃是**两条路径**。
- 决斗[注册时][reg]覆盖通用伤害表。下表的 B 是新宿档案的基础值，不是扣血保证值。[技能组合目录][comp]也有同名技能、旧场景有[另一套御厨子脉冲][legacy]，不能把它们的名义参数拼到 Web 决斗。组合目录的 [`shrine-barrage`][barrage] 是捌＋解的配方（威力系数 1.25、范围系数 1.15），不是决斗中额外的第十个 AI 技能。

## 二、每招的最小可复用单位

以下矩阵按 **Geometry/Carrier（形状与载体）→ Payload/Traits（效果与特性）→ Eligibility（资格）→ Interaction（相遇裁决）→ State/Follow-up（状态与后续）→ Receipts/VFX（回执与表现）** 读取。数值、路径是现状；“应”字后的改法不代表已经上线。

|技能|形状与载体|效果与特性|资格|相遇裁决|状态与后续|回执与表现|
|---|---|---|---|---|---|---|
|解 `dismantle`|普通移动斩线；基础速度 76|B42，`approach / slash`|玩家、AI；固有术式受熔断限制|普通投射路径查结构、对拼、角色；有距离过滤|决斗合法出手计解一次，打空也可计|读接触点与短刀痕，不画贯穿全程的光柱|
|零距离解 `zero_dismantle`|近身接触，不生飞行弹|复用解，`variant=point_blank`|显式命令或旧槽贴身分支|距离和墙体复核；不是必中|仍记解，不记捌|命中才可按身体附着绘制|
|蓄解／网格解|一发、多个平行偏移通道|射程 38+26q，倍率 1+0.85q|服务器接受蓄力释放|每条通道先到的实面可截停；同弹同目标最多一次|各通道独立消耗，不能按线数刷进度|读取实际密度、`net_contact`、`surface_cut`、`actor_hit`|
|捌 `cleave`|手边短扫，非远射|B62，`approach / adaptive_cut`；接触时按目标当前 HP 缩放|玩家、AI；旧手动分支另有 0.40 s 前摇|带蓄力的短扫先查身体与遮挡；普通路径可改触碰地形|捌出手进度与伤害分开；不继承领域的必中|受击部位、UV、实际伤害分开；动作释放不等于接触|
|蜘蛛之丝|支持面上的多条有限折断线|切开地面或屋顶，非圆形角色爆伤|蓄捌 q≥0.88 且有支持面|找不到面或有效线就 miss；不穿屋顶投到路面|先标线，0.30 s 后按原线断裂|同一 cast 串起 `spiderweb`、`spiderweb_burst`；`spiderweb_actor_contact` 是部位接触，不是新扣血|
|领域展延 `domain_amplification`|有触距的近身招|B58，`domain_amp` 可绕距离过滤|AI 可选，非占地领域；熔断期仍可选|到达与遮挡仍须通过；不免疫所有控制|准备展延期间暂停部分影子代适应积累|应报被绕过的防御层与接触结果，不生成领域壳|
|世界斩 `world_cutting_slash`|锁向、有限速度 86 的移动切面|B145，`coordinate_cut / world_slash`|6、AI 或显式命令；对五条需同一目标 3 解＋2 捌|绕距离过滤≠跟踪必中；结构用扫面，角色用分段近碰|可侧移离开；结构接触受穿越预算限制|锁线与 `hit / passed / miss` 分开；视觉延长不扩大命中|
|御厨子 `malevolent_shrine`|世界锚定的三维开放球|角色基础 50/s；结构 `shred`|5、AI、领域命令；检查储备、控制、熔断|局部抵消必中，独立施压闭壳|持续、维护、粉尘三本账|域快照、壳击、环境切割和 VEC1 分发，见下文|
|普通灶 `fuga_flame`|速度 56 的火焰投射物|B92，`fusion / fire`，碰撞后局部 blast|3 或 AI；不消费领域粉尘|检查飞越高度、建筑与对拼；不按锁定目标提前结算|接触或过期终止|释放手势与 `fuga_impact` 分离，不能借用领域大爆燃|
|灶·开（域内引燃）|固定域心向外扩张，非另一发瞄准弹|范围伤害、韧性、径向推离与地形波|当前仅自动路径，须满尘、有破绽、无对拼|大图按水平距离首次覆盖敌方；小图另算|一域一次；取消不花粉尘；已发波可跨域消失继续运行|充能、取消、释放同一 `cast_id`；前端与服务器差异见第四节|
|魔虚罗／颚吐（鄂吐）|生成或恢复实体|独立生命、行为、归属和占用|AI 或显式命令；救场另设条件|先核可用位置与登记资格|死亡、收回、再现不能混为一谈|实体成功才登记，不以召唤动作直接伤敌；见第五节|

### 接触的细节决定技能能不能迁移

1. [蓄力曲线与通道][lanes]：`q=clamp((持有秒数−0.10)/1.10,0,1)`，解在 0.25、0.55、0.85 由 1 变 3、5、9 条候选，出手点遮挡还能裁掉通道。蓄捌不足蛛网阈值时，米制触距 3.5+1.3q，旧图 8.4+2.6q；[直触捌][power]附加 `clamp(目标当前 HP / 施术者最大 HP,0,1)`，蓄力再乘 1+0.65q。这不是读护甲，也不是领域里的自适应斩伤害公式。普通 AI 触距另按双方 size 估算。蛛网从 [24 条候选][web]按支持连续性裁剪，半径参数 9+3q，不保证画满。
2. [首个接触][first]、[可附着位置][marks]和[身体连接损伤][links]是三个不同事实。擦过粗碰撞包络可能有伤害却没有精确贴痕。身体连接只读减伤后正伤害，不再扣 HP；当前御厨子依次取尚未断开的左臂、右臂、腰，世界斩直取腰并跳过常规阈值。后续应把这些写成 `link_selection` 与 `failure_policy`，不要拿刀光图案猜部位。
3. [解锁][unlock]计合法完成／发射，不计技能按下，也不要求正伤害；蓄捌的进度代码甚至在检查蛛网是否有支持面**之前**。非五条目标读另一标志 `_world_slash_unlocked`，可来自[同标签高层攻击的两次观察][vow]或[友方适应完成][immune]，不能兜底代替对五条的同目标进度。通用做法应让配方明确订阅 `release_committed`、`contact_confirmed` 或 `damage_applied` 之一，不能混计。
4. [结构扫面][plane]与[角色判定][shot]目前不同：前者对实走区段执行宽切面，后者取最近点并分测水平及竖直距离；同段多个候选的先后不能只靠容器遍历顺序。应按命中时间、稳定实体 ID 排序，以实际轨迹回执驱动空间切痕。普通灶也有量纲混用风险：场景 `fire` 配置半径 7，决斗投射元数据给出 8.8；不要把后一数直接当作所有目标的伤害半径。


## 三、体术、恢复和反制不能藏在动作名里

|路径|几何、资格与当前结算|要保留的事实／应改的边界|
|---|---|---|
|[四段玩家体术][melee]与[命中入口][punch]|第一人称近距检测或旧距离、身高、墙体分支。诅咒裂爪 → 解·附魔肘击 → 伏魔重蹴 → 伏魔·裂地重击，B 为 28/36/46/64，击退配置 2.6/4/7.2/12.8，间隔超过 1.85 s 重置。末段挑飞、地形爆开半径 8.5|后三招名字不代表另发术式。冲击圈不应凭视觉半径再扣一次。当前直接写血且最低留 1 HP，维护值另用名义伤害倍率；须分别记录真实扣血、破势与维护损耗|
|[被动黑闪][passive]|确定近战接触后、扣血之前抽取。四段基础概率 16/16/24/36%，进入状态后再加 18 个百分点，上限 65%。触发倍率 2.5，续 12 s，已有状态下伤害再乘 1.2，熔断减 2.5 s|1 HP 目标可能没实际掉血却已触发。名义概率远高于想要的稀有节奏|
|[主动黑闪][active] `black_flash`|B52，另一条命中钩子给宿傩至多 65 HP、减熔断 2.5 s，并置下一次 1.25 倍标记。与连段的期限标记不是同一状态|[命中钩子][hooks]会遍历双方，双方注册同一函数时有重复结算风险。移除玩家、AI 主动入口，不能只藏快捷栏|
|[反转治疗][regen]与[修复熔断][repair] `rct_ct_recovery`|Web 导演里，五条存活时，宿傩血比低于 60% 回 14/s，低于 30% 合计 34/s；五条缺席或死亡此函数早退。另有独立[领域储备][reserve] 1000，开域花 210；R 花 80，另扣 55+35×既有负荷 HP，最多三次|R 清熔断，不是回血。五条也有域管理器在任意域活动时 +30/s 与导演的御厨子 +16/s 等多条加血路径。应按自身的治疗请求、输出衰减与储备统一结算，不能让导演或另一人的存活控制治疗|
|[借楼][vault] `terrain_vault`、[移动][shift]与[战术反应][tactics]|9 按距离突进或拉开，可借低屋顶。Shift 疾跑，Q 冲刺（空中仅一次），Space 跳跃／蹬墙，Z 滑铲。另有侧闪、格挡、破势反击、对拼等 AI 反应|位移请求先通过移动系统，回执给实际起终点、受阻、支撑与空冲消耗。锁定只给方向，不能自动支付一次命中|

**提案：只保留一次黑闪抽取。** 先算这次普通体术通过拦截、免疫、减伤与血量下限后能否造成正伤害；能才用比赛种子和逻辑动作 ID 取一次样，连击各段独立，同一段多部位、碎片与网络重试共用一次。决定倍率后一次性提交扣血。记录触发前后的状态期限、治疗输出和熔断变化，不直接送 HP。首发与连发概率独立调，先用每局有效体术接触次数校准分布，而非把时序设定换算成固定概率。

**[空间与代价][boundary]。** 未熔断的空间分割会让普通解、直接捌、普通灶的通用命中倍率降至 0.22；同为融合类不代表有穿距权限。展延与坐标切割只越过这一层。带抓破绽能力且攻击层级足够时，对方硬直、恢复空档或熔断可触发 1.18 倍。低于半血、未熔断且代价冷却就绪时，普通灶与世界斩可用 4% 最大 HP（最低留 1）换取消距离减伤和 1.28 倍，冷却 10 s。当前支付点早于最终扣血；应明示是按接触付费还是按有效命中付费，不能由函数调用顺序决定。

## 四、领域不是一个圆形伤害包

### 4.1 三种空间，三种判定

- **覆盖谁。** [御厨子][shrine]为开放域，层级 4、精炼 98、持续 12.5 s，默认半径 42，[米制大图][scene]覆盖为 200。展开时[冻结中心][anchor]，不是每帧读取宿傩脚下。角色取脚底上方 1.5 的[三维判定点][geometry]，包含条件为严格小于半径。对除自己以外的存活可见单位，不分敌我；有咒力走 `adaptive_cut`、无咒力走 `slash`，不是逐个调用捌与解。按可暴露时长×50 计基础伤害，再看适应、[落花之情][sure]等。落花现将指定斩类必中乘 0.28，不清域、不回血，现判定还包括另一种剑雨必中。
- **抵消什么。** [所有敌对相交域][pairs]分别参与，旧界面只显示一对。目标点被对抗双方覆盖则取消该点必中，外侧继续；不是把几个球合成一个球，也不是全域停机。层级相差至少两级可压制。先开者只补未付的暴露尾段；[同一模拟步][stage]先取当前域计算必中，统一处理坍塌，破壳这一帧不倒补原受保护位置的伤害。
- **什么能打破。** 开放域对闭壳每步施压 = 62 × 被包覆的球壳面积占比 × 共同有效秒数 × 精炼比 ÷ 外抗。不是交叠体积，也不要求壳内目标受伤。闭域[缩壳][compact]使外半径乘 0.55，外抗 2.1、内抗 0.7；现几何直接改变判定范围，没有独立的内部空间。宿傩的开放域不能把档案中的 520 当成必经闭壳；可通过[打断施术者][maintain]消耗 420 维护量，或等其死亡、超时。**提案**：分开 `shell_world`、`occupants`、`effect_volume`。作用外物用世界锚；只作用本人的域才允许随身锚。换壳不能误把原占用者瞬移或踢出。

[AI 反开][counter]、[主动开域][openai]、手动咏唱与演示对拼是不同入口。手动[导演释放][extra]还额外请求一次环境破坏，不能与正式场重复产尘。建议把红光作为公开前摇，服务器发出可响应时间窗，玩家按 5 缓存对开，也可撤离或打维护；AI 读同一提示，不能偷看未公开输入。**这是提案，不是已有完美格挡。**

### 4.2 每道刀光不等于一次破坏

当前[环境脉冲][dust]与逐步角色结算独立。每 0.65 s 到期处理一批，一次更新最多一批；大步长不是循环补足。以域球减对手球集合为有效区，全部被遮盖则跳过；局部相抵时外部仍可切，该调用关掉坍塌检查，整域暂停攒粉与引燃。角色边界为严格小于，[向量场][field]用包含等号的内外界判定，边界处须做同点测试。

|阶段|实际依据|不能替代它的数据|
|---|---|---|
|选候选|大域自由块按空间扇区分批，结合高度、距离、结构；粘结点可积累疲劳|在屏幕上画的刀线数量|
|接受切割|[自由块][free]、[粘结剥离][bond]、[已有碎块再切][debris]在实际接受位置记样。改变支撑、脱离、粉碎是不同状态|位移变化、碰撞过一次，或画面上看似碎了|
|裂纹与坍塌|[现存损伤][crack]可削弱强度；该路径的 0–3 级裂纹递增要求非领域场。不能声称每个领域脉冲都写一级裂纹|把疲劳、材质裂纹、整栋坍塌混成一个血条|
|产尘|未对拼、未引燃时每个 `pulverized` 加 1，上限 100；当前是计数，不是守恒质量，碎片容量退化成粉的处理也会影响结果|受影响数 `affected`、接触数、粒子数、退役的旧刚体|
|显示|[抽样][samples]上限为 12 条切线、8 个粉尘点、48 个崩碎样本。线段跨相抵球也要拒绝，不能只看端点。[每连接][dedup]按拥有者、开域时刻、脉冲去重，摘要仍可重复|前端把缺样当零伤害、按渲染帧补扣一次、用抽样估算燃料|

**提案：守恒的不是粒子，是材料份额。** 给原始结构单元稳定键和可燃预算，切分时父份额只在子块间分配；仅由服务器确认的“仍有实体 → 粉碎”转移一次，按归属域记账。已消耗、被封锁、超出上限和自然散失分别记去向。换 LOD、换区、重连、剔除碎片、同一残块再次切开均不能创造预算。把同一段楼换成两倍细分，不应凭空把下一发威力翻倍。

### 4.3 灶的选择与波前

**现状。** [普通灶演出][chant]标题就含「开」，但不能据此认定玩家消耗了粉尘。[真实引燃][ignite]要求 100 粉、未花过、无对拼、施术者为可用 AI 且域寿命足够。在域内敌人里找破绽至少 0.30 s 者，选暴露窗口最长者，平手按稳定 ID；承诺 0.90 s 后复核原目标、域内位置与破绽还在，不偷偷换人。取消不扣粉，释放前记 `fuel_used` 后清零。目标只是 AI 下决心的理由，**爆心仍是域心**。

- [大域][wave]半径至少 150 时，[发波][release]后按 XZ 水平距离结算敌人，地形破坏只走核心圆柱，外围另加 100。核心速度 55，外环速度 80，都是游戏里的**咒力冲击环**参数。旧小域 42→72，角色按三维立即结算，地形另以 30 推进。不要从米制图反推旧图。
- 当前大图[实判][hitwave]是扩张的实心圆盘：没命中过且此刻 `d ≤ r(t)` 即中，有去重，**不等于**只在薄环穿过时中。波能在领域消失后继续走。未适应火的魔虚罗基数 360，其他 175；已有火免标记在这条分支只是回到 175，并非零。核心 `x=d/R` 时伤害倍率、韧性损耗、径向速度是 `1−0.50x, 200−80x, 22−10x`，外围 `y=(d−R)/扩展宽度` 时是 `0.45−0.30y, 110−70y, 12−8y`，交界处伤害有台阶。不是所有通路都走了普通招式的防御与适应接口。
- 以释放为零点，满量 200 m 应在 **3.636 s** 到边，250 m 在 **4.261 s**，300 m 在 **4.886 s**，模拟按步量化。[主线前端][fx]外环于核心旅时 85% 就起跑，快约 0.545 s；[同步分支][sync]改为核心到边才启动并保留末端可读性，只有前端及其测试改动，不能当成后端新机制。前端仍按拥有者索引，蓄势显示要求粉尘至少 99.995；此门槛若不改，半尘开招就看不到预告。

**提案：一个动作，状态选招。** 玩家与 AI 都发同一种意图。没有适用的本人开放域、没有可用粉或本域已花过则预览普通灶；有域、有粉、未花过且引燃窗口合法则预览灶·开。已显示强化但在提交前失去资格，返回拒绝原因，不能暗换为普通弹或自动换目标。破绽长短可用于 AI 选时，不应是玩家必需的隐形门槛。一次按下即承诺，不能靠长短按选这两种灶。

|候选粉量 q|米制核心 R|外界 E（含核心）|到核心边 / 到最外边|
|---|---:|---:|---:|
|25%|50 m|75 m|0.909 / 1.222 s|
|50%|100 m|150 m|1.818 / 2.443 s|
|100%|200 m|300 m|3.636 / 4.886 s|

这是**待验证曲线**，不是主线现状。用 `q=预留粉量/100`、`R=q×域半径`、`E=1.5R`，几何类型由场景和施术配置决定，不能因小粉量的 R 小于 150 就误走旧图瞬伤。首轮可对照 `B(q)=q×满量基数` 和较缓的单调曲线，分别看早放留人、晚放清场与撤离成功率，别把半径增长带来的覆盖面积增益再无意算成伤害增益。

**同一份服务器快照贯穿前摇、释放和结果：**

1. `charge` 预留额度，冻结 `cast_id, domain_instance, owner, center_xyz, ground_y, metric, fuel_reserved, damage_profile, R, E, v_core, v_ring, release_tick`。后来生成的粉不反向改变本次预警。按施术 ID 幂等取消或提交；取消释放预留，不允许通过断线、再次按键、重放多消费。
2. `release` 一次记 `fuel_used`，角色与地形共享起点和时钟；核心 `r=55t`，到 R 后 `r=min(E,R+80(t−R/55))`。建议按**前缘穿越**结算：把跨核心边界的大步拆成两段，算角色连续移动与扩张前缘的最早交点，不对后来进入已熄灭内部的人追补伤害。要做灼烧则另列持续区。地形、移速、预警图例使用同一距离度量。
3. `impact` 记录 `cast_id, target_generation, hit_tick, point, phase, absorbed, hp_delta, poise_delta, impulse, reason`，核心与外环共用一次命中集合。相同输入在不同帧率下交点一致。前端按服务器时钟重建在途波，切图丢弃旧局，重连不重播旧爆炸。现有事件已有施术号，但波对象尚没带齐这些字段。

## 五、十影：把许可、实体和适应分离

[登记表][forms]有十族、十一种基础形态（玉犬分黑白）、三种衍生形态。**有名字或模型，不等于已能在双人决斗施放。** 新宿路径实际围绕两个常驻实体；其余列的是登记内容及可提取机制，不把外部报告当主线。

|形态或子技|当前可查的含义|提取时的边界|
|---|---|---|
|玉犬·白／黑、玉犬·浑|扑击 `pounce`；[独立接触意图][reach]长 3／3／4.5，扫半径 0.35／0.35／0.55|浑有继承门槛，不能因一次收回就触发|
|虾蟇、不知井底|牵引／飞行牵引，接触意图长 8、扫半径 0.15|确认接触后才允许牵引；衍生体消失不杀父形态|
|鵺、大蛇、满象|空中电击、缠绕、水；满象占两格|先声明载体、持续窗与解绑条件，目前只是这些效果键，不等于决斗已接通|
|脱兔、圆鹿、贯牛、虎葬|诱饵、恢复、直冲、空效果|分别需目标选择、友军资格与路径规则；虎葬不凭空补独立招式|
|魔虚罗 `summon_mahoraga`|独立实体；[冲击][minions] `arcane_impact` B42、空间斩击 `spatial_slash` B48、适应破壳|其斩击不是宿傩世界斩；初次会被空间过滤，学会后才允许后续接触绕过|
|嵌合兽·颚吐 `summon_agito`|鵺雷击 `agito_nue_lightning` B50 可远射；蛇击 `agito_serpent_lash` B44 近身；[鹿反转][heal] `agito_deer_rct` 自疗 55，并给 32 内视线可达、血比最低的合格友方 45|鹿反转不是打敌人 18 点。组合支援来自剧本许可，不是所有形态默认已调伏|

- [召唤账本][ledger]区分拥有者、形态、实体、代次、容量、死亡与解除。外援介入使单人调伏无效。新宿 [普通召唤][elig]要求阶段及压力：近期受击窗口 4 s，黑闪压力或低于 70% 且代适应足够；尚未召唤且没准备展延时，合格正伤害可为普通现象预备至 3 层。颚吐需在场的魔虚罗能夹击，或近期重压／伤势等条件；[实际落点与登记][spawn]仍要成功。
- [紧急救场][rescue]不是“中任何控制都自动解控”。当前非玩家路径需要不同无量空处对抗实例积累 4 次代理暴露，且当下真实受到未抵消的控制、尚未救过等。魔虚罗须靠近**原壳**至 4.5 内且无遮挡，按接触力 550、间隔 0.65 s [实际打壳][blade]；壳被替换则停止。代承担没有把宿傩肉身变成免疫体。
- [适应][adapt]按现象归类，剩余倍率 1 / 0.65 / 0.35 / 0.15 / 0；同施术对同实体同现象去重。普通斩、直接捌、坐标切割、空间过滤、无量信息各有不同语义；同为斩击不应共享所有免疫。苍、赫、茈的重力、斥力、湮灭要分账；仅有伤害抗性不证明能消掉牵引、冲量或整个场。完成适应的那次接触仍按旧状态判定。

## 六、把五宿打磨成可移植规则的验收门槛

现有[声明层][declaration]已有层级、投递方式、现象、穿距许可。不要再造一套并行战斗引擎；先修复三个会让跨作品推演失真的断点。

|现存断点|最小修复与可证伪测试|
|---|---|
|[受击映射][mapping]把斩击写成 `cutting`、有些防御写成 `shadow`；[八维表][basis]只有 physical / spatial / slash / thermal / electric / cursed / gravity / pierce，[未知键默认落首列或首行][fallback]|编译时规范别名；没有通道的语义另做标签，缺映射直接报错。选矩阵系数不相同的样本，验证角色命中与投射对拼读同一属性|
|[对拼][clash]会改投射物剩余威力，但[无施术计划的命中][shot]传入的 `power_scale` 仍为 1；[带蓄力斩线][skip]跳过普通对拼循环|显式声明载体能与谁相交，不能默认为穿透。相同弹的直达、抵消、削弱后再命中，最终应分别为全量、零、仅余量，不能命中时回填原数值|
|招式注册值、导演、普通攻击、领域和独立灶波各自能写状态|预演只读；权威结算写一次，前端消费事实。按 `比赛/施术/阶段/目标代次/逻辑段` 去重。持续场另带时间区间，不得因多帧同一施术而漏扣，也不因一次脉冲多条样本而多扣|

**跨世界验收不是再加一个角色。** 给两项匿名游戏能力分别配置“移动接触体，带穿透特性”和“有限承载的魔法盾面”。轨迹先与盾相交才判相克；盾承载与速度加权后的游戏穿透预算同单位。规则可约定低于门槛拦下、相等盾碎且无余量、超过门槛只让余量继续。绕过距离过滤不等于穿过盾面。交换施术者名字、换材质外观、打乱实体枚举次序，结果应保持；把盾挪出轨迹则不能再扣盾值。唯一语义 ID 仍标识“留下了哪块场、谁的哪笔粉、哪代召唤”，不要把名字变成通行证。

**回归门槛。** 同位置一侧在对拼区、另一侧在开放域外缘；同座楼换细分和渲染密度；同一粉量取消、断线、重新施放；同一目标高速跨环、越界逃离、从波后进入；同一斩线接触多个身体部位；同一代理暴露回放四次与四个不同实例。每组都需同时给出资格理由、实际 HP 差、维护量、粉量、结构转移、回执序列。没有变化也要能解释是没接触、被抵消、无资格，还是已处理。

### 本次实测边界

在与上述快照相同的后端树运行下列 14 组测试，**83/84 通过**。未实测浏览器画面或设备帧率，未更改运行时代码。复现方式（已配好项目依赖，从 `engine/` 执行）：

```sh
python -B -m unittest test_shrine_furnace test_domain_geometry test_domain_resources \
  test_ten_shadows_registry test_ten_shadows_decisions test_ten_shadows_rescue \
  test_mahoraga_adaptation_replay test_slash_charge test_spiderweb_fracture \
  test_v5_furnace_and_park test_declarative_combat_rules test_furnace_projectile_release \
  test_domain_fx_backend test_sukuna_vfx_wiring_ws
```

唯一失败为[连续 WebSocket 测试][fixture]，首个环境脉冲观察数为 0。测试夹具只在 `shibuya_open` 开域，但请求 `/ws?vector=1`，[路由默认][route]显式传入 `shibuya_crossing`，覆盖了夹具默认值。原用例单跑复现；仅在内存给两次连接补 `&scene=shibuya_open` 后同例通过。这个对照支持“测试场景没有对齐”的解释，不证明线上所有去重都正确，不能把原结果改写为全绿。

[base]: https://github.com/handlast/vector-world/tree/92984e98e42b73cfdd905e75a0184c1a83a187cb
[roster]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/shinjuku_duel.py#L325-L403
[keys]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/web_bridge.py#L1941-L2044
[charge]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/web_bridge.py#L1650-L1736
[commands]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/web_bridge.py#L1819-L1880
[bar]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/web/anime_arena.js#L264
[input]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/web/anime_arena.js#L3407-L3424
[decision]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/shinjuku_duel.py#L706-L762
[counter]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/boss_ai.py#L1247-L1272
[reg]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/shinjuku_duel.py#L870-L891
[comp]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/skill_composition.py#L109-L124
[legacy]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/skill_runtime.py#L417-L461
[barrage]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/skill_composition.py#L243-L246
[lanes]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/slash_charge.py#L8-L98
[web]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/slash_charge.py#L144-L202
[power]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/boss_ai.py#L463-L526
[first]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/combat_feel.py#L527-L590
[marks]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/cleave_body_marks.py#L180-L245
[links]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/body_links.py#L35-L72
[unlock]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/shinjuku_duel.py#L411-L438
[vow]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/universal_combat_rules.py#L259-L300
[immune]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/boss_ai.py#L654-L672
[plane]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/skill_scene_interactions.py#L187-L235
[shot]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/combat_feel.py#L892-L968
[melee]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/melee_combos.py#L72-L139
[punch]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/web_bridge.py#L2092-L2133
[passive]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/melee_combos.py#L215-L272
[active]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/shinjuku_duel.py#L794-L823
[hooks]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/boss_ai.py#L565-L575
[regen]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/anime_director.py#L1187-L1242
[repair]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/domain_engine.py#L497-L572
[reserve]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/domain_engine.py#L94-L111
[vault]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/melee_combos.py#L487-L600
[shift]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/vertical_traversal.py#L256-L333
[tactics]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/tactical_combat.py#L137-L205
[boundary]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/universal_combat_rules.py#L215-L300
[shrine]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/domain_engine.py#L205-L219
[scene]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/data/scenes/tokyo_10km.json#L4
[anchor]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/domain_engine.py#L674-L708
[geometry]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/domain_engine.py#L317-L345
[sure]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/domain_engine.py#L813-L863
[pairs]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/domain_engine.py#L610-L648
[stage]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/domain_engine.py#L890-L985
[compact]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/domain_engine.py#L297-L314
[maintain]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/domain_engine.py#L772-L791
[openai]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/boss_ai.py#L1331-L1346
[extra]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/anime_director.py#L831-L839
[dust]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/domain_engine.py#L969-L1039
[field]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/shrine_vector_field.py#L150-L235
[free]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/scene_destruction.py#L1748-L1807
[bond]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/scene_destruction.py#L2107-L2129
[debris]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/scene_destruction.py#L2197-L2225
[crack]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/scene_destruction.py#L344-L381
[samples]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/shrine_vector_field.py#L9-L119
[dedup]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/web_bridge.py#L1158-L1185
[chant]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/anime_director.py#L144-L171
[ignite]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/domain_engine.py#L1086-L1164
[wave]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/domain_engine.py#L34-L88
[release]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/domain_engine.py#L1160-L1215
[hitwave]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/domain_engine.py#L1216-L1278
[fx]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/web/shrine_furnace_blast_fx.js#L188-L264
[forms]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/ten_shadows_registry.py#L27-L45
[reach]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/ten_shadows_registry.py#L201-L227
[minions]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/boss_ai.py#L132-L134
[heal]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/shinjuku_duel.py#L844-L861
[ledger]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/ten_shadows_registry.py#L72-L187
[elig]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/ten_shadows.py#L56-L124
[spawn]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/ten_shadows.py#L137-L188
[rescue]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/ten_shadows.py#L232-L289
[blade]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/ten_shadows.py#L203-L230
[adapt]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/mahoraga_adaptation.py#L6-L53
[declaration]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/universal_combat_rules.py#L39-L124
[mapping]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/boss_ai.py#L531-L545
[basis]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/vector_rules_100.py#L23-L54
[fallback]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/vector_rules_100.py#L441-L457
[clash]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/combat_feel.py#L819-L885
[skip]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/combat_feel.py#L737-L746
[fixture]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/test_domain_fx_backend.py#L219-L261
[route]: https://github.com/handlast/vector-world/blob/92984e98e42b73cfdd905e75a0184c1a83a187cb/engine/web_bridge.py#L2367-L2372
[sync]: https://github.com/handlast/vector-world/blob/dot/furnace-wave-sync/web/shrine_furnace_blast_fx.js#L250-L261

