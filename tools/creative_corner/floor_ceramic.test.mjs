import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {Mesh,MeshBasicMaterial,Raycaster,Vector3,DoubleSide} from 'three';
import {buildManualPartFromSpec,ManualPartTransactionPort} from '../../research/vw_636/manualPartTransaction.mjs';
import {deriveCreativeParts,bakeCreativeParts,defaultConstruction,validateCreativeCandidate} from './creative_material_consumer.mjs';
import {deriveCeramicFloor,ceramicFloorEligible,floorRecipeForRole} from './floor_ceramic.mjs';
import {planFloorDrag} from './direct_build.mjs';
import {compileWalkWorld,supportHeight,resolveWalk,bodyOverlaps} from './walk_collision.mjs';
import {tiltExistingPart} from './manual_tilt.mjs';
import {exportBoardState,importBoardState} from './scene_persistence_adapter.mjs';
const spec={id:'corner/ceramic',role:'tile',color:0xdc6041,construction:'ceramicFloor',widthM:3.6,depthM:2.6,height:.18,baseY:.18,origin:[0,0],yawRad:Math.PI/7};
const part=(p={})=>buildManualPartFromSpec({...spec,...p});
const pos=(name,fn)=>test('POS ceramic '+name,fn),neg=(name,fn)=>test('NEG ceramic '+name,fn);
const withBake=(p,fn,opts={})=>{const g=bakeCreativeParts(Array.isArray(p)?p:[p],opts);try{return fn(g)}finally{g.geometry.dispose()}};
const near=(a,b,e=1e-5)=>assert.ok(Math.abs(a-b)<=e,`${a} != ${b}`);
const hash=a=>createHash('sha256').update(Buffer.from(a.buffer,a.byteOffset,a.byteLength)).digest('hex');
const hashes=g=>Object.fromEntries([...Object.entries(g.geometry.attributes).map(([k,v])=>[k,hash(v.array)]),['index',hash(g.geometry.index.array)]]);
function grid(p,g){
 const mesh=new Mesh(g.geometry,new MeshBasicMaterial({side:DoubleSide}));mesh.updateMatrixWorld(true);
 const ray=new Raycaster(new Vector3(),new Vector3(0,-1,0)),c=Math.cos(p.yaw),s=Math.sin(p.yaw),ids=new Set();let n=0;
 const world=compileWalkWorld(g);
 for(let i=0;i<18;i++)for(let j=0;j<13;j++){
  const x=-1.7+i*.2,z=-1.2+j*.2,wx=p.origin[0]+x*c+z*s,wz=p.origin[1]-x*s+z*c;
  ray.ray.origin.set(wx,1+p.meta.baseY,wz);
  const hit=ray.intersectObject(mesh)[0];assert.ok(hit);assert.equal(g.memberAt(hit),p.id);assert.ok(hit.point.y<=.36+1e-5);assert.ok(hit.point.y>=.348-1e-5);
  near(supportHeight(world,{x:wx,z:wz},p.yaw,.5),.36,2e-5);
  ids.add(g.childAt(hit).childId);n++;
 }
 assert.equal(n,234);assert.ok(ids.size>65);mesh.material.dispose();return ids.size;
}
pos('default tile slab only, wood floor and tile wall unchanged',()=>{assert.equal(defaultConstruction('slab','tile'),'ceramicFloor');assert.equal(defaultConstruction('wall','tile'),'runningBond');assert.equal(defaultConstruction('slab','wood'),'floorPlanks');assert.equal(floorRecipeForRole('stone'),'stoneFloor')});
pos('real one source, 92 tile slabs and full mortar with real triangles',()=>withBake(part(),g=>{assert.equal(g.totalChildren,93);assert.equal(g.children.filter(c=>c.floorTile).length,92);assert.equal(g.children.filter(c=>c.floorBase&&c.ceramicMortar).length,1);assert.ok(g.geometry.index.count/3>93*12);assert.equal(g.counts.get(spec.id),93);assert.equal(g.children[0].part.role,'concrete');assert.ok(g.children.slice(1).every(c=>c.part.role==='tile'))}));
pos('rotated rectangle 234 true rays and actual foot support across joints',()=>withBake(part(),g=>grid(part(),g)));
pos('other yaw and translated parent local exact same geometry seed/color',()=>{const a=deriveCreativeParts(part()),b=deriveCreativeParts(part({origin:[1,-1],yawRad:1.2}));assert.deepEqual(a.map(c=>[c.childId,c.part.poly,c.part.z,c.part.color,c.part.seedVal]),b.map(c=>[c.childId,c.part.poly,c.part.z,c.part.color,c.part.seedVal]));withBake(part({yawRad:1.2}),g=>grid(part({yawRad:1.2}),g))});
pos('true full mortar envelope and constant total thickness',()=>{const p=part(),a=deriveCreativeParts(p);assert.deepEqual(a[0].part.z,p.z);assert.deepEqual(a[0].part.poly.slice(0,2),p.poly.slice(0,2));for(const c of a.slice(1)){assert.ok(c.part.z[0]>=p.z[0]-1e-10&&c.part.z[1]<=p.z[1]+1e-10);assert.ok(c.part.poly.every(v=>v[0]>=p.poly[0][0]-1e-10&&v[0]<=p.poly[1][0]+1e-10&&v[1]>=.348-1e-8&&v[1]<=.36+1e-8));assert.equal(c.part.meta.isSubpart,true);assert.equal(c.part.meta.uvAnchorMode,'local')}});
pos('all tile footprints disjoint, no thin scraps, staggered joints',()=>{const a=deriveCreativeParts(part()).slice(1);for(let i=0;i<a.length;i++){const q=a[i].part;assert.ok(q.poly[1][0]-q.poly[0][0]>.065);for(let j=i+1;j<a.length;j++){const r=a[j].part;assert.ok(Math.min(q.poly[1][0],r.poly[1][0])-Math.max(q.poly[0][0],r.poly[0][0])<1e-8||Math.min(q.z[1],r.z[1])-Math.max(q.z[0],r.z[0])<1e-8)}}const r0=a.filter(c=>c.floorTile.row===0).map(c=>c.part.poly[1][0]),r1=a.filter(c=>c.floorTile.row===1).map(c=>c.part.poly[1][0]);assert.notDeepEqual(r0,r1)});
pos('stable natural tile color and sparse physical chip, no roof role',()=>{const a=deriveCreativeParts(part()).slice(1);assert.ok(new Set(a.map(c=>c.part.color)).size>35);assert.ok(a.some(c=>c.floorTile.nick>0));assert.ok(a.some(c=>c.floorTile.nick===0));assert.ok(a.every(c=>!c.shingle&&!c.roofPart&&c.part.color<=0xffffff))});
pos('actual continuous first person walking across true floor',()=>withBake(part({yawRad:0}),g=>{const w=compileWalkWorld(g);let p={x:-1.1,z:0,footY:.36,bodyYaw:0,grounded:true,fallVelocity:0};for(let i=0;i<36;i++){near(supportHeight(w,p,0,.5),.36);assert.equal(bodyOverlaps(w,p),null);p=resolveWalk(w,p,{dx:.06,dz:0,seconds:.016});near(p.footY,.36)}assert.ok(p.x>1)}));
pos('precise outer edge without overhang and actual mortar seam ray',()=>withBake(part({yawRad:0}),g=>{const mesh=new Mesh(g.geometry,new MeshBasicMaterial({side:DoubleSide}));mesh.updateMatrixWorld(true);const ray=(x,z)=>new Raycaster(new Vector3(x,1,z),new Vector3(0,-1,0)).intersectObject(mesh)[0];for(const a of [[-1.8+1e-6,-1.3+1e-6],[1.8-1e-6,1.3-1e-6],[-1.8+1e-6,1.3-1e-6],[1.8-1e-6,-1.3+1e-6]])near(ray(...a).point.y,.36);assert.equal(ray(1.8001,0),undefined);const c=g.children.find(x=>x.floorTile?.row===0&&x.floorTile?.col===0),next=g.children.find(x=>x.floorTile?.row===0&&x.floorTile?.col===1);const h=ray((c.part.poly[1][0]+next.part.poly[0][0])/2,(c.part.z[0]+c.part.z[1])/2);assert.equal(g.childAt(h).ceramicMortar,true);near(h.point.y,.348);mesh.material.dispose()}));
pos('drag plan exact preview one source and true budget',()=>{const plan=planFloorDrag([[-1.8,-1.3],[1.8,1.3]],{...spec,idPrefix:'corner/f'},{counts:new Map(),totalChildren:0},()=>true);assert.equal(plan.newParts.length,1);assert.equal(plan.newChildren,deriveCreativeParts(plan.newParts[0]).length);assert.ok(plan.triangles>1000)});
pos('real ledger rotation, resize and undo restore all source/buffers',()=>{const b=new ManualPartTransactionPort('corner');b.create(spec);const a=b.get(spec.id).part,h=withBake(a,hashes);b.resize(spec.id,{axis:'x',deltaM:.4,anchor:'center'},{expectedRevision:b.revision});assert.equal(b.get(spec.id).part.meta.widthM,4);b.undo();assert.deepEqual(b.get(spec.id).part,a);const q=b.previewControlledEdit(spec.id,{expectedRevision:b.revision,transform:p=>({...p,yaw:p.yaw+.4,meta:{...p.meta,yawRad:p.yaw+.4}})});q.commit();b.undo();assert.deepEqual(withBake(b.get(spec.id).part,hashes),h)});
pos('real save and import preserves actual identical geometry with one parent',()=>{const b=new ManualPartTransactionPort('corner');b.create(spec);const a=b.get(spec.id).part,h=withBake(a,hashes),save=exportBoardState(b);const q=new ManualPartTransactionPort('corner'),res=importBoardState(q,save.json,{expectedRevision:q.revision});assert.equal(res.ok,true);res.baked?.geometry.dispose();assert.deepEqual(q.get(spec.id).part,a);assert.deepEqual(withBake(q.get(spec.id).part,hashes),h)});
pos('old tile solid remains original 12tri and old runningBond still wall',()=>withBake(part({construction:'solid'}),g=>{assert.equal(g.totalChildren,1);assert.equal(g.geometry.index.count/3,12);assert.equal(defaultConstruction('wall','tile'),'runningBond')}));
pos('global geometry bevel will not remove substrate and seams',()=>withBake(part(),g=>grid(part(),g),{bevelMeters:.015}));
for(const [name,p] of Object.entries({wood:{role:'wood'},glass:{role:'glass'},metal:{role:'metal'},stone:{role:'stone'},concrete:{role:'concrete'},thin:{height:.04},tall:{height:1},narrow:{widthM:.09},shallow:{depthM:.09},wall_like:{depthM:.18},tilted:{tiltRad:.2},inverted:{tiltRad:Math.PI},nan_height:{height:NaN},infinite_width:{widthM:Infinity},negative_span:{depthM:-2},huge_budget:{widthM:9,depthM:9},invalid_color:{color:-1},invalid_yaw:{yawRad:NaN}})){
 neg(name+' fails without ledger write',()=>{const b=new ManualPartTransactionPort('corner');assert.throws(()=>b.create({...spec,...p}));assert.equal(b.list().length,0);assert.equal(b.revision,0)});
}
neg('true support absent rejects drag',()=>assert.throws(()=>planFloorDrag([[0,0],[2,2]],{...spec,idPrefix:'corner/f'},{counts:new Map(),totalChildren:0},()=>false),/FLOOR_SUPPORT/));
neg('board cap rejects actual derived count',()=>assert.throws(()=>validateCreativeCandidate(part(),{counts:new Map(),totalChildren:1000}),/BOARD_CHILD_BUDGET/));
neg('parent cap rejects full recipe including substrate',()=>assert.throws(()=>deriveCeramicFloor(part(),{maxChildren:10}),/PARENT_CHILD_BUDGET/));
neg('invalid candidate recipe roof or openings rejected',()=>{const p=part();for(const meta of [{roof:{}},{openings:[{kind:'door'}]}])assert.throws(()=>deriveCeramicFloor({...p,meta:{...p.meta,...meta}}),/SOURCE_UNSUPPORTED/)});
neg('invalid selected tilt edit cannot commit',()=>{const b=new ManualPartTransactionPort('corner');b.create(spec);assert.throws(()=>b.previewControlledEdit(spec.id,{expectedRevision:b.revision,transform:p=>tiltExistingPart(p,.2)}));assert.equal(b.revision,1)});
neg('malformed saved ceramic cannot replace valid source',()=>{const b=new ManualPartTransactionPort('corner');b.create(spec);const before=b.get(spec.id).part,packet=exportBoardState(b).packet;packet.records[0].part.role='glass';const q=importBoardState(b,JSON.stringify(packet),{expectedRevision:b.revision});assert.equal(q.ok,false);assert.equal(b.revision,1);assert.deepEqual(b.get(spec.id).part,before)});
