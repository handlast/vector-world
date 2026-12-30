import {createHash} from 'node:crypto';
import {createControlPointWall,wallToSegments,removeControlPoint,insertControlPoint,moveControlPoint,confirmClosedCircleSuggestion,evaluateWallSuggestion,subdivideArcAdaptive,SUPPORTED_WALL_ROLES,SUPPORTED_WALL_CONSTRUCTIONS} from './lane/tools/creative_corner_stroke_fit/control_point_wall.mjs';
import {planGesture} from '../vw-root-direct-2310/lane/tools/creative_corner/gesture.mjs';
import {bakeCreativeParts,CONSTRUCTION_LABELS} from '../vw-root-direct-2310/lane/tools/creative_corner/creative_material_consumer.mjs';
import {CREATIVE_ROLES} from '../vw-root-direct-2310/lane/tools/creative_corner/material_realism.mjs';
import {ManualPartTransactionPort,buildManualPartFromSpec} from '../vw-root-direct-2310/lane/research/vw_636/manualPartTransaction.mjs';
const err=e=>e.code??e.message;
const out={schema:[],roleRecipe:[],bounds:[],closedRemove:[],arcs:[],close:[],adaptive:[]};
function plan(world,params={},mode='commit'){
 const b=new ManualPartTransactionPort('test');
 try{const p=planGesture(world,{parts:[],role:'wood',construction:'solid',height:2.4,depthM:.04,baseY:.18,idPrefix:'test/w',mode,...params});
  if(mode==='preview')return {ok:true,pieces:p.specs.length,children:p.newChildren,tri:p.triangles,rev:b.revision};
  const receipts=b.previewCreateBatch(p.specs,{expectedRevision:b.revision,expectedHead:b.historyHead});receipts.commit();
  const baked=bakeCreativeParts(b.list().map(r=>r.part),{owner:'test'});
  const g=baked.geometry, six=['position','normal','aUv','aCol','aSem','index'].map(k=>createHash('sha256').update(Buffer.from((k==='index'?g.index:g.attributes[k]).array.buffer)).digest('hex'));
  g.dispose();return {ok:true,pieces:p.specs.length,children:p.newChildren,tri:p.triangles,rev:b.revision,ids:b.list().map(v=>v.part.id),six};
 }catch(e){return {error:err(e),rev:b.revision}}
}
const w=opts=>createControlPointWall({id:'test/w',points:[[0,0],[4,0]],...opts});
const wallPlan=(x,m='commit')=>plan(x.closed?[...x.points,x.points[0]]:x.points,{role:x.role,construction:x.construction,height:x.height,depthM:x.depthM,baseY:x.baseY,idPrefix:x.id},m);
for(const [role,construction] of [['wood','solid'],['tile','runningBond'],['glass','glazedFrame']]){
 try {const o=w({role,construction});let direct;try{direct=buildManualPartFromSpec(wallToSegments(o)[0]).id}catch(e){direct=err(e)};out.schema.push({role,construction,direct,bridge:wallPlan(o)})}catch(e){out.schema.push({role,construction,error:err(e)})}
}
const roles=[...new Set([...CREATIVE_ROLES,...SUPPORTED_WALL_ROLES])],cs=[...new Set([...Object.keys(CONSTRUCTION_LABELS),...SUPPORTED_WALL_CONSTRUCTIONS])];
for(const role of roles)for(const construction of cs){let cp;try{w({role,construction});cp='OK'}catch(e){cp=err(e)};let actual=plan([[0,0],[4,0]],{role,construction});out.roleRecipe.push({role,construction,cp,actual:actual.ok?'OK':actual.error});}
for(const params of [{height:13},{height:20},{depthM:2.1},{depthM:5},{height:.01},{depthM:.001},{baseY:1e20}]){
 let cp;try{w(params);cp='OK'}catch(e){cp=err(e)};const a=plan([[0,0],[4,0]],params);out.bounds.push({params,cp,actual:a.ok?'OK':a.error});
}
let ring=createControlPointWall({id:'test/closed',points:[[0,0],[4,0],[4,4],[0,4]],closed:true});
const same=(a,b)=>a.start[0]===b.start[0]&&a.start[1]===b.start[1]&&a.end[0]===b.end[0]&&a.end[1]===b.end[1];
for(let i=0;i<4;i++){try{const after=removeControlPoint(ring,i);const prev=wallToSegments(ring),next=wallToSegments(after);out.closedRemove.push({i,expectedUnchanged:next.filter(n=>prev.some(p=>same(n,p))).map(n=>({edge:n.id,expected:prev.find(p=>same(n,p)).id,ok:prev.find(p=>same(n,p)).id===n.id})),merged:next.filter(n=>!prev.some(p=>same(n,p))).map(n=>({edge:n.id,fresh:!prev.some(p=>p.id===n.id)}))})}catch(e){out.closedRemove.push({i,error:err(e)})}}
const mk=(r,deg,n)=>Array.from({length:n},(_,i)=>{let a=Math.pow(i/(n-1),1.35)*deg*Math.PI/180;return [r*Math.cos(a),r*Math.sin(a)]});
for(let r of [.5,1,2,4])for(let n of [9,25,81,161]){let s=evaluateWallSuggestion(mk(r,180,n),{id:'test/arc',role:'wood',construction:'solid'});out.arcs.push({r,n,status:s.status,segments:s.segments.length,points:s.proposedWall?.points,actual:s.proposedWall?wallPlan(s.proposedWall):null})}
for(const deg of [360,361,365,370,380,390,400]){const s=evaluateWallSuggestion(mk(2,deg,101),{id:'test/close'});let a={status:s.status,requiresConfirmation:s.requiresConfirmation,segments:s.segments.length};if(s.status==='suggest_close'){try{let x=confirmClosedCircleSuggestion(s,{id:'test/close',role:'wood'});a.explicit=wallPlan(x);let y=confirmClosedCircleSuggestion(s,{id:'test/brick',role:'tile',construction:'runningBond',height:3,depthM:.12});a.brickPreview=wallPlan(y,'preview');a.brickCommit=wallPlan(y)}catch(e){a.error=err(e)}}out.close.push({deg,...a})}
try{let x=confirmClosedCircleSuggestion({status:'suggest_close',center:[2,0],radius:2,sweepRad:Math.PI},{id:'test/forged-intent'});out.forged={accepted:true,closed:x.closed,count:x.points.length,actual:wallPlan(x)}}catch(e){out.forged={error:err(e)}}
for (const [label,sweep,opts] of [['short',.01,{}],['oneSegment',Math.PI,{maxSegments:1}],['coarseError',Math.PI,{maxSegments:2,maxChordErrM:.001}],['badMin',Math.PI,{minSegM:-1}],['badError',Math.PI,{maxChordErrM:NaN}]]){
 try{const z=subdivideArcAdaptive([0,0],.5,0,sweep,opts);const lens=z.points.slice(1).map((p,i)=>Math.hypot(p[0]-z.points[i][0],p[1]-z.points[i][1]));out.adaptive.push({label,count:z.segmentCount,min:Math.min(...lens),points:z.points})}catch(e){out.adaptive.push({label,error:err(e)})}
}
console.log(JSON.stringify(out,null,2));
