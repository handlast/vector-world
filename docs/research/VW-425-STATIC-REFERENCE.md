# VW-425 工作包 A · 静态建筑公共采集合同

适用范围为 `9b03fe4767bcee809bf2a7d79878bca23d84a215` 的 R3 采集器、验证器和对应的城市源码。结果仅证明这一次运行的静态建筑参考数据。旧观察器、编辑恢复语义和引擎接入仍须另验。原五工具及发布器不经本入口改写。

## 在产品仓库根运行

使用 Python 3.12、Node 24 和具有基线树对象的 Git 工作树。清空 Node 预加载选项。每次指定尚不存在的输出目录，报告写到该目录之外。

```sh
work=$(mktemp -d)
python3 -B -m tools.vw_toolchain.acceptance --out-dir "$work/pair" > "$work/pair.json"
python3 -B -m tools.vw_toolchain.acceptance --with-c --out-dir "$work/four" > "$work/four.json"
python3 -B -m tools.vw_toolchain.acceptance --district --out-dir "$work/district" > "$work/district.json"
python3 -B -m unittest discover -s tests -p test_vw_static_reference.py -v
```

公共 Python 入口为 `tools.vw_toolchain.acceptance.run_acceptance(out_dir, district=False, with_c=False)`。调用方应直接启动此入口并检查本次返回值或命令退出码。只读消费 `<out_dir>/<阶段>/<地块>/record.json` 及同目录下七个缓冲。按本次源、世界、阶段、修订、seed、count、地块和 member_id 共同定位，不能按相同 ID 跨轮拼接。各阶段的原始命令、子进程 PID、输入 blob、输出字节及 SHA256、角色分布、LOD 和覆盖量在标准输出中。Python CPU 和采集子进程自测 CPU 分列，不能相加推断全链成本或渲染性能。

| 运行 | 数据范围 | 阶段与预期构件数 |
|---|---|---|
| 默认 | planDistrict(seed,10) 的 nw_01 和 ne_01 | A1 387+1081，B 578+923，A2 387+1081 |
| --with-c | 同上，在 B 与 A2 之间额外插入 C | C 795+598，采用独立 seed 23 |
| --district | planDistrict(seed,30) 的完整 30 地块，逐栋烘焙 | 12641、13311、12641 |

### 独立性的边界

- 验收方掌握工作树和解释器，指定目录不能已存在。先后核对基线树中的 R3 两个入口、render.mjs 与八个源 blob。每一阶段都重新调用 planDistrict 获取覆盖清单，每一栋都由父进程启动新的 R3 Node CLI，显式传入 seed、count、楼、世界和递增的场景修订号。A1 与 A2 用 11，B 用 17。四阶段模式必须跑完 A1、B、C、A2。C 是静态种子变化，尚未验证编辑分支或动态依赖。
- R3 使用 generateBuilding(lot,seed)、bakeSector、memberAt({faceIndex})。Python 验证器另起生成器逐件核对 lot、身份、几何、角色、LOD、拓扑与属性。每栋实读 position、normal、aCol、aUv、aSem、index、triangle_member，核对非空覆盖、摘要和完整文件集合，返回前再读磁盘。B/C 每栋 position 必须发生变化。A2 七通道与 A1 相同。整个 record 除已逐项核对的场景修订号外执行规范化比较。原始 record SHA 因修订号变化而不同。
- `STATIC_REFERENCE_PASS` 只由当前进程从头运行产生。没有从文件、摘要、ID、PID、nonce 或历史报告导入独立通过的接口。完全复制的确定性字节无法证明采集过程。存档只能复查内容，复验必须新起进程。受信任范围为本地验收代码、Git、Node、Python 及独占输出目录，不提供针对恶意本地主机的远程证明。失败返回非零，超时返回 UNKNOWN，保留现场，换新目录复跑。
- `render.mjs` 第 50、55 行先规划地块再显式传 seed。漏传时两栋分别得到 490、801 件，不能用这些输出支撑影格结论。默认只覆盖 10 栋中的两栋。全街区模式仍为逐栋静态几何，不含区块合批、街景或运行帧。旧工具固定样本不计为全覆盖。

### 未完成的原编号门槛

VW-425 仅落实公共静态参考与反例，通用失败最小化未实现。VW-424 帧页来源、464 局部编辑保留、472 地块移动及接缝、488 参数面边界引用、504 动态依赖及重算、512 局部与全量对照均未获得该入口的独立功能验收。旧观察器、真实 GPU、像素和实战保留 WAIT_INPUT。反向应用本补丁即可回退，采集数据留在外部目录。
