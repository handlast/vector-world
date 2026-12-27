# MANUAL-PART-1  静态游戏构件编辑

入口是 [manualParts.mjs](manualParts.mjs)。在仓库根用 Node 24 和仓内 Three r180 运行以下命令。无需安装依赖。

```sh
node --experimental-loader ./tools/vw138_three_loader.mjs --input-type=module <<'JS'
import { ManualParts } from './research/vw_633_635_r5/manualParts.mjs';
const board = new ManualParts('demo');
const a = board.create({ id: 'demo/a', widthM: 2, height: 3, depthM: 0.4,
  tiltRad: Math.PI / 6, yawRad: 0.37, origin: [7, 4], lod: 'detail' });
board.create({ id: 'demo/b', role: 'metal', widthM: 4, height: 1, origin: [-4, 3], lod: 'macro' });
const draft = board.preview(a.id, { axis: 'y', deltaM: 2 });
draft.cancel();
board.resize(a.id, { axis: 'x', deltaM: 0.5, anchor: 'center' });
const copy = board.copy(a.id, 'demo/c', [5, 0]);
board.remove(copy.id);
board.undo();
const sector = board.bake();
try {
  console.log(board.get(a.id).part.meta, board.revision, sector.tris());
  console.log(Array.from({ length: sector.tris() }, (_, faceIndex) => sector.memberAt({ faceIndex })));
} finally { sector.geometry.dispose(); }
JS
```

示例预期宽 2.5、高 3、深 0.4，编辑器修订号 6，36 个三角形依次属于 b、a、c，各 12 个。实际接入可直接取 sector.geometry，在使用结束时释放。若只需要原始 city 对象，用 board.list().map(r => r.part)。导出 createManualVectorPart 与 resizeManualMemberAxis 供低层调用。

## 使用边界

- 创建使用 633 原字段 id、role、color、origin、widthM、height、depthM、baseY、yawRad、lod、seedVal。增加 tiltRad，绕 XY 轮廓第 0 角逆时针转动，单位弧度。yawRad 是另一步城市变换，世界坐标为 [ox + cos(yaw) x + sin(yaw) z, y, oz − sin(yaw) x + cos(yaw) z]。origin 为 [ox, oz]。meta.baseY 记录首角 y。旋转后高指局部边长，不能当作世界高度。
- 仅支持逆时针有序矩形的直挤出。x 沿 0→1，y 沿 1→2，z 沿厚度。deltaM 使用带符号的米数。min 固定低侧，center 两侧等分。目标绝对尺寸可用目标值减当前 meta.widthM、height 或 depthM。编辑域为正尺寸，最多 500 m（含浮点容差），局部轮廓坐标及 origin 各分量绝对值不超过 10000 m。实际 Float32 烘焙须有效。支持 city 调色板角色及 macro、detail。未知创建字段拒绝。
- ID 须以作用域加斜线开头。copy 复制当前形状，偏移为世界 XZ 增量，保留最初 sourceId。generation 在同一会话内递增，编辑只改 version。撤销恢复原快照和顺序，编辑器 revision 继续递增。删除或撤销新增后禁止重用 ID。撤销删除恢复同一代。记录不可变。
- preview 返回冻结的 part 供预览。调用 commit() 提交或 cancel() 放弃。期间任何提交或撤销都会令旧预览失效。resize 为直接提交。undo 为空时返回 null。历史在内存中，适用于小批静态编辑。复制、反序列化或重建对象后局部坐标基准重新开始。需要精确恢复任意历史状态时用 undo，浮点增量链不承诺普遍可逆。
- OFFLINE_PREP。仅验证 Three 静态数据，不生成真洞口。屏幕、原生 GPU、玩家输入、生产接入均 WAIT_INPUT。

## 复跑

```sh
d=research/vw_633_635_r5
node --experimental-loader ./tools/vw138_three_loader.mjs --test "$d"/test*.mjs
node --test web/tests/tw-city.test.mjs tools/vw138143_city_adapter.test.mjs
```

原始 633 R3、634 R5、635 R5 用例与新增入口回归一起运行。新增测试逐三角核对 ID，检查双件六缓冲、反向尺寸与撤销、错参、退役和过期预览。回退时在干净候选上应用交付包 reverse.patch。
