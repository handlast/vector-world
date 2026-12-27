# DISPLAY-RESOURCE-1 使用指南

适用于本机 Node 24、Git、仓内 Three r180。用于虚构游戏单栋静态显示。预览加载和换代分开，允许旧显示在新的配方生成期间继续读取。真实渲染、设备与旧固定源码验收见 REPORT.md。

## 验证

下载全部归档文件，执行 `sha256sum -c SHA256SUMS`，按下述累计或相对PREVIEW增量路径二选一；原始收件不需要用于使用本工具。前置见 [PREVIEW-CONSUMER-SAVE-1](../PREVIEW-CONSUMER-SAVE-1/GUIDE.md)。

## 安装并保留独立副本

以下命令在同一终端执行。已有干净独立 PREVIEW 副本时，进入该副本，跳过创建目录、克隆和 checkout。勿在原件目录执行。累计补丁已包含 PREVIEW、HOST 与 605，无需再应用散补丁。

```bash
set -e
O=/absolute/path/to/DISPLAY-RESOURCE-1
B=c24d267347167d932f0bc8b84139ff7ddfd53852
W=$(mktemp -d)
git clone -q --no-hardlinks --no-checkout /absolute/path/to/local/vector-world "$W/repo"
cd "$W/repo"
git checkout -q --detach "$B"
git diff --quiet
start=$(git write-tree)
case "$start" in
  031f1e56c44b5c59385326641c1f3e8a7841e388) test "$(git rev-parse HEAD)" = "$B"; suffix='' ;;
  84424abe0a1a79d41cc5a0cb53055e58fe87f0ad) suffix=.incremental ;;
  *) echo '基线不符' >&2; exit 1 ;;
esac
git apply --index --check "$O/forward$suffix.patch"
git apply --index "$O/forward$suffix.patch"
test "$(git write-tree)" = "$(cat "$O/TREE")"
run_display() { node --no-warnings --loader ./tools/vw138_three_loader.mjs "$1"; }
run_display "$O/example.mjs"
run_display research/preview/test_display_resource.mjs
```

## 预览与借阅

最短单读者调用见补丁内 `web/tw-buildings/research/vw-565/README.md`，已在开发方实跑。双读者完整示例见 example.mjs。调用文件以 ESM 方式运行，使用上面的 loader。示例先用真实预览获取 seed 11，再换到 17。一个读者构造 Three Mesh，另一个从同一旧几何计算包围盒。两者归还前旧几何的释放次数应为 0。

- 从 `research/preview/display_resource.mjs` 导入 `createDisplayResources`。用 `createPreview().load` 取得 bridge。调用 `d.swap({bridge,id:recipe.lotId,material})` 返回 ok、id 和 vertexCount。id 是新资源代号。失败检查 reason，旧代保持有效。交换是同步的，`preview.load` 成功撤回旧桥不影响已发布的独立显示快照。
- 每次发布读取一次当前七组缓冲的副本。变色、恢复或重新载入后需重新发布。position、normal、aCol、aUv、aSem 与有效 index 绑定 Three 几何，color 和 uv 别名共用存储。按 `sector.partIds[sector.triangle_member[faceIndex]]` 取成员 ID。只使用可信的现有桥，快照不授予来源验证权。
- 每位读者独立调用 `h=d.acquireReader(id)`。先查 h.ok，再读 `h.read().sector`。在 finally 里 `h.release()`。旧代不能再借，已有读者能继续读取。归还后 read 返回 null，重复归还被拒。兼容旧 `d.releaseReader(id)` 仅限该代第一次且唯一一次借阅。多个读者、重新借阅都用独立句柄。getActive 仅用于即时查看，不延长生命周期。调用 `d.dispose()` 关闭新借阅，已借出的仍须归还。另行销毁预览会话。
- 管理器接管显示几何、单个材质及可选单个纹理，默认 material.map。不会扫描其他材质插槽、着色器或任意场景树。已交付对象按只读使用，归还后丢弃原始引用。JavaScript 无法撤销已取走的对象。勿直接 dispose、改写资源或在借阅中改绑贴图。
- 要跨管理器保留资源，使用同一模块实例的 `createSharedResourceRegistry()`。对每个实际对象分别 `register(alias,obj,kind)` 和 `acquire(owner,alias)`，完成后在同一注册表 `release(owner,alias)`。kind 取 geometry、material、texture。只登记别名不持有。每个注册表内部同名 owner 对相同对象幂等，跨注册表独立。inspect 的 owners 是本地名单，refCount 是全局持有数。一个仍有读者的退休代保留一份所有权。不能识别第一次登记前已经手动释放的对象，不跨进程、模块副本或重复加载的 Three 库。
- 已有生成器可直接导入 `web/tw-buildings/research/vw-565/capacity_lifecycle.mjs` 的 `createCapacityLifecycleManager({buildFn})`。同步函数返回 bakeSector 结果，可另带 material 与 texture。几何交给管理器，即便校验失败也回收。构造函数返回前抛错由它自己清理。几何校验覆盖非交错 position 和三角绘制范围，未实现任意网格修复。外部释放监听器应正常返回，异常可查看 getStats().cleanupErrors，不自动重试。

## 独立城市配置及计数

`createConfigPublisher({scene:new Scene()})` 使用仓内 createCity。调用 `pub.publish({seed:11,count:1,shadowSize:128})`，再传 `{shadowSize:256}`。检查 `pub.getCity().info().shadowSize`。重复传 256 时 deduplicated 为 true。结束执行 pub.dispose()。该城市独占自身资源，请勿将内部对象交给另一个管理器或自行更改城市。配置冻结，未指定值沿用上一次。支持普通对象，拒绝未知字段及相互矛盾的 preset 与 presetKey。

| 字段 | 初始值 | 静态预览支持范围 |
| --- | --- | --- |
| seed | 11 | 正安全整数 |
| count | 10 | 规划器的 1–30 整数 |
| presetKey 或 preset | night | CITY_PRESETS 自有键 |
| on | 全开 | FEATURE_KEYS 的布尔值子集 |
| shadowSize | 128 | 2–2048 整数 |
| aoCell | 3.2 | 0.1–128 有限数 |
| lightFieldSize | 32 | 2–512 整数 |

尺寸限制是本工具的离线输入选择。原子性限同步调用返回后的配置和场景成员。Three 事件可能观察到过渡状态，不承诺撤回外部副作用。发布后的清理及回调异常分开看 cleanupError、callbackError。

`captureRendererInfo(null)` 返回 WAIT_INPUT。只有显式传入 `{allowOfflineValidationOnly:true,contextId:'local',generation:1}` 才计算未核验的输入计数。代次要求非负安全整数，遇到已丢失或查询抛错的上下文会等待。`diffRendererSnapshots` 只比较本模块签发且标签和代次相同的快照，结果始终 UNVERIFIED。标签由调用方填写，不能证明真实设备或上下文身份。

## 撤回

在安装后未改动的同一副本执行。增量逆补丁保留 PREVIEW。

```bash
git diff --quiet
test "$(git write-tree)" = "$(cat "$O/TREE")"
git apply --index --check "$O/reverse$suffix.patch"
git apply --index "$O/reverse$suffix.patch"
test "$(git write-tree)" = "$start"
```

**独立复验限制**：若城市关闭时外部 Scene removed 监听器在对象已移除后抛错，当前 dispose 会抛出并保留旧 city/state 指针；不能把这种异常声明为可靠关闭。移除异常监听器后再正常关闭；此路径待修。正常同步替换及真实资源借阅已验。
