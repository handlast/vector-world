# 涩谷站前十字路口还原样板

网页预览：`/previews/shibuya-scramble/`。这是 155×148 米的米制片段，不替换正式战斗地图。路面使用 PLATEAU 2025 道路多边形裁切与并集；标线及路缘大致位置由地理院地图 z18 航拍人工描绘，不是现场测绘，区内地面暂作平面。屋顶只是外轮廓+来源高度，未复刻车站营业层、QFRONT 立面、屋檐、门窗、树冠或交通设施。建筑盒与道路冲突时裁去近道路的代理范围，不将其用作正式碰撞。

## 独立实战入口：shibuya_scramble

运行 `python engine/web_bridge.py`，选择「涩谷站前 · 调查街区 155 × 148 m」，或直接打开 [调查街区实战](http://127.0.0.1:8765/?scene=shibuya_scramble&play=1)。这是与前述美术预览共享底图、立面和路面代码的战斗地图，不是全区复刻。原 10 km 程序城仍是独立地图。范围口径：

- 调查矩形 X=[−76,79]、Z=[−72,76] m；移动半径 71 m，地面金线标示可走边界。场景参数中 200 m 为技能范围上限所需的蓝图半径，不会把调查数据扩大到 200 m，也不在外面生成代理楼。这里适合测交叉口近战、穿墙、登顶，不适合测 300 m 外圈追逃。
- `engine/shibuya_scramble_battle.py` 将同一底图的 23 个建筑部件按稳定几何指纹排序，编译为一层厚的外墙和屋顶，建筑格宽 1.2 m，屋顶顶面与来源高度对齐。碰撞、支撑、VEC1 共享格位。斜墙碰撞为栅格近似，内部空心，未搭建室内楼梯或楼层；模板玻璃、招牌、窗格与真实测量不是一回事。
- `web/previews/shibuya-scramble/scramble_surfaces.js` 在独立预览和同一个战斗画布中共用。8 个部件有美术立面（含 QFRONT、MAGNET、车站）；其余为基础几何。地面使用 2 m 物理格，五条横道为地表涂装；路缘和坡口高差为设计值，不作为独立障碍。
- `web/arena/shibuya_scramble_battle_lod.js` 用随完整 VEC1 帧发送的 JSON 所有权表进行核对。初始画面用调查曲面代替相应格位的绘制，不删除底层格位。楼体受损时仅该部件切回可见体素；纹理和色调会有变化，未实现局部保留屏幕。路面受损时逐格裁掉标线和路缘。重置、恢复后可回到原立面。资源或身份校验失败则保留原始战斗向量，不套错楼体。
- 验证：`python -m unittest discover -s engine -p "test_shibuya_scramble_battle.py"` 与 `node --test web/tests/shibuya*.test.mjs`。运行时 `window.__ANIME_ARENA__.diagnostics.survey` 给出立面数量、横道/坡口数与已回退到体素的部件 ID；其他地图为 null。

## 复现、来源和署名

- 建筑和道路：[国土交通省 Project PLATEAU](https://docs.plateauview.mlit.go.jp/datasets/3d-tiles/)（涩谷，2025 年度，建筑 LOD1 / 道路数据，按[许可与署名](https://www.mlit.go.jp/plateau/site-policy/)加工）。
- 五条横道：[国土地理院・地理院地図](https://maps.gsi.go.jp/development/ichiran.html) 的全国最新写真（シームレス，z18/x232798–232799/y103245–103246；航拍描绘生成素材），仅保存生成的标线坐标，不打包原图；条纹密度近似，不主张还原拍摄版本的每条白漆线。
- 旅游方位核对：[日本国家旅游局涩谷路口](https://www.japan.travel/en/spot/2177/)。
- 米制底图与涩谷/新宿样板使用同一锚点，+X 东、−Z 北。用 `PYTHONPATH=engine python scripts/tokyo_survey/build_scramble_layout.py <city-projection.json> web/previews/shibuya-scramble/scramble_source_layout.json` 重建（独立安装 Shapely）。五条标线均落在道路面或 1 米的源数据对齐容差内，斜穿中心线约 30m。
- 预览沿用已有材质表的 PBR 数值：道路 32、标线 34、人行道 35、楼面 2、屋顶 5；外观颜色可独立校。正式接战时应用同一材质 ID 和世界坐标纹理到网格以及被激活的向量块，而不是给每块重新铺 UV。

## 后续精细接入

1. 确认道路、步道、道路设施和邻近楼实体不堵标线；碰撞/支撑接入单独验证，不把斜纹当路面几何凸起。
2. 用独立部件写语义：楼板/承重、外墙、屋顶/檐口、门窗、道路标线、植物、灯杆/信号灯。近处能通行、命中、碎裂的窗口才开实体洞；远处仅共享材质的窗口遮罩。植被和灯复用已有资产，有来源锚点按来源，无来源补配单独标记。
3. 渐进激活局部可破坏模板；别将演示的平面道路或建筑代理当权威破坏数据。验收原材质在网格→向量块之间连续、命中与碰撞不跳、切区后破坏记录保留。
