import {fitStroke,sampleFittedGeometry} from './lane/tools/creative_corner_stroke_fit/stroke_fit.mjs';
import {planGesture} from './lane/tools/creative_corner/gesture.mjs';
import {ManualPartTransactionPort} from './lane/research/vw_636/manualPartTransaction.mjs';
const dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
const arc=(r,n,s=2*Math.PI,center=[0,0])=>Array.from({length:n},(_,i)=>{let a=s*i/(n-1);return [center[0]+r*Math.cos(a),center[1]+r*Math.sin(a)]});
function probe(name,raw,opts={},stepM=.25,role='wood',construction='solid'){
 try{
 const r=fitStroke(raw,opts), sample=sampleFittedGeometry(r,{stepM});
 const metrics={name,kind:r.kind,reason:r.reason,radius:r.geometry.radius,closed:r.geometry.closed,rawEnd:raw.at(-1),fittedEnd:sample.at(-1),endDrift:dist(raw.at(-1),sample.at(-1)),count:sample.length,minSegment:Math.min(...sample.slice(1).map((p,i)=>dist(p,sample[i]))),maxAbsCoord:Math.max(...sample.flat().map(Math.abs))};
 const board=new ManualPartTransactionPort('probe'), conf={parts:[],role,construction,height:2.4,depthM:.12,baseY:.18,idPrefix:'probe/path'};
 try { const p=planGesture(sample,conf); metrics.consumer={ok:true,segments:p.segmentCount,children:p.newChildren,triangles:p.triangles}; const d=board.previewCreateBatch(p.specs,{expectedRevision:board.revision,expectedHead:board.historyHead});d.commit();metrics.consumer.rev=board.revision;board.undo({expectedRevision:board.revision,expectedHead:board.historyHead});metrics.consumer.remainder=board.list().length; }catch(e){metrics.consumer={ok:false,error:e.message,revision:board.revision};}
 return metrics;
 }catch(e){return {name,error:e.message,code:e.code}}
}
const results=[
 ...[9,24,25,81,161].map(n=>probe('circle4_'+n,arc(4,n))),
 probe('backtrack',[[0,0],[5,0],[3,0]]),
 probe('doubletrace',arc(2,101,4*Math.PI)),
 probe('deliberate_gap_4m_352deg',arc(4,161,352*Math.PI/180)),
 probe('small_closed_point2',arc(.2,81),{},.05),
 probe('arc_short_step',arc(.3,81,40*Math.PI/180),{},.05),
 probe('circle_brick',arc(4,81),{},.25,'tile','runningBond'),
 probe('nan_options',[[0,0],[3,0]],{maxAbsCoordM:NaN,resampleStepM:NaN}),
 probe('override_limit',[[0,0],[10001,0]],{maxAbsCoordM:20000})
];
console.log(JSON.stringify(results,null,2));
