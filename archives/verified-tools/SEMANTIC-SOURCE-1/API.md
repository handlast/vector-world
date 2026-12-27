# SEMANTIC-SOURCE-1 · A1 只读语义选择

适用于 Node 24、仓内 Three r180，基于 RESOURCE-CLOSE-1 树 b3042908。仓根执行以下命令。

```sh
node --no-warnings --loader ./tools/vw138_three_loader.mjs research/preview/semantic_source/example.mjs 11 all
node --no-warnings --loader ./tools/vw138_three_loader.mjs research/preview/semantic_source/test.mjs
```

真实入口见 [example.mjs](example.mjs)。参数为正整数 seed 和 all、macro 或 detail。也可从 VW-573 的 createMemberBridge 获取多楼桥。以下调用在持有本次 load 返回的 bridge 和 recipe 期间进行。

```js
const id = recipe.lotId;
const host = bridge.getHost(id);
if (!host) throw Error('WAIT_INPUT');
const source = bridge.semanticSource(id,host.current);
const [row] = source.select({floor:1,facade:'front'});
const hit = source.memberAt(row.start/3);
const exact = source.locate(row.member);
const m = source.resolve(exact);
const ports = source.anchors(hit);
if (m.sourcePart !== ports.member || ports.member !== row.member) throw Error('mismatch');
```

- 只从活桥调用 semanticSource(id,record)。它按引用要求该桥和 HOST 当前的同一份 605 记录。内部 auditBuildingHierarchy 用 605 验证、投影，读取 PREVIEW 的活动七数组副本与实际键。内部的投影和编码函数不签发身份。桥之外的自报 sector、parent、版本、ID 和角色均不能绑定。
- audit() 返回冻结快照。sourceCounts 和 tierCounts 统计全体真实成员的 LOD 和生成段，activeCounts、rangeCount、members 对应当前绘制。start 含、end 不含，单位为活动 index 元素。faceIndex 使用三角形编号。sourceIndex 指向原 parts 和 tags，不是地址。缺原生父级时 parentStatus 为 UNKNOWN_MISSING。width、depth 是原 spec 的 w、d。
- select(query) 按源顺序返回交集。仅接受非空普通对象的可枚举数据属性。只支持 floor（从 0 起的安全整数、multi 或 NOT_APPLICABLE）、facade（front/back/left/right 或实际作用域）、role、lod（macro 或 detail）和 memberId。属性值严格相等，multi 不匹配具体层。房间、材质、列、父级和额外屋面标签缺源时抛 WAIT_INPUT。未知字段、非法值、无活动匹配分别抛 UNKNOWN_FIELD、INVALID_VALUE、NO_ACTIVE_MATCH。重复构件来源不予绑定。输入是 JS 对象，重复 JSON 键必须在解析上游处理。
- locate(member) 只接收实际原件，返回冻结的 {key,address}。key 为本桥已签发的 VW-573 活键。exact_locator.mjs 的 encodeExactLocator 和 decodeExactLocator 处理规范的 UTF-8 长度前缀文本。文本可逆，仅描述地址。resolve 要求当次活键、地址和当前对象三者对应，返回 VW-573 member。单独文本、复制键、同内容新代均不能充当凭据。memberAt(faceIndex) 由 PREVIEW 拾取后返回定位结果。anchors(locator) 解析到同一原件再调用 HOST 并核验。
- 如需另一 LOD 或外部已有合法 host.edit 后的新显示，保留原根和 host，调用 const next = bridge.previewCurrent(id,host.current,'detail')，再用 next.semanticSource(id,host.current)。它按同一原件独立烘焙，沿用初始配色选项，不继承 573 后续改色。并行视图的键互不通用。它不更新父 recipe 或截图请求。结束时 next.dispose()。编辑后所有旧视图查询抛 STALE_SOURCE，旧快照只可作历史数据。恢复相同几何仍需重新取键。根释放或重新 load 会回收全部子视图。请在 finally 内释放 session 或多楼桥。
- 仅支持可信进程内的静态源。改宽深无可信 HOST、派生壳仅供显示，均 WAIT_INPUT。无持久地址迁移、父路径推断、写色会话、生产、物理、破坏、网络、原生 GPU、真实玩家验证。R3 和 VW-425 仍按固定源拒绝。回退时在同一未变候选树使用 SEMANTIC-SOURCE-1 的 reverse.incremental.patch，保留 ENGINE 和 RESOURCE 前置。
