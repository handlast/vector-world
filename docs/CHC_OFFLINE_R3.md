# VW-189–195 R3 离线遮挡候选回放

固定产品基线为 handlast/vector-world 的 `b93a871c35bd0dce1042d9039769348a818dca87`。
研究输入基线为 `7a505ccd74d3570e982eacd9a4bc7ee198f22bf1`。
只读观察静态展示几何。没有游戏挂接、图形上下文、实体写入或运行时跳绘接口。

## 复跑

在产品基线的干净副本应用联合补丁后，从根目录执行。验证环境为 Python 3.12.14 和 Node v24.22.3，使用标准库、仓内 Three 和现有 loader。输出路径可自行调整。

```sh
sha256sum -c tools/chc_offline/source.sha256
python3 -B -m unittest discover -s tests -p test_chc_offline.py -v
node --no-warnings --experimental-loader ./tools/vw138_three_loader.mjs tools/chc_offline/capture.mjs > capture.json
sha256sum capture.json
python3 -B -m tools.chc_offline > replay.json
```

单独导出 capture.json 只用于检查原始数据，最后一条命令自行抓取一次。入口先核对 13 个只读依赖及诊断文件，随后核对抓取输出的完整 SHA-256。
固定样本摘要为 `68380b2726342c51d97d6540d21b23089a4ea35e95b9dcc38832bef70478c40f`。
不匹配时停止并标 WAIT_INPUT。跨平台浮点或引擎版本差异也可能改变摘要，不自动改锚点。
source.sha256 固定使用的文件，完整 Git 树另用交付清单校验。

## 限定接口

```python
from tools.chc_offline import AABB, SceneItem, Replay, View

items = (SceneItem("p", "batch", AABB((-1, -1, -1), (1, 1, 1))),)
view = View((0, 0, 10), (4, 4), 1, 30)
result = Replay().step(items, view, frame=1, scene=1, generation=1, view_epoch=1)
assert result["draw"] == ["p"] and result["physical_queries"] == 0
```

- 只接受静态 SceneItem。批内 item_id 唯一，两个 ID 都为非空白字符串。AABB 每端均为有序三元组，逐轴下界不大于上界。相机沿 −Z 正交投影，eye 三元组，half 二元组且各项至少 1e-100，0 < near < far。有限 float 绝对值至多 1e100，整数绝对值至多 2^53，拒绝布尔数。只在该域内评估。
- 每条流复用一个 Replay。frame 严格递增，scene、generation、view_epoch 为不回退的正整数，变化时必须升版。同版本只许复用同一快照。展示项、次序、视图、版本或模拟能力变动都会清空模拟状态。未编码的场景变化由调用端升版。非法快照或时钟抛 ValueError，调用方保留整批原始输入。
- 默认零查询。simulate 只接受六个严格布尔能力位。即使全满足也只发行进程内模拟票据。Reply 只认同一 Replay 当前在途的 Ticket 对象，复制字段不能重建，序列化日志只供审阅。回包必须晚于发行且等于当前帧，visible 和 available 必须为布尔。间隔达到 4 帧即超时，模拟遮挡结果经过 8 帧重查。无效、迟到、重复、未发行回包不更新结果。不可用回包只能撤销对应票据。
- 唯一保留清单 draw 总是全部输入 ID，保持源序，包括视锥外和未决定对象。frustum_candidates 是 190 的粗筛结果，混合叶片会包含额外对象。rectangle_pairs 只说明 192 外矩形包含及深度严格分离。每个目标最多检查前 16 个安全深度区间。未确认材质、开口、真实覆盖或深度写入。通过或未通过均不授权跳绘。
- 191 与 194 模拟池默认上限 16。195 的 pass_b_query_demand 是模型请求量，simulated_issued 是当帧模拟发行，physical_queries 恒为 0。hypothetical_omissions 记录模拟状态会建议省略的对象，不能用作绘制清单。两套状态一致只检查接线。GPU、屏幕真值和遮挡证据仍为 WAIT_INPUT。

## 实证和成本边界

取 planDistrict(11, 1) 的 nw_01，经 generateBuilding 和展示端 bakeSector 生成完整 macro + detail 批次，检查范围连续、memberAt 映射、索引数量和唯一性。抓取保存每个索引范围、Float32 顶点外包盒、两种缓冲摘要、视图和逐射线最近命中。32×24 网格从 +Z 向 −Z 对双面三角形求交。每项为 [构件 ID, 三角形编号, 距离] 或 null，按 y 再 x 递增。该观察不读取模拟状态。它忽略着色、透明度、其他批次、实例和 GPU 光栅化，未命中无法证明遮挡。

对 387 个构件、4644 个三角形，737 条射线命中 51 个不同构件，均在 251 个粗筛候选内。3106 次矩形检查得到 26 组潜在覆盖。负对照将首帧 16 个模拟票据全部回报为不可见，4 项与最近三角形命中冲突。默认和负对照均保留全部 387 项。该反例只针对本样本的模拟建议。

21 轮固定 A1/B/A2。A 每次验证输入、重建 BVH、遍历并取 ID。B 每次新建 Replay 并执行包含 A 的完整无硬件回放，含矩形、能力预算、模拟状态和报告组装。逐轮记录进程 CPU 和墙钟毫秒。Node 抓取墙钟另计，模拟错误回包、文件输出与 JSON 序列化不计入 A/B。只衡量这份 Python 工具的成本，不能外推游戏帧耗、GPU 成本或收益。

## 代码来源

原始 VW189-195-R3-reviewed-inputs.json 的 SHA-256 为 `a899db38a3ca0d17d63c46a8c83f645f6409a5a75adfe973bd749c041116f5a9`。各原始补丁 SHA-256 如下。

```text
3e4870ef4de9ba8e71dcb6e0fdd74aadcdf6369324037fcaa87fa20bcf6868d4  VW-189.patch
f12f75c4ea2a0890a91461188e4503a9d4630742dc39438fd8745b8b0766a3b7  VW-190.patch
b03e59155f9c7b3e4759d9dc2309e516706621b50080c654bc022b2e880c4c3b  VW-191.patch
8cc70fb1e330025eb8d63868e45abb9b320ca35b8942d93fa0fee1d061aa113d  VW-192.patch
4ddb293e34e7441278f9e08cedc88afa55c2bbfa59760ee231b1ca2e83f2c67c  VW-193.patch
3228b5ec341bebf842c647d7abcfca47197f83599efa53a0988ed5f09f3f313f  VW-194.patch
4b0f021c7adac80a47f9bad928879ebfc90aabb96bcb4f58647474955956e10d  VW-195.patch
```

| R3 | 复用和裁剪 |
|---|---|
| 189 | 仅保留行号搜索和有限符号扫描，移除自报 proof 与权威断言。 |
| 190 | _bounds 保留 Fraction 符号回退、BVH 与遍历，去掉共享判断的参考函数。入口先验证数据，相机平面偏移向外扩一 ULP。 |
| 191 | _scheduler 保留调度、超时和重查，跳绘标记改成 candidate。外层校验票据生命周期、版本、可用性与时序。 |
| 192 | _coverage 只取矩形和深度检查，补充结构校验，不接受自报深度验证。 |
| 193 | 只作为来源审查及原版回归输入。缺序列号和 owner 生命周期问题仍在，联合工具不带该缓存或 undo，不管理实体。 |
| 194 | _budget 严格校验能力位，移除硬件已验证入口和可用计时暗示。 |
| 195 | _passes 保留两种分类，提前拒绝未知枚举，去掉合成真值与情景生成器，另以实际批次计时。 |
