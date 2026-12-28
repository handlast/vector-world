import assert from 'node:assert/strict';
import * as THREE from 'three';
import * as L from '../helium-night-20261229-receipts/lane3/tools/creative_corner/creative_lighting_slice.mjs';
import * as A from '../helium-night-20261229-receipts/lane3/tools/creative_corner/creative_audio_motion_slice.mjs';
import * as M from '../helium-night-20261229-receipts/chain/research/vw_431_material_craft/materialCraftSlice.mjs';
import * as G from '../helium-night-20261229-receipts/chain/research/vw_637_build_feel/buildFeelStateSlice.mjs';
import {previewPreset} from '../creative-lookdev-joint-1/checkout/web/tw-buildings/city/preview.mjs';
import {buildManualPartFromSpec,ManualPartTransactionPort} from '../creative-lookdev-joint-1/checkout/research/vw_636/manualPartTransaction.mjs';
import {bakeCreativeParts} from '../creative-lookdev-joint-1/checkout/tools/creative_corner/creative_material_consumer.mjs';
import {suggestPlacement} from '../creative-lookdev-joint-1/checkout/tools/creative_corner/placement_suggestion.mjs';
function log(k,v){console.log(k,JSON.stringify(v));}
const fail=fn=>{try{fn();return 'accepted'}catch(e){return e.message}};
log('three',THREE.REVISION);
for(let key of ['neutral_clear_day','warm_oblique_dusk']){
 let rig=L.createCreativeLightingRig(key),old=previewPreset(key);
 const actual=rig.sunLight.position.clone().normalize().toArray();
 let sunError=Math.hypot(...actual.map((x,i)=>x-old.sunDir[i]));
 assert(sunError>.1 && !rig.sunLight.castShadow);
 log('lighting existing-v-new', {key,oldDir:old.sunDir,newDir:actual,sunError,oldColor:old.sunCol,newColor:rig.sunLight.color.toArray().map(v=>v*rig.sunLight.intensity),castShadow:rig.sunLight.castShadow,shadowActual:rig.sunLight.shadow.mapSize.toArray(),shadowClaim:rig.getSnapshot().shadowMapSize,shadowBasis:rig.shadowBasis});
 rig.dispose();
}
for(let deg of [15,45,75,90]){
 let r=L.evaluateElevationSweep([deg])[0], actual=Math.asin(r.sunDir[1])*180/Math.PI; log('elevation semantic mismatch',{asked:deg,actual,reportedFactor:r.eaveShadowLengthFactor,actualHorizontalOverVertical:Math.hypot(r.sunDir[0],r.sunDir[2])/r.sunDir[1]});assert(Math.abs(actual-deg)>.1);
}
assert.equal(L.evaluateVisibilityAndCapability('neutral_clear_day',{}).mode,'native_gpu_shadow');
log('no renderer claimed native mode',L.evaluateVisibilityAndCapability('neutral_clear_day',{}));
const part=role=>buildManualPartFromSpec({id:'corner/test',origin:[1,2],widthM:1.8,height:1.8,depthM:.18,baseY:.18,role,color:0xdc6041,yawRad:.3,construction:'solid'});
for(const role of ['wood','tile','concrete','metal','glass']){
 const p=part(role);
 let matInput={pieceId:p.id,materialId:p.role,widthM:p.meta.widthM,heightM:p.meta.height,thicknessM:p.meta.depthM};
 log('real role interface',{role:p.role,lighting:fail(()=>L.classifyShadowAndOrder(p)),audio:fail(()=>A.resolveMaterialSfx(p.role,13)),material:fail(()=>M.buildMaterialCraftDescriptor(matInput))});
}
const a=part('wood'), b={...a,origin:[a.origin[0]+2,a.origin[1]+3],meta:{...a.meta,origin:[a.origin[0]+2,a.origin[1]+3]}};
const baked1=bakeCreativeParts([a]),baked2=bakeCreativeParts([b]);
const uv1=baked1.geometry.attributes.aUv.array,uv2=baked2.geometry.attributes.aUv.array;
assert(uv1.some((x,i)=>x!==uv2[i]));
const mat=M.buildMaterialCraftDescriptor({pieceId:a.id,materialId:a.role,widthM:a.meta.widthM,heightM:a.meta.height,thicknessM:a.meta.depthM,localAxis:[1,0,0]}, {THREE});
log('actual material consumer',{parentId:baked1.memberAt({faceIndex:0}),sameIdentityAfterMove:baked2.memberAt({faceIndex:0}),uv1:Array.from(uv1.slice(0,8)),uv2:Array.from(uv2.slice(0,8)),hasStandardUV:!!baked1.geometry.attributes.uv,hasShaderUV:!!baked1.geometry.attributes.aUv,feature:mat.microFeature,normalMap:mat.threeMaterial.normalMap,bumpMap:mat.threeMaterial.bumpMap,map:mat.threeMaterial.map,roughnessMap:mat.threeMaterial.roughnessMap,materialType:mat.threeMaterial.type,bevel:mat.bevel,trianglesBefore:baked1.geometry.index.count/3,trianglesAfterApplyingOnlyDescriptor:baked1.geometry.index.count/3});
baked1.geometry.dispose();baked2.geometry.dispose();mat.threeMaterial.dispose();
const weird=M.buildMaterialCraftDescriptor({pieceId:'p',materialId:'wood',widthM:1,heightM:1,thicknessM:.2,localAxis:[1.7e308,1.7e308,1.7e308]});
log('material axis overflow',weird.grainDirectionLocal);assert.deepEqual(weird.grainDirectionLocal,[0,0,0]);
const seed1=M.deriveStablePieceSeed({pieceId:'b|c',materialId:'wood',worldSeed:'a'});
const seed2=M.deriveStablePieceSeed({pieceId:'c',materialId:'wood',worldSeed:'a|b'});
assert.equal(seed1,seed2);log('material seed delimiter collision',{seed1,seed2});
const board=new ManualPartTransactionPort('corner');
const rec=board.create({id:'corner/real',origin:[0,0],widthM:1.8,height:1.8,depthM:.18,baseY:.18,role:'tile',color:0xdc6041,yawRad:0},{expectedRevision:0});
log('real board create receipt',{recordKeys:Object.keys(rec),id:rec.id,revision:board.revision,depth:board.historyDepth,sourceRole:rec.part.role});
const self=G.validatePlacementOutcome({partCount:256,addParts:-1,subpartCount:1024,addSubparts:-1,widthM:0,heightM:0,thicknessM:0,minSizeM:-1});
assert(self.ok);log('feel negative counts/dims', self);
assert(G.validatePlacementOutcome({}).ok);
log('feel empty fake host',G.validatePlacementOutcome({}));
const g=new G.GestureArbitrator();g.handleEvent({type:'pointerdown',pointerId:1,x:30,y:30});
const up=g.handleEvent({type:'pointerup',pointerId:2,explicitCommit:true});assert(!up.committed);
// Since ID 1 is still active, now release ID1 with explicitCommit true. Actual false host not consulted.
const legit=g.handleEvent({type:'pointerup',pointerId:1,explicitCommit:true});assert(legit.committed); log('gesture abstract history vs actual board',{claimed:legit,actualRevision:board.revision});
const actualSuggest=suggestPlacement({records:board.list(),revision:board.revision,expectedRevision:board.revision,spec:{origin:[0,0],widthM:1.8,height:1.8,depthM:.18,baseY:.18,yawRad:0},support:{kind:'member',id:'corner/nonexistent',topY:.18,version:77,generation:77},isAnchorLegal:()=>true});
assert.equal(actualSuggest,null);
const ghost=G.selectSuggestionWithHysteresis([{id:'corner/nonexistent',distanceM:.05}],{});assert.equal(ghost.selectedId,'corner/nonexistent');
log('suggestion false identity',{actualSuggest,ghost});
const ads=A.createAudioFeedbackDispatcher();ads.unlockByGesture();
const valid={kind:'commitPlacement',committed:true,material:'wood',seed:1,timestampMs:1000,source:'touch',id:'first'};
const bogus=ads.onTransaction(valid),dedup=ads.onTransaction({...valid,source:'click',id:'different',timestampMs:1010});
log('audio distinct second commit wrongly suppressed',{bogus,dedup});
assert.equal(dedup.reason,'deduplicated_synthetic_click');
let v=fail(()=>ads.onTransaction({...valid,material:'tile',timestampMs:2000}));
log('actual tile sound throws',v);assert(v.includes('INVALID_SFX_MATERIAL'));
