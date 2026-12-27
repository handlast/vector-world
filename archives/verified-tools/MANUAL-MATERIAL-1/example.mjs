import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {resolve} from 'node:path';
const local = path => import(pathToFileURL(resolve(path)));
const {ManualPartTransactionPort} = await local('research/vw_636/manualPartTransaction.mjs');
const {createPartWithOptionalDefaults, applyMaterialChange, applyThicknessChange} = await local('research/vw_659/manualMaterialThicknessConsumer.mjs');
const board=new ManualPartTransactionPort('demo');
const w=createPartWithOptionalDefaults(board,{id:'demo/wall',role:'wood',depthM:.02,widthM:2,height:3,yawRad:Math.PI/6});
const changed=applyMaterialChange(board,w.id,{role:'concrete',color:0x886644},{expectedRevision:board.revision,expectedVersion:w.version});
assert.equal(changed.part.z[1]-changed.part.z[0],.02);
const thick=applyThicknessChange(board,w.id,{depthM:.6,anchor:'min'},{expectedRevision:board.revision,expectedVersion:changed.version});
assert.equal(thick.part.role,'concrete');assert.ok(Math.abs(thick.part.z[1]-thick.part.z[0]-.6)<1e-12);
assert.throws(()=>applyMaterialChange(board,w.id,{role:'wood',depthM:.02},{expectedRevision:board.revision}),/UNKNOWN_MATERIAL_FIELD/);
board.undo();board.undo();assert.equal(board.get(w.id),w);
const sector=board.bake();try{console.log({restoredRole:board.get(w.id).part.role,restoredDepth:board.get(w.id).part.z[1]-board.get(w.id).part.z[0],triangles:sector.tris()})}finally{sector.geometry.dispose()}
