import test from 'node:test';import assert from 'node:assert/strict';import * as T from 'three';
import {ManualPartTransactionPort as Board} from '../../research/vw_636/manualPartTransaction.mjs';
import {previewDoorLeaf,doorLeafAssemblyChildren,doorLeafPose,checkDoorLeafSweep} from './door_leaf.mjs';
import {previewUpdateOpening,wallLocalBasis,previewResizeWithOpenings} from './wall_openings.mjs';
import {windowCraftChildren,validateWindowCraftClearance} from './window_craft.mjs';
import {bakeCreativeParts} from './creative_material_consumer.mjs';
import {compileWalkWorld,resolveWalk} from './walk_collision.mjs';
import {previewCreativeMaterialChange} from './material_realism.mjs';
import {exportBoardState,importBoardState} from './scene_persistence_adapter.mjs';
const id='corner/w',D={id:'door',kind:'door',u0:1.275,u1:2.225,v0:0,v1:1.72,frameStyle:'frame',frameRole:'wood',frameWidthM:.045},W={id:'win',kind:'window',u0:1.15,u1:2.35,v0:.80,v1:1.50,frameStyle:'glazed',frameRole:'wood',frameWidthM:.045};
const make=(construction='stoneWall',op=D,q={})=>{const b=new Board('corner');b.create({id,role:'stone',construction,widthM:3.5,height:2.3,depthM:.26,baseY:.18,origin:[0,0],yawRad:0,color:0x9c9b8c,openings:[op],...q});return b;};
const opts=b=>({expectedRevision:b.revision,expectedVersion:b.get(id).version,expectedHead:b.historyHead}),p=b=>b.get(id).part,o=b=>p(b).meta.openings[0],leaf={hinge:'left',swing:1,open:false};
const add=(b,l=leaf)=>previewDoorLeaf(b,id,o(b).id,l,opts(b)).commit(),craft=b=>previewUpdateOpening(b,id,o(b).id,{craft:'timber'},opts(b)).commit();
const bake=(b,f)=>{const g=bakeCreativeParts(b.list().map(r=>r.part),{handcraftA:true});try{return f(g)}finally{g.geometry.dispose()}};
const buf=g=>({...Object.fromEntries(Object.entries(g.geometry.attributes).map(([k,v])=>[k,v.array])),index:g.geometry.index.array});
const state=b=>JSON.stringify([b.list(),b.revision,b.historyDepth,b.historyHead]);
const reject=(b,f,re=/DOOR_|WINDOW_|OPENING_|STONE_|CREATIVE_|INVALID/)=>{const s=state(b);assert.throws(f,re);assert.equal(state(b),s);};
const pos=(n,f)=>test('POS SJ '+n,f),neg=(n,f)=>test('NEG SJ '+n,f);
function ray(g,start,dir,len){const mesh=new T.Mesh(g.geometry,new T.MeshBasicMaterial({side:T.DoubleSide}));try{return new T.Raycaster(new T.Vector3(...start),new T.Vector3(...dir),0,len).intersectObject(mesh)}finally{mesh.material.dispose()}}
function walk(g,b){const world=compileWalkWorld(g),yaw=p(b).yaw,c=Math.cos(yaw),s=Math.sin(yaw);let a={x:p(b).origin[0]+s*.8,z:p(b).origin[1]+c*.8,footY:.18,bodyYaw:yaw,grounded:true};for(let i=0;i<36;i++)a=resolveWalk(world,a,{dx:-s*.05,dz:-c*.05,yaw,seconds:.05});return a;}
function local(b,x,y,z){const a=p(b);return [a.origin[0]+Math.cos(a.yaw)*x+Math.sin(a.yaw)*z,y,a.origin[1]-Math.sin(a.yaw)*x+Math.cos(a.yaw)*z]}
for(const c of ['solid','stoneWall']){
 pos(c+' optional door actual five wood boards plus sixteen real hardware and passage',()=>{const b=make(c);bake(b,g=>assert.equal(g.children.filter(x=>x.doorLeaf).length,0));add(b);bake(b,g=>{assert.equal(g.children.filter(x=>x.doorLeaf).length,21);assert.ok(walk(g,b).blocked?.includes('/leaf_'));assert.ok(ray(g,[0,.52,1],[0,0,-1],2).length>=2);assert.doesNotThrow(()=>checkDoorLeafSweep(p(b),o(b),compileWalkWorld(g),walk(g,b)))});add(b,{...leaf,open:true});bake(b,g=>{assert.ok(walk(g,b).z<-.8);assert.equal(ray(g,[0,.52,1],[0,0,-1],2).length,0)})});
 for(const f of ['none','frame','glazed'])pos(c+' '+f+' real 8 attached pieces, both sill rays and unchanged opening',()=>{const b=make(c,{...W,frameStyle:f});const before=bake(b,g=>ray(g,[.01,1.15,1],[0,0,-1],2).length);craft(b);bake(b,g=>{assert.equal(g.children.filter(x=>x.windowCraft).length,8);assert.equal(ray(g,[.01,1.15,1],[0,0,-1],2).length,before);for(const z of [-.20,-.15,.15,.20])assert.match(g.childAt(ray(g,[.01,1.35,z],[0,-1,0],.65)[0]).windowCraft,/sill/);assert.ok(compileWalkWorld(g).solids.filter(s=>s.id.includes('/craft/')).every(s=>s.convex&&s.vertices.length===16));})});
 pos(c+' both door states and window craft same source one ledger exact save and undo',()=>{for(const [op,doAdd] of [[D,add],[W,craft]]){const b=make(c,op);const before=bake(b,buf),h=b.historyDepth;doAdd(b);assert.equal(b.historyDepth,h+1);for(const open of [false,true]){if(op.kind==='door')add(b,{...leaf,open});const packet=exportBoardState(b),bb=new Board('corner');assert.ok(packet.ok);assert.ok(!packet.json.includes('/hardware/')&&!packet.json.includes('/craft/')&&!packet.json.includes('stoneFacet'));assert.ok(importBoardState(bb,packet.json,{expectedRevision:0,handcraftA:true}).ok);assert.deepEqual(p(bb),p(b));bake(bb,g=>bake(b,a=>assert.deepEqual(buf(g),buf(a))));}while(b.historyDepth>h)b.undo();bake(b,g=>assert.deepEqual(buf(g),before));}});
 pos(c+' material transitions retain valid leaf and window craft',()=>{for(const [op,doAdd] of [[D,add],[W,craft]]){const b=make(c,op);doAdd(b);previewCreativeMaterialChange(b,id,{role:'wood'},opts(b)).commit();assert.equal(p(b).role,'wood');assert.ok(op.kind==='door'?o(b).leaf:o(b).craft);previewCreativeMaterialChange(b,id,{role:'stone'},opts(b)).commit();assert.equal(p(b).role,'stone');assert.ok(op.kind==='door'?o(b).leaf:o(b).craft)}});
}
pos('rotated true ashlar door default width and wood jamb plus real walk',()=>{const {frameWidthM,...op}=D,b=make('stoneWall',op,{yawRad:.73,origin:[.8,-.4]});add(b,{hinge:'right',swing:-1,open:false});bake(b,g=>assert.ok(walk(g,b).blocked));add(b,{hinge:'right',swing:-1,open:true});bake(b,g=>assert.ok(Math.hypot(walk(g,b).x-.8,walk(g,b).z+.4)>.85));});
pos('rotated thick stone eight seated trims remain valid after depth resize',()=>{const b=make('stoneWall',W,{yawRad:.63,origin:[.5,-.8],depthM:.44});craft(b);previewResizeWithOpenings(b,id,{axis:'z',deltaM:.08,anchor:'center'},opts(b)).commit();bake(b,g=>{assert.equal(g.children.filter(c=>c.windowCraft).length,8);assert.match(g.childAt(ray(g,local(b,0,1.35,.31),[0,-1,0],.65)[0]).windowCraft,/sill/)})});
pos('seating requires actual stone, not merely the core or source AABB',()=>{const b=make('stoneWall',W);craft(b);bake(b,g=>{assert.doesNotThrow(()=>validateWindowCraftClearance([p(b)],g));const altered={...g,children:g.children.map(c=>c.stoneBlock?{...c,stoneBlock:false}:c)};assert.throws(()=>validateWindowCraftClearance([p(b)],altered),/WINDOW_CRAFT_UNSUPPORTED_SEAT/)})});
for(const c of ['solid','stoneWall']){
 for(const role of ['glass','metal'])for(const [op,doAdd] of [[D,add],[W,craft]])neg(c+' '+op.kind+' cannot convert active joinery to '+role,()=>{const b=make(c,op);doAdd(b);reject(b,()=>previewCreativeMaterialChange(b,id,{role},opts(b)).commit())});
 neg(c+' tilted leaf rejected',()=>{const b=make(c,D,{tiltRad:.12});reject(b,()=>add(b))});
 neg(c+' elevated leaf rejected',()=>{const b=make(c,D,{baseY:.4});reject(b,()=>add(b))});
 neg(c+' near floor but elevated opening rejects leaf',()=>{const b=make(c,{...D,v0:.01});reject(b,()=>add(b))});
 neg(c+' glazed leaf rejected',()=>{const b=make(c,{...D,frameStyle:'glazed'});reject(b,()=>add(b))});
 neg(c+' window cannot add door leaf',()=>{const b=make(c,W);reject(b,()=>add(b))});
 neg(c+' door cannot add window casing',()=>{const b=make(c,D);reject(b,()=>craft(b))});
 neg(c+' unsafe player sweep',()=>{const b=make(c);add(b);bake(b,g=>assert.throws(()=>checkDoorLeafSweep(p(b),o(b),compileWalkWorld(g),{x:-.1,z:-.35,footY:.18,bodyYaw:0}),/DOOR_LEAF_PLAYER_BLOCKED/))});
 neg(c+' real obstructing solid prevents opening sweep',()=>{const b=make(c);b.create({id:'corner/obstacle',role:'stone',construction:'solid',widthM:.17,height:.3,depthM:.15,baseY:.18,origin:[-.2,-.35],yawRad:0});reject(b,()=>add(b),/DOOR_LEAF_SWEEP_BLOCKED/)});
 neg(c+' real outward sill obstacle rejects casing',()=>{const b=make(c,W);b.create({id:'corner/block',role:'stone',construction:'solid',widthM:.10,height:.04,depthM:.03,baseY:.93,origin:[.03,.19],yawRad:0});reject(b,()=>craft(b),/WINDOW_CRAFT_BLOCKED/)});
}
neg('ashlar adjacent hole within casing footprint rejects',()=>{const b=make('stoneWall',W,{openings:[W,{...W,id:'near',u0:2.38,u1:2.9}]});reject(b,()=>craft(b),/WINDOW_CRAFT_NEIGHBOR/)});
neg('ashlar actual neighbor door sweeps into proposed stone mounted timber casing',()=>{const b=make('stoneWall',W);b.create({id:'corner/doorwall',role:'wood',construction:'solid',widthM:3,height:2.2,depthM:.25,baseY:.18,origin:[.4,1],yawRad:0,openings:[{...D,u0:1.025,u1:1.975,leaf}]});reject(b,()=>craft(b),/DOOR_LEAF_SWEEP_BLOCKED:.*craft\/front_sill/)});
neg('ashlar forged derived window piece save cannot be imported',()=>{const b=make('stoneWall',W);craft(b);const packet=JSON.parse(exportBoardState(b).json),s=state(b);packet.records[0].part.stoneBlock=true;assert.equal(importBoardState(b,JSON.stringify(packet),{expectedRevision:b.revision}).ok,false);assert.equal(state(b),s)});
neg('ashlar casing may not overlap neighboring mounting plane',()=>{const b=make('stoneWall',W,{depthM:.56});reject(b,()=>craft(b),/WINDOW_CRAFT_UNSUPPORTED_HOST/)});
