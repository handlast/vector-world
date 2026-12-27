# API
在已有当前 HOST/PREVIEW 桥上，使用用户明确选择的活动面：
```js
import {openVariants} from './research/preview/variant_role/variants.mjs';
const editor = openVariants(bridge,id,bridge.getHost(id).current);
const plan = editor.preview('cool_slate');
const selected = [faceA,faceB].map(face => {
  const {key}=editor.history.source.memberAt(face);
  return plan.candidates.find(row=>row.target.key===key);
});
const result=editor.apply(plan,'paint-group-1',selected);
if(!result.ok) throw Error(result.code);
const back=editor.history.undo(result.state,'paint-group-1');
if(!back.ok) throw Error(back.code);
const again=editor.history.redo(back.state,'paint-group-1');
if(!again.ok) throw Error(again.code);
```
三个预设：warm_terracotta（cladding #c28a6b、mullion #5c3e32、frame #3b2a24），cool_slate（#7b8b9c、#41505e、#26323d），original（空映射，不是恢复命令）。其他角色不改。真实源角色、活动成员索引和 buildingKey(paletteColors) 决定线性色。计划包含 totals/total/active/hidden/candidates/wholeBlock/activeBlock/historyFull；候选绑定当前 state 和当前实际编辑器。数组超过32或不足2、伪造/过期/跨源、隐藏、重复及满额明确拒绝。B的64成功组、顺序撤销重做与A2互斥不改。全楼超限不自动分批；发布快照需再发布。不持久化或联机同步。仅静态CPU工具。
