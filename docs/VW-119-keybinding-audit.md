# 第一人称瞄准与 Apex 键位（可选）

普通 `/playtest` 仍用原键位和瞄准。要试新版，开 `/playtest?keyLayout=apex&fpsAim=1&fpsAimDiag=1`，正常选角进入死斗。可以分别开关。键盘动作仍走原移动、施法和命令发送函数；鼠标、触屏和技能栏保留原有入口。这里没有修改伤害或物理。

**实玩检查**：按住 W + Shift 前进，再按 C 滑铲；用 E 冲刺。五条按住 Q 后再按 1，先松 Q 不应结束苍，最后松 1 仅结束一次。输入框打 N、按 Ctrl+R 或失焦不应触发重开。先按方向再松 Shift、失焦再回场，不应持续走动。对比关开两次，查看 HUD（快捷键显示与底层技能槽分开）。

**诊断怎么读**：`lookHandlerMs` 是网页处理转向的时间，绝不是输入到显示器亮起的总延迟。 `ackRttMs` 按命令序号匹配回执，不是 GPU 帧率；`presentationOffsetM` 只表示镜头与角色的水平距离，正常插值也会出现，不能解释成拉回。旧诊断里的 first_move 是接到带本次位移的服务器快照，不是画面真正提交或显示。F8 会改变输入缓冲，A/B 须锁定同一设置。原生 GPU 延迟和连续战斗手感要另测。自定义绑定校验和设置组件为库接口；此版实玩只启用显式 Apex URL，不自动读取旧存储或挂自定义改键面板。

Node 24+ 在仓库根目录复跑，无需额外下载脚本：
```sh
node --test web/tests/vw115_fps_aim_response.test.mjs web/tests/vw119_keybinding_layout.test.mjs web/tests/vw119_keybinding_negatives.test.mjs web/tests/vw119_arena_keyboard.test.mjs web/tests/arena_socket_recovery.test.mjs
```

## 2. 迁移表：Legacy（默认）vs Apex 风格（可选）

| 语义动作 ID | Legacy（默认） | Apex 风格（可选） | 说明 |
| --- | --- | --- | --- |
| `move_forward/back/left/right` | `W/S/A/D` + 方向键 | `W/S/A/D` + 方向键 | 不变 |
| `sprint_traverse` | `Shift` | `Shift` | 保留垂向瞬步/攀爬语义 |
| `move_jump` | `Space` | `Space` | 保留跳跃/蹬墙 |
| `move_dash` | `Q` | **`E`** | 消除与战术术式冲突，复用原 `isDuelKey` 未绑定槽位 `E` |
| `move_slide` | `Z` | **`Ctrl` / `C`** | C 立即滑铲；左 Ctrl 单独松开才滑铲；画布聚焦或指针锁定时允许 Ctrl 配合方向输入，Ctrl+R 不发操作 |
| `attack_primary` | `LMB` / `J` | `LMB` / **`V`** / `J` | 对齐 Apex 近战 `V` |
| `attack_secondary` | `RMB` | `RMB` | 仅当 `vector_loadouts[id].RMB` 存在时生效 |
| `skill_tactical` | 未绑定（走 `1`） | **`Q`** | 映射到当前角色战术槽位 `"1"`（不跨角色硬编码技能名） |
| `skill_ultimate` | 未绑定（走 `5`） | **`Z`** | 映射到领域/终极槽位 `"5"`；`rift_runner` 返回 `noop`（不伪造技能） |
| `skill_slot_1..9` / `B` | `1..9`, `B`(=7) | `1..9`, `B`(=7) | 完整保留全部额外术式与 `9` 借楼跑酷 |
| `blue_focus_*` | `[` / `]` / `\` | `[` / `]` / `\` | 保留苍在场上下文控制 |
| `target_lock` | `Tab` | `Tab` | `Alt+Tab` 被修饰键门禁屏蔽 |
| `rct_recovery` | `R` | `R` | 维持灼毁优先与不转移控制 |
| `round_restart` | **`N`（独占）** | **`N`（独占）** | 禁止复用、禁止改为战斗/移动键、仅非重复明确按下触发 |
| `camera_cycle` | `C` | **`K`** | 释放 `C` 给滑铲/蹲伏 |
| `vector_mode_toggle` | `V` | **`U`** | 释放 `V` 给近战平A |
| `switch_actor` / `camera_fixed` / `slowmo_toggle` / `audio_mute` / `toggle_player_fps` / `toggle_spectate` / `cinema_clean` / `xray_toggle` / `fps_feel_toggle` / `visual_bench_toggle` | `G` / `F` / `T` / `M` / `P` / `O` / `H` / `X` / `F8` / `F9` | 不变 | 均保持零内部冲突 |

## 3. 角色槽位可达性（严禁伪造缺失技能）

- `gojo_satoru`: 槽位 `1,2,3,5,6,7,8,9`（战术=1 苍，终极=5 无量空处）
- `ryomen_sukuna`: 槽位 `1,2,3,5,6,9`（战术=1 解，终极=5 伏魔御厨子）
- `yuta_okkotsu`: 槽位 `1,2,3,4,5,6,9`（战术=1 里香，终极=5 真贋相愛）
- `rift_runner`: 槽位 `1,2,9`（战术=1 解·7km，终极=`null` 不伪造）
