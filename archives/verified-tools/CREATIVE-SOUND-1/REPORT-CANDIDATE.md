# CREATIVE-SOUND-1 独立验收候选

从 `out/Vector-World-Corner.html` 离线打开「街区」，开启「材质声音」后放置。默认保留 120 ms 旧声，关掉材质声音即恢复。总声音开关优先。候选用现有 Web Audio，不含音乐、录音、外部资源或新动作。交 Dot 独审，未更改 main、原 archive 或源暂存树。

## 身份及范围

| 条目 | 值 |
|---|---|
| 源暂存树 | `0c3258dc727c1f79c6e97f7f3dff9bdc7b9bbce4` |
| 候选暂存树 | `e9d931ef2ff372e4e31962b8e93dd3af870d41ff` |
| 输入附件 | 25175 B · `cc60fde75abb5a688d02a67f707921d4508a9b994a9e5a860a862b4bbe55d39f` |
| out/forward.patch | 22233 B · `8834da0ea5442dce989620581e9db7f5610dba8d87cdb880c318dceda04edf38` |
| out/reverse.patch | 22241 B · `7c439d9947c8faa3d4f7b5ae6cbcafd1d3ae6444d63228460130602c7e764cd8` |
| out/Vector-World-Corner.html | 1488623 B · `6e85bc6623a4f79e8f0553c64d447147a09ad98178477c257dfe79dd1a19bc08` |

复制源 index 后以 git write-tree 核对，按树打包对象，解入独立 `checkout/`，无 alternates。源码以索引为准，未建提交。源 HEAD 为 b5e465af9512bf544644943ecb5bed64e773e918。原 patch 第一文件与重放源码逐字节核对。证据见 evidence/provenance.log、build.log、replay.log、offline.log。重放只提取基树对象，新仓正逆正各用 git apply --check --index 和 git apply --index，两个版本重建 HTML 均经 cmp。

只改 app.mjs、index.html、placement_sound.mjs、placement_sound.test.mjs、创作 README 和索引。真实 commitPlacement 的 createPartWithOptionalDefaults 成功并刷新后，核对原始不可变回执、当前板修订及单调 version。回执 role 选音，tile 对应砖，version 作微扰种子。时间间隔不参与去重。触摸确认沿用 pointerup，过滤由触摸产生的 click，鼠标进入建造确认区时保留锚点。原 400 ms 粗筛曾拦独立点击。未改动作、几何、城市渲染、账本、灯光、其他玩法或 ABC、STYLE、606 状态。

只复用 Helium 五组音色、包络及抖动。原声取自指定基树的真实入口。所有短音共用一个 WaveShaper，中心 ±0.19 线性，外部平滑限至 ±0.24。最多 16 个并发短音，满时释放最早的。真实手势开启或恢复，150 ms 超时释放，暂停时绝不保存待播回执。未恢复的提交保留建造，放弃该次音效。静音关闭上下文，解除静音需要新手势。关闭编辑器后不可复活。audioPlays 仅统计状态为 running 时成功安排了 start 和 stop 的次数。

## 基线复现

- evidence/five-old.log 与 old-trace.json 覆盖五次真实鼠标建造，全为 triangle 140→42 Hz。旧 HTML 由同一打包脚本从指定基树重建，与上游候选相同。
- old.log 复现 tile 抛错与 touch 后不同 id 点击被误吞。old-pcm.log 新跑 Sol 脚本，真实 suspended 错报 running 且同提交报 played 两次，四个同相水泥峰 0.6204310656，五个单音 PCM 互异。receipts.log 再用真实账本、运行中音频上下文，旧分派器第一声成功，第二个不同 id 相隔 10 ms 仍报去重。10 ms 为旧接口给定时间戳，真实入口另测。
- 初版独立候选的 hybrid-before.log 显示鼠标从 CANVAS 进入 confirm-placement 触发清空，确认失败。最终 hybrid-after.log 同一序列经确认得到修订 10、播放数 2。保留 pre-hybrid.html 只供该项对照。

## 独立声音测试

软件 Chromium 158.0.8127.0。pcm.log 从最终 HTML 取实际声音模块并与源码比对。OfflineAudioContext 单声道 48 kHz、12000 个样本，seed 19。五份 PCM 哈希互异，峰值与 Sol 复跑相差小于 0.000001，非零样本阈值 0.0001。限幅节点会改变低位浮点，未宣称音频逐位相同。全部输出有限，7400 样本后为零。

| 正例 | 峰值 | 超阈样本 |
|---|---:|---:|
| 原木 | 0.15492821 | 4939 |
| 陶砖 | 0.10636002 | 3257 |
| 水泥 | 0.15152586 | 5981 |
| 金属 | 0.09737098 | 4204 |
| 玻璃 | 0.08950722 | 4618 |
| 旧声 | 0.10922670 | 4816 |

另通过同种子 PCM 完全相同、种子变化输出改变、真实手势恢复、真实触摸与鼠标两次事件相隔 16 ms 均播放、撤销后新分支可响。pcm.log 的触摸和鼠标经独立接收器验证，receipts.log 补真实账本，sound-node.log 使用真实账本和测试音频替身。

| 独立反例 | 实测 |
|---|---|
| 空、伪造、未知 id 及复制回执 | 0 |
| 同回执重送、过期回执、撤销后重送 | 无额外播放 |
| 无可信手势 | 未创建上下文 |
| 静音中建造、解除静音后重送 | 0 |
| 真实 suspended | 0 次 start，状态 suspended |
| 恢复后重送暂停时的提交 | 0 |
| resume Promise 拒绝 | unavailable，已释放 |
| resume 同步抛错 | unavailable，账本修订继续推进 |
| resume 虚假 resolve，设备仍暂停 | unavailable，无播放 |
| resume 悬挂、超时后再 resolve | 上下文已关闭，未补播 |
| 恢复途中静音或关闭，回调晚到 | 无复活，关闭幂等 |
| 无设备、创建振荡器抛错 | 成功回执仍在历史 |
| 四个同相水泥、十六个同相水泥、48 次混合触发 | 三者峰值均为 0.239999995，混合触发遵守 16 声上限 |
| 渲染前静音 | 全缓冲精确零 |

## 联合验收

多次独立启动同版 Chromium，ANGLE SwiftShader。使用 Playwright 实际鼠标和模拟触控，外部请求拦截并记录。未测真机、其他浏览器内核、原生 GPU、扬声器听感、硬件延迟或生产。故障通过浏览器 API 注入，正常路径和实际 suspend/resume 使用真实上下文。

- five-on-final.log、on-trace.json 与 five-default.log 在种子 11、1120×740、相同轨道镜头下点击放置原木竖栏、陶砖错缝、水泥预制板、金属空框、玻璃带框，子件数依次 6、36、6、24、30。预览和提交数据一致。开关开时实测初频依次 159.51、342.56、117.68、859.96、1534.43 Hz。关时五声均为旧频率。每次成功一次 start，旁接 ScriptProcessor 只确认该事件有非零输出，完整波形和峰值以离线渲染为准。
- old.json、on.json、default.json 对比相机、投影、所有城市批次、街道与手建六缓冲、阴影、灯光、账本、修订、选中件及像素。RGBA SHA-256 为 `7a1d85bfdd8c7411bb36378c20cdbec9820c64ea86c4cfa915573a26d83aa749`。切换中性晴日、温暖斜阳、夜景、原版，验证几何不变、像素变化、原版复原、未附加播放。
- rapid.log 在 1280×800 CSS、0.25 DPR 下对两个真实立柱，触屏确认后鼠标点击，时间差 44.6 ms，修订 8、9，两个独立 id、两次实际振荡器启动。改错缝构法再输入宽 500，拒绝且修订保持 10，无新增播放。
- live.log 与 hybrid-after.log 测 430×900 CSS、0.5 DPR。触控确认、混合输入鼠标确认、真实暂停再恢复、材质模式切回旧声、故障后下一次放置均成功。触摸预览、拖动、红色侧面、取消、双撤销、静音、无设备、振荡器故障、账本拒绝、关闭后点击均无多余声音。静音、无设备和振荡器故障仍建造成功。模拟账本拒绝时修订 21、7 件、4 次 start 均不变。
- silent.log 额外逐步断言 touchStart、touchMove、touchEnd 在预览位置实际改变时仍为修订 7、播放计数 0、振荡器启动 0。真实建造入口中，先暂停真实上下文再注入恢复拒绝、恢复悬挂和延迟 resolve。两次建造分别推进至修订 8、10，启动与播放计数持续为 0。
- feedback-current.log 和 preview_tilt-current.log 测桌面与触屏预览、强轮廓、自由无网格、动画恢复、真实顶面、倾斜和偏航、局部尺寸、撤销及六缓冲。原仓 browser_check_feedback.py 曾以单个实体 bakeSector 和分块陶砖比较，失败日志 feedback.log 保留。ui.sh 在工作区副本使用基树已有的 bakeCreativeParts 作为当前构法对照，DPR 调至 0.5 并延长等待，原仓检查脚本未修改。红态和拖动的原断言分别检查播放数及修订。其余早期调试日志包含误选侧面、测试注入异常及高负载下定位器超出快速间隔，最终以本节列名的日志为准。
- tests.log 汇总既有 63 个城市、15 个构法及 26 个事务与倾斜等测试。新 3 项真实账本回归见 sound-node.log。所有新增代码局限独立离线候选。

## 同机复跑

从本目录执行。Node 24，Python Playwright、Pillow、numpy 和现有软件 Chromium。保留上游相邻目录供溯源与旧反例。快速输入测试宜串行运行，时差使用实测日志。

```sh
bash provenance.sh
bash build-patch.sh
bash pack.sh
bash roundtrip.sh
python offline.py
node old.mjs
python audio-browser.py
python pcm.py
python receipts.py
bash node-tests.sh
node --test checkout/tools/creative_corner/placement_sound.test.mjs
python five.py old
python five.py on
python five.py default
python hybrid.py
python live.py
python silent.py
python rapid.py
bash ui.sh feedback preview_tilt
```
