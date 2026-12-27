# API
```js
import {openLayout} from './research/preview/layout_edit/session.mjs';
const session=openLayout(bridge,id,bridge.getHost(id).current);
const old=session.read();
const proposed=session.preview(old,{
 bayCount:5,required:[{key:'leftMargin',op:'==',value:1.25}],
 soft:[{key:'rightMargin',value:0.5,weight:9},{key:'bayWidth',value:3,weight:1}]
});
if(!proposed.ok) throw Error(proposed.reason);
console.table(proposed.state.pending.plan.bays);
console.table(proposed.state.pending.droppedSoft);
// 只在用户确认后调用；或者 session.cancel(proposed.state)
const confirmed=session.confirm(proposed.state);
```
实际前立面 main/front 两角柱局部外缘与当前语义源核对，初始开间以真实 gf/front/glass 连续编号推导；仅参考包络，当前立面有其他形状/细部并不支持任意墙开口写回。plan.bays 包含局部起止/中心/节距和 worldBase 导引点。硬约束 W固定、left/right非负、正整数n和正节距且left+right+n*pitch=W；最多4096间，8eps*W总和误差，坐标塌缩拒绝；软偏好逐项优先可行才接受，不证明全局最优。字段与值非法、旧代/不同楼/外来记录不接受。所有读写绑定当前真实source及原state对象引用，版本过期拒绝；preview不动已确认值，cancel清待确认；lock/unlock清pending，undo/redo遇锁冲突拒绝，新确认截断redo，最多64提交历史。只编辑会话规划，不能当作生成器或实际构件改变，原七数组不动；非恶意JS隔离。
