# ENGINE-CONTRACT-1 使用指南

在 Node 24 运行，使用仓内 Three 和现有 loader。仅适用于虚构游戏单栋静态显示的独立副本。直接看代码可打开 example.mjs。

## 复验

下载本目录全部归档文本，执行 `sha256sum -c SHA256SUMS`。按下列累计或相对DISPLAY增量安装路径择一。前置见 [DISPLAY-RESOURCE-1](../DISPLAY-RESOURCE-1/GUIDE.md)。probe.mjs 需复制到独立克隆仓根再用 loader 运行；原历史对照收件不公开且不影响本包安装。

## 安装和使用

使用新克隆时按下列操作。已有干净 DISPLAY 副本时从设置 start 开始，保留上面的 D 变量。两条路径择一，增量已经包含原三票，无需重复叠加。

```bash
set -e
D=/absolute/path/to/ENGINE-CONTRACT-1
W=$(mktemp -d)
git clone -q --no-hardlinks --no-checkout /absolute/path/to/local/vector-world "$W/repo"
cd "$W/repo"
git checkout -q --detach c24d267347167d932f0bc8b84139ff7ddfd53852
start=$(git write-tree)
git diff --quiet
case "$start" in
  031f1e56c44b5c59385326641c1f3e8a7841e388) suffix='' ;;
  5bb9fa940834264d341befb75a952fcafba3a29e) suffix=.incremental ;;
  *) echo '基线不符' >&2; exit 1 ;;
esac
git apply --index --check "$D/forward$suffix.patch"
git apply --index "$D/forward$suffix.patch"
test "$(git write-tree)" = "$(cat "$D/TREE")"
node --no-warnings --loader ./tools/vw138_three_loader.mjs "$D/example.mjs"
node --no-warnings --loader ./tools/vw138_three_loader.mjs research/preview/test_member_colors.mjs
```

示例应显示 indexStart 7380、24 顶点、288 字节计划范围、重复 0 和 restored true。需要单独复跑资源与预览等前置时，在此仓根执行 `bash "$D/regression.sh"`。

## 接口约定

- 请从 generateBuilding 取单栋 b，按 example.mjs 使用其 parts、paletteColors 和 id 烘焙独立 s。调用者持有并在使用后释放几何。不要将已经发布、借出或仍由其他代码改写的缓冲交给会话。
- 563 的 buildMemberAttributeSpans(s) 只返回当前画面启用的成员。indexStart 和 indexEnd 是有效全局绘制索引区间，右端不含。aColOffsetFloats 和 aColCountFloats 为 Float32 元素。s.apply({macro:false}) 选 detail，s.apply({detail:false}) 选 macro，s.apply() 恢复 all。切换后旧查询返回空，重取范围。写入会话每次按当前版本校验。字符串 ID 只在当次独占副本中查找，不是跨代凭据。
- 564 用 createColorSubrangeSession(s,b)，先检查 applyColor(id,0x123456) 的 ok，再看 changed、version 和 uploadBytes。restoreMember(id) 回到原始 aCol。BAKE_MATCH 表示内容匹配。单参旧接口只提供 DISPLAY_HEX 和 UNVERIFIED，不可用于确认角色校色。
- 567 用 createVariantPrecedenceSession({building:b,sector:s})。setVariant({cladding:0x334455}) 只替换当前活动成员的角色覆盖。setLocalOverride(id,0x123456) 优先，clearLocalOverride(id) 回到该构件的角色色或原始字节。getEffectiveColor 返回输入 hex。隐藏层维持原状。撤回整栋时先切回 all，清除每个局部覆盖并 setVariant({})。每次检查 ok。
- 两者只接收整数 0 到 0xffffff。573 的 setMemberColor 接受其签发的活键和线性 RGB 数组，不能互传。任何会话收到失败结果先检查当前 LOD、来源和缓冲完整性。
- 单模块实例内每份 aCol 存储只允许一个写入者。第二会话构造时抛 COLOR_WRITER_CONFLICT。原样恢复后 dispose 才能交接。dispose 只终止会话，不代替撤销，未恢复的副本请直接丢弃。

## 撤回

在安装后未再修改的同一副本中执行。增量逆补丁保留 DISPLAY。

```bash
git diff --quiet
test "$(git write-tree)" = "$(cat "$D/TREE")"
git apply --index --check "$D/reverse$suffix.patch"
git apply --index "$D/reverse$suffix.patch"
test "$(git write-tree)" = "$start"
```

**范围提醒**：BAKE_MATCH 是创建写色会话时的内容匹配，非跨进程、非后续不变性证明。根额外实际变更打开后原 geometry.position 数组的一项，写色仍返回 BAKE_MATCH；本工具明确限独占可信静态副本，禁止其他写者与外部几何变更。若需运行时源完整性必须另处理，不以该状态为权威门禁。606异常关闭也仍待修。
