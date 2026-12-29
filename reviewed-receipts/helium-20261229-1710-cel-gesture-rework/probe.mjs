import {pathToFileURL} from 'node:url';
const root=process.env.VW_CHECKOUT, here=new URL('./lane/research/',import.meta.url),get=p=>import(pathToFileURL(root+'/'+p).href),f=(a,b)=>import(new URL(a+'/'+b+'.mjs',here));
const {buildManualPartFromSpec:build}=await get('research/vw_636/manualPartTransaction.mjs');
const {bakeCreativeParts,CONSTRUCTION_LABELS}=await get('tools/creative_corner/creative_material_consumer.mjs');
const T=await get('web/vendor/three/build/three.module.min.js');
const {syncRenderUniformsPreservingCel,validateShaderSource}=await f('vw_1633_a1','celUniformSync');
const {evalCelBandExact}=await f('vw_1633_a2','celBandParity');
const {resolveRealWoodAxis}=await f('vw_1633_b1','woodMetaAxisResolver');
const {analyzeChildSeams}=await f('vw_1633_b2b3','geometrySeamBinding');
const {buildRealSurface35}=await f('vw_1633_b4','realCatalog35');
const {evalMetalFootprint2D}=await f('vw_1633_b5','metalFootprintFilter2D');
const {sanitizeAndBudgetGesture}=await f('vw_1633_r1','gestureQuantizedBudget');
const {buildCanonicalManualSpec}=await f('vw_1633_r2','manualPartSpec35');
const ck=fn=>{try{return{ok:true,v:fn()}}catch(e){return{ok:false,reason:e.message}}};
let result={combos:[],straight:[]}; let flags={street:true,props:false,sky:true};
let U={uFc:{value:new T.Vector4(1,1,1,0)}};result.vector4=ck(()=>syncRenderUniformsPreservingCel(U,flags,'cel_soft'));
result.bogusShader=validateShaderSource('uniform vec4 uFc; void main(){ uFc.w; this is not GLSL; }');
result.overlap=evalCelBandExact(.5,[.48,.52],.2,[0,.55,1]);
let part=build({id:'pillar',role:'wood',widthM:.28,height:2.4,depthM:.28,construction:'solid'});result.woodMeta=part.meta;result.woodActual=ck(()=>resolveRealWoodAxis(part));result.woodWorldNormal=ck(()=>resolveRealWoodAxis({role:'wood',meta:part.meta}));
for(let material of ['wood','tile','concrete','metal','glass'])for(let construction of Object.keys(CONSTRUCTION_LABELS)){
let spec=buildCanonicalManualSpec({start:[0,0,0],end:[2,0,0],height:2.4,depthM:.12,material,construction});
let direct=ck(()=>build(spec).id);
let p=build({id:'x',role:material,widthM:2,height:2.4,depthM:.12,construction});let g=bakeCreativeParts([p]);
result.combos.push({material,construction,actual:g.totalChildren,direct,recipe:ck(()=>buildRealSurface35({material,construction,baseColorHex:0xAAA999}).comboKey)});g.geometry.dispose();
}
for(let n of [2,9,81,161]){let s=sanitizeAndBudgetGesture(Array.from({length:n},(_,i)=>[i*8/(n-1),0]),{mode:'preview'});let parts=ck(()=>s.points.slice(1).map((end,i)=>{let a=s.points[i];return build({id:"w"+i,role:"tile",widthM:Math.hypot(end[0]-a[0],end[1]-a[1]),height:2.4,depthM:.12,construction:"runningBond",origin:[(end[0]+a[0])/2,0],yawRad:0})}));let actual=parts.ok?ck(()=>{let g=bakeCreativeParts(parts.v);let r={children:g.totalChildren,triangles:g.geometry.index.count/3};g.geometry.dispose();return r}):parts;result.straight.push({n,segments:s.segmentCount,estimate:s.estimatedChildren,ok:s.ok,actual});}
result.tiny=ck(()=>sanitizeAndBudgetGesture([[0,0],[4e-7,0]]));result.forgedBudget=ck(()=>sanitizeAndBudgetGesture([[0,0],[1000,0]],{mode:'preview',childrenPerMeter:0}));
result.badQuant=ck(()=>sanitizeAndBudgetGesture([[0,0],[2,0]],{quantizeM:0}));result.zeroDerivative=ck(()=>evalMetalFootprint2D({material:'metal',brushDir:'x',duvDx:.0065,duvDy:0}));result.signedDerivative=ck(()=>evalMetalFootprint2D({material:'metal',brushDir:'x',duvDx:-.0065,duvDy:0}));
result.seam=analyzeChildSeams([{childId:'a',min:[0,0,0],max:[1,1,1]},{childId:'b',min:[1.1,0,0],max:[2.1,1,1]}],{childId:'a',x:0,y:.5,z:.5});
console.log(JSON.stringify(result,null,2));
