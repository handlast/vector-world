# CREATIVE-ABC-CLOSURE-1 · 独立反例验收
候选树 f426a5b6bff7ce5bf567aca2e9d1a4bba565b058，材料编辑器基树 920122362fa9f41b30566ab04b8d01d2e365eba9。未修改这些 Git 对象、产品仓库或主线。受测 HTML 是原始 Neon 1,660,089 字节交付件。

## 实际玩家入口
Chromium 158 / SwiftShader / 1280×800 / 本地 file://：通过「清空」UI，从空平台用鼠标放了四墙（2×90°在旋转控件应用）；没有调用 board.create 或模拟 JS 注入放置。为建立稳定测试机位用相机接口，仅读取 board 做取证。检测到一个矩形，点「开窗」后记录增加到 1，点「按闭合墙生成屋顶」实际出现屋顶，保存、清空、恢复的 5 件 ID、坐标、偏航、洞口数、屋顶标签匹配。0 页面错误 / 0 外联 / GL error 0。六缓冲逐位比较、实际洞心射线、移动模拟和全部旧套件由根验收负责，不以本结果声称真机或生产门禁。
同一真实入口第二次「+开窗」未新增，显示 OPENING_OVERLAP:window_1:window_2；目前只有类型/窗框选择，没有第二窗的位置/尺寸输入。另将 5 件一键清空后点一次撤销，只恢复 1 件，实际是 5 次删除操作且不是单次撤销。

## 新反例
- A / REVISE（诊断接口）：30° 倾斜的 4×.2×2 板，中心真实 Three 射线 y=1.38207250 / normalY=.86602541，而支撑查询接受 y=2.35320508，拓扑甚至把这个高度的浮空件判为 stack_support。支撑输出是全局最高点与投影矩形而非对应水平面。编辑器实际落地路径仍以原有三角所有权/法向/面高校验为准，不能将离线诊断错误扩大成现有 UI 全部允许浮空。
- B / PARTIAL（真开洞成立，版本认证及 UI REVISE）：在真实墙内开窗后，当前 mesh 同一射线 0 hit；旧无孔墙的 baked + Raycast hit 在 expectedRevision=当前版时仍被 resolveOpeningHostFromHit 标成当前版 host，虽然显式旧 revision 正确拒绝。原因是 baked 与命中未绑定源 revision/version。该 helper 未接入 app.mjs；普通 UI 使用当前选中件，并无任意位置第二窗控制。
- C / REVISE：四面宽 3.5 m、厚 .2 m、中心线围 4×4 m 的墙，在每个角有 .15 m × .15 m 实距（约 .212 m 最近间距）；A 将其判为 separated，但 C 仍认可有效闭环并允许屋顶。整改应使用实际接触/连接（或将较远处的结果独立明确标成建议），不是继续扩大近邻阈值。L 形屋顶可将屋脊 x 改 z，账本元数据改变、UI 宣称成功，但 8 个子件几何位置 SHA-256 完全相同；应真正编辑或禁用未支持控件。上述两项都不等于申明的任意多凹角/斜向谷线 WAIT_INPUT。
- 保存 / PARTIAL：合法 513 个实体件仅用 513/1024 总子件预算，保存成功、恢复却报 RESTORE_INVALID_PARTS_LIST（写端无 512 限制，读端有）。一次合法 Copy 的 sourceId 在保存恢复后从 t/p 改成 t/copy，显示几何一致不代表源身份一致。还需明确用户对一次清空与一次撤销的原子预期。
- 预览 / LIMITED：可静态留候选供试玩，不能据此合入 main；可优先重跑真接触、旧命中拒绝、可配置第二洞、L 屋脊参数一致、513 可保存恢复及一键撤销。真机仍 WAIT。

## 复跑
从独立审查目录：node --no-warnings --loader ./checkout/tools/vw138_three_loader.mjs ./sol-adversarial-probes.mjs；python sol-browser-actual.py。证据 sol-adversarial-probes.log 与 sol-browser-actual.log。Node 24.24.0。测试脚本只写于独立审查目录，未推送。
