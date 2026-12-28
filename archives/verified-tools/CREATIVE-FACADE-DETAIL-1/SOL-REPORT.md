# CREATIVE-FACADE-DETAIL-1 R2 — Sol 独立增量复验

候选树 3e1ec2ae95e686129827d7009250b80411a942d3，基树 e9d931ef2ff372e4e31962b8e93dd3af870d41ff；原 Trim HTML SHA256 05d82dedc1bd309768c0071d6d9f2a24b9af9f3ba62e69791107ff0be3ecfee4。独立复查 R1 已有问题和额外种子；未写原件、产品或远端。R1报告不覆盖。

## 通过：范围限定为六栋原 stock 直角矩形棱柱的可选静态显示

11种子（8,44,47,5,19,71,222,9007199254740991,31337,99999,1099511627791），66栋，38505原构件，2114保留饰条。独立的世界坐标SAT（包含所有原件及已接受新件，验证矩形/正交几何域）残余碰撞0。另直接读取实际 baked geometry Float32 position 和原 macro/detail 索引范围，对7,594,099对实体严格正轴宽>0的判定，残余0；全部原件烘焙坐标AABB与原版精确一致。实际 Three.Raycaster 验1057保留窗的中心两版均命中自身原玻璃；1057个下缘近点正确从原玻璃改为新窗台。所有原始建筑 records 原样保留，cancel 不写，remove 精确还原，重新 apply 和冷启精确相同，保留件逐字段等于R1。

旧问题3种 seed 8/44/47 剔除6/6/4，22件总剔除中另发现 seed99999 的R1同类6处。用R1独立SAT重新复现99999真实碰撞6件；R2自动跳过、标明确的 left/cornerL 和 right/cornerR 原邻件，不依赖三种固定seed。实际被拒源玻璃中心、近边 ray 原样，未裁切原始窗或角柱。旧含冲突的R1窗口尾部 apply/cancel/remove 全部拒绝；伪造 sourceWindowId、错种子地块亦拒绝。

getter / 继承问题已闭合：真实 createCity 与 createPreviewCity 自有 getter 调用均0；5栋预览 getter0；继承 facade:'trim'、null、toString 会抛错的对象、TRIM 大写近似输入均0饰条且不执行 getter/强转；未对任意Proxy做隔离承诺。

## 真实软件 WebGL2

Chromium158.0.8127.0、SwiftShader；840×600 CSS、DPR .5（420×300实际画布），原始HTML、Trim启动、Trim?facade=off各独立启动和真实种子表单。真实鼠标建造默认陶砖墙板、切换暖斜阳、撤销、恢复原版；真实全景与街面按钮；独立侧/背窗的机位取真实玻璃 ray 命中位置，额外 seed8 原失败窗真实机位。

- seed8：原版/Trim/关闭后八组状态；原版与关闭后的状态及像素全部精确相等，Trim与原版的原建筑源、街道与手建六缓冲、相机、光照、阴影/AO/光场、记录、选件、历史深与修订（7→8→9，记录7→8→7）一致。新增192件，普通全景19像素，真实放置19、暖暮19、撤销19，街面0，背窗4012、左窗6350。原冲突窗 nw_03/main/f1/back/win1 的 source/window/corner 均在，饰条 source记录与 baked ranges 均0；原冲突专门机位原版/Trim/off逐像素完全相同，RGBA SHA69ea62022200edf2c6369b1d96c4a1c0d7c69f9bdb05e12faa01677755b356e0。该固定机位恰好不受其他饰条影响，不外推。
- seed19：实际A/B/A七组完整通过，原版/关闭Trim的状态与像素严格相同；Trim与原版除新增饰条及可见像素外数据全部一致。新增188件，变化像素全景7、真实放置7、暖暮7、撤销7、街面0、背窗1761、左窗6312；同一独立机位与R1良性种子的实测结果一致。

真实UI非法种子019均未改变当前数据、机位、材质。正常流程0 GL错误、页面异常、外联。摄像机近景是独立诊断，普通UI用户不具有这般漫游功能；普通全景仅十几个像素，街面0，不能当成显著全景改善。只建议保留为可选近景显示候选，不直接升格完整通用建造工具。任意旋转棱柱、独立实例道具、真机GPU、触屏、生产、其它样板、内存与旧606均不在本轮验证。

## 证据

- node --experimental-loader ./creative-facade-detail-joint-1/r2/checkout/tools/vw138_three_loader.mjs facade-r2-independent-sol/probe.mjs → probe.log；真实SAT、真ray、原/取消/移除、getter等。
- 同 loader facade-r2-independent-sol/f32.mjs → f32.log；实际烘焙Float32位置/索引与严格实体区间对。
- node --experimental-loader ./creative-facade-detail-joint-1/checkout/tools/vw138_three_loader.mjs facade-r2-independent-sol/r1-extra-counterexample.mjs → r1-extra-counterexample.log；新增 seed99999 的R1碰撞复现。
- python -u facade-r2-independent-sol/browser.py 8 或 19 → browser8.log / browser19.log，实际每组 PNG 与 JSON 分别在 8/19 子目录。
- 因首轮测试脚本把exe误拼到seed子目录，保留browser-initial-path.log；纠正本方独立路径后重跑，不构成产品异常。
