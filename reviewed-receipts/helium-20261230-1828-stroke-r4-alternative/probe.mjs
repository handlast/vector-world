import {fitStroke,sampleFittedGeometry} from './lane/tools/creative_corner_stroke_fit/stroke_fit.mjs';
import {createStrokeSession,pushStrokeSample} from './lane/tools/creative_corner_stroke_fit/stroke_retraction.mjs';
import {planBrickWallBudget} from './lane/tools/creative_corner_stroke_fit/stroke_budget.mjs';
import {planGesture} from './lane/tools/creative_corner/gesture.mjs';
import {ManualPartTransactionPort,buildManualPartFromSpec} from './lane/research/vw_636/manualPartTransaction.mjs';
import {deriveCreativeParts} from './lane/tools/creative_corner/creative_material_consumer.mjs';
const dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]), circle=(r,n,s=2*Math.PI)=>Array.from({length:n},(_,i)=>[r*Math.cos(i*s/(n-1)),r*Math.sin(i*s/(n-1))]);
const consumer=(points,height,role='tile',construction='runningBond',parts=[])=>{let board=new ManualPartTransactionPort('probe');try{let p=planGesture(points,{parts,role,construction,height,depthM:.12,baseY:.18,idPrefix:'probe/shape'});board.previewCreateBatch(p.specs,{expectedRevision:board.revision,expectedHead:board.historyHead}).commit();return {ok:true,children:p.newChildren,triangles:p.triangles,segments:p.segmentCount,revision:board.revision}}catch(e){return {ok:false,error:e.code??e.message,children:e.newChildren,revision:board.revision,segments:e.segmentCount}}};
function open(gap,opts={}){
 let raw=circle(4,96,2*Math.PI-2*Math.asin(gap/8)),fit=fitStroke(raw,opts),sample=sampleFittedGeometry(fit),budget=planBrickWallBudget(fit,{wallHeightM:2,maxSegments:48,maxBricks:4000,maxTriangles:48000});
 return {gap,kind:fit.kind,closed:fit.geometry.closed,declaredGap:fit.geometry.openingGapM,sampleGap:dist(sample[0],sample.at(-1)),sampleStartDrift:dist(raw[0],sample[0]),sampleEndDrift:dist(raw.at(-1),sample.at(-1)),budgetPoints:budget.points.length,budgetGap:dist(budget.points[0],budget.points.at(-1)),budgetEndDrift:dist(raw.at(-1),budget.points.at(-1)),budgetBricks:budget.totalBricks,budgetTriangles:budget.totalTriangles,real2m:consumer(budget.points,2),real24m:consumer(budget.points,2.4)};
}
function trace(name,raw){
 let s=createStrokeSession(), action=[];
 for(const pt of raw){try{let r=pushStrokeSample(s,pt);action.push(r.action)}catch(e){action.push(e.code??e.message)}}
 let fit=s.lastFit, sample=fit?sampleFittedGeometry(fit):null;return {name,action:raw.length>20?action.reduce((a,c)=>(a[c]=(a[c]??0)+1,a),{}):action,active:s.activePoints.length,raw:s.rawTrace.length,fit:fit?.kind,rawEnd:raw.at(-1),activeEnd:s.activePoints.at(-1),sampleEnd:sample?.at(-1),endDrift:sample?dist(raw.at(-1),sample.at(-1)):null,consumer:sample?consumer(sample,2.4,'wood','solid'):null};
}
let budget=[];
for(let L of [.2,1,3,5,8]){
 let fit=fitStroke([[0,0],[L,0]]);
 try{let q=planBrickWallBudget(fit,{wallHeightM:2.4,maxBricks:1024,maxTriangles:12288});let b=consumer(q.points,2.4);budget.push({L,estimate:q.totalBricks,actual:b})}catch(e){budget.push({L,error:e.code})}
}
let badOpts={};
for(let [key,opts] of [['nan',{resampleStepM:NaN,maxAbsCoordM:NaN}],['cap',{maxAbsCoordM:20000}],['closeCap',{closeGapMaxM:1,closeGapRatio:.28,minCircleSpanRad:300*Math.PI/180}]]){
 try{let f=key==='closeCap'?fitStroke(circle(4,96,2*Math.PI-2*Math.asin(.9/8)),opts):fitStroke([[0,0],[key==='cap'?10001:3,0]],opts);badOpts[key]={kind:f.kind,closed:f.geometry.closed}}catch(e){badOpts[key]={error:e.code}}
}
console.log(JSON.stringify({open:[open(.558),open(.9),open(.1,{allowAutoClose:false})],trace:[trace('sparse',[[0,0],[5,0],[3,0]]),trace('dense',[[0,0],[1,0],[2,0],[3,0],[4,0],[5,0],[3,0]]),trace('tightForwardCircle',circle(1,81)),trace('double',circle(2,101,4*Math.PI)),trace('closePassNearEarlier',[[0,0],[2,0],[2,2],[0,2],[.1,.1],[2,.1]])],budget,badOpts},null,2));
