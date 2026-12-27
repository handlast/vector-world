# EYE-SOURCE-2 · 两栋静态建筑的构件属性

适合编辑器离线复查给定面序号与面内重心权重。输出只读，修改返回的字典不会改动采集或下次查询。新入口一次启动 [VW-425](VW-425-STATIC-REFERENCE.md) 默认两栋、三阶段采集，经 [EYE-STATIC-1](EYE-STATIC-1.md) 提取 R3 记录和顶点数据。没有文件注册接口。不要把索引、摘要或导出的 JSON 当作下次可用的来源对象。

## 应用与调用

需要 Python 3.12、Node 24、Git 以及仓库内 VW-425 固定树对象。以下命令从 handlast/vector-world 根目录运行。把 dir 设为解压目录的绝对路径。补丁已含 EYE-STATIC-1 和 350/351 所采用部分，仅从指定基线应用一次。

```bash
dir=/absolute/path/to/unpacked
git worktree add --detach ../try-eye-source c24d267347167d932f0bc8b84139ff7ddfd53852
cd ../try-eye-source
git cat-file -t 0738805e6b949020a3b9575502c6ccff714609ed
git apply --check --index "$dir/EYE-SOURCE-2.patch"
git apply --index "$dir/EYE-SOURCE-2.patch"
git write-tree
unset NODE_OPTIONS
python3 -B - <<'PY'
from pathlib import Path
from tempfile import TemporaryDirectory
from tools.eye_source import capture
import json

with TemporaryDirectory() as folder:
    pair = capture(Path(folder) / "new")
    for lot, stages in pair.items():
        for stage, bound in stages.items():
            result = bound.read([0, 12], expected_source=bound.source, weights=(.25, .125, .625))
            print(json.dumps(result, allow_nan=False))
PY
```

每次需要未占用的新目录，外层由调用者管理。任一步异常即停止，保留 WAIT_INPUT，不能回退到旧目录或手填摘要。运行信任本机代码、解释器、Git 和独占目录。读取器持有本次核过的内存快照，不监看磁盘后续变化。返回的来源对象限定本次、本栋、本阶段。用原对象传参，即使逐字段复制也会被拒绝。

- count 固定 10，地块 nw_01 和 ne_01。阶段与 seed/revision 为 A1 11/1、B 17/2、A2 11/3。跨阶段不得用相同的 word、构件名或数值相等的坐标替代绑定。
- 传入非空列表或元组，三角序号从 0 起，不能重复。权重按原 index 的三个顶点排序，各在 [0,1]，和距 1 至多 1e-9，通过后再归一化。默认重心。位置为 R3 世界米，UV 为 aUv，geom_normal 来自绕序，shading_normal 为归一化顶点法线的加权单位向量。
- 构件 role、sem_id、lod 和线性反照率直接取自已核验记录，不插值。没有独立材质资产 ID。调用结果可序列化，保留 source、stage、count、tri_id 和 member_id。每个 read 只接收同一组权重。
- 仅测静态显示几何的编辑数据。生产写入、其他地块与种子、动态编辑、屏幕、遮挡和 GPU 都未验证。

## 复验与回退

在上面的独立工作树中运行。若有后续编辑先保留，避免覆盖。

```bash
for suite in vw_visibility_349 vw_watertight_357 eye_static eye_source vw_static_reference
do
    python3 -B -m unittest discover -s tests -p "test_${suite}.py" -v || exit 1
done
git apply --check --index "$dir/EYE-SOURCE-2.rollback.patch"
git apply --index "$dir/EYE-SOURCE-2.rollback.patch"
test "$(git write-tree)" = 031f1e56c44b5c59385326641c1f3e8a7841e388
git status --short
```
