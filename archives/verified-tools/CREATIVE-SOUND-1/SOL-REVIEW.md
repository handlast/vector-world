# CREATIVE-SOUND-1 独立 Sol 验收

候选 e9d931ef2ff372e4e31962b8e93dd3af870d41ff，基树 0c3258dc727c1f79c6e97f7f3dff9bdc7b9bbce4。测试原件 HTML SHA256 6e85bc6623a4f79e8f0553c64d447147a09ad98178477c257dfe79dd1a19bc08。真实 Chromium 158.0.8127.0、ANGLE SwiftShader 软件 WebGL2，真实 WebAudio；未改产品源、未推远端。测试 harness 仅读取、记录或明示故障注入。无音乐/外联/版权素材。真实设备扬声器的听感和延迟 WAIT。

## 正常功能 PASS，限离线创作编辑预览

原本旧切片的材料名、重复/快速提交、暂停报错、混声音量均得到实际更正：
- 真实 Chromium OfflineAudioContext 单声道48kHz 12000采样，直接从最终 HTML 原样导入 mixer。旧声与5种素材类声音的PCM均互异；同种子 wood 重复逐位一致，seed改变则不同，尾部7400以后严格0。峰值 legacy .1092267 / wood .1549282 / tile .1063600 / concrete .1515259 / metal .0973710 / glass .0895072，全部在 .25 以内。此前 tile 被拒绝的问题已修。
- 32个同相水泥音实际混音峰0.2399999946，32木音渲染前静音输出精确0，均无尾音。此前四声峰 .620431 的缺口已修。
- 最终HTML原样模块与真实原有 ManualPartTransactionPort 实际回执，在独立测试按钮获得可信 touch 后 133.7ms 鼠标，两笔独立创建，每个回执重送一次，仍只真实 start 2次。并发声音静音关闭所有实际上下文、oscillator.onended 清除；再次开启正常，显式 close 后无法复活。
- 实际430×900创作HTML模拟触屏：真实预览并确认陶砖，之后额外注入相同按钮 click，仅1次创建/声音；随后在真实暂停上下文中注入 resume 拒绝，下一建造仍 revision10、8件，start总1；静音仍建 revision12、8件，不发音；另一次可信鼠标确认正常 revision14、start总2。UI验收不是抽象接收器。
- 实际1120×740桌面，同机位基线初始/候选默认/候选开启材质声音三帧像素相同，原版与候选共同在真实同点创建正例木墙板后，源数据、历史深度、相机、选件、城市和手建六缓冲、截图相同；默认实录均为旧三角波140→42Hz。初始共同RGBA SHA923c61aa0bdbe0dee7d01c197b46d9519bde715266d4b77c80853fbcdc7b3bf8；木墙共同RGBA SHAef40f5cffaab00ae5096c42480769541d8f4369fe44900c7033de33a15396b0c。开启材质声音后，以真实鼠标同一锚点逐一放置和撤销五种实际构法墙板，实测初频 wood164.32、tile355.63、concrete119.75、metal912.1、glass1520.3 Hz，每笔仅1次实际start，44100 Hz实时AudioContext上旁接非侵入采样节点取得6次非零PCM片段，声种互异、峰值全部≤.25（最高0.15677）。该音频片段受真实调度/采样块影响，不宣称完整波形长度，完整PCM由离线测试证明。音效没有介入几何权威数据。

## 保留缺口，非新可见回归

1. 模拟意外外部终止真实 AudioContext：在实际创作HTML已有正常声音情况下，执行 ctx.close()；下次真实可信手势放置玻璃成功（revision16、8件），仍无声（start总2）、feedback=closed。没有自动创建新上下文，因为 activate 遇已关闭的 ctx 只 display(true)。撤销后在真实菜单“声音关→开”，创建新的真实上下文，下一玻璃建造成功 revision18、8件、start总3，最终正常 m.close 两次全部三个上下文 closed。0页面异常/外联。已验证手动恢复，不能声称设备故障自动恢复。旧版代码同样保留关闭的ctx引用且旧声音开关不 dispose，因此不算本轮引入的回归；新版还新增了手动恢复途径。小修建议：确认不是编辑器 close 后，再将已经关闭但尚存引用的上下文清理并在下次可信手势重建，不保存该次未播放回执。

2. 公共 helper 只认“新鲜不可变真回执”，还没证明其操作类型。直接通过真实 board.move 从原 origin [0,0]→[1,0] 得到 rev2、同一 id 的合法 immutable receipt，moveReceipt===board.get(id)。手工调用 afterPlacement(move,true) 确实发第2声。现有 app 仅在真实 commitPlacement 内调用，常规 move/resize/undo 并无调用；不是当前UI故障。未来复用 helper 应绑定真实 add 操作标志/专门的 placement receipt 或受限调用入口，不能让真实编辑回执也冒充创建。

结论：正常离线创作声音候选 DISPLAY_ONLY/PREP_REVIEWED 限定通过，保持默认旧声音、可选材质声音。两个低风险边界作为增量修复事项，不阻塞现有效果归档。不宣称生产运行、真机扬声器听感或与尚未合装的风格/ABC/其他玩法一致。

## 可复跑原始证据

- python -u sound-independent-sol/browser.py desktop → desktop.log，实际UI及原版/候选同机位
- python -u sound-independent-sol/browser.py touch_and_fault → touch.log，真实触屏/鼠标/上下文故障及恢复
- python -u sound-independent-sol/rapid-and-lifecycle.py → rapid.log，实际打包模块 + 真实账本可信快速触发，32声混音与清理
- python -u sound-independent-sol/pcm-independent.py → pcm-independent.log，最终原样模块真实离线PCM
- python -u sound-independent-sol/edit-receipt.py → edit-receipt.log，公共 helper 的真实 move 回执误用
- touch-initial-harness.log 是首轮 harness 在选择角色之前注入一次性拒绝，选择角色时已消耗故障导致断言不匹配；随后把同一故障注入移至真实确认前复跑（touch.log 完成），不当作产品失败。
