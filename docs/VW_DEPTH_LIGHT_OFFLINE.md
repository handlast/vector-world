# VW260–267 R2 受限离线联合验证

**OFFLINE_DISPLAY_ONLY**。基线 handlast/vector-world `b93a871c35bd0dce1042d9039769348a818dca87`，tree `33853e1eaf7869109c66f15a1d7419a2fb66cfb9`。只新增 tools、tests、docs。运行时没有导入本工具。真实展示网格与实验性 CPU 观察输出可读，深度由离线数学投影生成。产品眼睛、编译器接入仍为 PARTIAL。硬件、原始画面和真实帧耗时均为 WAIT_INPUT。

## 复跑

在精确基线应用文本补丁后，从仓库根目录运行。使用 Linux x86-64、Node 24.22.3、Python 3.12.14、仓库内置 Three.js，保留 LF。无联网或安装步骤。将 OUT 设为仓库外新目录。

```sh
OUT=$(mktemp -d)
node tools/vw_depth_light/capture.mjs > "$OUT/display.json" 2> "$OUT/capture.json"
python3 -B tools/vw_depth_light/compose.py "$OUT/display.json" > "$OUT/measurement.json"
python3 -B tests/test_vw_depth_light.py -v
node --test web/tests/typed_shape_eye.test.mjs
node --test tools/vw138143_city_adapter.test.mjs
sha256sum "$OUT/display.json"
python3 -c 'import json,sys; print(json.dumps(json.load(open(sys.argv[1]))["report"],indent=2))' "$OUT/measurement.json"
```

仅接受该生成器的单一快照。JS 在执行前校验 18 个依赖文件的有序聚合 SHA-256，Python 对四份原核及快照逐字节校验。快照 1,231,909 B，SHA-256 `ae859a4be886a7911dd97faebaea7ed3d87584a7889044910b41ccef44e99e31`。缺文件、截断、追加、换序、相机或 ID 漂移均阻断。不同平台若序列化浮点数有差异，先复核环境与原始证据，不自动更换摘要。摘要固定复跑输入，来源仍要通过干净基线重新生成来核实。这不是任意 JSON 导入接口。只将两条命令成功退出的输出视为有效。

## 输入、真值和输出

1. `web/tw-buildings/city/render.mjs:createCity` 生成 seed 11、count 1、night 默认开关的展示区。读取 city-block-NW 原始 Float32 位置、线性 aCol、Uint32 索引，检查矩阵、正面、drawRange。按 bakeSector 的 macro/detail 范围关联 nw_01 的全部 387 个构件和 4,644 个三角形。另建同配置的 `tools/vw138143_city_adapter.mjs:openDisplaySession`，逐构件比对 inventory 和 streams 的 owner、label、资格、索引。保留原有 `TW/373b13d/display-v1` 元组作为展示 UID，名称中的旧版本串不代表当前提交。UID 仅在该布局与快照内解释。
2. 固定对称正交相机，眼点 (5,14,15)，目标 (−19,14,−17)，Y 向上，单位米，宽高均 32 m，近远 1、80 m。65×65，左上原点，整数像素中心偏移 0.5。Python 重心坐标光栅化，取最近轴向米数 d，编码 round((d−1)×16777215/79)。保留 16777215 清屏，碰撞即拒绝。禁用反向 Z、透视、外部矩阵和任意相机。
3. Three.Raycaster 在独立正交相机上对原 mesh 做全格射线求交，记录最近面集合、距离、视空间点和几何面法线。Python 不使用这些真值生成深度。两路分别将 1e−9 m 内的最近面并列，核对完整集合。第三条测试先验证每个构件恰好具备轴对齐盒子的八个角，再用解析区间交集核对全格距离、身份集合和受理法线。三路共享原始展示几何，无法检出源资产本身的共同错误。
4. VW261 只执行正交反投影。VW262 支路只算正轴向米数的 min，背景 −1，65→33→17→9→5→3→2→1，回到原始射线足迹暴力校验每格。无均值、单像素输入、ragged 或 GPU mip 结论。VW263 限中心及四邻全属同一唯一四边形，深度跳变上限 0.8 m，放弃裁边、并列和跨面。独立用射线构件与法线验证筛选结果。
5. VW266 使用来自展示缓冲的线性 aCol。设环境项为 0.2×aCol，直射项为 0.7×aCol×max(0,n·(0.6,0,0.8))，自发光固定为 (0.01,0.02,0.03)。诊断 AO 为 0.35、0、已烘焙时输入 0.35 并跳过重复变暗。分别用独立射线法线与闭式表达式核对。这里没有估算真实 AO、还原材质或执行城市着色器。
6. display.json 的 triangles 为 [构件索引, 三个顶点索引, 线性 RGB]，与 positions、ids 对应。oracle 为 [第一命中三角形, 米数, 视空间点, 法线, 并列集合] 或 null。measurement.json 按行优先存放 depth24、triangle、rasterM（80 表示空）、ties、minLevelsM 和 samples。triangle 为 −1 表示空，−2 表示并列。samples 依次为 null、[点,null] 或 [点,法线,常规光,AO零光,烘焙保护光]。未受理点禁止填补。report.timing 每次变化，其余数据复跑应一致。

## 此次实测与边界

4,225 点中 1,981 空，2,244 命中，含 115 个并列点。按唯一面识别 121 个构件。1,808 个命中点未通过邻域或唯一性条件，436 个点涉及 31 个构件，可检验法线与三组光照。深度字与最近面集合全格一致。5,723 个 min 格含原层。最大误差如下。

| 比较项 | 最大误差 | 拒绝上限 |
|---|---:|---:|
| 量化前轴向深度 | 2.132e−14 m | 1e−9 m |
| 反投影三维距离 | 2.353e−6 m | 2.36e−6 m |
| 层次最近深度 | 2.353e−6 m | 2.36e−6 m |
| 法线夹角 | 0.00016427° | 0.001° |
| 线性颜色单通道 | 1.559e−6 | 1e−5 |

每隔 8 点另查一次完整展示会话的 project。81 条中 31 条命中同 UID，距离最大差 1.4211e−14 m，49 条双方皆空。**(56,48) 只在完整场景命中树冠，36.78374 m**。单栋背景不能证明视线无阻或世界为空。此项是实验性 CPU 展示观察，未观测实际提交、画面、遮挡或游戏对象。

云端 AMD EPYC 9V74，Python 预热 1 次后 9 次 process_time_ns 中位数。光栅 17.48 ms，组合 16.61 ms，校验 26.26 ms，整段独立中位数 62.34 ms，墙钟 62.43 ms。排除 JSON 读写与 Node。Node 单次建场和索引联查进程 CPU 604.01 ms，射线 751.91 ms，墙钟分别 373.64 和 665.91 ms，进程 CPU 可含多线程。数据只描述本机离线诊断，不能据此推算帧率或引擎增量。

原始块的五个属性和索引数组 byteLength 合计 613,008 B。实际序列化 24 位小端深度 12,675 B，SHA-256 `8476b58a77f370352545303fdf621167a6d0548f6c84a6f74762314d5e48f71c`。不含 Python 堆开销。未使用 266 的理论显存估算。

## R2 范围和缺口

原基线 `7a505ccd74d3570e982eacd9a4bc7ee198f22bf1`。输入 JSON SHA-256 `0bdf67bac741267f6f1e99a1edbeac9a41356ecffa133d781409184f2b52734e`。八份原补丁分别在旧树校验，26 项原测独立复跑。仅复制 261、262、263、266 原模块，保持字节不变，受限入口在 compose.py。260 仅静态符号 PARTIAL，无法判定活调用。264、265 只可作局部说明，非有限值及 sigma=0 等缺口仍在。267 可被构造数组通过，完全不参与验收。原核的其他函数或宽泛文档不扩大联合范围。

尚缺同一权威几何及向量编译产物的 owner/member、版本、变换和材质来源，真实观察者同帧提交、相机矩阵和深度附件、眼睛原始输出与像素的对应证据。typed_shape_eye 的单元测试只能验证已有接口。未运行游戏、未验证可玩性、碰撞、人物、材质或 GPU。后续须另行授权，取得同帧资料与硬件计时后再评估。移除本补丁新增的八个文件即可撤销离线工具。
