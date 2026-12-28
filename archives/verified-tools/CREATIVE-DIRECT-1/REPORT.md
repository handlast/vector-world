# 街角工坊 · 直接拖动版（CREATIVE-DIRECT-1）

- 独立基线：CREATIVE-BROWSER-1 tree ae5528119e288117b0ba4f15cf2ad48741d2ab6d。
- 候选 tree d140b79c1f61f13a8023a17f59d567f88cdef4aa；仅修改 tools/creative_corner 中的 UI、入口和说明/复验脚本，正反应用回原树再回此树精确成功。没有推远程、未改原引擎或原候选。
- 直接打开 Vector-World-Direct.html。原创温和底部选择、放置、圆形色板、撤销工具条，街区/机位和精确数值改为折叠菜单。默认无网格、放置时显示淡参考网格且位置不吸附。左/右键选中真实构件。三个贴附构件的拖动手柄，实时尺寸及真实金色轮廓。鼠标拖动竖直调整高度、沿侧边调整宽度和前后厚度，接近正对镜头时需转视角。
- 每次拖动由既有 ManualPartTransactionPort.previewResize 或 previewThicknessChange 创建只读事务 draft，调用原 bakeSector([draft.part]) 创建 24 个实际顶点的独立半透明预览。鼠标释放仅 commit 最新合法草稿，取消/无变化不提交；撤销仍使用原账本。预览不擅自放缩生产网格、不建立第二账本。拖动屏幕方向按起始投影的一米雅可比近似换算，0.02–500m，0.01m精度，实际提交验证沿用原接口。支持 Esc、pointercancel、失焦取消；真实独立浏览器已验 Esc，窗口失焦未独立验。
- 原城市生成、手建宽高厚、材质 aCol、选择、事务身份和相机 OrbitControls 沿用。没有复制第三方美术、源码或音乐；仅参考 Tiny Glade 官方公开的简明工具、直接拖动和上下文交互思路，不实现其完整建造玩法。

## 实测
Chromium (software WebGL2, file://, 1280×800)：宽 2.84→3.71、高 .93→1.50、厚 .52→1.63。每次鼠标移动真实预览 24 顶点，账本版本不变；每次释放恰增 1（7→8→9→10）。Esc 活动草稿撤销，保持完整快照等同；换金属仅材质改动，撤销恢复木材，版本各增1。点选平台放墙板得到真实新件，种子17/11切换保留手建。额外实测右键点屋顶选中、左键点柜台选中。无页面错误、无外部网络请求。初始和拖动截图经人工检查；初始无大面板。原生 GPU、真人手感、移动端、第一人称、鼠角色、保存/加载、碰撞、开洞、重做、任意轮廓均 WAIT/未提供。
- evidence.json 是13项实际 UI检查（真实鼠标、键盘与只读状态）；selection.log 单独记录两项实际选择。第一次收紧厚度至负值时合法拒绝，非可变换范围，后续正确方向通过。最终脚本可复验。
- 可用 Chromium/Playwright 本地环境复跑：在候选仓根 CHROME=实际路径 CORNER_HTML=独立HTML的绝对路径 EVIDENCE=/tmp/creative-direct-check python tools/creative_corner/browser_check_direct.py。HTML 用原 pack.mjs 从候选组装，25 个内嵌模块。重建文件逐字节一致。旧浏览器测试硬编码原面板坐标，本轮未声称该套仍通过。
