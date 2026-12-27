# LOCAL-EDIT-COMMAND-1 · VW-461 / VW-463

离线静态显示。适用于 SEMANTIC-SOURCE-1 树 2f3891cb807c142bbf6e3f28dbca3c50e3dbba2d，Node 24，仓内 Three r180。仓根执行以下命令。

```sh
node --no-warnings --loader ./tools/vw138_three_loader.mjs research/preview/local_edit_command/example.mjs 11 all
node --no-warnings --loader ./tools/vw138_three_loader.mjs research/preview/local_edit_command/test.mjs
```

[完整示例](example.mjs) 从 createPreview().load 开始，选中一个实际三角形对应的构件，写色后发布独立 DISPLAY-RESOURCE 快照并用 Three Mesh 读回，最后恢复原色。参数为正整数 seed 和 all、macro 或 detail。已有桥时，使用当前 lotId 和实际拾取的 faceIndex。

```js
const host = bridge.getHost(lotId);
if (!host) throw Error('WAIT_INPUT');
const edit = bridge.localEdits(lotId,host.current);
const {source} = edit;
const hit = source.memberAt(faceIndex);
const part = source.resolve(hit).sourcePart;
const target = source.locate(part);
const cmd = {cmdId:'paint-1',target,baseRev:edit.state().rev,
  intent:'exact',field:'color',value:[0.12,0.44,0.73]};
const result = edit.submit(cmd);
if (!result.ok) throw Error(result.code);
const retry = edit.submit(cmd);
if (retry.status !== 'REPLAY') throw Error('retry failed');
// 在没有其他变更时立即恢复这一件。若期间有新编辑，原 baseRev 会失效。
if (result.status === 'APPLIED') {
  const restore = edit.submit({...cmd,cmdId:'restore-1',baseRev:result.rev,value:result.receipt.before});
  if (!restore.ok) throw Error(restore.code);
}
```

## 契约

- 唯一绑定入口为真实 bridge.localEdits(id,host.current)。每栋每份烘焙一次，重复取回同一会话。多栋可用 createMemberBridge。先前已调用裸写者的存储拒绝打开，需从根桥 previewCurrent(id,host.current,lod) 建立全新视图。开启后仅本会话能调同一份 PREVIEW setMemberColor。裸写和整栋 restoreBuildingColors 返回 EDIT_SESSION_ACTIVE。未开启的楼保持原有接口。无跨写者同步，不在同一存储使用 ENGINE 写者。结束在 finally 释放所属 preview 或 bridge。已有快照保持独立，展示新状态须重新 swap。
- source 为 [A1](../semantic_source/README.md) 活来源。可先 select 查询，由调用者明确选定实际 member 后 locate。拒绝自动取中心、多目标、数组和额外字段。target 只含 key 和 address。每次提交含重试都经 A1 resolve，核对 HOST 当前记录、版本、实际原件、标签和活动键。对活动索引另检顶点独占。源变更后重开视图，恢复同一内容也须重选。地址、ID、复制键、旧回执和自报 revision 都不能授权。
- submit 仅接受一个包含示例中全部六字段的普通 JS 数据对象。cmdId 为无首尾空白的非空有效字符串，最多 128 个 UTF-16 码元。baseRev 为正安全整数。intent 和 field 仅支持 exact 和 color。value 只接收三个有限的 0 到 1 线性 RGB 分量，含端点，拒绝负零、hex、稀疏或附加属性数组、代理和访问器。无 JSON 命令入口。解析 JSON 后已被上游覆盖的重复键无法辨认，外部解析必须先拒绝重复键。
- state() 返回冻结的 {rev,limit,receipts}。楼内编辑版本从 1 开始，独立于 HOST 代次、颜色属性版本 getColorVersion(id) 和回执数量。每栋最多 256 个成功 ID，满额拒绝新 ID，旧回执仍可重试。同桥各楼禁止复用已成功 ID，各独立桥可用同一 ID 加当前新选择。回执仅存描述、原色、请求值和版本，不能用作活键。底层两个模块只处理数据，不能签发身份或写桥。
- 成功返回 {ok:true,status,rev,updatedVertices,receipt}。APPLIED 仅写一件并推进一次版本。与实际 Float32 颜色相等时 UNCHANGED 记录新 ID，版本与缓冲不动。同 ID、目标、原 baseRev 和原数值完全相同返回 REPLAY，携带当前 rev 与当时的 receipt，永远不重写。即使两个合法值舍入后相同，换请求值仍为 CMD_ID_PAYLOAD_CONFLICT。失败返回 {ok:false,code}，例如 STALE_REVISION、STALE_SOURCE、INVALID_TARGET、UNSUPPORTED_INTENT、LEDGER_FULL。失败不占 ID。绑定和 A1 查询错误抛异常。
- 仅支持可信进程内、单线程、当前可见且原色均匀可恢复的静态构件。恢复是一次新命令，需留有回执容量。也可释放视图并从原配方重建，从而放弃整份改动。无完整撤销栈、持久键、跨代迁移、批量原子操作、任意材质或几何编辑。改宽深、派生显示壳、固定源 R3/VW-425、屏幕、GPU、实战与网络均 WAIT。回退代码用同包 reverse.incremental.patch 回到 A1，或在累计路径用 reverse.patch 回到 c24d267 的索引树。
