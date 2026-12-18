# 东京实景底图预览
默认地图不变。将 UTF-8 JSON（或 gzip JSON）路径传给启动进程的 `VECTOR_TOKYO_SURVEY`，再选择 `tokyo_10km`，即可用来源建筑体块替换外圈程序生成楼群。WebSocket 协议不变，新增可选 `macro_city.survey` 说明。这是只读观景覆盖层，不是完成的战斗地图：旧战斗核心保留，外圈新体块不参加碰撞或破坏。

```json
{"schema":"tokyo-survey/1","wards":[{"id":"shibuya","source":"https://example.org/source","coverage":"source and spatial extent","buildings":[[139.70055,35.6695,21,14,19.5]],"landmarks":[["参考点",139.70055,35.6595]]}]}
```

所有建筑行都按 WGS84 `[经度, 纬度, 东西宽, 南北深, 高]`；尺寸单位是米，拒绝空值与非有限数。在涩谷统一参考点建立局部 WGS84 平面：向东是 +X，向北是 -Z，1 单位 = 1 米。绝不拿缺失高度伪装成来源实测。每个区块最多 140 个低楼代理，永久天际线最多 384 栋；保留来源计数和裁切数量，不将抽样宣称为整区建筑均进入战斗。高度来源可包含 PLATEAU 的模型/推定值，不当作逐栋实测高度。旧核心、天空、体素技能与材质编号均不变。

- 建筑与道路：国土交通省 [Project PLATEAU](https://www.mlit.go.jp/plateau/)；核对所用区包、年度、LOD 与[再利用条款](https://www.mlit.go.jp/plateau/site-policy/)，按来源署名。本代码仓库不包含从第三方下载的全量源包。
- 地形验收用单独的 [国土地理院 DEM10B](https://maps.gsi.go.jp/development/demtile.html) 离线截图；它未用于碰撞、走路、技能或破坏模拟。
- 后续次序：同一地图接入真实路面轮廓和地形碰撞，再做站区近景、楼体立面、室内和破坏代理；不把方向轴对齐的建筑盒当原始足迹。

复现脚本和固定来源清单见 [scripts/tokyo_survey](../scripts/tokyo_survey/PLATEAU_BUILDINGS.md)。道路脚本要为两个区分别运行，并用同目录的校验脚本检查；它需要单独的 GIS 依赖，不是游戏启动依赖。区界来自国土交通省 [国土数値情報・2025 年行政区域数据](https://nlftp.mlit.go.jp/ksj/gml/datalist/KsjTmplt-N03-2025.html)。下载源瓦片、缓存、生成后的地理包和 Python 依赖不要加入仓库。
