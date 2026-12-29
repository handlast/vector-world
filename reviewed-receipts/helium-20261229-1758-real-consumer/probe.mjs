import { ManualPartTransactionPort as Board, buildManualPartFromSpec as build } from './lane/research/vw_636/manualPartTransaction.mjs';
import { bakeCreativeParts, deriveCreativeParts } from './lane/tools/creative_corner/creative_material_consumer.mjs';
import { createDragPreviewController as ctrl } from './lane/tools/creative_corner/drag_preview_controller.mjs';
import { buildAndVerifyDiagonalWall as diag } from './lane/tools/creative_corner/diagonal_wall_path.mjs';
import { preflightCreativeBudget as budget, simplifyStrokeDP as simp } from './lane/tools/creative_corner/creative_budget_preflight.mjs';
import { resolveWoodGrainAxis as wood } from './lane/tools/creative_corner/wood_grain_meta_guard.mjs';
import { runRealConsumerAblation as ablate } from './lane/tools/creative_corner/cel_gesture_ablation.mjs';
let out={diagonal:[],straight:[]};const ck=fn=>{try{return{ok:true,data:fn()}}catch(e){return{ok:false,error:e.message}}};
for(const angle of [0,.37,-.37,Math.PI/2]){const p0=[3,4],p1=[3+2*Math.cos(angle),4+2*Math.sin(angle)];out.diagonal.push({angle,actual:ck(()=>diag({id:'p',p0,p1,depthM:.12}).metrics)});}
{let b=new Board('creative_corner'),c=ctrl({board:b});c.pointerDown([0,0]);c.pointerMove([2,0]);out.defaultBoard=ck(()=>c.pointerUp());out.defaultBoardParts=b.list().length;}
for(const n of [2,9,81,161]){let b=new Board('creative_corner'),c=ctrl({board:b,idPrefix:'creative_corner/drag'});c.pointerDown([0,0]);for(let i=1;i<n;i++)c.pointerMove([8*i/(n-1),0]);let r=c.pointerUp();let g=bakeCreativeParts(b.list().map(x=>x.part));const a=g.geometry.attributes.position.array;let min=Infinity,max=-Infinity;for(let i=0;i<a.length;i+=3){min=Math.min(min,a[i]);max=Math.max(max,a[i]);}out.straight.push({n,r,child:g.totalChildren,minX:min,maxX:max,rev:b.revision});g.geometry.dispose();}
let b=new Board('creative_corner'),c=ctrl({board:b,idPrefix:'creative_corner/drag',construction:'solid',role:'concrete'});c.pointerDown([0,0]);c.pointerMove([2,0]);c.pointerMove([2,2]);let r=ck(()=>c.pointerUp());out.atomic={r,parts:b.list().length,history:b.historyDepth,revision:b.revision};b.undo();out.atomic.afterUndo=b.list().length;
let d=new Board('creative_corner');for(let i=0;i<4;i++)d.create({id:'creative_corner/e'+i,role:'tile',widthM:8,height:3.2,depthM:.12,construction:'runningBond'});let f=ctrl({board:d,idPrefix:'creative_corner/drag',construction:'runningBond',role:'tile',height:3.2});f.pointerDown([0,0]);f.pointerMove([8,0]);out.existing={before:980,commit:ck(()=>f.pointerUp()),parts:d.list().length,afterBake:ck(()=>{let g=bakeCreativeParts(d.list().map(x=>x.part));let x=g.totalChildren;g.geometry.dispose();return x})};
let parts=Array.from({length:5},(_,i)=>build({id:'w'+i,role:'tile',widthM:8,height:3.2,depthM:.12,construction:'runningBond'}));out.budget=budget(parts);
out.grain=wood(build({id:'wood',role:'wood',widthM:.28,height:2.4,depthM:.28,construction:'solid',grainAxis:'y'}));
out.backtracking=ck(()=>simp([[0,0],[8,0],[1,0]]));out.ablation=ablate();delete out.ablation.totalCpuMs; for(const z of out.ablation.results)delete z.cpuMs;
console.log(JSON.stringify(out,null,2));
