# GROUND-STREET-1 · 独立候选

**OFFLINE_PREP 通过，限虚构静态切片。** 原有 planDistrict → buildStreetscape → bakeSector 路径生成两段共源坡面与紧邻的人行道。消费入口和已实跑示例见 USAGE.md。原页面默认仍展示平地。未提交、推送或发布。

## 版本与安装

| 项目 | 值 |
|---|---|
| 基线 commit | c24d267347167d932f0bc8b84139ff7ddfd53852 |
| 基线 tree | 031f1e56c44b5c59385326641c1f3e8a7841e388 |
| 独立候选 tree | 6ebe69337fc0a82d678c6dd377e15435e74229f4 |
| forward.patch SHA-256 | 6736a3bb7e4a1848f3a0d9ea995bc1ebf12c2457e2a7a67b70d4766247003302 |
| reverse.patch SHA-256 | 54cfb6e185f5800b5012a947eac1cf4b9a91b3088202a112f008358a9efd5b17 |
| 可选预览归档 tree | 926cd4e7fc78a058d4e16bbdd77a4cca14620be9 |
| 可选归档正补丁 SHA-256 | aedb8517bb5a3fbdd44f004ab9b95e5e98e9c20792e40cc582185a21869115b6 |
| 双向组合验证 tree | 7d9d3b0985261d94317a24fd4059301c83f32981 |

在干净的本地仓库执行。以下假定已解包到独立目录，P 为其绝对路径。补丁已含所需原件内核，不另装任何 Helium 补丁或归档。恢复包解码方式见末尾。

```sh
set -eu
P=/absolute/path/to/unpacked
(cd "$P" && sha256sum -c SHA256SUMS)
git worktree add --detach ../ground-1 c24d267347167d932f0bc8b84139ff7ddfd53852
cd ../ground-1
test "$(git rev-parse HEAD^{tree})" = 031f1e56c44b5c59385326641c1f3e8a7841e388
git apply --check --index "$P/forward.patch"
git apply --index "$P/forward.patch"
test "$(git write-tree)" = "$(cat "$P/TREE")"
git diff --cached --check
node --test web/tests/tw-city.test.mjs
# 在此按 USAGE.md 调用。以下是回退步骤
git apply --check --index "$P/reverse.patch"
git apply --index "$P/reverse.patch"
test "$(git write-tree)" = 031f1e56c44b5c59385326641c1f3e8a7841e388
git status --short
```

## 取舍和可复核结果

- intake.log、originals.log 记录首批八原件。恢复包 SHA-256 为 d581d57826f4747e5db3b43d73a02dad802993fe2e8f7758c7ef7767e814772f。逐项检查原始字节，对照两目录，静审、逐份正反应用、跑原测并核树。223、224、465、660、673 各 20，225、227、469 分别 16、14、13。原测通过只说明各自覆盖范围。
- 保留 660 R3 的 s1 种子规范化与文字散列，去掉与本阶段无关的建筑及任意选项。673 R3 的混合、相位、地形函数未换公式。实比 6 种子 × 3 profile × 2 baseY × 48 个 x × 19 个 z，共 32,832 个高度与原件严格一致。文字输入用原 660 散列转 uint64。完整配方和边界进入 ID，冻结对象并在模块内记录签发实例。区块比较须独立实例，实际路段可共享实例。
- 原 223 R2 的有限点、长度及高程采样收进 trace。历史断层取 hills，种子 11 的 (0,0)→(2,0) 和 17 的 (2,0)→(2,2)，旧版均 ATTACHED，高差 0.5845537456829992 m。新版先报 street source mismatch，在合法直段范围也验证拒绝混源。未把该转弯说成支持的正例。未引入 224 路网判交，直线有序相接已排除折返和重叠。225、227 的轮廓与统计、465、469 的地块与临街关系未纳入。
- alternatives.log 为新到四原件的字节核对、分组正反应用与实测，恢复包 SHA-256 为 30f33ea0a39f9ad99ff700a438c4e8d188fe960a749e292a82dbfbd7b6dd2906。第一组相邻端点检查按整数格收紧后沿用。其高度公式偏离 R3，且 ghost 来源获准。第二组更改了地形算法，复制源再覆盖回调为 99 仍被接受，改 baseY 后可复用原 ID。两组均未整体安装。
- city.log、roundtrip.log 为 Node 24.24.0 和仓内 Three.js。旧 10 项及新增 3 组通过。实际切片含 hills 11、4294967307、风铃、37868、45357，valley 11 加 5 m 和 flat 11。x=8/16/24，z=0，种子 11 的中心线依次为 -1.236694803、-0.920872767、-0.446894818 m。每组 352 个非退化三角形，水平投影 144 m²，逐顶点核同源采样与台阶偏移、法线、索引、成员及反向共边。16 对路面与立面下沿共边，11 对段间共边，内部无单边。独立烘焙左右段的 12 个边界点逐坐标相等。负例含历史混源、伪 ID、伪 NaN、同对象、错 world/revision/profile/baseY、长种子、越界、非有限、错端点、折返、非法轴与步长。
- flat-before.log 与 flat-after.log 对照默认、11、23、47、4294967307、风铃。每行依次为输入、构件数、索引数、plan/scene/ranges 摘要、索引和五属性摘要。全量一致。显式切片 flat 走新接口，场景默认入口与原平地模型不动。
- composition.log 记录另外隔离的合装检验。最初工具索引插入点与归档冲突，移开该行后两种应用顺序均已实测。使用其真实 research/preview/buffers.mjs 的 activeBuffers 三次启动 Node 重新生成 11→4294967307→11，七缓冲 A1=A2，B 的 position、normal、uv 变化，index、triangle_member、color、aSem 不变。双方可独立回退。没有运行整套归档功能验收。

## 复跑取证片段

以下片段以标准输入从仓根加载。flat-probe 可在基线与候选分别跑。historical 仅用于另一个已应用原始 660、673、223 的隔离基线。archive-aba 仅用于具备上述可选归档的组合树，独立模块不依赖它。片段以文本提供，不安装进仓库。

```sh
node --no-warnings --experimental-loader ./tools/vw138_three_loader.mjs --input-type=module < "$P/flat-probe.mjs.txt"
node --input-type=module < "$P/historical.mjs.txt"
for seed in 11 4294967307 11; do
  node --no-warnings --experimental-loader ./tools/vw138_three_loader.mjs --input-type=module - "$seed" < "$P/archive-aba.mjs.txt"
done
```

## WAIT

仅证实 CPU 侧构件、三角形和活动缓冲。整街转角和斜线需引入可裁切的实际道路边界及交口分割。街景页面需替换对应完整底板，并同步标线和附属件，当前不能直接叠画。浏览器、屏幕、GPU、生产均 WAIT。没有地块或建筑改动、真实地理、工程、碰撞、破坏或联网实现。

## 私有恢复包

在新目录旁运行，传入恢复包路径。逐文件按原始字节解码并核验。交付包括累计正逆补丁、树、说明、报告、日志、取证片段和清单。上游原件留在其原私有恢复包。

```sh
python3 - package.json <<'PY'
import base64, hashlib, json, pathlib, sys
out = pathlib.Path('unpacked')
out.mkdir()
for f in json.loads(pathlib.Path(sys.argv[1]).read_bytes())['files']:
    data = base64.b64decode(f['base64'], validate=True)
    name = f['name']
    if pathlib.Path(name).name != name or len(data) != f['bytes'] or hashlib.sha256(data).hexdigest() != f['sha256']:
        raise ValueError(name)
    with (out / name).open('xb') as target:
        target.write(data)
PY
```
