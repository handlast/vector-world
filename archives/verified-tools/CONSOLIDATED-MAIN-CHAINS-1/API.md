# 静态建筑公共入口

在基线 `c24d267` 的合装候选中，从仓根用 Node 24 和仓内 Three r180 运行。这里仅处理虚构游戏的离线建造、编辑与展示数据。公共入口只取已有函数引用，导入时不创建事务、楼或显示资源。配方检查依赖 Node 文件系统，浏览器画布仍从 `tools/editor_gesture/index.mjs` 直接导入。

```bash
node --no-warnings --loader ./tools/vw138_three_loader.mjs --input-type=module <<'JS'
import {source, freebuild, style, constraints, display} from './research/preview/index.mjs';
import {MeshBasicMaterial} from 'three';

const board = new freebuild.ManualPartTransactionPort('desk');
freebuild.createPartWithOptionalDefaults(board, {
  id:'desk/a', role:'wood', widthM:2, height:3, depthM:0.02, color:0x7a5533
});
const piece = board.bake();
try { console.log(board.get('desk/a').part.z, piece.tris()); }
finally { piece.geometry.dispose(); }

const bridge = source.createMemberBridge({seed:11,districtCount:10,lod:'all'});
const pool = display.createDisplayResources();
try {
  const id = 'nw_01', record = bridge.getHost(id).current;
  const layout = constraints.openLayout(bridge,id,record);
  const variants = style.openVariants(bridge,id,record);
  const plan = variants.preview('warm_terracotta');
  if (!plan.ok) throw Error(plan.code);
  console.log(layout.read().plan.kind, plan.active); // 仅列选择，不自动改色
  const material = new MeshBasicMaterial({vertexColors:true});
  const publication = pool.swap({bridge,id,material});
  if (!publication.ok) { material.dispose(); throw Error(publication.reason); }
  const reader = pool.acquireReader(publication.id);
  if (!reader.ok) throw Error(reader.reason);
  try { console.log(reader.read().sector.triangle_member.length); }
  finally { reader.release(); }
} finally { pool.dispose(); bridge.dispose(); }
JS
```

| 调用域 | 直接调用 | 所有权与限制 |
|---|---|---|
| source / eye | `createMemberBridge`、`createPreview`、`plannedRecipe`、`saveRecipe`、`decodeExactLocator` | 当前 HOST 的 `bridge.semanticSource(id,record)` 发出定位器。地址只能解释数据，无权代替真实 key。换代重取当前记录。固定 EYE-SOURCE-2 与屏幕观察 WAIT。 |
| freebuild / edit | `ManualPartTransactionPort`、`ManualWallOpeningSession`、`createPartWithOptionalDefaults`、`previewMaterialChange`、`applyMaterialChange`、`previewThicknessChange`、`applyThicknessChange`、`attachEditorGesture`、`createEditInput` | 手建件使用自己的 board，建议同时传预期 revision 和 version。显式选材和厚度独立。尺寸输入另有 host，仅 count=10、11/0/nw_01 或 17/1/ne_01。预览几何由调用者释放。 |
| style / appearance | `openVariants`、`openInstance` | 仅在原始计划中明确选择 2–32 行再 apply。用返回状态和同组 ID 撤销。一个存储只能选择 `bridge.localEdits` 或 `bridge.appearanceHistory`，后者由 variants 复用。实例单独重烘、归还 loan 后关闭。ART4 WAIT。 |
| constraints / plan | `openLayout`、`openOrnament`、`openSeam` | 同一 bridge、id 和当前 record，同一 layout 与其当前状态。仅 PLAN_ONLY，旧快照拒绝。导引 lines 由调用端 dispose。 |
| display / resources | `createDisplayResources`、`createSharedResourceRegistry`、`createConfigPublisher` | 仅显式发布显示副本。swap 成功转移材质，读者必须 release，最后一次归还才可回收。不要对借阅对象直接 dispose。 |

修改尺寸后，只可将已提交的 `frontageW`、`lotDepth` 与 seed、districtCount、lotId 一起交给 `source.saveRecipe`，再以新 `source.createPreview().load` 重建。保留 preview 引用并最终 dispose。偏离原规划尺寸的结果为 UNVERIFIED，不能获得当前 HOST 或调用其规划与历史接口。两个手建事务、不同桥或同名构件均不能互借身份。自动配色不写回手建件。

## 从仓根复跑

```bash
set -e
for d in semantic_source variant_role layout_edit ornament_plan seam_plan; do
  node --no-warnings --loader ./tools/vw138_three_loader.mjs "research/preview/$d/example.mjs"
done
node --no-warnings --loader ./tools/vw138_three_loader.mjs --test research/preview/editability_aba/consumers.test.mjs
```

独立 A/B/A 读取留在 [editability_aba](editability_aba/README.md)。原有导入路径仍可使用。完整累计安装与反向补丁见候选外层说明，历史目录中的增量步骤只适用各自原基线。原生鼠标、浏览器画面、GPU、真实像素、持久化及生产均 WAIT。
