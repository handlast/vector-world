# VW307–314 R2 离线数值真值候选

仅供眼睛、向量编译器开发阶段复查已表示的坐标。只读仓库文件，无需安装依赖。没有接入产品、改动编译器支持范围、修复输入量化、构造交点、决定碰撞或证明像素可见性。回退只需撤下本次新增的工具、测试和文档。尚未落库。

## 复跑

在产品基线 `caaf1f5d991633050d86f4a4e174c7f8f85a7e6c`（树 `7867cd6606afd60f106e06d46d80f05580bbbb5b`）应用单独候选补丁后，在根目录运行。Python 3.12，标准库，源数据须保留原字节。无 Git 写入或网络调用。

```sh
python3 -B -m unittest discover -s tests -p test_numeric_truth.py -v
python3 -B -m tools.numeric_truth > /tmp/vw-truth.json
# 可选，现有静态帧消费测试，Node 24
node --test tests/tw_building_preview.test.mjs
```

第二条命令的 JSON 提供所有输入摘要、字节数、结果及计时原值。缺件或 SHA 不符时退出 2 并输出 WAIT_INPUT。禁止用重新签名或替代场景跳过检查。无计时字段的 `facts` 使用键排序、紧凑 ASCII JSON，9,532 字节，SHA-256 `e1e57de5a248096931ae704cb2ce9f5aede0bc67eba88e178ee33dda9241b2e8`。测试同时独立核对各个符号和边对。

## API 与边界

```python
from tools.numeric_truth import decode, query, polygon

decode(0.1)  # m * 2**e 和约分后的 numerator / denominator
query("orient2d", [(0, 0), (1, 0), (0, 1)])  # SIGNED, +1
query("interval_det2", [[1, 1], [1, 1]])  # DEGENERATE, 0, EXACT_FALLBACK
query("segments", [(0, 0), (2, 0), (1, 0), (3, 0)])  # COLLINEAR_OVERLAP
polygon([[(0, 0), (2, 0), (0, 2)]], (1, 0))  # BOUNDARY
```

- 坐标只收内置有限 float 和能无损表示成 binary64 的内置 int。序列只收 list 或 tuple，拒绝布尔、字符串、非有限、超范围、维数错误、缺字段和未知操作。无效输入返回 `UNKNOWN`、空 sign 和原因。十进制解析、上游减法和 float32 量化的损失不可恢复。两种零按同值处理。
- `det2`、`det3` 取方阵行。`orient2d` 取三个二维点，逆时针为正。`orient3d` 取四个三维点，按 det(A−D,B−D,C−D) 定义。非零返回 ±1。零行列式返回 DEGENERATE、sign 0 和原因。仅 `interval_det2` 对原始 2×2 元素启用 VW309，要求标准 binary64、逐次舍入、渐进下溢及 nextafter。两个单点乘积分别外扩一个相邻值，区间相减再外扩，仅有限且严格排除零才返回 INTERVAL，其他情况精确回退。严禁把已舍入的坐标差当原始点定向的证明。
- `incircle` 取四个二维点，按 ABC 方向归一。INSIDE +1、OUTSIDE −1、COCIRCULAR 0。基三角共线或 D 重合返回 DEGENERATE 和空 sign。没有约束三角化或一般曲面实现。
- `segments` 取 A、B、C、D 两条闭线段，区分严格交叉、共线正长度重合、边界接触、分离。零长度拒绝。组合查询以 status 为准，sign 为空。
- `polygon([outer, *holes], point)` 只收隐式闭环，顶点不重复，末点重复首点也拒绝。总计最多 32 环、512 点，超预算 UNKNOWN。环少于三点、折返、零面积、自交、非相邻接触、洞相交或相切、外置或嵌套洞均返回 DEGENERATE。允许同向共线中间点。先验完整拓扑，再半开射线定位。省略 point 返回 VALID 和各环 winding，查询点返回 INSIDE、BOUNDARY、OUTSIDE、IN_HOLE 或 HOLE_BOUNDARY。洞和外环的方向任意。复杂度随边对数增长。

## 只读样本与结果

- [涩谷底图](../../web/previews/shibuya-scramble/scramble_source_layout.json) 10,489 字节。[来源与限制](../SHIBUYA_SCRAMBLE_SURVEY.md)及 [compile_ground](../../engine/shibuya_scramble_battle.py) 对应同一份输入。采用原 X,Z 数值顺序，文件哈希加零基数组下标定位，保留 source_key、exact 和 fallback 原标记。source_key 可重复。没有重建地块。数据含加工、裁切和代理轮廓，不能全称实测。
- 建筑 23 个中 22 个通过单体环校验，`buildings/1` 首尾同为 [32.22, −72.0]，不接受这种闭合编码。5 组步道均有重复点。这里只报告与研究输入契约不符，不推断产品错误。4 组道路通过，`roads/0` 两个洞各自的首个原始顶点均判为 HOLE_BOUNDARY。建筑本身没有带洞样本。
- 合法单体间仅比较同层不同对象的外环边。建筑共 9,658 对，其中严格交叉 22、共线重合 3、边界接触 14、分离 9,619。道路共 1,311 对，其中接触 8、分离 1,303。详见 `facts.outer_edge_pairs.*.contacts`，例如 buildings/11 边 0 和 buildings/19 边 4 重合一段。边对计数不代表交点数、相交面积、包含关系或三维实体穿透。
- [VW140 归档构件](../../data/VW-140-city-members-sample.json) 24,619 字节。读五个局部 poly，均通过，含记录厚度 0.05 的幕墙和 0.07 的窗缘。厚度只转录元数据。不混合局部坐标系，不把历史导出标作当前帧。所有通过的环取循环连续三点，合计 263 组，负 169、零 7、正 87。
- [静态 VEC1 样板](../../web/tw-buildings/README.md) 清单 2,089 字节及五包 33,276 字节。按现有 tw_preview_roles 布局和预览测试检查头、长度、摘要、坐标有限且唯一。1,842 个中心点原封不动按各包线序取连续四点，1,827 组中负 12、零 1,790、正 25。此序列仅用于数值压力测试，没有推断相邻拓扑、面片或眼睛帧 ID。

## 独立校验与开销

12 项 unittest。独立参考以 as_integer_ratio 同分母放大成整数，齐次矩阵按排列展开，圆内用未平移平方列。线段采用参数方程及共线投影。覆盖所有上述真实定向和边对、3,000 随机有限位值及零/次正规/最大值，种子 314 的全指数组合含 det2 1,000、det3 120、二维 300、三维 220、圆内 160。det2 区间 745 次、回退 255 次，均与整数真值相符。另有极薄、远坐标、输入丢位、无穷、邻点、三点共线往返和非法洞负例。312 指定近下溢反例在 ABC 六种顺序均为 OUTSIDE。310/311 原 R1 完整位串未在输入包中提供，原样重放 WAIT_INPUT。另列新独立反号样本和三维嵌入，精确分别 +1 与 −1。没有执行原 adaptive FAST。

云 Linux x86_64，AMD EPYC 9V74，CPython 3.12.14。一次测得 70,473 原始字节读取、校验和解析 CPU 4.214 ms，离线分析 379.485 ms。另做一次预热后交替测量 41 轮，process_time_ns 计整批 CPU，采用最近秩分位。相同已解码坐标，基准为本工具普通 binary64 直接行列式，候选含输入保护、精确计算和返回对象。两组真实数据普通浮点与精确符号差异均为 0。只比较离线 Python 调用，未测产品增量。

| 批次 | 批 JSON 字节 | 基准 p50/95/99 ms | 精确 p50/95/99 ms | 中位额外 ms | 中位倍率 |
| --- | ---: | --- | --- | ---: | ---: |
| 2D ×263 | 13190 | 0.048 / 0.113 / 2.127 | 4.481 / 9.458 / 29.650 | +4.433 | 93.79× |
| 3D ×1827 | 112391 | 2.294 / 3.416 / 6.360 | 66.589 / 85.442 / 88.904 | +64.295 | 29.03× |

尾数随负载变化，41 轮 p99 为最大值。完整测量文件 VW307-314-offline-evidence.json 的 SHA-256 为 `bde43d2bca7069be818f9e968a4e0c2e2cfcfca3fc15ab6b4b7f0871808bb98c`。实机、GPU、跨语言谓词等价、实时眼睛取样和游戏运行均为 WAIT_INPUT。现有 Node 静态消费测试只能佐证帧格式。

## 来源与交接

原输入 VW307-314-R2-reviewed-inputs.json，61,423 字节，SHA-256 `edb320db25ca68b73384591e2fc9af8b3f3408f337f9e060e695761941b096b7`。原基线 `b93a871c35bd0dce1042d9039769348a818dca87`。8 个 text 按 UTF-8 分别核 SHA 并在原基线独立检查可应用性。原件不用安装。308 位解码和有理数、309 的单点区间、310–312 精确公式、313 的线段与半开射线经统一入口改编。307 仅静态线索；314 原正常样本未用作门禁。任务账本查阅版本 `8db8e7a31e44286a8c2d18360b881e4aa58f037c`。

取得原输入后可单独核对，无需执行补丁代码。下列命令在仓库根目录运行，原件路径作参数。

```sh
python3 - /path/to/VW307-314-R2-reviewed-inputs.json <<'PY'
import hashlib, json, os, pathlib, subprocess, sys, tempfile
data = pathlib.Path(sys.argv[1]).read_bytes()
sha = lambda b: hashlib.sha256(b).hexdigest()
if sha(data) != "edb320db25ca68b73384591e2fc9af8b3f3408f337f9e060e695761941b096b7":
    raise SystemExit("WAIT_INPUT digest")
obj = json.loads(data)
if obj["base"] != "b93a871c35bd0dce1042d9039769348a818dca87" or len(obj["files"]) != 8:
    raise SystemExit("WAIT_INPUT baseline/count")
with tempfile.TemporaryDirectory() as tmp:
    env = dict(os.environ, GIT_INDEX_FILE=os.path.join(tmp, "index"))
    subprocess.run(["git", "read-tree", obj["base"]], env=env, check=True)
    for i, f in enumerate(obj["files"], 307):
        b = f["text"].encode()
        if f["name"] != f"VW-{i}.patch" or sha(b) != f["sha256"]:
            raise SystemExit("WAIT_INPUT " + str(i))
        subprocess.run(["git", "apply", "--cached", "--check", "-"], env=env, check=True, input=b)
        print(i, len(b), sha(b))
PY
```

待独立审查后才建议在研发索引第 3 节登记 OFFLINE_PREP，链接本文、tools/numeric_truth 和 tests/test_numeric_truth.py，注明严格二进制数值域、仅静态复验、无运行时接入及上述 WAIT_INPUT。此候选未改索引。
