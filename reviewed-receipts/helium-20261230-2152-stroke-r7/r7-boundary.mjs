import {fitStroke,sampleFittedGeometry} from './lane/tools/creative_corner_stroke_fit/stroke_fit.mjs';
import {hasPolylineSelfIntersection} from './lane/tools/creative_corner_stroke_fit/stroke_preprocess.mjs';
import {planBrickWallBudget} from './lane/tools/creative_corner_stroke_fit/stroke_budget.mjs';
import {createStrokeSession,pushStrokeSample} from './lane/tools/creative_corner_stroke_fit/stroke_retraction.mjs';
import {planGesture} from './lane/tools/creative_corner/gesture.mjs';
import {ManualPartTransactionPort} from './lane/research/vw_636/manualPartTransaction.mjs';
function apply(p,depthM=.04){const b=new ManualPartTransactionPort('probe');try{let x=planGesture(p,{parts:[],role:'wood',construction:'solid',height:2.4,depthM,baseY:.18,idPrefix:'probe/shape'});b.previewCreateBatch(x.specs,{expectedRevision:b.revision,expectedHead:b.historyHead}).commit();return {children:x.newChildren,tri:x.triangles,rev:b.revision}}catch(e){return {error:e.code??e.message,rev:b.revision}}}
function row(p,opts={},depthM=.04){const f=fitStroke(p,opts),o={rawSelf:hasPolylineSelfIntersection(p),kind:f.kind,reason:f.reason,rejected:!!f.geometry.rejected,raw:apply(p,depthM)};try{let q=sampleFittedGeometry(f);o.sample=q.length;o.sampleSelf=hasPolylineSelfIntersection(q);o.actual=apply(q,depthM)}catch(e){o.sample=e.code}try{let q=planBrickWallBudget(f,{maxBricks:4000,maxTriangles:48000});o.budget=q.budgetStatus;o.budgetActual=apply(q.points,depthM)}catch(e){o.budget=e.code}return o}
const arc=(r,deg,n)=>Array.from({length:n},(_,i)=>[r*Math.cos(i/(n-1)*deg*Math.PI/180),r*Math.sin(i/(n-1)*deg*Math.PI/180)]);
let out={};
out.arcs=[];for(let deg of [360,361,365,370,375,379,380,381,385,389,390])for(let r of [.5,2,4])out.arcs.push({deg,r,...row(arc(r,deg,101))});
out.rotations=[];for(let z of [.04,.045,.05,.06,.08])for(let a of [0,37,90,135,-90]){let rad=a*Math.PI/180,p=[[0,0],[5,0],[3,z],[1,z]].map(([x,y])=>[x*Math.cos(rad)-y*Math.sin(rad),x*Math.sin(rad)+y*Math.cos(rad)]);out.rotations.push({z,a,...row(p)})}
out.crosses=[];for(let z of [.005,.01,.02,.03,.04,.05,.06,.08,.1,.15]){let p=[[0,0],[5,0],[3,z],[4,-z],[1,z]];out.crosses.push({z,...row(p)})}
console.log(JSON.stringify(out,null,2))
