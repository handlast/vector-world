# PREVIEW 同楼外观历史

使用 Node 24 和仓内 Three r180，在仓根执行下方命令。example.mjs 从真实配方和 HOST 进入，按当前楼与活动面取两个不同构件，对比改色、撤销和重做后的七缓冲及 Three Mesh。

```bash
node --no-warnings --loader ./tools/vw138_three_loader.mjs research/preview/appearance_history/example.mjs 11 all
node --no-warnings --loader ./tools/vw138_three_loader.mjs research/preview/appearance_history/test.mjs
```

在已有的全新 HOST_CURRENT 桥上，使用当前楼的两次真实命中。每个请求在用户发起操作时捕获 base。异步到达后直接提交原请求，拒绝后需要重新确认选择和版本。

```js
const history = bridge.appearanceHistory(id,bridge.getHost(id).current);
const base = history.state();
const ops = [faceA,faceB].map((face,i)=>({
  target:history.source.memberAt(face),field:'color',
  value:i ? [0.9,0.23,0.4] : [0.1,0.7,0.3]
}));
const result = history.apply({groupId:'paint-1',base,ops});
if (!result.ok) throw Error(result.code);
const back = history.undo(result.state,'paint-1');
if (!back.ok) throw Error(back.code);
const again = history.redo(back.state,'paint-1');
if (!again.ok) throw Error(again.code);
```

- 每楼每烘焙视图只可选 appearanceHistory 或 localEdits 一种模式，重复打开同模式返回同一对象。开启后裸写、整楼恢复及另一模式锁定至桥释放。曾被裸写的存储不可打开。确需独立新视图由原桥 previewCurrent 创建并明确重选，该视图从源重新烘焙，不继承编辑或容量。撤销无法跨视图。
- 字段仅 color，线性 RGB 三个有限数，闭区间 0 到 1，拒绝负零、洞、额外字段、代理容器、访问器。每组 2 至 32 个不同活动构件，每个目标必须通过 A1 的精确 key 和地址解析。相同 key 重复、跨楼、跨代、隐藏项、复制的 key、非法值会使整组失败。HOST 更新或桥失效后旧会话只保留历史摘要，无法再写。不能把显示副本或字符串当作可写引用。
- state() 是冻结的原引用，包括从 1 开始的 rev、Three colorVersion、cursor（初始 -1）、length、undoId、redoId、limit、used、remaining、maxMembers。apply 和 undo/redo 需要本会话当前 state 的对象身份。undo/redo 还要求确切的栈顶或下一组名。过期回执不能触发撤销，即使回到同样颜色也不行。应保存新返回的 state。只支持顺序操作，包括不相交的组。
- 组名为去掉首尾空白后不变的非空合法字符串，最多 128 个 UTF-16 单元。每会话 64 个成功组 ID，各视图各楼独立。成功的新组删除游标右侧记录，仍保留被截断的 ID。重复 ID 拒绝。全部目标按 Float32 不变时返回 UNCHANGED，整组拒绝且无记录。部分相同时保留完整组，仅计算实际改色顶点。取消只需丢弃尚未提交的请求，不预占资源。成功撤销、重做增加版本，复用已有条目，满额也可恢复。新组满额返回 HISTORY_FULL，不自动淘汰、不清空。既有 A2 的 256 成功 ID 规则保持独立。
- 成功返回 ok、status（APPLIED、UNDONE、REDONE）、groupId、baseRev、state、updatedVertices、stagedBytes、receipt。每项目回执给出地址、成员、活动索引半开区间和本次真实 before、after，均为线性 Float32。常见拒绝码为 STALE_SOURCE、STALE_REVISION、INVALID_TARGET、WRONG_GROUP、EMPTY_HISTORY、NOTHING_TO_REDO、DUPLICATE_GROUP_ID。开会话失败会抛错，普通编辑拒绝返回 {ok:false,code}。
- 仅同步 CPU 显示存储。发布是快照，更新显示需要再次发布。没有屏幕渲染、GPU 上传、存盘、选择性撤销或协作同步承诺。
