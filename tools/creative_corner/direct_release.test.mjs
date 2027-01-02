import test from 'node:test';
import assert from 'node:assert/strict';
import {BufferGeometry} from 'three';
import {planRoomBrush} from './room_brush.mjs';
import {planGesture} from './gesture.mjs';
import {planControlWall,proposeControlWall} from './control_point_preview.mjs';
import {planTwigRow} from './twig_row.mjs';
import {bakeCreativeParts} from './creative_material_consumer.mjs';
import {directReleaseDecision,visibleStrokeReceipt,assertPresentedStroke,geometryFingerprint} from './stroke_resume.mjs';
import {ManualPartTransactionPort} from '../../research/vw_636/manualPartTransaction.mjs';
const cfg={idPrefix:'corner/direct-release',role:'wood',color:0xc0a286,construction:'logWall',height:2.4,depthM:.18,baseY:.18,boardChildren:0,parts:[],support:()=>true};
const legal={visible:true,valid:true,stale:false};
const {boardChildren,support,...gestureCfg}=cfg;
function room(a=[-2,-2],b=[0,0],opts={}){return {...planRoomBrush([a,b],{...cfg,...opts}),points:[a,b]};}
function wall(points=[[0,0],[1.2,0]],opts={}){const q={...gestureCfg,role:'tile',construction:'runningBond',...opts};return planControlWall(proposeControlWall(points,q),q,'commit');}
function twig(points=[[0,0],[1.2,0]]){return {...planTwigRow(points,{...cfg,construction:'rawLog',depthM:.1}),points};}
function geom(p){return bakeCreativeParts(p.newParts,{owner:'corner_stroke_preview'}).geometry;}
function withEvidence(p,fn){const g=geom(p),a={geometry:g,receipt:visibleStrokeReceipt(p,g)};try{fn(a,g);}finally{g.dispose();}}
function decision(a,p,g,flags=legal){return directReleaseDecision(a,p,g,flags);}
function equal(p,q=p){withEvidence(p,(a,g)=>assert.equal(decision(a,q,g),'commit'));}
function unseen(p,q){withEvidence(p,(a,g)=>assert.equal(decision(a,q,g),'present'));}

test('POS01 actual room unchanged release commits without presentation delay',()=>equal(room(),room()));
test('POS02 actual straight direct control wall same release fast',()=>equal(wall(),wall()));
test('POS03 actual bent control wall same release fast',()=>equal(wall([[0,0],[1,0],[1,1]]),wall([[0,0],[1,0],[1,1]])));
test('POS04 changed room endpoint truly requires a new presentation',()=>unseen(room(),room([-2,-2],[.7,.5])));
test('POS05 changed wall endpoint truly needs a new presentation',()=>unseen(wall(),wall([[0,0],[1.8,0]])));
test('POS06 complete actual room preview can consume its exact one batch source',()=>{const p=room(),b=new ManualPartTransactionPort('corner');withEvidence(p,(a,g)=>{const d=b.previewCreateBatch(p.specs,{expectedRevision:b.revision,expectedHead:b.historyHead});assertPresentedStroke(a.receipt,p,g,d.parts);d.commit();assert.equal(b.list().length,4)});});
test('POS07 actual room new full geometry has the same empty-board buffer fingerprint',()=>{const p=room(),g=geom(p),b=bakeCreativeParts(p.newParts);try{assert.equal(geometryFingerprint(g),geometryFingerprint(b.geometry))}finally{g.dispose();b.geometry.dispose()}});
test('POS08 actual non-default ceramic room remains fast when unchanged',()=>equal(room([-2,-2],[0,0],{role:'tile',construction:'runningBond'})));
test('POS09 actual stone wall remains fast when unchanged',()=>equal(wall([[0,0],[1.2,0]],{role:'stone',construction:'solid'})));
test('POS10 actual ordinary closed curved wall unaffected canonical receipt',()=>{const points=Array.from({length:16},(_,i)=>[1.5*Math.cos(i*2*Math.PI/15),1.5*Math.sin(i*2*Math.PI/15)]);const p=planGesture(points,{...gestureCfg,role:'tile',construction:'runningBond',mode:'commit'});equal(p);});
test('POS11 actual twig generated source can be fast on same points',()=>equal(twig(),twig()));
test('POS12 once newly displayed changed room plan replaces prior receipt it can commit',()=>{const p=room([-2,-2],[.8,.6]);equal(p,room([-2,-2],[.8,.6]));});

test('NEG01 missing actual display receipt cannot shortcut',()=>{const p=room(),g=geom(p);try{assert.equal(decision(null,p,g),'present')}finally{g.dispose()}});
test('NEG02 invisible ghost cannot shortcut',()=>withEvidence(room(),(a,g)=>assert.equal(decision(a,room(),g,{...legal,visible:false}),'present')));
test('NEG03 blocked/red ghost cannot shortcut',()=>withEvidence(room(),(a,g)=>assert.equal(decision(a,room(),g,{...legal,valid:false}),'present')));
test('NEG04 stale ghost cannot shortcut',()=>withEvidence(room(),(a,g)=>assert.equal(decision(a,room(),g,{...legal,stale:true}),'present')));
test('NEG05 equal bytes from an unshown replacement object cannot shortcut',()=>withEvidence(room(),(a,g)=>{const other=g.clone();try{assert.equal(decision(a,room(),other),'present')}finally{other.dispose()}}));
test('NEG06 missing target geometry cannot shortcut',()=>withEvidence(room(),(a,g)=>assert.equal(decision(a,room(),null),'present')));
test('NEG07 malformed receipt on real marker fails closed',()=>withEvidence(room(),(a,g)=>assert.equal(decision({...a,receipt:null},room(),g),'present')));
test('NEG08 changed actual position buffer invalidates receipt',()=>withEvidence(room(),(a,g)=>{g.attributes.position.array[0]+=.04;assert.equal(decision(a,room(),g),'present')}));
test('NEG09 changed actual index buffer invalidates receipt',()=>withEvidence(room(),(a,g)=>{g.index.array[0]=g.index.array[1];assert.equal(decision(a,room(),g),'present')}));
test('NEG10 changed actual normal buffer invalidates receipt',()=>withEvidence(room(),(a,g)=>{g.attributes.normal.array[0]+=.04;assert.equal(decision(a,room(),g),'present')}));
test('NEG11 changed actual material color invalidates receipt',()=>withEvidence(room(),(a,g)=>{g.attributes.color.array[0]+=.04;assert.equal(decision(a,room(),g),'present')}));
test('NEG12 changed canonical material must be re-presented',()=>unseen(room(),room([-2,-2],[0,0],{role:'tile',construction:'runningBond'})));
test('NEG13 changed thickness requires re-presentation',()=>unseen(room(),room([-2,-2],[0,0],{depthM:.22})));
test('NEG14 changed height requires re-presentation',()=>unseen(wall(),wall([[0,0],[1.2,0]],{height:2.8})));
test('NEG15 changed canonical source prefix cannot reuse old receipt',()=>unseen(room(),room([-2,-2],[0,0],{idPrefix:'corner/different'})));
test('NEG16 moved hidden host cannot reuse old receipt',()=>unseen(room(),room([-2,-2],[0,0],{baseY:.4})));
test('NEG17 room release off bounds fails before display or commit',()=>assert.throws(()=>room([-2,-2],[5.1,.8]),/ROOM_INVALID_POINTS/));
test('NEG18 room too small after release fails before display/commit',()=>assert.throws(()=>room([-2,-2],[-1,-1]),/ROOM_TOO_SHORT/));
test('NEG19 actual wall outside platform rejected',()=>assert.throws(()=>wall([[0,0],[5.2,0]]),/OUTSIDE|INVALID/));
test('NEG20 forged plan with budget marker cannot enter fast or delayed release',()=>{const p=room();assert.throws(()=>decision(null,{...p,code:'PREVIEW_BUDGET_EXCEEDED'},new BufferGeometry()),/AUTHORITATIVE/)});
test('NEG21 forged empty specs or changed derived source count rejected',()=>{const p=room();assert.throws(()=>decision(null,{...p,specs:[]},null),/AUTHORITATIVE/);assert.throws(()=>decision(null,{...p,newParts:[]},null),/AUTHORITATIVE/)});
test('NEG22 forged receipt key cannot authorize same world marker',()=>withEvidence(room(),(a,g)=>assert.equal(decision({...a,receipt:{...a.receipt,key:'forged'}},room(),g),'present')));
