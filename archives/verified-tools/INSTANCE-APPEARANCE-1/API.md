# API 与边界
从仓根导入 openInstance(root,id,record)。同一真实 root bridge 的 current 记录调用两次；每个子视图独立重烘且不继承根或其他视图局部改色。
```js
import {openInstance} from './research/preview/instance_appearance/instance.mjs';
const a=openInstance(bridge,id,bridge.getHost(id).current);
const plan=a.preview('warm_terracotta');
// userSelected 为本计划明确选好的两个至32个原行引用。
const applied=a.apply(plan,'paint-1',userSelected);
if(!applied.ok) throw Error(applied.code);
const loan=a.borrow();
try {
  const {mesh,state,triangle_member,partIds}=loan.read();
  scene.add(mesh);
  // 只作显示和位置变换，不裸写几何或材质，不主动 dispose。
  scene.remove(mesh);
} finally {loan.release();}
const undone=a.undo(applied.state,'paint-1');
if(!undone.ok) throw Error(undone.code);
a.close();
```
每次成功编辑撤销旧借阅读取资格；旧资源仍持有直到 release。重新 borrow 才取得新版本。借阅核验七缓冲、布局、别名、实际成员、版本、实际Mesh材质色；仅当前期待快照，不抵御检查间改后复原或恶意运行时。失败编辑不撤销现有有效读取。失效/异常借阅释放后重借；关闭根或子桥后旧借阅不再可读，仍必须释放；最后合法持有人释放触发真实 Three dispose 事件。不代表GC或GPU显存回收。不要重复创建全套，只用现有B历史/variant真实写口。两份独立快照无底模共享，真实共享收益与性能未验证。
