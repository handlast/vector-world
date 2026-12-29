import {pathToFileURL} from 'node:url';
const root=process.env.VW_CHECKOUT, here=new URL('./lane/research/',import.meta.url),get=p=>import(pathToFileURL(root+'/'+p).href),f=(a,b)=>import(new URL(a+'/'+b+'.mjs',here));
const {buildManualPartFromSpec:build}=await get('research/vw_636/manualPartTransaction.mjs');
const {bakeCreativeParts,CONSTRUCTION_LABELS}=await get('tools/creative_corner/creative_material_consumer.mjs');
const T=await get('web/vendor/three/build/three.module.min.js');
const {planGestureSegments}=await f('vw_1720_r1','gestureSimplifyAndBudget');
const {toBuildManualPartSpec}=await f('vw_1720_r2','exactManualPartSpec');
const {resolveWoodGrainAxisContract}=await f('vw_1720_b1','woodGrainAxisContract');
const {evaluatePointMortarProximity}=await f('vw_1720_b2b3','pointProximityMortar');
const {evalSignedMetalFootprint}=await f('vw_1720_b5','signedMetalFilter2D');
const {syncCelModeHonest}=await f('vw_1720_a1','celModeNoFakeCompile');
const ck=fn=>{try{return{ok:true,v:fn()}}catch(e){return{ok:false,reason:e.message}}};
const result={combos:[],straight:[],rotations:[]};
const spec=(start,end,role='tile',construction='runningBond',id='x',height=2.4)=>toBuildManualPartSpec({id,start,end,role,construction,height,depthM:.12});
for(const role of ['wood','tile','concrete','metal','glass'])for(const construction of Object.keys(CONSTRUCTION_LABELS)){let r=ck(()=>{let p=build(spec([0,0,0],[2,0,0],role,construction));let g=bakeCreativeParts([p]);let n=g.totalChildren;g.geometry.dispose();return n});result.combos.push({role,construction,r});}
for(let n of [2,9,81,161]){let s=planGestureSegments(Array.from({length:n},(_,i)=>[8*i/(n-1),0]),{mode:'preview'});let ps=s.points.slice(1).map((p,i)=>build(spec([s.points[i][0],0,s.points[i][1]],[p[0],0,p[1]],'tile','runningBond','wall'+i)));let g=bakeCreativeParts(ps);result.straight.push({n,segments:s.segmentCount,estimate:s.newChildren,children:g.totalChildren,triangles:g.geometry.index.count/3});g.geometry.dispose();}
for(const angle of [0,.37,Math.PI/2,-.37]){let end=[2*Math.cos(angle),0,2*Math.sin(angle)];let s=spec([0,0,0],end,'concrete','solid');let p=build(s);let g=bakeCreativeParts([p]);let pos=g.geometry.getAttribute('position');let maxPerp=0;for(let i=0;i<pos.count;i++){maxPerp=Math.max(maxPerp,Math.abs(-Math.sin(angle)*(pos.getX(i)-end[0]/2)+Math.cos(angle)*(pos.getZ(i)-end[2]/2)));}result.rotations.push({angle,yaw:s.yawRad,maxPerp,expected:.06});g.geometry.dispose();}
let p=build({...spec([0,0,0],[2,0,0],'wood','solid'),grainAxis:'y'});result.actualWoodMeta=p.meta;result.woodAxis=ck(()=>resolveWoodGrainAxisContract(p));result.woodPolicy=ck(()=>resolveWoodGrainAxisContract(p,{legacyDefaultAxis:'x'}));
result.overBudget=planGestureSegments([[0,0],[8,0],[8,8],[16,8],[16,16],[24,16]],{mode:'commit',construction:'runningBond'});let tall=build(spec([0,0,0],[8,0,0],'tile','runningBond','tall',3.2));let g=bakeCreativeParts([tall]);result.realTallChildren=g.totalChildren;g.geometry.dispose();result.tallTotal=result.realTallChildren*5;
result.tiny=ck(()=>planGestureSegments([[0,0],[4e-7,0]]));result.forgedBudget=ck(()=>planGestureSegments([[0,0],[1000,0]],{childrenPerMeter:0}));
let U={uFc:{value:new T.Vector4(1,1,1,0)}};let fake={compileShader(){},getShaderParameter(){},linkProgram(){},lastLinkOk:true};result.fakeGl=syncCelModeHonest(U,{street:true,props:true,sky:true},'cel_soft',fake);
result.signed=evalSignedMetalFootprint({role:'metal',brushDir:'x',duvDx:-.0065,duvDy:0});
result.seam=evaluatePointMortarProximity([{childId:'a',min:[0,0,0],max:[1,1,1]},{childId:'b',min:[1.01,0,0],max:[2.01,1,1]}],{childId:'a',x:0,y:.5,z:.5});
console.log(JSON.stringify(result,null,2));
