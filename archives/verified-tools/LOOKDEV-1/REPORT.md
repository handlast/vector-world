# LOOKDEV-1 · 向量世界静态城市日光

**结论**　两套预设已接入原 /tw-buildings/city/，只用于虚构建筑的独立显示。建议先看图册第 1 页的街面，再看第 4 页同档前后和第 5 页只切换天空反射的实验。没有推送、建远端分支或 PR，产品 main c24d267347167d932f0bc8b84139ff7ddfd53852 未操作。

## 打开与操作

解压 LOOKDEV-1-preview.zip，运行 `python open-preview.py` 或 `py open-preview.py`，需 Python 3.9+ 和 WebGL2。它仅绑定本机，使用动态端口，从原入口打开种子 11 的中性晴日，时间固定在 2.5 秒。时间菜单可切换两种新预设或原三档。空参数页面仍是 stock、11、30 栋、hero、night。Ctrl+C 停止本机服务。包内 28 件源码、依赖和许可逐字节匹配候选树，另含启动脚本和简述。启动脚本与截图均在源码补丁外。

也可在解压目录或已应用补丁的仓库中运行 `python -m http.server 8901 --bind 127.0.0.1 --directory web`，随后打开下列地址。

- [中性晴日](http://127.0.0.1:8901/tw-buildings/city/?seed=11&count=30&cam=avenue&preset=neutral_clear_day&t=2.5)
- [温暖斜阳](http://127.0.0.1:8901/tw-buildings/city/?seed=11&count=30&cam=avenue&preset=warm_oblique_dusk&t=2.5)
- [原默认](http://127.0.0.1:8901/tw-buildings/city/)

精确复拍追加 `&capture=1&fixed=1280x720&animate=0`，视口 1280×720，DPR 1。近景 cam=closeup_office，街面 cam=avenue，远景 cam=aerial。固定每组种子和相机，30 栋，art=stock，原开关全开。原页面的地址参数用于首次加载，时间菜单只切换当前页面，重载以原地址为准。

## 看到了什么

| 原入口新选项 | 太阳仰角 | 环境光 | 雾密度 | 曝光 | 种子 11 的非零深度样点 |
|---|---:|---:|---:|---:|---:|
| A 中性晴日 neutral_clear_day | 44.51° | 0.88 | 0.0018 | 1.00 | 472094 |
| B 温暖斜阳 warm_oblique_dusk | 16.25° | 0.84 | 0.0028 | 1.02 | 394346 |

晴日能分开浅墙、冷灰玻璃和街面背光区。斜阳把左侧外墙和路口照暖，右侧窗框仍可辨识，建筑背光面偏紫。对比原 day 和 dusk，新档的变化比 A 与 B 之间柔和。亮窗来自原 dusk 的夜间系数 0.52 和原灯牌控制，不应将窗户亮起归功于反射。近景投影边缘仍见颗粒，俯瞰能看到街区边界。图中局部大块广告牌仍偏抢眼。

单项变化选用共同天空。两档中，可见天空与反射方向共用天顶、地平线、下半球渐变和城市天光，保留原材质角色、粗糙度、太阳高光和亮窗。反射方向和太阳点积在新分支内限幅。原三档沿用原反射路径。对种子 11 近景做单独消融，在另一份临时解压副本只关闭 sharedSky，同角度同参数。共用渐变使中下排原本发黑的窗格呈现蓝灰层次，对照的每通道平均绝对变化约为晴日 5.88/5.78/5.24、斜阳 5.43/2.96/2.71（8 位）。是解析天空反射，未实现邻楼镜像、真实透射、全局光照、天气或完整 PBR。

## 证据范围

- 独立本地 ART 基线以 60b086bf24ee2de539083231789032951184d3bb 和 9c7ac29492ce8518ccd5242b0c2521561c07c578 双重固定。先复现暖斜阳和错键落入 night、曝光 1.08，以及 constructor 在报错前污染状态。记录见 originals.log。
- 原包批次 0 的 6 补丁及报告与指定恢复件逐字节核对，独立副本重跑合计 50/50，合树 0c56577011aa7989a3e1b7fd8d7ce3555eb9d0ab，精确逆回。VW-632/291 的两套值和父档雾色照用，沿用 VW-645/648 的选择思路，不导入假 uniform、估算 LOD 或新增离线审美检查器。旧 VW-609 R3 补丁 13663 B，SHA256 8537e3f470fa19eb6e9ee38847551c6e88a3ce00ef14027deb6a385601315908，单独在 ART 上测试 6/6，此处单补丁树 378cee5eb2ae4904e14f10eb23f4c6163a769d74，区别于旧档自报树。新实现只移用先烘焙、校验、真实向量原位提交、失败恢复和提交后清理分离。
- 在独立副本先验证 STYLE-SOURCE-1 单包树 18df90a273de93c3f9812e845d6bdb617b9b12fc，再在 LOOKDEV-1 上叠加原件跑 17/17、根探针 6 例和示例，逆回候选。VW-609 原 6 例也在候选上分别跑了原件与仅改导入的集成版，均 6/6。见 compat.log。两包没有整包并进补丁，旧色板和亮窗能力保留独立使用。
- Node 24.24.0、仓内 Three r180。独立正向应用后 68/68，无跳过，含原 web/tests/tw* 43 项、LOOKDEV-1 11 项、既有城市适配器及 VW-162 契约共 14 项。覆盖五款真实材质 uniform、真实 DataTexture、阴影 A/B/A、键名与原型、别名、零曝光、缺向量、NaN、非法线性色和太阳方向、抛错/空值/不完整烘焙、提交失败及旧纹理 dispose 监听抛错。提交成功时可单独读取 committed 与 cleanupError。见 replay.log。
- 种子 11、17、23 各 30 栋，分别 12641、13311、12798 个真实建筑构件。每个街区实查 position、normal、aCol、aUv、aSem、index 和按原 ranges 派生的 triangle_member，逐项哈希、归属和源数据与基线一致。另用原工具导出三组 nw_01 的七件二进制逐字节对比。原版 day/dusk/night 的光照和深度哈希完全一致。原 1024² Float32 影图仍按 69/73/72 个建筑体块烘焙，未新增细部投影。见 geometry.log 和 *-geometry.jsonl。
- 本机 Chromium 158.0.8127.0、WebGL2、ANGLE SwiftShader 软件渲染。通过原 URL、可见菜单、window.__city.set 和固定机位复核。UI 错键、空键、原型键被拒，非法 URL 显式提示 INVALID_PRESET_KEY。基线 readPixels 与候选屏幕 PNG 解码后的同方向 RGBA 哈希 18/18 一致。种子 11 和 23 各 3 个机位，6/6 组 A→B→A 的首次和返回 PNG 字节、像素、LOD、跟踪的 GL 资源数一致，每组 7 个存活纹理、4 个程序。所有抓图均来自原页面。打包后另测启动地址和两档近景，PNG 与源码版完全一致。见 base.log、look.log、base.json、look.json、portable-test.log、pixels.csv。39 张原图含 18 基线、18 新档往返、1 菜单和 2 共用天空关闭对照。
- WAIT 项为原生硬件 GPU、生产和玩家实际交互。资源计数不证明无内存泄漏，截图不提供性能结论。未触及权威几何、碰撞、游戏流程、远程服务、64 位种子路径或引擎。

## 独立应用与回退

| 文件 | 字节数 | SHA256 |
|---|---:|---|
| forward.patch | 28478 | 6b54b78e1823af2103e9e879e56102744e761a3759ca9325c2729a2d8daea773 |
| reverse.patch | 28490 | 73729828dd040bcb164425a28ea7f17b752068559c2a1a59676d57ece8d28bdb |

在单独、干净的本地副本执行。P 为补丁所在目录的绝对路径。累积补丁只依赖精确 ART 起点。不要先应用研究包。

```sh
git checkout --detach 60b086bf24ee2de539083231789032951184d3bb
git write-tree  # 9c7ac29492ce8518ccd5242b0c2521561c07c578
git apply --check --index "$P/forward.patch"
git apply --index "$P/forward.patch"
git write-tree  # 7d4d30569a7fb7013b6dd93dbc3868e212107feb
node --experimental-loader ./tools/vw138_three_loader.mjs --test web/tests/tw*.test.mjs tools/vw138143_city_adapter.test.mjs tools/tests/VW-162-art-acceptance.test.mjs
git apply --check --index "$P/reverse.patch"
git apply --index "$P/reverse.patch"
git write-tree  # 9c7ac29492ce8518ccd5242b0c2521561c07c578
git status --porcelain
```

恢复包内 manifest.json 逐件记录文件名、字节数和 SHA256，原字节按清单路径作为 ZIP 成员保存。图像只放在 shots/。解压后先在包根运行 `sha256sum -c SHA256SUMS`。独立重放可运行 `BASE=/本机/ART仓库 bash replay.sh`。复现几何和浏览器记录时，在新父目录下放 baseline 和 candidate 两份对应树，将证据脚本放在 out/，输出到新的空目录以保留原证据。使用 bash out/verify.sh、设置 CHROMIUM 指向本机 Chromium 后依次执行 python out/capture.py baseline base、python out/capture.py candidate look 及 python out/portable-test.py。浏览器脚本需要 Playwright 与 Pillow，像素统计另用 NumPy。不同硬件和浏览器需各自重拍基线。

## 资料

[视觉任务](https://github.com/handlast/agent-briefs/blob/main/batches/helium-visual-lookdev-learning-20261228-1244.md) · [光照、反射和色调](https://github.com/handlast/agent-briefs/blob/main/batches/research-20261228-1250-lighting-reflection-tone-coherence.md) · [投影体块](https://github.com/handlast/agent-briefs/blob/main/batches/research-20261228-1320-shadow-caster-footprint.md) · [原包复核](https://github.com/handlast/agent-briefs/blob/main/batches/helium-terrain-twin-and-visual-eighteen-review-20261228-1320.md) · [609 R3](https://github.com/handlast/agent-briefs/blob/main/batches/helium-20-rework-g3-20261227-1340.md)
