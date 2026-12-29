import {pathToFileURL} from 'node:url';
const root=process.argv[2],base=process.argv[3],get=async p=>import(pathToFileURL(p).href);
const {ManualPartTransactionPort:P}=await get(root+'/research/vw_636/manualPartTransaction.mjs');
const {derivePanelFamily}=await get(root+'/tools/creative_corner/material_panel_family.mjs');
const {bakeCreativeParts:bake}=await get(root+'/tools/creative_corner/creative_material_consumer.mjs');
const {evaluateLayeredSurface:layer}=await get(base+'/0/checkout/research/vw_craft_0020_s5/layeredSurfacePatina.mjs');
const {assignUnitTemplate:variant}=await get(base+'/0/checkout/research/vw_craft_0020_s1/brickTemplateSet.mjs');
const {CraftCoordTxStore:S}=await get(base+'/0/checkout/research/vw_craft_0020_s6/txBoundCraftCoords.mjs');
const {verifyCraftJointOracle:oracle}=await get(base+'/0/checkout/research/vw_craft_0020_s8/materialCraftJointOracle.mjs');
const {worldOpeningToPanelLocal:open}=await get(base+'/1/checkout/research/vw_night_fix_0201_p2/panelLocalOpening.mjs');
const capture=f=>{try{return {accepted:true,result:f()}}catch(e){return {accepted:false,error:e.message}}};
const p=new P('test');const roles=['wood','tile','concrete','metal','glass'];let layers=[];
for(let role of roles){let spec={id:'test/'+role,role,color:0xaaa999,widthM:2,height:1.6,depthM:.12,origin:[0,0],construction:'solid'};p.create(spec);
 const part=p.get(spec.id).part,g=bake([part]);const label=role==='tile'?'brick':role,ss={sourceId:part.id,family:label,thicknessM:part.meta.depthM,color:part.color,albedoHex:'#aaa999'};
 let off=layer(ss,{enabled:false}),on=role==='glass'?null:layer(ss,{enabled:true,strength:1,albedoHex:'#224488'});layers.push({role,actualSourceHex:'#'+part.color.toString(16),expectedBaseHex:ss.albedoHex,outputBaseHex:off.base.albedoHex,outputOffHex:off.derived.albedoHex,outputOnHex:on?.derived.albedoHex,vertices:g.geometry.attributes.position.count});g.geometry.dispose();
}
const v=new P('brick');v.create({id:'brick/one',role:'tile',widthM:2,height:1.6,depthM:.12,origin:[0,0],construction:'runningBond'});
const part=v.get('brick/one').part,fam=derivePanelFamily(part,{unitWidthM:.45,unitHeightM:.22,gapXM:.025,gapYM:.02,staggerFraction:.5});
const unit=fam.children[0],input={unitId:unit.childId,sourceWallId:unit.sourceId,family:'brick',course:unit.row,col:unit.col,widthM:unit.part.meta.widthM,heightM:unit.part.meta.height,depthM:unit.part.meta.depthM,isContactLocked:true};
let samples=[];for(let seed=1;seed<=8;seed++){const x=variant(input,seed);samples.push({seed,templateId:x.templateId,authoritativeWidth:x.authoritativeWidthM,visualWidth:x.visualWidthM,authoritativeHeight:x.authoritativeHeightM,visualHeight:x.visualHeightM,offset:x.depthOffsetM,yaw:x.yawRad})}
let invalidVariant=capture(()=>variant(input,1,{templates:[{templateId:'bad',widthScale:NaN,heightScale:1,depthOffsetM:0,cornerInsetM:Infinity}]}));
const store=new S();let bind={sourceId:part.id,revision:v.revision,family:part.role,localOriginM:[0,0,0],localScale:[1,1,1],uvScalePerMeter:1,edgeWearSeed:1,colorSeed:2};store.create(bind);let changed=store.scale(part.id,1,[2,1,1]),staleActual={actualRevision:v.revision,candidateRevision:changed.revision,actualWidth:v.get(part.id).part.meta.widthM,candidateScale:changed.localScale};
store.undo();let oldToken=store.get(part.id).revision;store.scale(part.id,oldToken,[3,1,1]);let repeatedRevision=store.get(part.id).revision;
let entries=[];for(let family of ['wood','brick','concrete','metal','glass'])for(let tier of ['near','far'])entries.push({family,tier,sourceId:'invented/'+family,ghostFamily:family,uiLabel:'fake'});
let fabricatedGate=capture(()=>oracle({cameraId:'x',entries},{cameraId:'x',entries,gpuPixelsAvailable:true},{cameraId:'x',entries},['not','real','pairings']));
let wallCases=[];
for(let yaw of [0,.37,Math.PI/2]){
 const t=new P('wall');t.create({id:'wall/a',role:'tile',widthM:4,height:3,depthM:.12,baseY:2,yawRad:yaw,origin:[3,4],construction:'runningBond'});
 const record=t.get('wall/a').part;
 // True source endpoints of desired 1m opening in wall-local X, full depth intersection not asserted.
 const x1=record.origin[0]+Math.cos(record.yaw)*(-.5),x2=record.origin[0]+Math.cos(record.yaw)*.5;
 const out=capture(()=>open({wallId:record.id,widthM:record.meta.widthM,heightM:record.meta.height,thicknessM:record.meta.depthM,centerXM:record.origin[0],baseYM:record.meta.baseY,yawRad:record.yaw},{xMinM:Math.min(x1,x2),xMaxM:Math.max(x1,x2),yMinM:2.3,yMaxM:3.5,shape:'rect'}));
 wallCases.push({yaw,actualLocalWidth:1,worldProjectedWidth:Math.abs(x2-x1),out});
}
console.log(JSON.stringify({layers,contactLockedVariants:samples,invalidVariant,staleActual,reusedRevisionAfterUndo:{beforeUndo:changed.revision,afterUndo:oldToken,afterDifferentEdit:repeatedRevision},fabricatedGate,wallCases},null,2));
