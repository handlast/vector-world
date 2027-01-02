import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {Mesh,MeshBasicMaterial,Raycaster,Vector3,DoubleSide} from 'three';
import {buildManualPartFromSpec,ManualPartTransactionPort} from '../../research/vw_636/manualPartTransaction.mjs';
import {deriveCreativeParts,bakeCreativeParts,defaultConstruction,validateCreativeCandidate} from './creative_material_consumer.mjs';
import {deriveFloorPlanks,floorPlankEligible} from './floor_planks.mjs';
import {planFloorDrag} from './direct_build.mjs';
import {compileWalkWorld,supportHeight,resolveWalk,bodyOverlaps} from './walk_collision.mjs';
import {tiltExistingPart} from './manual_tilt.mjs';
import {exportBoardState,importBoardState,validateScenePacket} from './scene_persistence_adapter.mjs';
const spec={id:'corner/floor',role:'wood',color:0xd28a49,construction:'floorPlanks',widthM:3.6,depthM:2.6,height:.18,baseY:.18,origin:[0,0],yawRad:Math.PI/7};
const part=(p={})=>buildManualPartFromSpec({...spec,...p});
const pos=(name,fn)=>test('POS '+name,fn),neg=(name,fn)=>test('NEG '+name,fn);
const withBake=(p,fn,opts={})=>{const g=bakeCreativeParts(Array.isArray(p)?p:[p],opts);try{return fn(g)}finally{g.geometry.dispose()}};
const near=(a,b,e=1e-5)=>assert.ok(Math.abs(a-b)<=e,`${a} != ${b}`);
const hash=a=>createHash('sha256').update(Buffer.from(a.buffer,a.byteOffset,a.byteLength)).digest('hex');
const hashes=g=>Object.fromEntries([...Object.entries(g.geometry.attributes).map(([k,v])=>[k,hash(v.array)]),['index',hash(g.geometry.index.array)]]);
const opts=b=>({expectedRevision:b.revision,expectedHead:b.historyHead});
function grid(p,g){
 const mesh=new Mesh(g.geometry,new MeshBasicMaterial({side:DoubleSide}));mesh.updateMatrixWorld(true);
 const ray=new Raycaster(new Vector3(),new Vector3(0,-1,0)),c=Math.cos(p.yaw),s=Math.sin(p.yaw),ids=new Set();let n=0;
 for(let i=0;i<18;i++)for(let j=0;j<13;j++){
  const x=-1.7+i*.2,z=-1.2+j*.2;
  ray.ray.origin.set(p.origin[0]+x*c+z*s,1+p.meta.baseY,p.origin[1]-x*s+z*c);
  const hit=ray.intersectObject(mesh)[0];assert.ok(hit);assert.equal(g.memberAt(hit),p.id);assert.ok(hit.point.y<=.36+1e-5);assert.ok(hit.point.y>=.333-1e-5);
  ids.add(g.childAt(hit).childId);n++;
 }
 assert.equal(n,234);assert.ok(ids.size>30);mesh.material.dispose();return ids.size;
}
pos('default wood slab only; old wall material defaults unchanged',()=>{assert.equal(defaultConstruction('slab','wood'),'floorPlanks');assert.equal(defaultConstruction('wall','wood'),'slats');assert.equal(defaultConstruction('slab','concrete'),'solid')});
pos('one source, real 49 children, real closed baked triangles',()=>withBake(part(),g=>{assert.equal(g.children.length,49);assert.equal(g.children.filter(c=>c.floorBase).length,1);assert.equal(g.children.filter(c=>c.floorPlank).length,48);assert.ok(g.geometry.index.count/3>49*12);assert.equal(g.counts.get(spec.id),49)}));
pos('rotated 234 downward hits across top and seams',()=>withBake(part(),g=>grid(part(),g)));
pos('other yaw and translated parent retains local geometry, color and IDs',()=>{const a=deriveCreativeParts(part()),b=deriveCreativeParts(part({origin:[2,-1],yawRad:-1.2}));assert.deepEqual(a.map(c=>[c.childId,c.part.poly,c.part.z,c.part.color,c.part.seedVal]),b.map(c=>[c.childId,c.part.poly,c.part.z,c.part.color,c.part.seedVal]));withBake(part({yawRad:1.5}),g=>grid(part({yawRad:1.5}),g))});
pos('true complete substrate extents, board top trimmed to total thickness',()=>{const p=part(),a=deriveCreativeParts(p);assert.deepEqual(a[0].part.z,p.z);assert.deepEqual(a[0].part.poly.slice(0,2),p.poly.slice(0,2));for(const c of a.slice(1)){assert.ok(c.part.z[0]>=p.z[0]-1e-10&&c.part.z[1]<=p.z[1]+1e-10);assert.ok(c.part.poly.every(v=>v[0]>=p.poly[0][0]-1e-10&&v[0]<=p.poly[1][0]+1e-10&&v[1]>=.333-1e-8&&v[1]<=.36+1e-8));assert.equal(c.part.meta.grainAxis,'x')}});
pos('all board footprint seams disjoint, no thin end fragments',()=>{const a=deriveCreativeParts(part()).slice(1);for(let i=0;i<a.length;i++){const q=a[i].part;assert.ok(q.poly[1][0]-q.poly[0][0]>.08);for(let j=i+1;j<a.length;j++){const r=a[j].part;assert.ok(Math.min(q.poly[1][0],r.poly[1][0])-Math.max(q.poly[0][0],r.poly[0][0])<1e-8||Math.min(q.z[1],r.z[1])-Math.max(q.z[0],r.z[0])<1e-8)}}});
pos('staggered end joints and stable natural tint variation',()=>{const a=deriveCreativeParts(part()).slice(1),r0=a.filter(c=>c.floorPlank.row===0).map(c=>c.part.poly[1][0]),r1=a.filter(c=>c.floorPlank.row===1).map(c=>c.part.poly[1][0]);assert.notDeepEqual(r0,r1);assert.ok(new Set(a.map(c=>c.part.color)).size>20);assert.ok(a.some(c=>c.floorPlank.nick>0))});
pos('real walk foot support and actual continuous movement',()=>withBake(part({yawRad:0}),g=>{const w=compileWalkWorld(g);let p={x:-1.1,z:0,footY:.36,bodyYaw:0,grounded:true,fallVelocity:0};for(let i=0;i<36;i++){near(supportHeight(w,p,0,.5),.36);assert.equal(bodyOverlaps(w,p),null);p=resolveWalk(w,p,{dx:.06,dz:0,seconds:.016});near(p.footY,.36)}assert.ok(p.x>1);}));
pos('true edge: outside no false loaded solid, actual floor bottom exact',()=>withBake(part({yawRad:0}),g=>{const w=compileWalkWorld(g);near(supportHeight(w,{x:2.5,z:0},0,.5),.18);assert.ok(w.solids.some(s=>s.id.endsWith('/base')&&Math.abs(s.box.lo[1]-.18)<1e-6));}));
pos('drag planner exact preview and one authored record',()=>{const b={totalChildren:0,counts:new Map()},plan=planFloorDrag([[-1.8,-1.3],[1.8,1.3]],{...spec,idPrefix:'corner/f'},b,()=>true);assert.equal(plan.newParts.length,1);assert.equal(plan.newChildren,deriveCreativeParts(plan.newParts[0]).length);assert.ok(plan.triangles>500)});
pos('real ledger resize, rotation and undo exact source plus buffers',()=>{const b=new ManualPartTransactionPort('corner');b.create(spec);const a=b.get(spec.id).part;const h=withBake(a,hashes);b.resize(spec.id,{axis:'x',deltaM:.4,anchor:'center'},{expectedRevision:b.revision});assert.equal(b.get(spec.id).part.meta.widthM,4);b.undo();assert.deepEqual(b.get(spec.id).part,a);assert.deepEqual(withBake(b.get(spec.id).part,hashes),h);const q=b.previewControlledEdit(spec.id,{expectedRevision:b.revision,transform:p=>({...p,yaw:p.yaw+.4,meta:{...p.meta,yawRad:p.yaw+.4}})});q.commit();assert.notEqual(b.get(spec.id).part.yaw,a.yaw);b.undo();assert.deepEqual(b.get(spec.id).part,a)});
pos('save / clear / import same one record and buffers',()=>{const b=new ManualPartTransactionPort('corner');b.create(spec);const a=b.get(spec.id).part,h=withBake(a,hashes),save=exportBoardState(b);const q=new ManualPartTransactionPort('corner');const result=importBoardState(q,save.json,{expectedRevision:q.revision});assert.equal(result.ok,true);result.baked?.geometry.dispose();assert.deepEqual(q.get(spec.id).part,a);assert.deepEqual(withBake(q.get(spec.id).part,hashes),h)});
pos('old solid floor canonical save remains exact 1 child',()=>withBake(part({construction:'solid'}),g=>{assert.equal(g.totalChildren,1);assert.equal(g.geometry.index.count/3,12)}));
pos('optional global bevel does not remove true floor support',()=>{const a=part();withBake(a,g=>grid(a,g),{bevelMeters:.015})});
pos('thin valid .06m floor remains thickness and continuous substrate',()=>withBake(part({height:.06}),g=>{assert.equal(g.children.filter(c=>c.floorBase).length,1);assert.ok(g.children.every(c=>c.part.poly.every(v=>v[1]>=.18-1e-8&&v[1]<=.24+1e-8)))}));
for(const [name,p] of Object.entries({wrong_material:{role:'tile'},glass:{role:'glass'},metal:{role:'metal'},concrete:{role:'concrete'},thin:{height:.04},tall:{height:1},narrow:{widthM:.09},shallow:{depthM:.09},wall_like:{depthM:.18},tilted:{tiltRad:.2},inverted:{tiltRad:Math.PI},nan_height:{height:NaN},infinite_width:{widthM:Infinity},negative_span:{depthM:-2},huge_budget:{widthM:9,depthM:9},invalid_color:{color:-1},invalid_yaw:{yawRad:NaN},unknown_recipe:{construction:'floorPlanksBAD'}})){
 neg(name+' fails without ledger write',()=>{const b=new ManualPartTransactionPort('corner');const run=()=>{const built=part(p);deriveCreativeParts(built);b.create({...spec,...p});};assert.throws(run);assert.equal(b.list().length,0);assert.equal(b.revision,0)});
}
neg('true support absent rejects drag',()=>assert.throws(()=>planFloorDrag([[0,0],[2,2]],{...spec,idPrefix:'corner/f'},{counts:new Map(),totalChildren:0},()=>false),/FLOOR_SUPPORT/));
neg('board cap preflight rejects actual derived 49 count',()=>assert.throws(()=>validateCreativeCandidate(part(),{counts:new Map(),totalChildren:1000}),/BOARD_CHILD_BUDGET/));
neg('parent cap rejected without partial material',()=>assert.throws(()=>deriveFloorPlanks(part(),{maxChildren:10}),/PARENT_CHILD_BUDGET/));
neg('stale drag ID rejected',()=>assert.throws(()=>planFloorDrag([[0,0],[2,2]],{...spec,idPrefix:'corner/f'},{counts:new Map([['corner/f/1',1]]),totalChildren:1},()=>true),/DUPLICATE/));
neg('host not rectangle rejects source',()=>{const p=part();assert.equal(floorPlankEligible({...p,poly:[[0,0],[2,0],[1,1]]}),false)});
neg('slope roof or openings conflict',()=>{const p=part();for(const meta of [{roof:{}},{openings:[{kind:'door'}]}])assert.throws(()=>deriveFloorPlanks({...p,meta:{...p.meta,...meta}}),/SOURCE_UNSUPPORTED/)});
neg('invalid selected thickness edit cannot commit',()=>{const b=new ManualPartTransactionPort('corner');b.create(spec);assert.throws(()=>b.previewResize(spec.id,{axis:'y',deltaM:-.15,anchor:'min'},{expectedRevision:b.revision}));assert.equal(b.revision,1);assert.equal(b.get(spec.id).part.meta.height,.18)});
neg('invalid selected tilt edit cannot commit',()=>{const b=new ManualPartTransactionPort('corner');b.create(spec);assert.throws(()=>b.previewControlledEdit(spec.id,{expectedRevision:b.revision,transform:p=>tiltExistingPart(p,.2)}));assert.equal(b.revision,1)});
pos('all 234 rotated sample points have real foot support including board joints',()=>{const p=part(),c=Math.cos(p.yaw),s=Math.sin(p.yaw);withBake(p,g=>{const w=compileWalkWorld(g);for(let i=0;i<18;i++)for(let j=0;j<13;j++){const a=-1.7+i*.2,b=-1.2+j*.2;near(supportHeight(w,{x:a*c+b*s,z:-a*s+b*c},p.yaw,.5),.36,2e-5)}})});
pos('true precise outer footprint and millimetre seam rays hit continuous base',()=>{const p=part({yawRad:0});withBake(p,g=>{const mesh=new Mesh(g.geometry,new MeshBasicMaterial({side:DoubleSide}));mesh.updateMatrixWorld(true);function ray(x,z){return new Raycaster(new Vector3(x,1,z),new Vector3(0,-1,0)).intersectObject(mesh)[0]};for(const a of [[-1.8+1e-6,-1.3+1e-6],[1.8-1e-6,1.3-1e-6],[-1.8+1e-6,1.3-1e-6],[1.8-1e-6,-1.3+1e-6]])near(ray(...a).point.y,.36);assert.equal(ray(1.8001,0),undefined);assert.equal(ray(0,-1.3001),undefined);const c=g.children.find(x=>x.floorPlank?.row===0&&x.floorPlank?.col===0),next=g.children.find(x=>x.floorPlank?.row===0&&x.floorPlank?.col===1);const h=ray((c.part.poly[1][0]+next.part.poly[0][0])/2,(c.part.z[0]+c.part.z[1])/2);assert.equal(g.childAt(h).floorBase,true);near(h.point.y,.333);mesh.material.dispose()})});
neg('malformed saved wood floor cannot replace another valid scene',()=>{const b=new ManualPartTransactionPort('corner');b.create(spec);const before=b.get(spec.id).part,packet=exportBoardState(b).packet;packet.records[0].part.role='glass';const q=importBoardState(b,JSON.stringify(packet),{expectedRevision:b.revision});assert.equal(q.ok,false);assert.equal(b.revision,1);assert.deepEqual(b.get(spec.id).part,before)});
