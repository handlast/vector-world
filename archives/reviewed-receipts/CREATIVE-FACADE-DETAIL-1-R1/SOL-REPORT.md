# CREATIVE-FACADE-DETAIL-1 独立 Sol 验收

基树 e9d931ef2ff372e4e31962b8e93dd3af870d41ff，候选 8662dc51a95ac8324283e5e7bd5167821c8e117c；原件 Trim HTML SHA256 2c1fdd05359fce8141fa1bf291832587fce94504c1609955a701726150c08aab。仅普通虚构游戏静态建筑展示，只读，未改源/远端/生产。

## 结论：REVISE，范围有限的画面效果存在，但不能当通用安全方案

1. 独立正向拓扑试验用候选真实 generateStockFacades/createPreviewCity、Three r180 真 mesh、真实 bake 与 memberAt。选择交付原三种之外的种子5、19、71、222、9007199254740991，共30栋、968新增饰条、484实际窗。所有饰条源ID确有原 macro glass，role/detail/变换保持；位于净宽/高与凹槽，不与原窗真实体积相交；新增件与全城原建筑 parts 的独立SAT正体积交叠0。完整原建筑 records、附加后 remove 还原精确。484窗中心由两版实际Raycaster命中相同原玻璃ID，484个靠下缘采样原版玻璃→真实窗台，窗口中部未被封闭。新增饰条的视觉作用本来就是占用边缘的少量空间，而不是完全不挡投影。
2. 按根的广域测试反例，用独立 SAT 算法复验3种真实坏种子：8有6件、44有6件、47有4件窗饰条与既有角柱正体积重叠，共16。典型 seed8 nw_03/main/f1/back/win1/trim_reveal/sill 与真实 nw_03/main/left/cornerL，双方 yaw0、origin[-33.2,-15.789590227109148]、均为矩形棱柱，局部3轴精确交叠0.014979446530342333×0.10500000000000043×0.15500000000000025 m，体积0.00024379049228132285 m³。明确不是边界共面或浮点容差。其他同窗head和 f2/back/win0 右角柱，f3/back/win1左角柱同类冲突。现只检查上下墙带和窗深/净宽，没有将既有角柱约束纳入。必需在真实生成器上检测候选饰条与完整原件正体积交叠，选择无冲突裁剪或明确跳过配对；新增回归必须含8/44/47及跨更多种子。不能仅修改测试排除反例，不能以视觉截图掩盖几何重叠。
3. 伪造附件的 sourceWindowId 传 stockFacade remove，实际拒绝 TRIM_SOURCE_MISMATCH。新的 preview 参数 API 仍需隔离：旧 createCity 的 facade getter 不读取(0次)，新 buildCity 首先解构 facade 导致同一旧入口读取1次、抛 PREVIEW_FIELD_READ；新 preview 继承的 facade:'trim'（无自有字段）也错误启用188件。建议仅在 preview=true 且 Object.hasOwn 时读取，保持默认生产入口对新预览选项不依赖。这是实际输入边界复现但正常UI传自有字符串，并非现玩家普通操作错误。

## 实际浏览器软件 WebGL2（非生产或原生GPU）

真实 Chromium 158、840×600 CSS / DPR .5（420×300画布），原版、Trim、Trim?facade=off 三个独立页面，seed19由真实UI种子表单切换。独立选择真正可见的两个窗户作为近景相机（跳转仅复核用，普通UI无此自由漫游功能）：
- 背窗 nw_01/main/f2/back/win0，观察位置[-33.00842283990933,11.923019214108587,-22.005489233325548]；
- 左窗 ne_01/main/f1/left/win0，观察位置[24.277228762241624,7.170828360617036,-29.63476554272929]。
真实射线先命中对应原玻璃窗才采用机位。普通全部/街面机位用原UI。所有三个入口通过鼠标实际放置相同木/陶砖默认墙板（corner/墙板 8，真实UI默认材料为陶砖）、换暖斜阳、撤销、恢复原光。Trim 7→8→7记录，revision 7→8→9；原手建缓冲在撤销后回归。实际UI非法种子019不改变当前记录、画面或选项，正常流程 WebGL错误0、页面异常0、外联0。原版与 Trim?facade=off 的7组实际状态/像素严格逐位相等（全景、真实放置、暖暮、撤销、街面、背窗、左窗）；Trim与原版所有原建筑源hash、街地/手建六缓冲、板记录、历史深、修订、选择、相机、种子、光照、阴影/AO/光场相等，仅饰条和像素不同。420×300实际126000像素，变化：全景7、真实放置7、暖暮7、撤销7、街面0、背窗1761、左窗6312。原版/回退全景RGBA SHA3019b97ad01e718b935b81cd58a8bca659e91e156df3859a51f6cb27478a389f，Trim全景6cfa7315b54bbb50f17bb15bb83b7895b81bb0073b51659baf05432c3e5946aa，真实UI街面三者一致308c09ba9df1ae59870935eafa6168c14490f390c1b5e47edec2467758cbda58。

实际画面评价：侧背近景玻璃下沿细金属台阶、上缘修边确有变化，窗边能看出层次；但这不是提高街道总体美术质量的主要突破。背窗还被邻栋遮挡大部分，正常工坊无法自由漫游到这些机位；没有增加窗/材质种类、反光、道路植被或光源变化。必须区分实际可见局部与常用玩家视角几乎不变。更重要的是3种新反例证明现方案未达到“无穿模”。建议修完几何边界后作为低风险可选研发成果重验，非默认，不合生产。

## 复跑证据

- node --experimental-loader ./creative-facade-detail-joint-1/checkout/tools/vw138_three_loader.mjs facade-independent-sol/probe.mjs → probe.log（独立良性五种种子，真实射线与输入）
- 同 loader facade-independent-sol/counterexample.mjs → counterexample.log（8/44/47独立SAT冲突）
- 同 loader facade-independent-sol/volume.mjs → volume.log（精确局部棱柱交叠体积）
- python -u facade-independent-sol/browser.py → browser.log；独立实图 PNG / 对应状态 JSON。未验证原生GPU、真实触屏/扬声器、生产入口或任意建筑样板。
