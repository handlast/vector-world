# API
```js
import {openLayout} from './research/preview/layout_edit/session.mjs';
import {openOrnament} from './research/preview/ornament_plan/session.mjs';
const record=bridge.getHost(id).current;
const source=bridge.semanticSource(id,record);
const target=source.memberAt(faceIndex);
const layout=openLayout(bridge,id,record); // 已有会话时沿用
const editor=openOrnament(bridge,id,record,target,layout,layout.read());
const result=editor.preview(editor.read(),{
 style:'rect',fixedIndices:[0,1,2],tol:1e-3,
 deltas:[[0,0,0],[0,0,0],[0,0,0],[.002,.003,.005]]
});
if(!result.ok) throw Error(result.reason);
const snapshot=editor.lines(result.state);
try { console.table(result.state.pending.residual); scene.add(snapshot.group); }
finally { snapshot.dispose(); }
editor.cancel(result.state);
```
真实活动sign（gf/front/signFace、media/front/panel、roof/crownF）或frame（gf/front/frameT/L/R数字）正面四角；源、当前布局、真实活动身份与版本绑定，改布局/换代/换载则旧计划无效。四个相对原轮廓三维偏移，不累计，每点最大原短边20%，锁点禁止移动；精度退化和无唯一方向拒绝。三非共线锁确定面，四锁非共面拒；投影最小正交距离，矩形首边定向，圆是受限均值半径候选，不声称全局最优。圆64点边界，矩形4；sourcePlane/inputPlane/projectedPlane/boundaryPlane/shapeFit/edgeRadial/movement/sourceMovement 分项报告，比较用双精度真实值；四角误差低不等于整段边误差低。七独立 CPU 线层需由持有人释放，未证明真实屏幕。确认生成器写回不支持；玩家可丢弃或更换提案，任何结果不自动修改源。
