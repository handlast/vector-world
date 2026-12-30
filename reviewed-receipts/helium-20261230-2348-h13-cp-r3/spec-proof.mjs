import {createControlPointWall,wallToManualPartSpecs,wallToSegments,evaluateWallSuggestion,confirmClosedCircleSuggestion} from './lane/tools/creative_corner_stroke_fit/control_point_wall.mjs';
import {buildManualPartFromSpec,ManualPartTransactionPort} from '../vw-root-direct-2310/lane/research/vw_636/manualPartTransaction.mjs';
import {planGesture} from '../vw-root-direct-2310/lane/tools/creative_corner/gesture.mjs';
import {bakeCreativeParts,CONSTRUCTION_LABELS} from '../vw-root-direct-2310/lane/tools/creative_corner/creative_material_consumer.mjs';
import {CREATIVE_ROLES} from '../vw-root-direct-2310/lane/tools/creative_corner/material_realism.mjs';
const fail=e=>e.code??e.message;
const out={direct:[],variants:[],token:{}};
const fix=s=>{const {seed,...x}=s;return {...x,origin:[s.origin[0],s.origin[2]],seedVal:seed,yawRad:-s.yawRad}};
function run(s,diagnostic=false){try{const p=buildManualPartFromSpec(s),g=bakeCreativeParts([p],{owner:'probe'});const a=g.geometry.attributes.position.array;let maxPerp=0;for(let i=0;i<a.length;i+=3)maxPerp=Math.max(maxPerp,Math.abs(a[i+2]-a[i])/Math.sqrt(2));const o={ok:true,id:p.id,tri:g.geometry.index.count/3,maxPerp};g.geometry.dispose();return o}catch(e){return {error:fail(e)}}}
for(const role of CREATIVE_ROLES)for(const construction of Object.keys(CONSTRUCTION_LABELS)){const w=createControlPointWall({id:'test/diag',points:[[0,0],[4,4]],role,construction,baseY:3,depthM:.04,seed:7});const s=wallToManualPartSpecs(w)[0];out.direct.push({role,construction,direct:run(s),canonicalBridge:run(fix(s))})}
const w=createControlPointWall({id:'test/diag',points:[[0,0],[4,4]],role:'wood',construction:'solid',baseY:3,depthM:.04,seed:7});const s=wallToManualPartSpecs(w)[0];const {seed,...noSeed}=s;
out.variants.push({label:'original spec',errors:run(s),spec:s},{label:'drop seed only',result:run(noSeed)},{label:'fix seed and origin, keep R3 yaw',result:run({...noSeed,origin:[s.origin[0],s.origin[2]],seedVal:seed})},{label:'fix seed, origin, yaw',result:run(fix(s))});
const p=Array.from({length:101},(_,i)=>[2*Math.cos(i/100*2*Math.PI),2*Math.sin(i/100*2*Math.PI)]);const sug=evaluateWallSuggestion(p),other=evaluateWallSuggestion(p.map(([x,z])=>[x+4,z]));let a,b;try{a=confirmClosedCircleSuggestion(sug,{id:'test/ring'});b=confirmClosedCircleSuggestion(sug,{id:'test/reused',height:3});out.token={auth:sug.status,replayed:!!b,first:a.id,second:b.id,secondHeight:b.height,other:other.status}}catch(e){out.token={error:fail(e)}}
if(a&&b){try{const board=new ManualPartTransactionPort('test');const add=x=>{const specs=wallToManualPartSpecs(x).map(fix);board.previewCreateBatch(specs,{expectedRevision:board.revision,expectedHead:board.historyHead}).commit()};add(a);add(b);out.token.commit={rev:board.revision,count:board.list().length}}catch(e){out.token.commit={error:fail(e)}}}
console.log(JSON.stringify(out,null,2));
