import {fitStroke,sampleFittedGeometry} from './lane/tools/creative_corner_stroke_fit/stroke_fit.mjs';
import {planBrickWallBudget} from './lane/tools/creative_corner_stroke_fit/stroke_budget.mjs';
import {createStrokeSession,pushStrokeSample} from './lane/tools/creative_corner_stroke_fit/stroke_retraction.mjs';
import {planGesture} from './lane/tools/creative_corner/gesture.mjs';
import {ManualPartTransactionPort} from './lane/research/vw_636/manualPartTransaction.mjs';
function apply(p){const b=new ManualPartTransactionPort('probe');try{let x=planGesture(p,{parts:[],role:'wood',construction:'solid',height:2.4,depthM:.04,baseY:.18,idPrefix:'probe/shape'});b.previewCreateBatch(x.specs,{expectedRevision:b.revision,expectedHead:b.historyHead}).commit();return {children:x.newChildren,tri:x.triangles,rev:b.revision}}catch(e){return {error:e.code??e.message,rev:b.revision}}}
let rows=[];
for(const z of [.04,.045,.05,.055,.06,.07,.08]){let p=[[0,0],[5,0],[3,z],[1,z]], s=createStrokeSession(),a=p.map(q=>pushStrokeSample(s,q)),q=sampleFittedGeometry(s.lastFit);rows.push({z,actions:a.map(r=>r.action),hint:a.some(r=>r.ambiguousRetractSuggested),active:s.activePoints,fitted:q,actual:apply(q),raw:apply(p)})}
for(const span of [390,395,400,420,450])for(const opt of [{},{maxSingleCircleSpanRad:Math.PI*3}]){let p=Array.from({length:101},(_,i)=>{let a=i/100*span*Math.PI/180;return [2*Math.cos(a),2*Math.sin(a)]});let f;try{f=fitStroke(p,opt)}catch(e){rows.push({span,override:!!opt.maxSingleCircleSpanRad,error:e.code});continue}let row={span,override:!!opt.maxSingleCircleSpanRad,kind:f.kind,reason:f.reason,reject:f.geometry.rejected??false};try{let q=sampleFittedGeometry(f,{allowRejected:true});row.actual=apply(q);row.sample=q.length}catch(e){row.sample=e.code}try{let b=planBrickWallBudget(f,{allowRejected:true});row.budget=b.budgetStatus}catch(e){row.budget=e.code}rows.push(row)}
console.log(JSON.stringify(rows,null,2))
