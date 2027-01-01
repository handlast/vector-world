import {woodlandSample} from './woodland_sample.mjs';
import {suggestSmartConnection} from './connection_advisor.mjs';
import {buildDefaultOpeningSpec,previewAddOpening,previewUpdateOpening,previewRemoveOpening,previewResizeWithOpenings} from './wall_openings.mjs';
import {detectClosedWallLoops,buildRoofSpecFromLoop,previewRoofParamEdit,previewSyncRoofToWalls} from './roof_generator.mjs';
import {stableSubpartSeed} from '../../web/tw-buildings/city/material_local.mjs';
import * as T from 'three';
import {projectDualRings} from '../rotation_rings/ring_projection.mjs';
import {getRingStyle,pickDualRing,trimOccludedSegments} from '../rotation_rings/ring_picking.mjs';
import {createRingDragSession,stepRingDragSession} from '../rotation_rings/ring_angle_drag.mjs';
import {beginDirectRotation as beginRingPlacement,moveDirectRotation as moveRingPlacement,stopDirectRotation as stopRingPlacement}
  from '../rotation_rings/placement_rotation_draft.mjs';
import {exportBoardState,importBoardState,MAX_PACKET_BYTES} from './scene_persistence_adapter.mjs';
import {bindCameraKeyboard} from './camera_keyboard.mjs';
import {compileWalkWorld,RAT_WALK_BODY} from './walk_collision.mjs';
import {bindFirstPerson} from './first_person.mjs';
import {createRatView} from './rat_view.mjs';
import {bindStrokeInput} from './stroke_input.mjs';
import {bindSelectedMove} from './selected_move.mjs';
import {clampControlsSlot,emptyBoardUiState,canRemoveSelected,removeSelectedPart,resolveSelectionAfterUndo,shouldIgnoreDeleteKey} from './edit_actions.mjs';
import {bindButtonActions} from './button_action.mjs';
import {createPlacementSound} from './placement_sound.mjs';
import {OrbitControls} from '../../web/vendor/three/examples/jsm/controls/OrbitControls.js';
import {bakeCreativeParts as bakeParts,validateCreativeCandidate,constructionOf,defaultConstruction,CONSTRUCTION_LABELS,MAX_BOARD_CHILDREN} from './creative_material_consumer.mjs';
import {copyPartWithMaterialAnchor,restoreMaterialAnchorBatch} from './material_anchor.mjs';
import {listSurfaceFinishes,surfaceFinishOf,defaultSurfaceFinish,previewSurfaceFinishChange,previewCreativeMaterialChange} from './material_realism.mjs';
import {syncGlassPaneGroup} from './glass_sort.mjs';
import {CITY_VS,CITY_FS,CREATIVE_GLASS_VS,CREATIVE_GLASS_FS} from '../../web/tw-buildings/city/shaders.mjs';
import {previewPreset} from '../../web/tw-buildings/city/preview.mjs';
import {CITY_RENDER_PROFILES,createPreviewCity} from '../../web/tw-buildings/city/render.mjs';
import {createWoodlandScene} from './woodland_scene.mjs';
import {createWoodlandHouseShadow} from './woodland_house_shadow.mjs';
import {normalizeDistrictType} from './woodland_layout.mjs';
import {parseOff} from '../../web/tw-buildings/city/flags.mjs';
import {catalog,mountCatalog} from './catalog.mjs';
import {suggestPlacement} from './placement_suggestion.mjs';
import {createWoodSwatch} from './wood_swatch.mjs';
import {createPlacementGuides,placementGuideFrame} from './placement_guides.mjs';
import {ManualPartTransactionPort,buildManualPartFromSpec} from '../../research/vw_636/manualPartTransaction.mjs';
import {prepareTiltPlacement,manualTiltFrame,tiltExistingPart} from './manual_tilt.mjs';
import {MAX_DIM_M} from '../../research/vw_633_635_r5/manualVectorPartPort.mjs';
import {createPartWithOptionalDefaults, previewMaterialChange, previewThicknessChange}
  from '../../research/vw_659/manualMaterialThicknessConsumer.mjs';

const $ = id => document.getElementById(id);
const canvas = document.querySelector('canvas'), status = document.querySelector('footer');
let statusTimer=0;
function tell(text, error=false) {
  clearTimeout(statusTimer);
  status.textContent = text;
  status.dataset.level = error ? 'error' : 'info';
  if(text&&!error)statusTimer=setTimeout(()=>{
    if(status.textContent===text)status.textContent='';
  },3400);
}
if (!canvas.getContext('webgl2',{antialias:true})) {
  tell('无法启动，请使用支持 WebGL 2 的浏览器并开启图形加速。',true);
  throw Error('WebGL2 unavailable');
}
const renderer = new T.WebGLRenderer({canvas,antialias:true});
const quality = $('render-quality');
const gl = renderer.getContext();
const [maxViewportWidth, maxViewportHeight] = gl.getParameter(gl.MAX_VIEWPORT_DIMS);
const maxBufferSide = Math.min(4096, gl.getParameter(gl.MAX_RENDERBUFFER_SIZE));
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = T.PCFSoftShadowMap;
const scene = new T.Scene();
const ratView = createRatView(scene,draw);
const camera = new T.PerspectiveCamera(52,1,.045,480);
// Only this view owns camera input. Replace the OrbitControls binding when VW-680 is ready.
const controls = new OrbitControls(camera,canvas);
controls.enablePan = false;
controls.minDistance = 2.8;
controls.maxDistance = 11;
controls.minPolarAngle = .12;
controls.maxPolarAngle = Math.PI/2-.035;
const light = new T.DirectionalLight(0xfff2d9,2.15);
light.position.set(5,9,4);
light.castShadow = true;
Object.assign(light.shadow.camera,{left:-8,right:8,top:8,bottom:-8,near:.1,far:32});
light.shadow.camera.updateProjectionMatrix();
light.shadow.normalBias = .015;
light.shadow.mapSize.set(1024,1024);
const fill = new T.HemisphereLight(0xe6f6ff,0xffe8d0,1.55);
scene.add(light,fill);
// The original platform rig is not the city day rig. Restore it exactly on opt-out.
const original = {
  position:light.position.clone(), sun:light.color.clone(), direct:light.intensity,
  sky:fill.color.clone(), ground:fill.groundColor.clone(), ambient:fill.intensity
};
const lighting=$('lighting');
let look='original';
const cityKey = key => key==='original' ? 'day' : key;
for (const key of ['neutral_clear_day','warm_oblique_dusk','day','dusk','night'])
  lighting.add(new Option(previewPreset(key).label,key));
lighting.value=look;

function changeLighting(key) {
  // The city owns the bake, uniforms and opaque parts. StandardMaterial glass and
  // platform use the same linear light values through the existing Three lights.
  const preset=cityKey(key), p=city.light?.(preset)??previewPreset(preset);
  const result=city.state.preset===preset ? null : city.setPreset(preset);
  if (key==='original'&&!city.light) {
    light.position.copy(original.position);
    light.color.copy(original.sun); light.intensity=original.direct;
    fill.color.copy(original.sky); fill.groundColor.copy(original.ground); fill.intensity=original.ambient;
  } else {
    light.position.fromArray(p.sunDir).multiplyScalar(original.position.length());
    light.color.fromArray(p.sunCol); light.intensity=1;
    fill.color.fromArray(p.skyCol); fill.groundColor.fromArray(p.gndCol); fill.intensity=p.ambI;
  }
  look=key;
  return result;
}
const floorY=.18;
const cityPlatformMaterial=new T.MeshStandardMaterial({color:0xe9e3d2});
const platform = new T.Mesh(new T.BoxGeometry(10,floorY,10),cityPlatformMaterial);
platform.position.y = floorY/2;
platform.receiveShadow = true;
scene.add(platform);
const placementGuides=createPlacementGuides(scene,camera);
let city,seed;
const districtSelect=$('district-type');
const creativePaint={value:1};
const creativeCraft={value:7};
let handcraftA=true;const handcraftB={value:1};
const woodSwatch=createWoodSwatch();
const logSideNormals={value:1},logSurfaceMaterial={value:1};
let smoothLogWalls=true;
const woodlandHouseShadow=createWoodlandHouseShadow();
function loadDistrict(value,type=districtSelect.value||'tokyo-city') {
  type=normalizeDistrictType(type);
  if (!/^[1-9]\d*$/.test(value) || !Number.isSafeInteger(+value)) {
    districtSelect.value=city?.group.name??'tokyo-city';
    tell('请输入不带前导零的正整数种子。场景未变。',true);
    return;
  }
  if (+value === seed&&type===city.group.name) return tell('已是当前场景');
  const next=prepareDistrict(+value,look,type),old=city;
  try{displayDistrict(next,+value,look);}catch(error){if(city!==next)next.dispose();throw error;}
  old?.dispose();
  tell('已生成'+(type==='woodland-clearing'?'林间空地':'城市街区')+' '+seed+' · 手建构件已保留');
}
function prepareDistrict(value,lightingKey,type='tokyo-city'){
  normalizeDistrictType(type);
  if(type==='woodland-clearing'){const next=createWoodlandScene({seed:+value,presetKey:cityKey(lightingKey)});next.setCelMode(city?.state.celMode??'cel_crisp');return next;}
  // Existing city pipeline owns planDistrict, generateBuilding, bakeSector and all its resources.
  const next = createPreviewCity({seed:+value,count:6,presetKey:cityKey(lightingKey),on:parseOff(''),shadowSize:512,renderProfile:CITY_RENDER_PROFILES.CREATIVE});
  next.setCelMode(city?.state.celMode??'cel_crisp');
  // World-space baked manual geometry uses the same aCol/aUv/aSem contract as a city block.
  // Use the static shader contract and share its city-owned lighting uniforms.
  const surface = next.blockBatches[0]?.mesh.material;
  if (!surface?.isShaderMaterial || surface.uniforms !== next.uniforms) {
    next.dispose();
    throw Error('City static surface unavailable');
  }
  return next;
}
function displayDistrict(next,value,key){
  next.sync?.(board.list(),board.revision);
  // Reuse the city lighting, shadow and AO uniform values. Only the painterly
  // flag is editor-owned, so tinted city props never enter the creative branch.
  const creativeUniforms={...next.uniforms,uCreativePaint:creativePaint,uCreativeCraft:creativeCraft,uHandcraftB:handcraftB};
  // Three's WebGL material cache retains the *uniform dictionary object*
  // first submitted to the program. Replacing .uniforms here leaves the
  // previous scene's shadow/AO/lighting bound after switching (A/B/A leak).
  // Keep the dictionary identity and rebind actual uniform slots in place.
  Object.assign(creativeOpaque.uniforms,creativeUniforms,woodSwatch.uniforms,woodlandHouseShadow.uniforms,
    {uRoundLogNormals:logSideNormals,uLogSurfaceMaterial:logSurfaceMaterial});
  Object.assign(creativeGlass.uniforms,creativeUniforms);
  creativeOpaque.uniformsNeedUpdate=true;creativeGlass.uniformsNeedUpdate=true;
  manual.material=baked?.hasGlass?[creativeOpaque,hiddenGlassSlot]:creativeOpaque;
  if(city!==next){
    if(city)scene.remove(city.group);
    city=next;
    scene.add(city.group);
    scene.fog=city.fog??null;
    platform.material=city.groundMaterial??cityPlatformMaterial;
    light.shadow.needsUpdate=true;renderer.shadowMap.needsUpdate=true;
  }
  seed=value;
  $('seed').value=String(seed);
  districtSelect.value=city.group.name;
  // Always restore the matching native light rig when changing scene types,
  // even if the named light preset has not changed.
  changeLighting(key);lighting.value=key;

}
const finishes = new Map([
  ['wood',['原木',0xd28a49]],['tile',['陶砖',0xdc6041]],
  ['metal',['金属',0x287c7a]],['concrete',['水泥',0xe0ddd2]],
  ['glass',['玻璃',0x7ca2bd]]
]);
const dimensions = [['widthM','宽度','x'],['height','高度','y'],['depthM','厚度','z']];
const board = new ManualPartTransactionPort('corner');
function partSpec(name,x,z,w,h,d,base,role,yawRad=0) {
  return {id:'corner/'+name,origin:[x,z],baseY:floorY+base,widthM:w,height:h,depthM:d,
    role,color:finishes.get(role)[1],yawRad};
}
function add(name,x,z,w,h,d,base,role,rev) {
  return createPartWithOptionalDefaults(board,partSpec(name,x,z,w,h,d,base,role),{expectedRevision:rev});
}
// A small editable street stall. All starter parts belong to the very same real board.
add('背板',0,-.95,3.2,2.45,.16,0,'metal',board.revision);
for (const x of [-1.51,1.51]) add(x<0?'左柱':'右柱',x,.68,.18,2.45,.18,0,'wood',board.revision);
add('顶棚',0,-.1,3.84,.16,2.42,2.45,'concrete',board.revision);
add('檐板',0,1.07,3.84,.27,.12,2.23,'tile',board.revision);
add('台面',0,.56,3.46,.12,.84,.93,'wood',board.revision);
add('柜台',0,.56,2.84,.93,.52,0,'wood',board.revision);
let initialHead=board.historyHead;
let selected='corner/柜台', baked, revision, head, placing=false, pointer, closed=false;
let creativeBevel=0;
function bakeCreativeParts(parts,options){return bakeParts(parts,{...options,bevelMeters:creativeBevel,smoothWallLogs:smoothLogWalls,handcraftA,contextParts:[...board.list().map(r=>r.part),...parts]});}
let legacyManualUv=false, lastGlassStats={paneCount:0,triangleCount:0,intersections:{supported:true,status:'SUPPORTED_NON_INTERSECTING',intersectingPairs:[]}};
const manual = new T.Mesh(new T.BufferGeometry(),null); // bound by loadDistrict before first draw
// One shared Fresnel glass ShaderMaterial across ALL independent glass panes (0 per-pane full Material objects).
const creativeOpaque=new T.ShaderMaterial({vertexShader:CITY_VS,fragmentShader:CITY_FS,uniforms:{},
  defines:{CREATIVE_HOUSE_SHADOW:1,CREATIVE_LOG_SURFACE:1,...(woodSwatch.available?{CREATIVE_WOOD_SWATCH:1}:{})}});
creativeOpaque.defaultAttributeValues.aLogSurface=[0];
const creativeGlass=new T.ShaderMaterial({vertexShader:CREATIVE_GLASS_VS,fragmentShader:CREATIVE_GLASS_FS,uniforms:{},transparent:true,depthWrite:false,side:T.FrontSide});
creativeGlass.opacity=.30;
// Invisible slot keeps manual.geometry === baked.geometry for raycasting/move while glassGroup renders depth-sorted panes.
const hiddenGlassSlot=new T.MeshBasicMaterial({visible:false});
const glassGroup=new T.Group(); glassGroup.name='creative_glass_panes';
function materialFor(result){return result.hasGlass?[creativeOpaque,hiddenGlassSlot]:creativeOpaque;}
function materialForAppearance(result){return result.hasGlass?[creativeOpaque,creativeGlass]:creativeOpaque;}
function syncDisplayGlass(result){lastGlassStats=syncGlassPaneGroup(glassGroup,result,creativeGlass);}
function bakeCandidate(part,owner='corner'){const result=bakeCreativeParts([part],{owner,legacyManualUv});if(baked&&baked.totalChildren-(baked.counts.get(part.id)??0)+result.totalChildren>MAX_BOARD_CHILDREN){result.geometry.dispose();throw Error('CREATIVE_BOARD_CHILD_BUDGET');}return result;}
function commitChecked(draft){try{validateCreativeCandidate(draft.part,baked);return draft.commit();}catch(err){draft.cancel();throw err;}}
manual.castShadow=manual.receiveShadow=true;
const outline = new T.Box3Helper(new T.Box3(),0xffdaad);
// Placement shows the exact canonical vector part that would be committed, in world coordinates.
// No temporary transaction board; only a transient immutable candidate and its baked geometry.
let blueprint=catalog[0],pathMode=false;
const isTwigTool=()=>placing&&blueprint.id==='twig-row';
const isRoomTool=()=>placing&&blueprint.id==='room-brush';
const isBrush=()=>isTwigTool()||isRoomTool();
const roomBlueprint={id:'room-brush',label:'围墙',widthM:2,height:2.35,depthM:.18,role:'tile'};
const dimsFrom=item=>({widthM:item.widthM,height:item.height,depthM:item.depthM});
let blueprintDims=dimsFrom(blueprint);
let blueprintConstruction=defaultConstruction(blueprint.id,blueprint.role),blueprintConstructionExplicit=false;
let blueprintSurfaceFinish=null,blueprintColor=null;
const previewGood=new T.MeshBasicMaterial({color:0xffffff,vertexColors:true,transparent:true,opacity:.65,depthWrite:false,depthTest:false});
const previewBad=new T.MeshBasicMaterial({color:0xe24c49,transparent:true,opacity:.56,depthWrite:false,depthTest:false});
const marker = new T.Mesh(new T.BufferGeometry(),previewGood);
marker.name='placement_preview'; marker.visible=false; marker.renderOrder=8;
const markerOutline=new T.Box3Helper(new T.Box3(),0x77b08b);
markerOutline.name='placement_preview_outline'; markerOutline.visible=false;
// Dark tube underlay and luminous edge tubes remain legible on sky, glass and ground.
const edgeDark=new T.MeshBasicMaterial({color:0x241d19,transparent:true,depthTest:false,depthWrite:false});
const edgeBright=new T.MeshBasicMaterial({color:0xffdf49,transparent:true,depthTest:false,depthWrite:false});
const strongOutline=new T.Group(); strongOutline.name='placement_high_contrast_outline'; strongOutline.visible=false;
scene.add(strongOutline);
const edgeGeometry=new T.CylinderGeometry(1,1,1,8);
for(let i=0;i<12;i++)for(const [mat,order] of [[edgeDark,12],[edgeBright,13]]){const mesh=new T.Mesh(edgeGeometry,mat);mesh.renderOrder=order;strongOutline.add(mesh);}
function clearEdges(){strongOutline.visible=false;}
function frameVector(v){return new T.Vector3(...v);}
function yawExistingPart(part,yaw){
  const center=manualTiltFrame(part).center,x=(part.poly[0][0]+part.poly[2][0])/2,z=(part.z[0]+part.z[1])/2,c=Math.cos(yaw),sn=Math.sin(yaw);
  const origin=x===0&&z===0?[...part.origin]:[center[0]-c*x-sn*z,center[2]+sn*x-c*z];
  return {...part,origin,yaw,meta:{...part.meta,origin:[...origin],yawRad:yaw}};
}
function drawEdges(part,valid){
  clearEdges();
  if(part.meta?.construction==='rawLog')return; // show the real solid ghost, not a false box
  edgeBright.color.setHex(valid?0xffe15b:0xff4844);
  const points=manualTiltFrame(part).corners.map(frameVector);
  let index=0;
  for(let i=0;i<8;i++)for(const bit of [1,2,4]){const j=i^bit;if(j<i)continue;
    const a=points[i],b=points[j],axis=b.clone().sub(a),len=axis.length();
    for(const radius of [.032,.017]){
      const mesh=strongOutline.children[index++];mesh.scale.set(radius,len+.025,radius);
      mesh.position.copy(a).lerp(b,.5);mesh.quaternion.setFromUnitVectors(new T.Vector3(0,1,0),axis.normalize());
    }
  }strongOutline.visible=true;
}
markerOutline.material.depthTest=false; markerOutline.renderOrder=9;
let blueprintRole='tile', blueprintAngle=0, blueprintTilt=0, placement=null, lastPlacement=null, hover=null, touchPlacement=false, touchId=null, cameraMode=false;
let rotationOpen=false,rotationDraft=null,rotationOriginal=0,rotationKind='yaw';
let selectedGesture=null,selectedLayout=null;
let lastScreenPointer=null,overlayExitGuard=null;
let directRotation=null,directReset=null,tiltReset=null,ghostToolPosition=null,approachingGhostTools=false,lastGhostMotion=0;
let directSize=null,sizeReset=null,sizePanelState=null;
let suggestionEnabled=true,suggestion=null,adoptedSuggestion=null;
const suggestionProvider=args=>blueprint.id==='wall'?suggestSmartConnection(args):suggestPlacement(args);
const suggestionLabels={WALL_CONTINUATION:'墙体续接',WALL_CORNER_JOIN:'墙角接合',WALL_T_JUNCTION:'T形接合',NEIGHBOR_EDGE_ALIGNMENT:'贴齐邻近构件边',NEIGHBOR_ENDPOINT_ALIGNMENT:'对齐邻近构件端部',NEIGHBOR_CORNER_CONTINUATION:'延续邻近构件转角',HOST_EDGE_ALIGNMENT:'贴齐宿主板边',HOST_CORNER_ALIGNMENT:'对齐宿主板角'};
const suggestionLabel=s=>{if(!s)return '';const d=Math.round(s.distanceM*100),a=Math.abs(s.angleDeltaRad*180/Math.PI).toFixed(1);return (suggestionLabels[s.reason]??'附近几何对齐')+' · '+d+' cm / '+a+'°';};
function overlayPointer(e){if(!overlayExitGuard)return false;if(Math.hypot(e.clientX-overlayExitGuard.x,e.clientY-overlayExitGuard.y)<1)return true;overlayExitGuard=null;return false;}
const wrapAngle=n=>((n+180)%360+360)%360-180;
const deg=rad=>wrapAngle(rad*180/Math.PI);
const rad=angle=>angle*Math.PI/180;
const blueprintRotation=kind=>kind==='tilt'?blueprintTilt:blueprintAngle;
function setBlueprintRotation(kind,angle){if(kind==='tilt')blueprintTilt=angle;else blueprintAngle=angle;}
const partRotation=(part,kind)=>deg(kind==='tilt'?manualTiltFrame(part).angleRad:part.yaw);
const resetRotation=kind=>kind==='tilt'?tiltReset:directReset;
function setResetRotation(kind,value){if(kind==='tilt')tiltReset=value;else directReset=value;}
const rotationName=kind=>kind==='tilt'?'倾斜':'水平旋转';
function mouseDrawTool(){
  if(isRoomTool()&&!cameraMode)return 'room';
  if(isTwigTool()&&!cameraMode)return 'twig';
  if(!placing||pathMode||cameraMode||touchPlacement||$('legacy-point-place').checked)return null;
  if(blueprint.id==='wall')return 'wall';
  if(blueprint.id==='slab')return 'floor';
  return null;
}
function directToolUi(){
  const mode=mouseDrawTool();
  $('tools').dataset.mouseDraw=String(!!mode);
  $('direct-build').hidden=!mode||['twig','room'].includes(mode);
  $('direct-build-hint').textContent=mode==='floor'?'拖矩形铺地 · 滚轮改厚':'拖动起墙 · 滚轮改厚';
}
function rotationUi(){
  const drawTool=mouseDrawTool();
  $('tools').dataset.placement=placing&&!pathMode&&!drawTool?'point':'';
  const construction=$('construction-select');
  const dockConstruction=pathMode||placing&&!drawTool;
  const constructionHost=dockConstruction?$('path-size').parentElement:$('precise-placement');
  if(construction.parentElement!==constructionHost){
    constructionHost.insertBefore(construction,dockConstruction?$('path-size'):null);
  }
  $('rotate').setAttribute('aria-pressed',String(rotationOpen&&rotationKind==='yaw'));$('tilt').setAttribute('aria-pressed',String(rotationOpen&&rotationKind==='tilt'));$('rotation-panel').hidden=!rotationOpen||!!selectedGesture;
  $('draw-path').setAttribute('aria-pressed',String(pathMode));
  $('cp-options').hidden=!pathMode;
  $('path-size').hidden=!pathMode;
  $('rotate').hidden=$('tilt').hidden=pathMode||!!drawTool;
  $('camera-tool').hidden=!placing||pathMode||document.body.dataset.view?.startsWith('first');$('camera-tool').setAttribute('aria-pressed',String(cameraMode));
  $('camera-tool').querySelector('small').textContent=cameraMode?'回建造':'转视角';
  if(rotationOpen){const angle=placing?blueprintRotation(rotationKind):rotationDraft?partRotation(rotationDraft.part,rotationKind):rotationOriginal;
    $('rotation-kind-label').textContent=rotationKind==='tilt'?'局部纵面倾斜':'水平旋转';$('tilt-limit-note').hidden=rotationKind!=='tilt';
    $('rotation-angle').value=String(angle);$('angle-readout').textContent=Number(angle.toFixed(1))+'°';
    $('rotation-apply').textContent=placing?'完成':'应用旋转';
    $('rotation-apply').disabled=!placing&&!rotationDraft;
  }
  $('touch-actions').hidden=isBrush()||!(placing&&(touchPlacement||adoptedSuggestion||placementRingPinned));$('confirm-placement').disabled=cameraMode||!placement?.valid||!!directRotation||!!directSize||!!sizePanelState;
  $('preview-size-panel').hidden=!sizePanelState;
  directToolUi();
  $('suggest-mode').hidden=!placing||pathMode||!!drawTool;$('suggest-mode').setAttribute('aria-pressed',String(suggestionEnabled));$('suggest-mode').querySelector('small').textContent=!suggestionEnabled?'建议关':Math.abs(blueprintTilt)>1e-9?'建议暂停':'建议开';
}
function closeRotation(commit=false){
  if(selectedGesture)releaseSelectedGesture();
  if(!rotationOpen)return;
  if(placing){if(!commit){setBlueprintRotation(rotationKind,rotationOriginal);restorePlacementAnchor();}overlayExitGuard=lastScreenPointer;rotationOpen=false;refreshSuggestion();rotationUi();return;}
  const draft=rotationDraft;rotationDraft=null;rotationOpen=false;ghost.visible=ghostOutline.visible=false;clearEdges();
  ghost.geometry.dispose();ghost.geometry=new T.BufferGeometry();outline.visible=true;
  try{if(draft){if(commit){commitChecked(draft);refresh();tell('已'+rotationName(rotationKind)+'构件 · 可撤销');}else draft.cancel();}}catch{tell('旋转未应用；构件未变。',true);}
  rotationUi();draw();
}
function rotatePreview(angle){
  if(!rotationOpen||!Number.isFinite(angle))return;angle=wrapAngle(angle);
  if(placing){releaseSuggestion();setBlueprintRotation(rotationKind,angle);restorePlacementAnchor();rotationUi();draw();return;}
  if(rotationDraft){rotationDraft.cancel();rotationDraft=null;}
  ghost.visible=ghostOutline.visible=false;clearEdges();
  if(Math.abs(wrapAngle(angle-rotationOriginal))<1e-8){outline.visible=true;rotationUi();draw();return;}
  outline.visible=false;
  const record=board.get(selected);
  try{const a=rad(angle);rotationDraft=board.previewControlledEdit(selected,{op:rotationKind==='tilt'?'tilt':'rotate',expectedRevision:revision,expectedVersion:record.version,transform:p=>rotationKind==='tilt'?tiltExistingPart(p,a):yawExistingPart(p,a)});
    const result=bakeCandidate(rotationDraft.part,'creative_rotate_preview');ghost.geometry.dispose();ghost.geometry=result.geometry;ghost.visible=true;drawEdges(rotationDraft.part,true);
  }catch{if(rotationDraft)rotationDraft.cancel();rotationDraft=null;outline.visible=true;tell('无法旋转该构件；原件未变。',true);}
  rotationUi();draw();
}
export function getRotationPreview(){return {open:rotationOpen,cameraMode,blueprintAngle,blueprintTilt,kind:rotationKind,direct:!!directRotation,selectedDirect:!!selectedGesture,draft:rotationDraft?JSON.parse(JSON.stringify(rotationDraft.part)):null};}
export function getPlacementSize(){return {dimensions:{...blueprintDims},activeAxis:directSize?.axis??null,panelOpen:!!sizePanelState};}
export function getPlacementSuggestion(){return JSON.parse(JSON.stringify({enabled:suggestionEnabled,suggestion,adopted:!!adoptedSuggestion}));}
let appearance=null, appearanceFrame=0;
const sound=createPlacementSound(board,$('sound'));
let materialSound=false;
const appearanceMesh=new T.Mesh(new T.BufferGeometry(),null);
appearanceMesh.name='construction_appearance';appearanceMesh.visible=false;appearanceMesh.castShadow=appearanceMesh.receiveShadow=true;appearanceMesh.frustumCulled=false;scene.add(appearanceMesh);
function finishAppearance(){
  if(!appearance)return;
  cancelAnimationFrame(appearanceFrame);appearanceFrame=0;
  manual.geometry.dispose();manual.geometry=baked.geometry;manual.material=materialFor(baked);syncDisplayGlass(baked);
  appearanceMesh.geometry.dispose();appearanceMesh.geometry=new T.BufferGeometry();appearanceMesh.visible=false;appearanceMesh.material=null;
  appearance=null;
}
function startAppearance(id){
  const piece=board.get(id).part;
  const result=bakeCreativeParts([piece],{owner:'corner',legacyManualUv});
  appearanceMesh.geometry.dispose();appearanceMesh.geometry=result.geometry;appearanceMesh.material=materialForAppearance(result);appearanceMesh.visible=true;
  const attr=result.geometry.attributes.position;const original=attr.array.slice();attr.setUsage(T.DynamicDrawUsage);
  appearance={id,original,base:manualTiltFrame(piece).lowestY,time:0,last:performance.now(),progress:0};
  const tick=ts=>{if(!appearance||closed)return;const a=appearance;
    // Bounded step permits visible intermediate frames even on a slow software renderer.
    a.time+=Math.min(65,Math.max(0,ts-a.last));a.last=ts;const p=Math.min(1,a.time/250);a.progress=p;
    const scale=.08+.92*(1-Math.pow(1-p,3));
    for(let i=1;i<original.length;i+=3)attr.array[i]=a.base+(original[i]-a.base)*scale;attr.needsUpdate=true;
    if(p>=1){finishAppearance();draw();return;}draw();appearanceFrame=requestAnimationFrame(tick);
  };
  for(let i=1;i<original.length;i+=3)attr.array[i]=appearance.base+(original[i]-appearance.base)*.08;attr.needsUpdate=true;
  appearanceFrame=requestAnimationFrame(tick);
}
export function getAppearanceFeedback(){return{active:!!appearance,id:appearance?.id??null,progress:appearance?.progress??1,...sound.feedback()};}
const floorPlane=new T.Plane(new T.Vector3(0,1,0),-floorY);

// Preview is baked from the real immutable transaction draft, never from scaling manual.geometry.
const ghost=new T.Mesh(new T.BufferGeometry(),new T.MeshBasicMaterial({color:0xd9a34d,transparent:true,opacity:.30,depthWrite:false,depthTest:false}));
ghost.name='resize_preview'; ghost.visible=false; ghost.renderOrder=10;
const ghostOutline=new T.Box3Helper(new T.Box3(),0xf8be59);
ghostOutline.visible=false; ghostOutline.material.depthTest=false; ghostOutline.renderOrder=11;
let resizing=null;
const handleEls=[...document.querySelectorAll('.handle')];
scene.add(manual,glassGroup,outline,marker,markerOutline,ghost,ghostOutline);
const ray = new T.Raycaster();
const subscription = new AbortController();
function on(el,type,fn,capture=false) {
  const options=typeof capture==='boolean'?{capture}:capture;
  el.addEventListener(type,fn,{...options,signal:subscription.signal});
}
function draw() {
  if (closed || !city) return;
  camera.updateMatrixWorld();
  city.update(camera,0);
  woodlandHouseShadow.update(renderer,baked,city.uniforms.uSunDir.value,city.group.name==='woodland-clearing',{hold:!!appearance});
  updateHandles();updateGhostTools();renderSelectedRings();updatePlacementGuides();
  stroke.renderControls((point,y)=>{
    const p=projection(new T.Vector3(point[0],y+.025,point[1]));
    if(!p||p.z>1||p.x<0||p.y<0||p.x>innerWidth||p.y>innerHeight)return null;
    return p;
  },()=>['tools','menu','advanced','direct-build','cp-draft','fps-ui','selection'].map(visibleRect).filter(Boolean));
  ratView.render(renderer,camera,firstPerson.playerPose());
}
// A render-scale change only reallocates the drawing buffer. Real viewport
// resize owns camera projection and invalidates screen-space edit gestures.
function resizeDrawingBuffer(w,h) {
  const smooth=quality.value==='smooth';
  const pixelBudget=smooth ? 1_166_400 : 4_665_600;
  const scale=Math.min(window.devicePixelRatio||1,smooth ? 0.75 : 1.5,
    Math.sqrt(pixelBudget/(w*h)),
    Math.min(maxBufferSide,maxViewportWidth)/w,
    Math.min(maxBufferSide,maxViewportHeight)/h);
  const width=Math.floor(w*scale),height=Math.floor(h*scale);
  if(width<1||height<1){
    renderer.setDrawingBufferSize(Math.max(1,width),Math.max(1,height),1);
  }else{
    renderer.setDrawingBufferSize(w,h,scale);
  }
}
function changeRenderQuality() {
  const w=canvas.clientWidth,h=canvas.clientHeight;
  if(!w||!h)return;
  resizeDrawingBuffer(w,h);
  draw();
}
function size() {
  const w=canvas.clientWidth, h=canvas.clientHeight;
  if(!w||!h)return;
  resizeDrawingBuffer(w,h);
  camera.aspect=w/h;
  // Preserve usable lateral ground in portrait rather than cropping to the stall.
  camera.fov=camera.aspect<.8?72:52;
  controls.maxDistance=camera.aspect<.8?14:11;
  camera.clearViewOffset();
  camera.updateProjectionMatrix();
  if(selectedGesture)closeRotation(false);selectedLayout=null;stopDirectSize(false);closeSizePanel(false);stopDirectRotation(false);pointer=null;
  hover=null; clearPlacement();
  stopResize(false);
  draw();
}
function view(low=false) {
  camera.position.set(...(low?[2.6,1.68,5.5]:[5.2,4.15,6.45]));
  controls.target.set(0,1.25,0);
  if(!low){
    const portrait=camera.aspect<.8;
    // The desktop overview includes the near edge of the platform and the rat
    // spawn. The first-person eye and working position do not depend on it.
    if(!portrait)controls.target.set(0,.30,1.65);
    camera.position.sub(controls.target).multiplyScalar(portrait?1.13:1.19).add(controls.target);
  }
  controls.update();
  draw();
}
// The new UI handles operate on the real transaction board. A fixed screen-space
// axis Jacobian is measured at the original handle for each pointer gesture.
function projection(point) {
  const local=point.clone().applyMatrix4(camera.matrixWorldInverse);
  if(local.z>=-.046)return null;
  const v=point.clone().project(camera),r=canvas.getBoundingClientRect();
  if(!Number.isFinite(v.x+v.y+v.z))return null;
  return {x:r.left+(v.x+1)*r.width/2,y:r.top+(1-v.y)*r.height/2,z:v.z};
}
function handlePoint(part,axis){return frameVector(manualTiltFrame(part).handles[axis]);}
function localDirection(part,axis){return frameVector(manualTiltFrame(part).axis[axis]);}
const overlaps=(a,b,pad=6)=>a.left<b.right+pad&&a.right>b.left-pad&&a.top<b.bottom+pad&&a.bottom>b.top-pad;
function rectAt(x,y,w,h){return {left:x-w/2,right:x+w/2,top:y-h/2,bottom:y+h/2};}
function buttonFootprint(el){return {w:el.offsetWidth,h:el.offsetHeight};}
function visibleRect(id){const el=$(id);if(!el||el.hidden||!el.offsetWidth||!el.offsetHeight)return null;return el.getBoundingClientRect();}
function freeScreenSlot(preferred,w,h,occupied,optional=[]){
  const minX=w/2+6,maxX=innerWidth-w/2-6,minY=h/2+6,maxY=innerHeight-h/2-6;
  const clamp=([x,y])=>[Math.max(minX,Math.min(maxX,x)),Math.max(minY,Math.min(maxY,y))];
  const [ox,oy]=preferred[0];
  const close=preferred.map(clamp);
  for(const radius of [20,35,51,70,96,128,175])for(let k=0;k<12;k++){
    const theta=k*Math.PI/6;
    close.push(clamp([ox+radius*Math.cos(theta),oy+radius*Math.sin(theta)]));
  }
  function fits([x,y],blockers){
    const r=rectAt(x,y,w,h);
    return !blockers.some(b=>overlaps(r,b,3));
  }
  for(const blockers of [[...occupied,...optional],occupied]){
    const here=close.find(p=>fits(p,blockers));
    if(here)return here;
    let best=null,distance=Infinity;
    for(let y=minY;y<=maxY;y+=12)for(let x=minX;x<=maxX;x+=12){
      const d=(x-ox)**2+(y-oy)**2;
      if(d<distance&&fits([x,y],blockers)){best=[x,y];distance=d;}
    }
    if(best)return best;
  }
  return null;
}
function placeElement(el,xy){el.style.left=xy[0]+'px';el.style.top=xy[1]+'px';}
function setLeader(axis,projected,xy){
  const group=$('leader-'+axis);
  if(!xy||!projected||projected.z>1||projected.x<0||projected.x>innerWidth||projected.y<0||projected.y>innerHeight||Math.hypot(projected.x-xy[0],projected.y-xy[1])<12){group.style.display='none';return;}
  group.style.display='';
  const line=group.querySelector('line'),dot=group.querySelector('circle');
  const distance=Math.hypot(projected.x-xy[0],projected.y-xy[1]);
  const inset=10/distance;
  line.setAttribute('x1',projected.x);line.setAttribute('y1',projected.y);
  line.setAttribute('x2',xy[0]+(projected.x-xy[0])*inset);line.setAttribute('y2',xy[1]+(projected.y-xy[1])*inset);dot.setAttribute('cx',projected.x);dot.setAttribute('cy',projected.y);
}
function updateHandles(){
  if(!baked)return;
  const controlsBox=$('selected-rotation-tools'),leaders=$('selected-leaders');
  $('move-selected').hidden=placing;
  const hasSel=board.has(selected);
  $('move-selected').disabled=!hasSel||!!(rotationOpen||resizing||selectedGesture);
  if($('selected-move'))$('selected-move').disabled=!hasSel||!!(rotationOpen||resizing||selectedGesture);
  if($('remove-selected')){$('remove-selected').hidden=placing;$('remove-selected').disabled=!hasSel||!!(rotationOpen||resizing||selectedGesture);}
  if($('selected-remove'))$('selected-remove').disabled=!hasSel||!!(rotationOpen||resizing||selectedGesture);
  const visible=document.body.dataset.view!=='first-look'&&!placing&&!move.enabled&&board.has(selected);
  controlsBox.hidden=!visible;leaders.style.display=visible?'':'none';
  for(const el of handleEls)el.hidden=!visible;
  if(!visible){selectedLayout=null;$('measure').hidden=true;return;}
  const part=resizing?.draft?.part??rotationDraft?.part??board.get(selected).part;
  const frame=manualTiltFrame(part);
  const projected={center:projection(frameVector(frame.center)),top:projection(frameVector(frame.topCenter)),
    foot:projection(frameVector(frame.lowestCenter))};
  for(const el of handleEls)projected[el.dataset.axis]=projection(handlePoint(part,el.dataset.axis));
  const fallback=[innerWidth/2,Math.max(95,innerHeight*.36)];
  const xy=p=>p?[p.x,p.y]:fallback;
  const c=xy(projected.center),t=xy(projected.top),foot=xy(projected.foot);
  const portrait=isPortraitRingLayout(innerWidth,innerHeight);
  const corners=frame.corners.map(p=>projection(frameVector(p))).filter(p=>p&&p.z<1);
  const extent=corners.length?{
    left:Math.min(...corners.map(p=>p.x)),right:Math.max(...corners.map(p=>p.x)),
    top:Math.min(...corners.map(p=>p.y)),bottom:Math.max(...corners.map(p=>p.y)),
  }:rectAt(...c,46,46);
  // Prefer to keep the entire hit region outside the visible model silhouette.
  // At large zoom the model can fill the screen; the panel and pointer targets
  // always take precedence over this optional obstacle.
  const silhouette={left:extent.left+9,right:extent.right-9,top:extent.top+8,bottom:extent.bottom-9};
  const dock=visibleRect('tools');
  const fixed=['tools','menu','advanced','building-panel','touch-actions','rotation-panel','preview-size-panel','fps-ui','selection']
    .map(visibleRect).filter(Boolean);
  if(dock)fixed.push({left:0,right:innerWidth,top:dock.top-33,bottom:innerHeight});
  const quiet=['title'].map(visibleRect).filter(Boolean);
  if(portrait){
    const reach=innerWidth*.53;
    quiet.push(rectAt(...c,reach,reach));
  }
  if(silhouette.left<silhouette.right&&silhouette.top<silhouette.bottom)quiet.push(silhouette);
  const topY=extent.top-27,bottomY=extent.bottom+28;
  const leftX=extent.left-28,rightX=extent.right+28;
  const entries=[
    ['y',$('handle-y'),projected.y,[[t[0],topY],[rightX,t[1]],[leftX,t[1]]]],
    ['x',$('handle-x'),projected.x,[[rightX,xy(projected.x)[1]],[leftX,xy(projected.x)[1]],[c[0]+32,bottomY]]],
    ['z',$('handle-z'),projected.z,[[xy(projected.z)[0]-24,bottomY],[leftX,foot[1]],[rightX,foot[1]]]],
    ...(portrait?[]:[
      ['rotation',$('selected-rotate'),projected.top??projected.center,[[t[0]-51,topY],[leftX,t[1]],[rightX,t[1]-45]]],
      ['tilt',$('selected-tilt'),projected.top??projected.center,[[t[0]+51,topY],[rightX,t[1]],[leftX,t[1]-45]]],
    ]),
    ['move',$('selected-move'),projected.foot??projected.center,[[foot[0],bottomY],[leftX,foot[1]],[rightX,foot[1]]]],
  ];
  if(portrait){
    for(const [name,id] of [['rotation','selected-rotate'],['tilt','selected-tilt']]){
      $(id).hidden=true;
      setLeader(name,null,null);
    }
  }
  // The target beneath a captured pointer must stay put until its gesture ends.
  const frozen=!!(resizing||selectedGesture)&&selectedLayout?.width===innerWidth&&selectedLayout?.height===innerHeight;
  const positions=frozen?selectedLayout.positions:{};
  if(!frozen){
    const occupied=[...fixed];
    for(const [key,button,,preferred] of entries){
      button.hidden=false;
      const size=buttonFootprint(button);
      const position=freeScreenSlot(preferred,size.w,size.h,occupied,quiet);
      positions[key]=position;
      if(position)occupied.push(rectAt(...position,size.w,size.h));
    }
    selectedLayout={width:innerWidth,height:innerHeight,positions};
  }
  for(const [key,button,anchor] of entries){
    const position=positions[key];
    button.hidden=!position;
    if(position)placeElement(button,position);
    setLeader(key,anchor,position);
  }
  for(const el of handleEls){
    const axis=el.dataset.axis;
    el.disabled=rotationOpen||!!(resizing&&resizing.axis!==axis)||!!selectedGesture||!!part.meta?.roof;
    el.dataset.active=String(resizing?.axis===axis);
    const entry=dimensions.find(d=>d[2]===axis);el.title=entry[1]+' '+Number(part.meta[entry[0]].toFixed(3))+'m · 拖动调整';
  }
  for(const [id,kind] of [['selected-rotate','yaw'],['selected-tilt','tilt']]){
    const el=$(id);el.querySelector('output').textContent=Number(partRotation(part,kind).toFixed(1))+'°';
    el.disabled=!!resizing||rotationOpen&&!selectedGesture||!!selectedGesture&&selectedGesture.kind!==kind||kind==='tilt'&&!!part.meta?.roof;
    el.dataset.active=String(rotationOpen&&rotationKind===kind);
  }
  const el=$('measure');
  if(resizing){
    el.hidden=false;el.style.left=Math.max(70,Math.min(innerWidth-70,resizing.lastX))+'px';el.style.top=Math.max(40,resizing.lastY-24)+'px';
    el.textContent=resizing.invalid?'超出可用尺寸':resizing.label+' '+resizing.target.toFixed(2)+' m';
  }else el.hidden=true;
}
// Directly manipulate the existing part's real controlled rotation draft.
// Drag commits on release. A tap keeps the explicit fine-angle Apply/Cancel path.
export function getSelectedControlsLayout(){return selectedLayout?JSON.parse(JSON.stringify(selectedLayout)):null;}
const ringSvg=$('selected-rings');
let ringView=null,hotRing=null,placementRingPinned=false;
const vecObject=([x,y,z])=>({x,y,z});
function ringCameraKey(){
  const r=canvas.getBoundingClientRect();
  return [r.left,r.top,r.width,r.height,...camera.position,...camera.quaternion,...camera.projectionMatrix.elements].join('/');
}
function isPortraitRingLayout(width,height){return width<=560&&height>width;}

function reachableArc(ring){
  // Score uninterrupted travel in CSS pixels, including the sample seam at 360°.
  const lengths=new Map(ring.segments.map(s=>[s.index,Math.hypot(s.bx-s.ax,s.by-s.ay)]));
  const count=ring.points.length-1;
  let longest=0,run=0;
  for(let i=0;i<2*count;i++){
    const length=lengths.get(i%count);
    run=length===undefined?0:run+length;
    longest=Math.max(longest,run);
  }
  const perimeter=[...lengths.values()].reduce((total,length)=>total+length,0);
  return Math.min(longest,perimeter);
}
function clippedRingProjection(frame,view,clip,portrait){
  const clipProjection=projection=>({...projection,rings:projection.rings.map(r=>({...r,segments:trimOccludedSegments(r,clip)}))});
  const original=projectDualRings(frame,view);
  let best=clipProjection(original);
  if(!portrait||original.rings.length!==2)return best;
  const score=projection=>Math.min(...projection.rings.map(reachableArc));
  let bestReach=score(best);
  if(bestReach>=64)return best;
  // Keep the world pivot and both rotation planes fixed. Try bounded smaller
  // circles when the outer arc is cut by the screen or existing controls.
  for(const scale of [.80,.64,.50]){
    const maxWorldRadius=original.radiusWorld*scale;
    if(maxWorldRadius<=.25)continue;
    const trial=clipProjection(projectDualRings(frame,view,{maxWorldRadius}));
    if(trial.rings.length!==2)continue;
    const reach=score(trial);
    if(reach>bestReach){best=trial;bestReach=reach;}
    if(bestReach>=64)break;
  }
  return best;
}
function canEditPlacementRing(){
  return placing&&!pathMode&&!mouseDrawTool()&&!cameraMode&&!adoptedSuggestion&&!rotationOpen&&!directRotation&&!directSize&&!sizePanelState&&
    touchId===null&&marker.visible&&placement?.valid&&placement.revision===board.revision&&head===board.historyHead;
}
function renderSelectedRings(){
  const active=selectedGesture?.ring??directRotation?.ring;
  const preview=canEditPlacementRing();
  const selectedPart=!placing&&!rotationOpen&&!resizing&&!move.enabled&&!cameraMode&&board.has(selected)?board.get(selected).part:null;
  const part=preview?placement.part:selectedPart;
  ringView=null;
  if(active)ringView=active.view;
  else if(part&&firstPerson.canEdit()){
    const rect=canvas.getBoundingClientRect(),frame=manualTiltFrame(part);
    if(rect.width>=32&&rect.height>=32){
      const viewpoint=camera.position.clone().add(camera.getWorldDirection(new T.Vector3()));
      const portrait=isPortraitRingLayout(rect.width,rect.height);
      const viewport={width:rect.width,height:rect.height,edgePaddingPx:7};
      const handles=preview?['ghost-tools','touch-actions']:['handle-x','handle-y','handle-z','selected-move','selected-rotate','selected-tilt'];
      const safeZones=['tools','menu','advanced','fps-ui','selection','title',...handles].flatMap(id=>{
        const r=visibleRect(id);
        if(!r)return [];
        // Touch target adjustment can prefer a nearby button beyond its box.
        const pad=preview&&portrait&&handles.includes(id)?18:0;
        return [{x:r.left-rect.left-pad,y:r.top-rect.top-pad,width:r.width+2*pad,height:r.height+2*pad}];
      });
      const projection=clippedRingProjection({center:vecObject(frame.center),corners:frame.corners.map(vecObject),
        axes:{x:vecObject(frame.axis.x),y:vecObject(frame.axis.y),z:vecObject(frame.axis.z)},yaw:part.yaw,tilt:frame.angleRad},
      {position:camera.position,target:viewpoint,up:camera.up,fovDeg:camera.getEffectiveFOV(),near:camera.near,far:camera.far,width:rect.width,height:rect.height},
      {viewport,safeZones},portrait);
      ringView={...projection,viewport,safeZones,placement:preview,left:rect.left,top:rect.top};
    }
  }
  ringSvg.style.display=ringView?.rings.some(r=>r.segments.length)?'':'none';
  if(!ringView)return;
  for(const group of ringSvg.children){
    const ring=ringView.rings.find(r=>r.axisKind===group.dataset.axis);
    const paths=group.children,style=getRingStyle(group.dataset.axis,(active?.session.axisKind??hotRing)===group.dataset.axis);
    const {left,top}=ringView;
    const d=ring?.segments.map(s=>`M ${s.ax+left} ${s.ay+top} L ${s.bx+left} ${s.by+top}`).join(' ')??'';
    paths[0].setAttribute('d',d);paths[1].setAttribute('d',d);
    paths[0].setAttribute('stroke',style.underlayColor);paths[0].setAttribute('stroke-width',style.underlayWidthPx);
    paths[1].setAttribute('stroke',style.strokeColor);paths[1].setAttribute('stroke-width',style.strokeWidthPx);
  }
}
function readRingView(view){
  return view?{left:view.left,top:view.top,rings:view.rings.map(({id,axisKind,segments})=>({id,axisKind,segments}))}:null;
}
export function getSelectedRotationRings(){return !ringView?.placement?readRingView(ringView):null;}
export function getPlacementRotationRings(){return ringView?.placement?readRingView(ringView):null;}
function ringHit(e){
  if(!ringView)return null;
  const pointer={x:e.clientX-ringView.left,y:e.clientY-ringView.top};
  const result=pickDualRing(ringView,pointer,{pointerType:e.pointerType||'mouse',viewport:ringView.viewport,safeZones:ringView.safeZones});
  if(!result.hit)return null;
  const ring=ringView.rings.find(r=>r.id===result.ringId);
  return {pointer,ring,segment:ring.segments.find(s=>s.index===result.segmentIndex)};
}
function ringRay(e){
  rayAt(e);
  return {origin:ray.ray.origin,dir:ray.ray.direction};
}
on(canvas,'pointerdown',e=>{
  if(!e.isTrusted||!e.isPrimary||e.button!==0||!firstPerson.canEdit()||rotationOpen||resizing||selectedGesture||move.enabled)return;
  const preview=canEditPlacementRing();
  if(placing&&!preview)return;
  const hit=ringHit(e);
  if(!hit)return;
  const {ring,segment,pointer}=hit,kind=ring.axisKind==='tilt_local_z'?'tilt':'yaw';
  const session=createRingDragSession({axisKind:ring.axisKind,frozenCenter:ring.center,planeNormal:ring.normal,
    startAngleRad:rad(preview?blueprintRotation(kind):partRotation(board.get(selected).part,kind)),startRay:ringRay(e),startPointer:pointer,
    tangentScreenVec:{x:segment.bx-segment.ax,y:segment.by-segment.ay},
    screenPxPerRad:Math.max(18,ringView.estimatedScreenRadiusPx)});
  if(!session.active)return;
  const grip={view:ringView,session,cameraKey:ringCameraKey()};
  if(preview){
    const anchor=placement;
    if(!anchoredSupport(anchor).valid)return;
    grip.placement=beginRingPlacement({anchor:vecObject(anchor.anchor),axisKind:ring.axisKind,initialYawRad:rad(blueprintAngle),
      initialTiltRad:rad(blueprintTilt),revision:board.revision,headId:board.historyHead,ledger:placementRingBoardState()});
    e.stopImmediatePropagation();
    beginDirectRotation(e,kind,grip);
    return;
  }
  e.stopImmediatePropagation();
  beginSelectedGesture(e,kind,grip);
},true);
on(canvas,'pointermove',e=>{
  if(selectedGesture?.ring){if(selectedGesture.id!==e.pointerId)return;e.stopImmediatePropagation();moveSelectedGesture(e);return;}
  if(directRotation?.ring){if(directRotation.id!==e.pointerId)return;e.stopImmediatePropagation();moveDirectRotation(e);return;}
  if(e.buttons||e.pointerType!=='mouse'||!ringView)return;
  const wasHot=hotRing;
  const next=ringHit(e)?.ring.axisKind??null;
  if(next!==hotRing){hotRing=next;renderSelectedRings();}
  if(next&&ringView?.placement&&(wasHot||performance.now()-lastGhostMotion>140))e.stopImmediatePropagation();
},true);
on(canvas,'pointerleave',()=>{if(!selectedGesture?.ring&&hotRing){hotRing=null;renderSelectedRings();}});
on(canvas,'pointerup',e=>{
  if(selectedGesture?.ring&&selectedGesture.id===e.pointerId){e.stopImmediatePropagation();endSelectedGesture(e);}
  else if(directRotation?.ring&&directRotation.id===e.pointerId){
    e.stopImmediatePropagation();
    const r=directRotation;
    const valid=e.isTrusted&&e.isPrimary&&e.button===0&&r.el.hasPointerCapture(r.id)&&
      r.ring.cameraKey===ringCameraKey()&&placement?.valid&&anchoredSupport(r.anchor).valid;
    stopDirectRotation(valid);
  }
},true);
for(const type of ['pointercancel','lostpointercapture'])on(canvas,type,e=>{
  if(selectedGesture?.ring&&selectedGesture.id===e.pointerId)cancelSelectedGesture();
  if(directRotation?.ring&&directRotation.id===e.pointerId){e.stopImmediatePropagation();stopDirectRotation(false);}
},true);
function releaseSelectedGesture(){
  const g=selectedGesture;if(!g)return null;
  selectedGesture=null;hotRing=null;controls.enabled=g.controls;pointer=null;
  try{if(g.el.hasPointerCapture(g.id))g.el.releasePointerCapture(g.id);}catch{}
  return g;
}
function beginSelectedGesture(e,ringKind=null,ring=null){
  if(!e.isTrusted||!e.isPrimary||placing||rotationOpen||resizing||selectedGesture||closed||!board.has(selected))return;
  if(e.pointerType!=='touch'&&e.button!==0)return;
  e.preventDefault();e.stopPropagation();finishAppearance();pointer=null;
  const kind=ringKind??(e.currentTarget.id==='selected-tilt'?'tilt':'yaw'),rec=board.get(selected);
  if(kind==='tilt'&&rec.part.meta?.roof){tell('使用房屋面板调整屋顶坡度');return;}
  rotationKind=kind;rotationOriginal=partRotation(rec.part,kind);rotationOpen=true;
  selectedGesture={el:e.currentTarget,id:e.pointerId,x:e.clientX,y:e.clientY,kind,original:rotationOriginal,revision:board.revision,head:board.historyHead,memberId:selected,controls:controls.enabled,moved:false,ring};
  try{e.currentTarget.setPointerCapture(e.pointerId);}catch{closeRotation(false);return;}
  controls.enabled=false;outline.visible=true;rotationUi();updateHandles();
  tell(ring?'拖动圆环 · 松手应用':(kind==='tilt'?'上下拖动倾斜':'左右拖动旋转')+' · 松手应用，轻点微调');
}
function selectedGestureIsCurrent(g){
  return board.revision===g.revision&&board.historyHead===g.head&&selected===g.memberId&&(!g.ring||g.ring.cameraKey===ringCameraKey());
}
function moveSelectedGesture(e){
  const g=selectedGesture;if(!g||e.pointerId!==g.id)return;
  e.preventDefault();e.stopPropagation();
  if(!selectedGestureIsCurrent(g)){cancelSelectedGesture();return;}
  const dx=e.clientX-g.x,dy=e.clientY-g.y;
  if(!g.moved&&Math.hypot(dx,dy)<=3)return;
  let delta=g.kind==='tilt'?-dy:dx;
  if(g.ring){
    const step=stepRingDragSession(g.ring.session,{ray:ringRay(e),pointer:{x:e.clientX-g.ring.view.left,y:e.clientY-g.ring.view.top}});
    if(!step.applied){cancelSelectedGesture();return;}
    g.ring.session=step.session;
    delta=step.totalDeltaRad*180/Math.PI;
  }
  g.moved=true;
  const angle=Math.abs(delta)<.05?g.original:wrapAngle(Math.round((g.original+delta)*10)/10);
  if(angle===g.lastAngle)return;
  g.lastAngle=angle;
  rotatePreview(angle);
}
function cancelSelectedGesture(){
  closeRotation(false);tell('已取消旋转');
}
function endSelectedGesture(e){
  const g=selectedGesture;
  if(!g||e.pointerId!==g.id)return;
  if(!e.isTrusted||!e.isPrimary||e.button!==0||!g.el.hasPointerCapture(g.id)){
    cancelSelectedGesture();return;
  }
  if(!selectedGestureIsCurrent(g)){cancelSelectedGesture();return;}
  // A touch release can report a coordinate newer than the displayed ring
  // draft. Only pointermove advances that draft. Keep the desktop behavior.
  if(!g.ring||e.pointerType!=='touch')moveSelectedGesture(e);
  if(!releaseSelectedGesture())return;
  overlayExitGuard={x:e.clientX,y:e.clientY};
  if(g.moved){
    const unchanged=!rotationDraft&&g.lastAngle===g.original;
    closeRotation(true);
    if(unchanged)tell('角度未变');
  }else if(g.ring){
    closeRotation(false);
  }else{
    rotationUi();updateHandles();tell('精确角度 · 点应用旋转确认一次');
  }
}
for(const [id,kind] of [['selected-rotate','yaw'],['selected-tilt','tilt']]){
  const el=$(id);
  on(el,'pointerdown',beginSelectedGesture);
  on(el,'pointermove',moveSelectedGesture);
  on(el,'pointerup',endSelectedGesture);
  for(const type of ['pointercancel','lostpointercapture']){
    on(el,type,e=>{if(selectedGesture?.id===e.pointerId)cancelSelectedGesture();});
  }
  on(el,'click',e=>{if(e.isTrusted&&e.detail===0&&!e.pointerType&&!placing&&!rotationOpen)openRotationKind(kind);});
}
on(window,'pointerdown',e=>{
  if(selectedGesture&&e.pointerId!==selectedGesture.id){
    cancelSelectedGesture();e.preventDefault();e.stopImmediatePropagation();
  }else if(directRotation?.ring&&e.pointerId!==directRotation.id){
    stopDirectRotation(false);e.preventDefault();e.stopImmediatePropagation();
  }
},true);
on(document,'visibilitychange',()=>{
  if(!document.hidden)return;
  if(selectedGesture)cancelSelectedGesture();
  if(directRotation?.ring)stopDirectRotation(false);
});
// On-object preview angle control. Keep it close to the actual base or top
// projection, never cover the pointer's placement point or the fixed toolbar.
function updateGhostTools(){
  const ui=$('ghost-tools'),angle=$('preview-rotate');
  if(!placing||cameraMode||!placement?.valid||!marker.visible||rotationOpen||sizePanelState){ui.hidden=true;ghostToolPosition=null;return;}
  ui.hidden=false;
  angle.querySelector('output').textContent=Number(blueprintAngle.toFixed(1))+'°';
  angle.dataset.active=String(directRotation?.kind==='yaw');
  $('preview-tilt').querySelector('output').textContent=Number(blueprintTilt.toFixed(1))+'°';$('preview-tilt').dataset.active=String(directRotation?.kind==='tilt');
  $('preview-angle-reset').hidden=directReset===null||!!directRotation||!!directSize;$('preview-tilt-reset').hidden=tiltReset===null||!!directRotation||!!directSize;
  for(const [key,label,axis] of dimensions){const el=$('preview-size-'+axis);el.querySelector('output').textContent=Number(blueprintDims[key].toFixed(3))+'m';el.dataset.active=String(directSize?.axis===axis);}
  $('preview-size-reset').hidden=!sizeReset||!!directSize||!!directRotation;
  const suggest=$('preview-suggestion');suggest.hidden=!suggestion&&!adoptedSuggestion;
  suggest.textContent=adoptedSuggestion?'取消建议':'采纳建议';
  suggest.title=suggestionLabel(suggestion)||'取消已采纳的位置与角度建议';
  $('suggest-reason').hidden=!suggestion||!!adoptedSuggestion;
  $('suggest-reason').textContent=suggestionLabel(suggestion);
  if((directRotation||directSize)&&ghostToolPosition)return;
  const frame=manualTiltFrame(placement.part);
  const base=projection(frameVector(frame.lowestCenter)),top=projection(frameVector(frame.topCenter));
  if(!base||!top){ui.hidden=true;ghostToolPosition=null;return;}
  const width=ui.offsetWidth,height=ui.offsetHeight,hw=width/2,hh=height/2;
  const fixed=['tools','touch-actions','rotation-panel','menu','advanced','fps-ui'].map(id=>$(id)).filter(el=>!el.hidden&&el.offsetWidth).map(el=>el.getBoundingClientRect());
  const mid={x:(base.x+top.x)/2,y:(base.y+top.y)/2};
  const options=[[base.x+hw+14,base.y-hh-5],[base.x-hw-14,base.y-hh-5],[top.x+hw+14,top.y-hh-6],[top.x-hw-14,top.y-hh-6],[top.x,top.y-hh-18],[mid.x+hw+15,mid.y],[mid.x-hw-15,mid.y],[base.x,base.y+hh+16]];
  const pos=options.find(([px,py])=>px-hw>=5&&px+hw<=innerWidth-5&&py-hh>=5&&py+hh<=innerHeight-5&&!fixed.some(r=>px+hw>r.left-5&&px-hw<r.right+5&&py+hh>r.top-5&&py-hh<r.bottom+5));
  if(!pos){ui.hidden=true;ghostToolPosition=null;return;}
  ui.style.left=pos[0]+'px';ui.style.top=pos[1]+'px';ghostToolPosition={x:pos[0],y:pos[1],base};
}
function towardGhostTools(e){
  // For a mouse, allow reaching the nearby handle after a deliberate pause;
  // without a short pause ordinary pointer-following remains continuous.
  if(e.pointerType!=='mouse'||!ghostToolPosition||!placement?.valid||e.buttons)return false;
  const {x,y,base}=ghostToolPosition;
  const targets=[[x,y],...[...$('ghost-tools').querySelectorAll('button')].filter(el=>!el.hidden&&el.offsetWidth).map(el=>{const r=el.getBoundingClientRect();return [(r.left+r.right)/2,(r.top+r.bottom)/2];})];
  const toward=targets.some(([tx,ty])=>{const dx=tx-base.x,dy=ty-base.y,len=dx*dx+dy*dy;if(len<1)return false;
    const t=((e.clientX-base.x)*dx+(e.clientY-base.y)*dy)/len;
    return t>.06&&t<1.4&&Math.hypot(e.clientX-(base.x+t*dx),e.clientY-(base.y+t*dy))<19;});
  if(toward&&(approachingGhostTools||performance.now()-lastGhostMotion>140)){approachingGhostTools=true;return true;}
  approachingGhostTools=false;return false;
}
function placementRingBoardState(){return {revision:board.revision,headId:board.historyHead};}
function stopDirectRotation(keep,openFine=false){
  if(!directRotation)return false;
  const r=directRotation;directRotation=null;controls.enabled=r.controls;pointer=null;hover=null;
  overlayExitGuard=lastScreenPointer;
  try{if(r.el.hasPointerCapture(r.id))r.el.releasePointerCapture(r.id);}catch{}
  if(r.ring){
    const ended=stopRingPlacement(r.ring.placement,{cancelled:!keep,ledger:placementRingBoardState()});
    keep=!ended.restored;
    const current=board.revision===r.revision&&board.historyHead===r.ring.placement.headId;
    placementRingPinned=current&&placing&&(!keep||r.moved||r.wasPinned);
    if(!current){clearPlacement();lastPlacement=null;rotationUi();draw();return false;}
    if(!keep)r.original=deg(r.kind==='tilt'?ended.tiltRad:ended.yawRad);
    hotRing=null;
  }
  if(!keep&&placing&&board.revision===r.revision){setBlueprintRotation(r.kind,r.original);setResetRotation(r.kind,r.previousReset);lastPlacement=r.anchor;restorePlacementAnchor();}
  if(keep&&r.moved){setResetRotation(r.kind,r.original);lastPlacement=placement;refreshSuggestion();tell('预览已'+rotationName(r.kind)+' '+Number(blueprintRotation(r.kind).toFixed(1))+'° · 建造才提交，复原可撤销角度');}
  if(openFine&&!r.moved&&placing){rotationOpen=true;rotationKind=r.kind;rotationOriginal=r.original;rotationUi();tell('精确角度 · 完成仅保留预览，不会建造');}
  rotationUi();draw();return r.moved;
}
function beginDirectRotation(e,ringKind=null,ring=null){
  if(!e.isPrimary||!placing||cameraMode||rotationOpen||directRotation||directSize||sizePanelState||!placement?.valid||board.revision!==placement.revision)return;
  e.preventDefault();e.stopPropagation();if(e.pointerType!=='touch'&&e.button!==0)return;
  releaseSuggestion();suggestion=null;pointer=null;hover=null;
  const kind=ringKind??(e.currentTarget.id==='preview-tilt'?'tilt':'yaw');
  directRotation={el:e.currentTarget,id:e.pointerId,x:e.clientX,y:e.clientY,kind,original:blueprintRotation(kind),previousReset:resetRotation(kind),revision:board.revision,anchor:placement,controls:controls.enabled,moved:false,ring,wasPinned:placementRingPinned};
  try{e.currentTarget.setPointerCapture(e.pointerId);}catch{stopDirectRotation(false);return;}
  controls.enabled=false;rotationUi();draw();
}
function moveDirectRotation(e){
  const r=directRotation;if(!r||e.pointerId!==r.id)return;
  e.preventDefault();e.stopPropagation();
  if(board.revision!==r.revision){stopDirectRotation(false);return;}
  const dx=e.clientX-r.x,dy=e.clientY-r.y;
  if(!r.moved&&Math.hypot(dx,dy)<=3)return;
  r.moved=true;
  if(r.ring){
    if(r.ring.cameraKey!==ringCameraKey()){stopDirectRotation(false);return;}
    const step=stepRingDragSession(r.ring.session,{ray:ringRay(e),pointer:{x:e.clientX-r.ring.view.left,y:e.clientY-r.ring.view.top}});
    const next=moveRingPlacement(r.ring.placement,{deltaRad:step.totalDeltaRad,
      supportValid:step.applied&&anchoredSupport(r.anchor).valid,ledger:placementRingBoardState()});
    if(!next.applied){stopDirectRotation(false);return;}
    r.ring.session=step.session;
    r.ring.placement=next.session;
    setBlueprintRotation(r.kind,deg(r.kind==='tilt'?next.ghostPart.tiltRad:next.ghostPart.yawRad));
  }else{
    setBlueprintRotation(r.kind,wrapAngle(Math.round((r.original+(r.kind==='tilt'?-dy:dx))*10)/10));
  }
  lastPlacement=r.anchor;restorePlacementAnchor();rotationUi();draw();
}
for(const [id,kind] of [['preview-rotate','yaw'],['preview-tilt','tilt']]){
  const el=$(id);
  on(el,'pointerdown',beginDirectRotation);
  on(el,'pointermove',moveDirectRotation);
  on(el,'pointerup',e=>{if(directRotation?.id===e.pointerId){moveDirectRotation(e);stopDirectRotation(true,true);}});
  on(el,'pointercancel',()=>stopDirectRotation(false));
  on(el,'lostpointercapture',()=>{if(directRotation)stopDirectRotation(false);});
  on(el,'click',e=>{if(e.detail===0&&placing&&placement?.valid&&!rotationOpen){rotationOpen=true;rotationKind=kind;rotationOriginal=blueprintRotation(kind);rotationUi();draw();}});
}
function resetPreviewRotation(kind){const prior=resetRotation(kind);if(placing&&prior!==null){overlayExitGuard=lastScreenPointer;releaseSuggestion();setBlueprintRotation(kind,prior);setResetRotation(kind,null);restorePlacementAnchor();rotationUi();draw();tell('已复原本次预览'+rotationName(kind));}}
on($('preview-angle-reset'),'click',()=>resetPreviewRotation('yaw'));
on($('preview-tilt-reset'),'click',()=>resetPreviewRotation('tilt'));
// Mutable blueprint dimensions are separate from immutable catalog defaults,
// material, yaw and the authoritative board. Every accepted pointer/numeric
// edit renders through the SAME constructor and host revalidation as placement.
function applyPreviewDims(next,anchor){
  if(!placing||!anchor||anchor.revision!==board.revision)return false;
  if(!['widthM','height','depthM'].every(k=>Number.isFinite(next[k])&&next[k]>0&&next[k]<=MAX_DIM_M))return false;
  const prior=blueprintDims,priorPlacement=placement;
  blueprintDims={...next};lastPlacement=anchor;
  const rendered=restorePlacementAnchor();
  if(!rendered?.valid){
    blueprintDims=prior;lastPlacement=priorPlacement??anchor;restorePlacementAnchor();return false;
  }
  updateToolUi();return true;
}
function resetPreviewSize(){
  if(!placing||!sizeReset||!placement?.valid)return;
  overlayExitGuard=lastScreenPointer;releaseSuggestion();
  if(applyPreviewDims(sizeReset,placement)){sizeReset=null;refreshSuggestion();tell('已复原本次预览尺寸');}
  draw();
}
function openSizePanel(anchor=placement){
  if(!placing||!anchor?.valid||cameraMode)return;
  releaseSuggestion();suggestion=null;
  sizePanelState={anchor,original:{...blueprintDims},oldReset:sizeReset,revision:board.revision,valid:true};
  for(const [key] of dimensions)$('preview-input-'+key).value=String(Number(blueprintDims[key].toPrecision(13)));
  $('preview-size-apply').disabled=false;rotationUi();draw();
  tell('输入任意合法尺寸 · 应用只保留虚影，不会建造');
}
function moveSizePanel(){
  const state=sizePanelState;if(!state)return;
  const proposed={};
  for(const [key] of dimensions){const raw=$('preview-input-'+key).value.trim();proposed[key]=/^(?:\d+\.?\d*|\.\d+)$/.test(raw)?Number(raw):NaN;}
  state.valid=applyPreviewDims(proposed,state.anchor);
  $('preview-size-apply').disabled=!state.valid;
  tell(state.valid?'预览尺寸已更新 · 应用才保留':'请输入大于 0 且不超过 '+MAX_DIM_M+' 米的合法尺寸',!state.valid);draw();
}
function closeSizePanel(keep){
  const state=sizePanelState;if(!state)return;
  if(keep&&!state.valid)return;
  sizePanelState=null;overlayExitGuard=lastScreenPointer;
  if(!keep&&placing&&board.revision===state.revision){applyPreviewDims(state.original,state.anchor);sizeReset=state.oldReset;}
  else if(keep&&dimensions.some(([key])=>blueprintDims[key]!==state.original[key]))sizeReset=state.original;
  refreshSuggestion();rotationUi();draw();
}
function stopDirectSize(keep,openFine=false){
  const r=directSize;if(!r)return false;
  directSize=null;controls.enabled=r.controls;pointer=null;hover=null;overlayExitGuard=lastScreenPointer;
  try{if(r.el.hasPointerCapture(r.id))r.el.releasePointerCapture(r.id);}catch{}
  if(!keep&&placing&&board.revision===r.revision){applyPreviewDims(r.original,r.anchor);sizeReset=r.oldReset;}
  if(keep&&r.moved){sizeReset=r.original;lastPlacement=placement;refreshSuggestion();tell('预览'+r.label+' '+Number(blueprintDims[r.key].toFixed(3))+'m · 建造才提交');}
  if(openFine&&!r.moved&&placing)openSizePanel();
  rotationUi();draw();return r.moved;
}
function beginDirectSize(e){
  if(!e.isPrimary||!placing||cameraMode||rotationOpen||directRotation||directSize||sizePanelState||!placement?.valid||board.revision!==placement.revision)return;
  if(e.pointerType!=='touch'&&e.button!==0)return;e.preventDefault();e.stopPropagation();
  const axis=e.currentTarget.dataset.axis,[key,label]=dimensions.find(d=>d[2]===axis),part=placement.part;
  const start=handlePoint(part,axis),end=start.clone().add(localDirection(part,axis)),a=projection(start),b=projection(end);
  // Use the real local-axis projected scale; labelled width/depth handles
  // respond to horizontal drag, height to vertical drag, independent of yaw.
  const px=a&&b?Math.max(20,Math.hypot(b.x-a.x,b.y-a.y)):60;
  releaseSuggestion();pointer=null;hover=null;
  directSize={el:e.currentTarget,id:e.pointerId,x:e.clientX,y:e.clientY,axis,key,label,px,original:{...blueprintDims},oldReset:sizeReset,revision:board.revision,anchor:placement,controls:controls.enabled,moved:false};
  controls.enabled=false;e.currentTarget.setPointerCapture(e.pointerId);rotationUi();draw();
}
function moveDirectSize(e){
  const r=directSize;if(!r||e.pointerId!==r.id)return;
  e.preventDefault();e.stopPropagation();
  if(board.revision!==r.revision){stopDirectSize(false);return;}
  const dx=e.clientX-r.x,dy=e.clientY-r.y;
  if(!r.moved&&Math.hypot(dx,dy)<=3)return;
  r.moved=true;
  const v=r.original[r.key]+(r.axis==='y'?-dy:dx)/r.px;
  const value=Math.max(.02,Math.min(MAX_DIM_M,Math.round(v*1000)/1000));
  if(value===blueprintDims[r.key])return;
  if(applyPreviewDims({...r.original,[r.key]:value},r.anchor)){
    tell(r.label+' '+value+'m · 松开保留虚影，未建造');
  }else tell('尺寸不可用 · 已保留上一个合法虚影',true);
  draw();
}
for(const [key,label,axis] of dimensions){
  const el=$('preview-size-'+axis);
  on(el,'pointerdown',beginDirectSize);on(el,'pointermove',moveDirectSize);
  on(el,'pointerup',e=>{if(directSize?.id===e.pointerId){moveDirectSize(e);stopDirectSize(true,true);}});
  on(el,'pointercancel',()=>stopDirectSize(false));on(el,'lostpointercapture',()=>{if(directSize)stopDirectSize(false);});
  on(el,'click',e=>{if(e.detail===0&&placing&&placement?.valid&&!sizePanelState)openSizePanel();});
  on($('preview-input-'+key),'input',moveSizePanel);
}
on($('preview-size-reset'),'click',resetPreviewSize);
on($('preview-size-apply'),'click',()=>closeSizePanel(true));
on($('preview-size-cancel'),'click',()=>closeSizePanel(false));
function stopResize(commit){
  if(!resizing)return false;
  const r=resizing; resizing=null;
  controls.enabled=true;
  const draft=r.draft;
  r.draft=null;
  ghost.visible=ghostOutline.visible=false;
  ghost.geometry.dispose(); ghost.geometry=new T.BufferGeometry();
  try{if(r.el.hasPointerCapture(r.pointerId))r.el.releasePointerCapture(r.pointerId);}catch{}
  if(draft){
    if(commit&&!r.invalid&&Math.abs(r.target-r.original)>1e-8){
      try{commitChecked(draft); refresh(); tell(r.label+' '+r.target.toFixed(2)+' m · 已应用');return true;}
      catch{tell('调整失败；构件未变。',true);}
    }else{draft.cancel();}
  }
  updateHandles();
  return false;
}
function beginResize(e){
  const el=e.currentTarget,axis=el.dataset.axis;
  if(!e.isPrimary||e.button!==0||placing||rotationOpen||closed||resizing)return;
  const part=board.get(selected).part;
  if(part.meta?.roof){tell('使用房屋面板调整屋顶尺寸');return;}
  const face=handlePoint(part,axis);
  const other=face.clone().add(localDirection(part,axis));
  const a=projection(face),b=projection(other);
  if(!a||!b){tell('请转动视角后再调整。',true);return;}
  let dx=b.x-a.x,dy=b.y-a.y,den=dx*dx+dy*dy;const endOn=den<5;
  if(endOn){dx=axis==='y'?0:60;dy=axis==='y'?-60:0;den=3600;}
  e.preventDefault();e.stopPropagation();
  pointer=null; marker.visible=false; controls.enabled=false;
  const rec=board.get(selected),[key,label]=dimensions.find(d=>d[2]===axis);
  resizing={el,axis,key,label,pointerId:e.pointerId,x:e.clientX,y:e.clientY,lastX:e.clientX,lastY:e.clientY,
    dx,dy,den,original:rec.part.meta[key],target:rec.part.meta[key],id:selected,rev:revision,version:rec.version,draft:null,invalid:false};
  el.setPointerCapture(e.pointerId); tell(endOn?(axis==='y'?'近乎正对镜头：上下拖动真实局部高度':'近乎正对镜头：左右拖动真实局部尺寸')+' · 松开提交':'拖动调整；松开一次提交 · Esc 取消'); draw();
}
function moveResize(e){
  const r=resizing;
  if(!r||e.pointerId!==r.pointerId)return;
  e.preventDefault();
  r.lastX=e.clientX;r.lastY=e.clientY;
  const delta=((e.clientX-r.x)*r.dx+(e.clientY-r.y)*r.dy)/r.den*(r.axis==='y'?1:2);
  const raw=r.original+delta;
  const target=Math.round(raw*100)/100;
  if(Math.abs(delta)<.004){if(r.draft){r.draft.cancel();r.draft=null;}r.invalid=false;r.target=r.original;ghost.visible=ghostOutline.visible=false;draw();return;}
  if(r.target===target&&r.draft&&!r.invalid){updateHandles();return;}
  if(r.draft){r.draft.cancel(); r.draft=null;}
  r.target=target;r.invalid=true;ghost.visible=ghostOutline.visible=false;
  try{
    if(!(target>=.02&&target<=500))throw Error('out of range');
    const opts={expectedRevision:r.rev,expectedVersion:r.version};
    const draft=r.axis==='z'?previewThicknessChange(board,r.id,{depthM:target,anchor:'center'},opts):
      previewWallResize(r.id,{axis:r.axis,deltaM:target-r.original,anchor:r.axis==='y'?'min':'center'},opts);
    r.draft=draft;
    const result=bakeCandidate(draft.part,'creative_resize_preview');
    ghost.geometry.dispose();ghost.geometry=result.geometry;
    const b=new T.Box3().setFromBufferAttribute(ghost.geometry.attributes.position);
    ghostOutline.box.copy(b);ghost.visible=ghostOutline.visible=true;r.invalid=false;
  }catch{if(r.draft){r.draft.cancel();r.draft=null;}}
  draw();
}
for(const handle of handleEls){
  on(handle,'pointerdown',beginResize);
  on(handle,'pointermove',moveResize);
  on(handle,'pointerup',e=>{if(resizing&&e.pointerId===resizing.pointerId){moveResize(e);if(!stopResize(true))tell('没有应用尺寸调整');draw();}});
  on(handle,'pointercancel',()=>{stopResize(false); draw();});
  on(handle,'lostpointercapture',()=>{if(resizing){stopResize(false);draw();}});
}
function cancel() {
  ratView.cancelConfirmation();
  stroke.cancel();pathMode=false;
  move.cancel();
  stopDirectSize(false);closeSizePanel(false);stopDirectRotation(false);closeRotation(false);cameraMode=false;lastPlacement=null;directReset=null;tiltReset=null;sizeReset=null;suggestion=null;adoptedSuggestion=null;approachingGhostTools=false;
  finishAppearance();
  if(touchId!==null){try{if(canvas.hasPointerCapture(touchId))canvas.releasePointerCapture(touchId);}catch{}touchId=null;}
  touchPlacement=false; placementRingPinned=false; overlayExitGuard=null; controls.enabled=true;
  stopResize(false);
  pointer=null;
  placing=false;
  clearPlacement();
  outline.visible=true;
  canvas.style.cursor='grab';
  $('select-mode').setAttribute('aria-pressed','true');
  updateToolUi();
}
function previewWallResize(id,change,opts){
  return board.get(id).part.meta?.openings?.length?previewResizeWithOpenings(board,id,change,opts):board.previewResize(id,change,opts);
}
let buildingLoopsRevision=-1,buildingLoops=[],roofUiSelection=null,openingUiSelection=null;
function updateBuildingUi(){
  const p=!placing&&selected&&board.has(selected)?board.get(selected).part:null;
  const wall=!!p&&!p.meta?.roof&&p.meta?.construction!=='rawLog'&&p.meta.height>=.7&&p.meta.widthM>=.65&&p.meta.depthM<p.meta.widthM*.7;
  const woodWallRecipe=placing?(blueprintRole==='wood'&&(blueprint.id==='wall'||isRoomTool()||pathMode)):!!(wall&&p?.role==='wood');
  $('wall-wood-recipe-row').hidden=!woodWallRecipe;
  if(woodWallRecipe)$('wall-wood-recipe').value=placing?blueprintConstruction:constructionOf(p);
  $('room-brush').setAttribute('aria-pressed',String(isRoomTool()&&blueprintConstruction!=='logWall'));$('log-room-brush').setAttribute('aria-pressed',String(isRoomTool()&&blueprintConstruction==='logWall'));
  $('add-door').disabled=$('add-window').disabled=!wall;
  $('remove-opening').disabled=!wall||!p.meta?.openings?.length;
  const list=wall?(p.meta?.openings??[]):[];
  if(openingUiSelection!==p){
   $('opening-list').replaceChildren(new Option('新洞口',''),...list.map(o=>new Option((o.kind==='door'?'门':'窗')+' · '+o.id,o.id)));
   openingUiSelection=p;
   $('opening-width').value=$('opening-height').value=$('opening-sill').value='';
  }
  $('apply-opening').disabled=!wall||!$('opening-list').value;
  $('opening-info').textContent=wall?'当前墙体 · '+(p.meta?.openings?.length??0)+' 个真实洞口':p?.meta?.roof?'当前选中屋顶':'先选择墙体再开门窗';
  if(buildingLoopsRevision!==board.revision){
    buildingLoopsRevision=board.revision;
    const roofs=board.list().filter(r=>r.part.meta?.roof).map(r=>r.part.meta.roof.wallIds.slice().sort().join('|'));
    try{buildingLoops=detectClosedWallLoops(board.list(),{revision:board.revision,expectedRevision:board.revision}).filter(l=>l.footprintKind==='rectangle'&&!roofs.includes(l.wallIds.slice().sort().join('|')));}catch{buildingLoops=[];}
    $('roof-loop').replaceChildren(...buildingLoops.map((l,i)=>new Option('围墙 '+(i+1)+' · '+l.spanX.toFixed(1)+' × '+l.spanZ.toFixed(1)+' m',String(i))));
  }
  $('generate-roof').disabled=!buildingLoops.length||placing;
  $('roof-params').hidden=!p?.meta?.roof;
  if(p?.meta?.roof){
    if(roofUiSelection!==p){
      const r=p.meta.roof;$('roof-style').value=r.style;$('roof-pitch').value=String(r.pitchDeg||28);$('roof-overhang').value=String(r.overhangM);$('roof-elevation').value=String(r.elevationOffsetM);$('roof-cladding').value=r.cladding??'plain';roofUiSelection=p;
    }
    const tiles=baked?.children?.filter(c=>c.sourceId===p.id&&c.shingle)??[];
    $('roof-cladding-info').textContent=tiles.length?`真实${p.role==='wood'?'木':'陶'}瓦 ${tiles.length} 片 · ${tiles[0].shingle.detail==='coarse'?'预算粗排':'自然错缝叠铺'}`:p.meta.roof.cladding==='craft'?(p.meta.roof.style==='flat'?'平顶保留整板':!['tile','wood'].includes(p.role)?'此材质保留整板':'超瓦片预算 · 保留真实底板'):'整板屋面';
  }else roofUiSelection=null;
}
function updateToolUi(){
  const rec=selected&&board.has(selected)?board.get(selected):null;
  const p=rec?.part??null;
  const n=placing?blueprintDims:(p?.meta??null);
  const role=placing?blueprintRole:(p?.role??blueprintRole);
  const cons=placing?blueprintConstruction:(p?constructionOf(p):blueprintConstruction);
  const rawOption=[...$('construction-select').options].find(o=>o.value==='rawLog');
  if(rawOption)rawOption.disabled=role!=='wood';
  const logOption=[...$('construction-select').options].find(o=>o.value==='logWall');if(logOption)logOption.disabled=role!=='wood'||(placing&&!['wall','room'].includes(mouseDrawTool())&&!pathMode&&blueprint.id!=='wall');
  const roofOption=[...$('construction-select').options].find(o=>o.value==='roof');if(roofOption)roofOption.disabled=true;
  if(mouseDrawTool()){
    $('selection').textContent=({wall:'画墙',floor:'铺地',twig:'拖绘枝栏',room:'拖绘围墙'}[mouseDrawTool()])+' · '+finishes.get(role)[0];
  }else if(pathMode){
    $('selection').textContent='连绘 · '+finishes.get(role)[0]+' · '+CONSTRUCTION_LABELS[cons];
  }else if(placing&&n){
    $('selection').textContent=blueprint.label+'预览 · '+finishes.get(role)[0]+' · '+[n.widthM,n.height,n.depthM].map(v=>+v.toFixed(2)).join(' × ')+' m';
  }else if(p&&n){
    $('selection').textContent=selected.slice(board.hostScope.length+1)+' · '+[n.widthM,n.height,n.depthM].map(v=>+v.toFixed(2)).join(' × ')+' m';
  }else{
    $('selection').textContent='场景为空 · 选择下方构件继续建造';
  }
  for(const el of $('finish').children)el.setAttribute('aria-pressed',String(el.dataset.role===role));
  for(const el of $('tools').querySelectorAll('[data-tool-id]'))el.setAttribute('aria-pressed',String(placing&&!pathMode&&el.dataset.toolId===blueprint.id));
  $('construction-select').value=cons;
  const finishSel=$('surface-finish-select');
  if(finishSel){
    const opts=listSurfaceFinishes(role);
    const curFinish=placing?(blueprintSurfaceFinish??defaultSurfaceFinish(role,cons)):(p?surfaceFinishOf(p):defaultSurfaceFinish(role,cons));
    finishSel.replaceChildren(...opts.map(o=>new Option(o.label,o.id,false,o.id===curFinish)));
  }
  const colorEl=$('surface-color-input');
  if(colorEl){
    const hex=placing?(blueprintColor??finishes.get(role)[1]):(p?p.color:finishes.get(role)[1]);
    colorEl.value='#'+hex.toString(16).padStart(6,'0');
  }
  $('material-note').hidden=role!=='glass';
  updateBuildingUi();
  rotationUi();
}
function sync() {
  const ui=emptyBoardUiState(board,{selected,head,initialHead});
  const record=ui.hasSelected?board.get(selected):null, p=record?.part??null;
  if(!ui.hasSelected&&selected!==null)selected=null;
  $('parts').replaceChildren(...board.list().map(r=>new Option(r.id.slice(board.hostScope.length+1),r.id,false,r.id===selected)));
  $('count').textContent=ui.count+' 件';
  $('undo').disabled=ui.undoDisabled;
  $('info').textContent=city.light?'林间空地 '+seed+' · 编辑范围 10 米 · 编辑 '+revision:'街区 '+seed+' · '+city.buildings.length+' 栋 · 编辑 '+revision;
  city.sync?.(board.list(),board.revision);
  updateToolUi();
  for (const [key] of dimensions) $(key).value=p?String(+p.meta[key].toPrecision(13)):'';
  outline.box.makeEmpty();
  outline.visible=ui.showOutline&&!placing;
  if(ui.hasSelected){
    const g=baked.geometry, pos=g.attributes.position, v=new T.Vector3();
    for (let i=0;i<g.drawRange.count;i+=3) {
      if (baked.memberAt({faceIndex:i/3})!==selected) continue;
      for (let j=i;j<i+3;j++) outline.box.expandByPoint(v.fromBufferAttribute(pos,g.index.getX(j)));
    }
    outline.box.expandByScalar(.009);
  }
  draw();
}
function refresh(animateId=null,prepared=null) {
  finishAppearance();
  baked=prepared??bakeCreativeParts(board.list().map(r=>r.part),{legacyManualUv});
  if(animateId){startAppearance(animateId);}
  else{manual.geometry.dispose();manual.geometry=baked.geometry;manual.material=materialFor(baked);syncDisplayGlass(baked);}
  revision=board.revision;
  head=board.historyHead;
  firstPerson.updateWorld();
  sync();
}
function perform(fn) {
  finishAppearance();
  cancel();
  if (revision!==board.revision || head!==board.historyHead) {
    tell('构件已变化，请刷新后重新选择。',true);
    draw();
    return;
  }
  const record=board.get(selected);
  try {
    const msg=fn(record,{expectedRevision:revision,expectedVersion:record.version});
    if (revision!==board.revision) refresh();
    else sync();
    tell(msg);
  } catch (err) {
    tell('未应用，请检查尺寸、材质或版本。',true);
    draw();
  }
}
for (const [role,[name,color]] of finishes) {
  const button=document.createElement('button'), sample=document.createElement('i');
  sample.style.background='#'+color.toString(16).padStart(6,'0');
  button.append(sample,name); button.title=role==='glass'?'玻璃（创作预览可透视）':name; button.setAttribute('aria-label',name);
  button.dataset.role=role;
  on(button,'click',()=>{
    if(placing){
      if(isTwigTool()&&role!=='wood'){tell('枝栏由天然木枝组成，请切换构件再用其他材质',true);return;}
      if(['rawLog','logWall'].includes(blueprintConstruction)&&role!=='wood'){blueprintConstruction='solid';blueprintConstructionExplicit=false;}
      releaseSuggestion();blueprintRole=role;blueprintSurfaceFinish=null;blueprintColor=null;
      if(!blueprintConstructionExplicit)blueprintConstruction=defaultConstruction(blueprint.id,role);
      updateToolUi();
      const hadAnchor=!!lastPlacement;if(hadAnchor)restorePlacementAnchor();else refreshPlacement();
      if(pathMode)tell('连绘 · '+name+' · 拖动绘制，松开确认');
      else if(!placement&&!hadAnchor)tell('预览材质：'+name+' · '+(touchPlacement?'触摸真实顶面移动预览':'点击真实顶面放置，Esc 取消'));
      draw();
      return;
    }
    if(selected&&['rawLog','logWall'].includes(board.get(selected)?.part?.meta?.construction)&&role!=='wood'){tell('圆木不能直接换成其他材质。先把构法改为整板。',true);return;}
    perform(({part},opts)=>{
      if (part.role===role) return '已是该材质';
      commitChecked(previewCreativeMaterialChange(board,selected,{role,color},opts));
      return '已换为'+name+' · 尺寸保留';
    });
  });
  $('finish').append(button);
}
// Compact, named construction choices; recipes are not bound to one role.
for(const [id,label] of Object.entries(CONSTRUCTION_LABELS))$('construction-select').append(new Option(label,id));
function changeConstructionChoice(id){
  if(!Object.hasOwn(CONSTRUCTION_LABELS,id)){updateToolUi();return;}
  if(placing){
    if(id==='roof'||(['rawLog','logWall'].includes(id)&&blueprintRole!=='wood')||(id==='logWall'&&!['wall','room'].includes(mouseDrawTool())&&!pathMode&&blueprint.id!=='wall')||(isTwigTool()&&id!=='rawLog')){updateToolUi();tell('天然圆木仅适用于木材，枝栏只使用整根木枝',true);return;}
    releaseSuggestion();blueprintConstruction=id;blueprintConstructionExplicit=true;if(id==='logWall'&&blueprintDims.depthM<.20)blueprintDims={...blueprintDims,depthM:.28};
    updateToolUi();const hadAnchor=!!lastPlacement;if(hadAnchor)restorePlacementAnchor();else refreshPlacement();draw();
    if(placement||!hadAnchor)tell('构法：'+CONSTRUCTION_LABELS[id]+' · 继续预览');return;
  }
  perform(({part},opts)=>{
    if(constructionOf(part)===id)return '构法未变';
    if(part.meta?.roof||id==='roof')throw Error('ROOF_RECIPE_BOUND');
    const draft=board.previewControlledEdit(selected,{...opts,op:'construction',transform:p=>({...p,meta:{...p.meta,construction:id}})});
    commitChecked(draft);return '构法已更新 · 保留材质、尺寸和构件身份';
  });
}
on($('construction-select'),'change',e=>changeConstructionChoice(e.target.value));
on($('wall-wood-recipe'),'change',e=>changeConstructionChoice(e.target.value));
if($('surface-finish-select')){
  on($('surface-finish-select'),'change',()=>{
    const id=$('surface-finish-select').value;
    if(placing){
      releaseSuggestion();blueprintSurfaceFinish=id;
      updateToolUi();const hadAnchor=!!lastPlacement;if(hadAnchor)restorePlacementAnchor();else refreshPlacement();draw();
      return;
    }
    perform(({part},opts)=>{
      if(surfaceFinishOf(part)===id)return '工艺未变';
      commitChecked(previewSurfaceFinishChange(board,selected,id,opts));
      return '表面工艺已更新 · 实体尺寸未变';
    });
  });
}
if($('surface-color-input')){
  on($('surface-color-input'),'change',()=>{
    const raw=$('surface-color-input').value;
    if(!/^#[0-9a-fA-F]{6}$/.test(raw))return;
    const color=parseInt(raw.slice(1),16);
    if(placing){
      releaseSuggestion();blueprintColor=color;
      updateToolUi();const hadAnchor=!!lastPlacement;if(hadAnchor)restorePlacementAnchor();else refreshPlacement();draw();
      return;
    }
    perform(({part},opts)=>{
      if(part.color===color)return '颜色未变';
      commitChecked(previewMaterialChange(board,selected,{color},opts));
      return '基色已更新 · 实体尺寸与构法保留';
    });
  });
}
for (const [key,label,axis] of dimensions) {
  const form=document.createElement('form');
  form.innerHTML='<label for="'+key+'">'+label+'</label><input id="'+key+
    '" inputmode="decimal" autocomplete="off"><button>应用</button>';
  $('sizes').append(form);
  on(form,'submit',event=>{
    event.preventDefault();
    const raw=$(key).value.trim(), n=Number(raw);
    if (!/^(?:\d+\.?\d*|\.\d+)$/.test(raw) || !(n>0 && n<=MAX_DIM_M)) {
      tell('请输入大于 0 且不超过 '+MAX_DIM_M+' 米的十进制数。',true);
      return;
    }
    perform(({part},opts)=>{
      const deltaM=n-part.meta[key];
      if (n===+part.meta[key].toPrecision(13)) return '尺寸未变';
      const draft=axis==='z'?previewThicknessChange(board,selected,{depthM:n,anchor:'center'},opts):previewWallResize(selected,{axis,deltaM,anchor:axis==='x'?'center':'min'},opts);
      commitChecked(draft);
      return label+'已更新 · '+$(key).value+' 米';
    });
  });
}
function undo() {
  if (head===initialHead) return;
  finishAppearance();
  cancel();
  if (revision!==board.revision || head!==board.historyHead) {
    tell('构件已变化，请刷新后重试撤销。',true);draw();return;
  }
  try{
    const entry=board.undo({expectedRevision:revision,expectedHead:head});
    selected=resolveSelectionAfterUndo(board,entry);
    refresh();
    tell('已撤销上一步');
  }catch{
    tell('无法撤销当前步骤。',true);draw();
  }
}
function removeSelected() {
  finishAppearance();
  if(!canRemoveSelected(board,{selected,revision,head,closed,placing,rotationOpen,resizing:!!resizing,selectedGesture:!!selectedGesture})){
    if(!board.list().length)tell('当前没有可拆除的构件',true);
    draw();return;
  }
  cancel();
  const res=removeSelectedPart(board,{selected,expectedRevision:revision,expectedHead:head});
  if(!res.removed){tell('未能拆除；构件未变。',true);draw();return;}
  selected=res.nextSelected;
  refresh(); // No placement sound on delete (E5)
  tell(res.emptyBoard?'已拆除最后一件 · 可撤销或继续建造':'已拆除构件 · 可撤销');
}

// The source ledger is the only save authority. Never serialize a transient
// placement, the preview mesh, display derivatives or undo history.
const fileInput=$('work-file'), fileNote=$('file-note');
let readSerial=0;
function fileStatus(message,error=false){
  fileNote.textContent=message;
  fileNote.style.color=error?'#923827':'';
  tell(message,error);
}
on($('empty-work'),'click',()=>{
 if(!window.confirm('清空当前试玩场地？此操作重置撤销历史，请先保存需要保留的作品。'))return;
 finishAppearance();cancel();
 const prior=baked;
 const result=importBoardState(board,'{"schemaVersion":2,"records":[]}',{expectedRevision:board.revision,legacyManualUv,bevelMeters:creativeBevel,smoothWallLogs:smoothLogWalls,handcraftA,
   publish(next){selected=null;initialHead=board.historyHead;attachSnapshot(next);}});
 if(result.ok){prior.geometry.dispose();$('menu').open=false;tell('场地已清空 · 可开始拖绘小屋');}
 else tell('未清空场地 · '+result.errors.join('，'),true);
});
on($('save-work'),'click',()=>{
  try{
    const result=exportBoardState(board,{district:{seed,type:city.group.name,lighting:look},selectedId:selected});
    if(!result.ok)throw Error(result.errors[0]);
    const url=URL.createObjectURL(new Blob([result.json],{type:'application/json'}));
    const a=document.createElement('a');
    a.href=url;a.download='街角工坊-'+seed+'-'+board.revision+'.json';
    try{document.body.append(a);a.click();}
    finally{a.remove();setTimeout(()=>URL.revokeObjectURL(url),30000);}
    fileStatus('已请求下载 · '+result.packet.records.length+' 件，含街区和光照');
  }catch{fileStatus('无法保存，请检查作品。',true);}
});
on($('load-work'),'click',()=>{readSerial++;fileInput.value='';fileInput.click();});
on(fileInput,'cancel',()=>{readSerial++;fileStatus('已取消，当前作品未变');});
on(fileInput,'change',async()=>{
  const file=fileInput.files?.[0],ticket=++readSerial;
  fileInput.value='';
  if(!file)return;
  const expected=board.revision,oldSeed=seed,oldLook=look,oldType=city.group.name;
  if(file.size>MAX_PACKET_BYTES)return fileStatus('文件超过 8 MiB，未打开',true);
  let text;
  try{
    fileStatus('正在读取作品…');
    text=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());
  }catch{
    if(ticket===readSerial)fileStatus('无法读取此文件，当前作品未变',true);
    return;
  }
  if(closed||ticket!==readSerial)return;
  if(expected!==board.revision||seed!==oldSeed||look!==oldLook||city.group.name!==oldType||revision!==expected||
     stroke.read().active||resizing||selectedGesture||directSize||directRotation||move.preview)
    return fileStatus('作品或操作已变化，请重新打开文件',true);
  const previous={city,baked,selected,initialHead};
  let staged=null,published=false,declined=false;
  const result=importBoardState(board,text,{
    expectedRevision:expected,legacyManualUv,bevelMeters:creativeBevel,smoothWallLogs:smoothLogWalls,handcraftA,
    preValidate(snapshot,district){
      // Legacy packets with no scene type were exported by the city-only
      // editor, so restore city; explicit woodland is persisted independently.
      const type=normalizeDistrictType(district?.type);
      if(!window.confirm('打开作品（'+snapshot.records.length+' 件）？\n将替换当前作品并清空撤销历史。未保存的修改会丢失。')){
        declined=true;return false;
      }
      const nextSeed=district?.seed??seed,key=district?.lighting??look;
      if(nextSeed!==seed||key!==look||type!==city.group.name)staged=prepareDistrict(nextSeed,key,type);
      cancel();
      return true;
    },
    publish(next,district,selection){
      published=true;
      if(staged)displayDistrict(staged,district.seed??seed,district.lighting??look);
      initialHead=board.historyHead;
      selected=selection??board.list().at(-1)?.id??null;
      attachSnapshot(next);
    }
  });
  if(!result.ok){
    if(published){
      initialHead=previous.initialHead;selected=previous.selected;
      displayDistrict(previous.city,oldSeed,oldLook);
      attachSnapshot(previous.baked);
    }
    staged?.dispose();
    const reason=result.errors[0]??'';
    const hint=reason.includes('BUDGET')?'构件超出预算':reason.includes('SCHEMA_VERSION')?'不支持此存档版本':
      reason.includes('DISTRICT')?'街区信息不受支持':'存档内容无效';
    fileStatus(declined?'已取消，当前作品未变':hint+'，当前作品未变',!declined);
    return;
  }
  previous.baked.geometry.dispose();
  if(staged)previous.city.dispose();
  fileStatus('已打开 '+result.recordCount+' 件 · 新操作可撤销');
});
function attachSnapshot(next){
  baked=next;manual.geometry=next.geometry;manual.material=materialFor(next);
  syncDisplayGlass(next);
  revision=board.revision;head=board.historyHead;firstPerson.updateWorld();sync();
}
on($('parts'),'change',()=>{cancel(); selected=$('parts').value; sync(); tell('');});
// Player-facing style switcher removed; warm hand-painted cel_crisp is the single default.
// Developer diagnostic hook only (not exposed in player UI).
export function setCelModeDiagnostic(mode){
  city.setCelMode(mode,()=>{
    draw();
    const gl=renderer.getContext(), programs=renderer.info.programs;
    if(gl.isContextLost()||!programs?.length||programs.some(p=>!gl.getProgramParameter(p.program,gl.LINK_STATUS)))
      throw Error('WEBGL2_LINK_FAILED');
  });
  return city.state.celMode;
}
export function setCelAblationDiagnostic(patch){const res=city.setCelAblation(patch);draw();return res;}
export function setCreativeBevelDiagnostic(meters){
  if(!Number.isFinite(meters))throw RangeError('INVALID_CREATIVE_BEVEL');
  if(closed||placing||resizing||selectedGesture||move.preview||stroke.read().active)
    throw Error('CREATIVE_BEVEL_EDIT_ACTIVE');
  if(meters===creativeBevel)return false;
  const next=bakeParts(board.list().map(record=>record.part),{legacyManualUv,bevelMeters:meters,smoothWallLogs:smoothLogWalls,handcraftA});
  creativeBevel=meters;
  refresh(null,next);
  return true;
}
export function setCreativeCraftDiagnostic(mask){
  if(!Number.isInteger(mask)||mask<0||mask>7)throw RangeError('INVALID_CREATIVE_CRAFT');
  creativeCraft.value=mask;
  draw();
}
// Compare the new geometry and material layers, preserving the currently
// shipped painterly baseline, camera, source records and single history.
export function setHandcraftDiagnostic(mode){
 if(!Number.isInteger(mode)||mode<0||mode>3)throw RangeError('INVALID_HANDCRAFT_MODE');
 if(closed||placing||resizing||selectedGesture||move.preview||stroke.read().active||rotationOpen)
   throw Error('HANDCRAFT_EDIT_ACTIVE');
 const nextA=!!(mode&1),nextB=Number(!!(mode&2));
 const next=nextA===handcraftA?null:bakeParts(board.list().map(r=>r.part),{legacyManualUv,bevelMeters:creativeBevel,smoothWallLogs:smoothLogWalls,handcraftA:nextA});
 handcraftA=nextA;handcraftB.value=nextB;
 if(next)refresh(null,next);else draw();
 return mode;
}
export function setCreativePaintDiagnostic(enabled){
  if(typeof enabled!=='boolean')throw TypeError('INVALID_CREATIVE_PAINT');
  creativePaint.value=Number(enabled);
  draw();
}

const woodSwatchOption=$('wood-swatch');
woodSwatchOption.disabled=!woodSwatch.available;
woodSwatchOption.checked=woodSwatch.setEnabled(woodSwatchOption.checked);
on(woodSwatchOption,'change',()=>{
  woodSwatchOption.checked=woodSwatch.setEnabled(woodSwatchOption.checked);
  draw();
});

on(lighting,'change',()=>{
  move.cancel();
  let result;
  try { result=changeLighting(lighting.value); }
  catch {
    lighting.value=look;
    tell('未能切换光照，已保留原场景。',true);
    return;
  }
  draw();
  if (result?.cleanupError) tell('光照已切换，旧影图释放异常。',true);
  else tell('');
});
function chooseDistrict(value,type){
  finishAppearance();cancel();
  try { loadDistrict(value,type); }
  catch { districtSelect.value=city.group.name; $('seed').value=String(seed); tell('无法生成该场景，请换一个种子。',true); }
  sync();
}
on(districtSelect,'change',()=>chooseDistrict(String(seed),districtSelect.value));
on($('district'),'submit',event=>{event.preventDefault();chooseDistrict($('seed').value,districtSelect.value);});
on($('street'),'click',()=>{if(firstPerson.state().active)firstPerson.toggle();cancel(); view(true); tell('街面观察 · 拖动旋转');});
on($('home'),'click',()=>{if(firstPerson.state().active)firstPerson.toggle();cancel(); view(); tell('');});
on($('select-mode'),'click',()=>{cancel();tell('');draw();});
function chooseBlueprint(item){
  if(stroke.read().active)stroke.cancel('工具已改变 · 已取消这笔');
  firstPerson.enterEdit();
  if(pathMode)cancel();
  move.cancel();
  if (placing && blueprint.id===item.id) { cancel(); tell('已取消放置'); draw(); return; }
  stopDirectSize(false);closeSizePanel(false);stopDirectRotation(false);closeRotation(false);stopResize(false);cameraMode=false;controls.enabled=true;directReset=null;tiltReset=null;sizeReset=null;suggestion=null;adoptedSuggestion=null;approachingGhostTools=false;
  if(placementRingPinned){placementRingPinned=false;clearPlacement();}
  blueprint=item;blueprintDims=dimsFrom(item);
  placing=true; touchPlacement=matchMedia('(hover: none) and (pointer: coarse)').matches;
  outline.visible=false;
  blueprintRole=item.role;blueprintConstruction=defaultConstruction(item.id,item.role);blueprintConstructionExplicit=false;blueprintSurfaceFinish=null;blueprintColor=null;blueprintAngle=0;blueprintTilt=0;lastPlacement=null;
  canvas.style.cursor='crosshair';
  $('select-mode').setAttribute('aria-pressed','false');
  updateToolUi();
  refreshPlacement();
  draw();
  if(isRoomTool())tell('按住拖出矩形范围，松手建四面真实墙');
  else if(isTwigTool())tell('在水平顶面按住拖动，松手建一排天然木枝');
  else if(mouseDrawTool())tell('在水平顶面按住左键拖动 · 滚轮改厚 · 松手建造');
  else tell(touchPlacement?'触摸地面或构件顶面预览'+item.label+'，再点「建造」确认':'移动鼠标预览'+item.label+' · 点击放置 · Esc 退出');
}
mountCatalog($('catalog'),chooseBlueprint,on,$('wood-tools'));
function chooseRoomBrush(log){
 const height=Number($('room-height').value);let depthM=Number($('room-depth').value);
 if(height<1||height>5||depthM<.04||depthM>.55||!Number.isFinite(height+depthM)){tell('请输入有效围墙高度与厚度',true);return;}
 if(log&&depthM<.20){depthM=.28;$('room-depth').value=String(depthM);}
 if(isRoomTool()&&(blueprintConstruction==='logWall')!==log)cancel();
 $('building-panel').open=false;chooseBlueprint({...roomBlueprint,height,depthM,role:log?'wood':'tile'});
 if(log&&isRoomTool()){blueprintConstruction='logWall';blueprintConstructionExplicit=true;updateToolUi();draw();tell('原木围墙 · 拖出矩形范围，松手建四面真实横木墙');}
}
on($('room-brush'),'click',()=>chooseRoomBrush(false));
on($('log-room-brush'),'click',()=>chooseRoomBrush(true));
on($('opening-center'),'input',()=>{$('opening-center-out').textContent=$('opening-center').value+'%';});
for(const [element,kind] of [['add-door','door'],['add-window','window']])on($(element),'click',()=>{
 perform(({part},opts)=>{
  const style=$('opening-style').value,center=(Number($('opening-center').value)/100)*part.meta.widthM,
    op=buildDefaultOpeningSpec(part,{kind,id:kind+'_'+(board.revision+1),centerU:center,widthM:optionalNumber('opening-width'),heightM:optionalNumber('opening-height'),sillV:optionalNumber('opening-sill'),frameStyle:kind==='door'&&style==='glazed'?'frame':style});
  if(style==='frame')op.frameRole='wood';
  commitChecked(previewAddOpening(board,selected,op,opts));return kind==='door'?'真实贴地门洞已开':'真实窗洞已开';
 });
});
function optionalNumber(id){const el=$(id);return el.value.trim()===''?null:Number(el.value);}
on($('opening-list'),'change',()=>{
 const p=selected&&board.has(selected)?board.get(selected).part:null,o=p?.meta?.openings?.find(x=>x.id===$('opening-list').value);
 if(o){$('opening-center').value=String((o.u0+o.u1)/2/p.meta.widthM*100);$('opening-center-out').textContent=$('opening-center').value+'%';$('opening-width').value=String(o.u1-o.u0);$('opening-height').value=String(o.v1-o.v0);$('opening-sill').value=String(o.v0);$('opening-style').value=o.frameStyle;}
 else $('opening-width').value=$('opening-height').value=$('opening-sill').value='';
 $('apply-opening').disabled=!o;
});
on($('apply-opening'),'click',()=>perform(({part},opts)=>{
 const old=part.meta.openings?.find(o=>o.id===$('opening-list').value);if(!old)throw Error('NO_OPENING');
 const center=Number($('opening-center').value)/100*part.meta.widthM,w=optionalNumber('opening-width')??old.u1-old.u0,h=optionalNumber('opening-height')??old.v1-old.v0,v0=old.kind==='door'?0:(optionalNumber('opening-sill')??old.v0);
 const frameStyle=$('opening-style').value;
 commitChecked(previewUpdateOpening(board,selected,old.id,{u0:center-w/2,u1:center+w/2,v0,v1:v0+h,frameStyle:old.kind==='door'&&frameStyle==='glazed'?'frame':frameStyle,...(frameStyle==='frame'?{frameRole:'wood'}:{})},opts));return '已调整真实洞口';
}));
on($('remove-opening'),'click',()=>perform(({part},opts)=>{
 const op=part.meta.openings?.find(o=>o.id===$('opening-list').value)??part.meta.openings?.at(-1);if(!op)throw Error('NO_OPENING');commitChecked(previewRemoveOpening(board,selected,op.id,opts));return '已恢复最后一个洞口';
}));
on($('generate-roof'),'click',()=>{
 const loop=buildingLoops[Number($('roof-loop').value)];if(!loop||placing)return;
 const current=board.revision;
 try{
   const spec=buildRoofSpecFromLoop(loop,{id:'corner/屋顶 '+(current+1),style:$('roof-style').value,cladding:'craft'});
   const draft=board.previewCreateBatch([spec],{expectedRevision:current,expectedHead:board.historyHead});
   let next;
   try{next=bakeCreativeParts([...board.list().map(r=>r.part),...draft.parts],{legacyManualUv});const [rec]=draft.commit();selected=rec.id;refresh(null,next);}
   catch(e){draft.cancel();next?.geometry.dispose();throw e;}
   $('building-panel').open=false;tell('按真实墙轮廓建成屋顶 · 可选中再调坡度');
 }catch(e){tell('无法生成屋顶 · '+e.message,true);draw();}
});
on($('apply-roof'),'click',()=>perform(({part},opts)=>{
 const patch={style:$('roof-style').value,pitchDeg:Number($('roof-pitch').value),overhangM:Number($('roof-overhang').value),elevationOffsetM:Number($('roof-elevation').value),cladding:$('roof-cladding').value};
 commitChecked(previewRoofParamEdit(board,selected,patch,opts));return '已调整真实屋顶';
}));
on($('sync-roof'),'click',()=>perform(({part},opts)=>{
 const res=previewSyncRoofToWalls(board,selected,{...opts,force:true});if(!res.ok)throw Error(res.reason);
 commitChecked(res.draft);return '屋顶已按闭合墙重新生成';
}));
function mouseOnCanvas(e){
  const r=canvas.getBoundingClientRect();
  return firstPerson.canEdit() && e && e.clientX>=r.left && e.clientX<r.right &&
    e.clientY>=r.top && e.clientY<r.bottom &&
    document.elementFromPoint(e.clientX,e.clientY)===canvas;
}
function rayAt(e){
  const r=canvas.getBoundingClientRect();
  camera.updateMatrixWorld();
  ray.setFromCamera({x:(e.clientX-r.left)*2/r.width-1,y:1-(e.clientY-r.top)*2/r.height},camera);
}
function hit(e) {
  rayAt(e);
  const visibleGeometry=manual.geometry,visibleMaterial=manual.material;
  if(appearance){manual.geometry=baked.geometry;manual.material=materialFor(baked);}
  try{return ray.intersectObjects([manual,platform,...city.blockBatches.map(b=>b.mesh)],false)[0];}
  finally{manual.geometry=visibleGeometry;manual.material=visibleMaterial;}
}
// Derive support exclusively from the foremost real ray hit, its baked
// triangle ownership, and the current authoritative VectorPart. No role/label
// exception and no synthetic elevated platform.
const closeY=(a,b)=>Math.abs(a-b)<=Math.max(2e-6,Math.abs(b)*2**-22);
function surfaceFromHit(h){
  if(!h?.face||h.face.normal.y<1-1e-6)return null;
  if(h.object===platform&&closeY(h.point.y,floorY))return {kind:'platform',id:'platform',topY:floorY};
  if(h.object!==manual||!baked)return null;
  const id=baked.memberAt(h);
  if(!id||!board.has(id))return null;
  const record=board.get(id),child=baked.childAt(h);if(!child)return null;
  if(child.part.meta?.roof&&!child.roofPart?.endsWith('flat_slab'))return null; // roof slopes are not horizontal placement hosts in A1
  const topY=child.logWallPart?baked.geometry.attributes.position.getY(h.face.a):manualTiltFrame(child.part).topY;
  // Confirm the hit triangle itself is a horizontal upper face of that
  // member. Positions are baked Float32; use source Y for the new base so
  // adjacent surfaces share the same exact authoritative coordinate.
  const pos=baked.geometry.attributes.position;
  if(!closeY(h.point.y,topY)||![h.face.a,h.face.b,h.face.c].every(i=>Number.isInteger(i)&&i>=0&&i<pos.count&&closeY(pos.getY(i),topY)))return null;
  return {kind:'member',id,childId:child.childId,version:record.version,generation:record.generation,topY};
}
function sameSurface(a,b){
  return !!a&&!!b&&a.kind===b.kind&&a.id===b.id&&a.childId===b.childId&&a.version===b.version&&a.generation===b.generation&&a.topY===b.topY;
}
function grainForTool(tool,construction){
  if(tool==='post'||construction==='rawLog'||construction==='slats'||construction==='thinRibs')return 'y';
  if(construction==='openFrame'||construction==='glazedFrame')return undefined;
  return 'x';
}
function makePlacementSpec(x,z,baseY){
  const spec={...partSpec(blueprint.label.replace('/','／')+' '+(board.revision+1),x,z,blueprintDims.widthM,blueprintDims.height,blueprintDims.depthM,0,blueprintRole,rad(blueprintAngle)),baseY};
  if(blueprintRole==='wood')spec.grainAxis=grainForTool(blueprint.id,blueprintConstruction);
  if(blueprintColor!==null)spec.color=blueprintColor;
  if(blueprintConstruction!=='solid')spec.construction=blueprintConstruction;
  if(blueprintConstruction==='rawLog')spec.seedVal=stableSubpartSeed(spec.id,spec.id,'wood');
  if(blueprintSurfaceFinish!==null)spec.surfaceFinish=blueprintSurfaceFinish;
  return spec;
}
function updatePlacementGuides(){
  const active=$('placement-grid').checked&&placing&&!pathMode&&!mouseDrawTool()&&!cameraMode&&firstPerson.canEdit()&&
    marker.visible&&placement?.valid&&placement.revision===board.revision&&head===board.historyHead;
  if(!active){placementGuides.update(null);return;}
  const frame=placementGuideFrame(platform,baked,placement.support,creativeBevel);
  let neighbor=null;
  if(frame&&!placementRingPinned&&suggestion?.reason.startsWith('NEIGHBOR_')&&board.has(suggestion.sourceId)){
    const source=board.get(suggestion.sourceId);
    if(source.version===suggestion.sourceVersion&&source.generation===suggestion.sourceGeneration)
      neighbor={origin:suggestion.spec.origin,sourceId:source.id};
  }
  placementGuides.update(frame,placement.anchor,neighbor);
}
export function getPlacementGuides(){return placementGuides.read();}
on($('placement-grid'),'change',()=>{overlayExitGuard=lastScreenPointer;draw();});
function blockedReason(h){
  return h?.object===manual?'请瞄准构件的水平顶面（侧面不可放置）':'须瞄准平台或手建构件的真实水平顶面';
}
function releaseSuggestion(){if(adoptedSuggestion){adoptedSuggestion=null;rotationUi();}suggestion=null;}
function refreshSuggestion(){
  suggestion=null;const raw=placement;
  if(!suggestionEnabled||placementRingPinned||Math.abs(blueprintTilt)>1e-9||!suggestionProvider||!raw?.valid||adoptedSuggestion||directRotation||directSize||sizePanelState||cameraMode)return;
  try{
    const next=suggestionProvider({records:board.list(),revision:board.revision,expectedRevision:raw.revision,spec:raw.spec,support:raw.support,isAnchorLegal:spec=>anchoredSupport(raw,spec).valid});
    // The suggestion is advisory only. Fail closed on any changed identity,
    // shape/material/elevation or revision; no alternate geometry authority.
    if(!next?.spec||!Number.isFinite(next.spec.yawRad)||!Array.isArray(next.spec.origin)||next.spec.origin.length!==2||!next.spec.origin.every(Number.isFinite))return;
    if(['id','role','color','baseY','widthM','height','depthM','construction'].some(k=>next.spec[k]!==raw.spec[k]))return;
    if(Math.abs(wrapAngle(deg(next.spec.yawRad)-deg(raw.spec.yawRad)))<1e-7&&Math.hypot(next.spec.origin[0]-raw.spec.origin[0],next.spec.origin[1]-raw.spec.origin[1])<1e-7)return;
    suggestion=next;
  }catch{suggestion=null;}
}
function acceptSuggestion(){
  const raw=placement,next=suggestion;
  if(placementRingPinned||!raw?.valid||!next?.spec||raw.revision!==board.revision||next.revision!==raw.revision||head!==board.historyHead)return;
  if(!board.has(next.sourceId)){suggestion=null;draw();return;}
  const source=board.get(next.sourceId);
  if(source.version!==next.sourceVersion||source.generation!==next.sourceGeneration){suggestion=null;draw();tell('建议来源已改变，请重新瞄准。',true);return;}
  if(!anchoredSupport(raw).valid){suggestion=null;draw();return;}
  const checked=anchoredSupport(raw,next.spec);
  if(!checked.valid||!sameSurface(checked.support,raw.support)){suggestion=null;draw();tell('建议位置已不可见，请重新瞄准。',true);return;}
  adoptedSuggestion={raw,sourceId:next.sourceId,sourceVersion:next.sourceVersion};
  suggestion=null;hover=null;blueprintAngle=deg(next.spec.yawRad);
  renderPlacement({spec:next.spec,rawSpec:next.spec,valid:true,support:checked.support,reason:'',revision:raw.revision});
  rotationUi();draw();tell('已采纳建议 · 仍是虚影，点「建造」才提交');
}
function cancelSuggestion(){
  if(!adoptedSuggestion)return;
  overlayExitGuard=lastScreenPointer;
  const raw=adoptedSuggestion.raw;adoptedSuggestion=null;blueprintAngle=deg(raw.spec.yawRad);hover=null;
  const verified=anchoredSupport(raw);
  renderPlacement({...raw,...verified});rotationUi();draw();tell('已恢复自由摆放');
}
on($('preview-suggestion'),'click',()=>{if(adoptedSuggestion)cancelSuggestion();else acceptSuggestion();});
on($('suggest-mode'),'click',()=>{overlayExitGuard=lastScreenPointer;suggestionEnabled=!suggestionEnabled;if(!suggestionEnabled&&adoptedSuggestion)cancelSuggestion();if(!placement&&lastPlacement&&placing)restorePlacementAnchor();refreshSuggestion();rotationUi();draw();});
function clearPlacement(){
  if(placement||marker.visible){
    marker.geometry.dispose(); marker.geometry=new T.BufferGeometry();
  }
  placement=null;suggestion=null; marker.visible=markerOutline.visible=false;clearEdges();
  $('confirm-placement').disabled=true;
}
function placementAt(e){
  if(!mouseOnCanvas(e))return null;
  const h=hit(e),support=surfaceFromHit(h),valid=!!support;
  const point=valid?h.point:ray.ray.intersectPlane(floorPlane,new T.Vector3());
  if(!point)return null;
  const spec=makePlacementSpec(point.x,point.z,support?.topY??floorY);
  return {spec,valid,support,reason:valid?'':blockedReason(h),revision:board.revision};
}
function placementHint(candidate){
  const {valid,support,reason}=candidate;
  $('confirm-placement').disabled=cameraMode||!valid;
  const host=valid&&support?.kind==='member'?' · '+support.id.split('/')[1]+' 顶面':'';
  const text=valid?(touchPlacement||placementRingPinned?'虚影已就绪 · 点「建造」确认'+host:'点击放置'+blueprint.label+host+' · Esc 退出'):'红色虚影：'+(reason||'此处不可放置');
  if(status.textContent!==text||status.dataset.level!==(valid?'info':'error'))tell(text,!valid);
}
function showPlacement(e){return renderPlacement(placementAt(e));}
function renderPlacement(candidate){
  if(!candidate){clearPlacement();return null;}
  const rawSpec=candidate.rawSpec??candidate.spec,tiltRad=rad(blueprintTilt);
  const priorRaw=placement?.rawSpec??placement?.spec;
  if(placement&&candidate.valid===placement.valid&&candidate.revision===placement.revision&&
      candidate.reason===placement.reason&&(sameSurface(candidate.support,placement.support)||!candidate.support&&!placement.support)&&
      placement.tiltRad===tiltRad&&rawSpec.baseY===priorRaw.baseY&&rawSpec.id===priorRaw.id&&rawSpec.role===priorRaw.role&&rawSpec.construction===priorRaw.construction&&rawSpec.yawRad===priorRaw.yawRad&&rawSpec.widthM===priorRaw.widthM&&rawSpec.height===priorRaw.height&&rawSpec.depthM===priorRaw.depthM&&rawSpec.origin.every((v,i)=>v===priorRaw.origin[i])){placementHint(placement);return placement;}
  clearPlacement();
  try{
    // This helper and board.create now share the canonical builder. Keep
    // zero-tilt spec bytes unchanged, with no display-only transform.
    const prep=tiltRad===0?{spec:rawSpec,part:buildManualPartFromSpec(rawSpec),anchor:[rawSpec.origin[0],rawSpec.baseY,rawSpec.origin[1]]}:prepareTiltPlacement(rawSpec,tiltRad,rawSpec.baseY);
    const part=prep.part,frame=manualTiltFrame(part);
    const bakedPreview=bakeCandidate(part);
    bakedPreview.geometry.setAttribute('color',bakedPreview.geometry.attributes.aCol);
    marker.geometry.dispose();marker.geometry=bakedPreview.geometry;
    marker.material=candidate.valid?previewGood:previewBad;
    markerOutline.box.setFromBufferAttribute(marker.geometry.attributes.position);
    markerOutline.material.color.setHex(candidate.valid?0x78b494:0xf65c55);
    marker.visible=true; markerOutline.visible=false;drawEdges(part,candidate.valid);
    placement={...candidate,spec:prep.spec,rawSpec,part,anchor:prep.anchor,tiltRad,lowestY:frame.lowestY,topY:frame.topY,childCount:bakedPreview.totalChildren};lastPlacement=placement;
    refreshSuggestion();placementHint(placement);return placement;
  }catch{clearPlacement();tell('此构法在当前尺寸无法生成，缩小尺寸或选择实体。原件未变。',true);return null;}
}
// Re-rasterize the same world anchor at its actual elevation, not floorY.
// Used by camera/angle/palette changes and the final touch confirmation.
function hitAnchor(x,z,y){
  const at=projection(new T.Vector3(x,y,z)),r=canvas.getBoundingClientRect();
  if(!at||at.z>1||at.x<r.left||at.x>=r.right||at.y<r.top||at.y>=r.bottom)return null;
  return hit({clientX:at.x,clientY:at.y});
}
function anchoredSupport(candidate,rawOverride=null){
  const raw=rawOverride??candidate.rawSpec??candidate.spec;const [x,z]=raw.origin,y=raw.baseY;
  const h=hitAnchor(x,z,y),actual=surfaceFromHit(h);
  const samePoint=!!actual&&Math.hypot(h.point.x-x,h.point.z-z)<.001&&closeY(y,actual.topY);
  // A pre-existing valid anchor may never silently migrate to another member.
  const valid=samePoint&&(!candidate.support||sameSurface(candidate.support,actual));
  return {valid,support:valid?actual:candidate.support,reason:valid?'':blockedReason(h)};
}
function restorePlacementAnchor(){
  if(!placing||!lastPlacement||lastPlacement.revision!==board.revision)return null;
  const raw=lastPlacement.rawSpec??lastPlacement.spec;const [x,z]=raw.origin,y=raw.baseY;
  const verified=anchoredSupport(lastPlacement);
  const spec=makePlacementSpec(x,z,y);
  return renderPlacement({spec,...verified,revision:board.revision});
}
function refreshPlacement(){
  if(pathMode||!placing||mouseDrawTool())return null;
  if(cameraMode||adoptedSuggestion||directRotation||directSize||sizePanelState||placementRingPinned)return placement;
  if(!hover||(!touchPlacement&&hover.buttons)||!mouseOnCanvas(hover)){if(rotationOpen||touchPlacement&&lastPlacement)return restorePlacementAnchor();clearPlacement();return null;}
  return showPlacement(hover);
}
// Read-only snapshot for verification; no external mutation of pending construction.
export function getPlacementPreview(){
  return placement?JSON.parse(JSON.stringify(placement)):null;
}
function updateHover(e){
  hover=mouseOnCanvas(e)?{clientX:e.clientX,clientY:e.clientY,buttons:e.buttons}:null;
}
function openRotationKind(kind){
  if(!placing&&kind==='tilt'&&selected&&board.has(selected)&&board.get(selected).part.meta?.roof){tell('使用房屋面板调整屋顶坡度');return;}
  move.cancel();
  if(selectedGesture)return;
  if(rotationOpen){if(rotationKind===kind){closeRotation(true);draw();return;}closeRotation(true);}
  if(directSize||directRotation)return;if(sizePanelState)closeSizePanel(sizePanelState.valid);
  if(cameraMode){cameraMode=false;restorePlacementAnchor();}
  finishAppearance();stopResize(false);rotationOpen=true;rotationKind=kind;
  rotationOriginal=placing?blueprintRotation(kind):partRotation(board.get(selected).part,kind);
  if(placing)restorePlacementAnchor();else outline.visible=false;
  rotationUi();draw();
  tell(placing?'拖动角度条预览'+rotationName(kind)+'；不会自动放置':'预览'+rotationName(kind)+'；点应用旋转确认一次');
}
on($('rotate'),'click',()=>{$('advanced').open=false;openRotationKind('yaw');});
on($('tilt'),'click',()=>{$('advanced').open=false;openRotationKind('tilt');});
on($('rotation-angle'),'input',e=>rotatePreview(Number(e.target.value)));
on($('rotate-minus'),'click',()=>rotatePreview(Number($('rotation-angle').value)-15));
on($('rotate-plus'),'click',()=>rotatePreview(Number($('rotation-angle').value)+15));
function toggleCameraMode(){
  if(firstPerson.state().active){tell('第一人称下按住右键观察，或按 Tab 切换');return;}
  if(!placing||directRotation||directSize)return;
  if(sizePanelState)closeSizePanel(sizePanelState.valid);
  if(rotationOpen)closeRotation(true);
  cameraMode=!cameraMode;pointer=null;hover=null;controls.enabled=true;
  if(cameraMode){restorePlacementAnchor();tell('视角模式 · 拖动转视角，点「回建造」继续放置');}
  else{restorePlacementAnchor();tell('建造模式 · 继续移动构件虚影');}
  rotationUi();draw();
}
const move=bindSelectedMove({
  on,canvas,camera,controls,board,manual,platform,selectButton:$('select-mode'),button:$('move-selected'),
  draw,tell,outline,drawEdges,clearEdges,commitChecked,refresh,onPreviewDisplay:syncDisplayGlass,
  bakeParts:parts=>bakeCreativeParts(parts,{legacyManualUv}),
  read:()=>({selected,baked,city,ready:!closed&&!placing&&!rotationOpen&&!resizing&&!selectedGesture&&
    !pointer&&board.has(selected)&&revision===board.revision&&head===board.historyHead})
});
export function getMovePreview(){return move.preview;}
export function setMaterialRealismLegacy(flag){
  const next=Boolean(flag);
  if(next===legacyManualUv)return false;
  legacyManualUv=next;
  refresh();
  return true;
}
export function getMaterialRealismDiagnostics(){
  const info=renderer.info;
  let glassVertexBytes=0,glassIndexBytes=0;
  for(const m of glassGroup.children){
    const g=m.geometry;
    for(const k of ['position','normal','aCol','aUv','aSem'])if(g.attributes[k])glassVertexBytes+=g.attributes[k].array.byteLength;
    if(g.index)glassIndexBytes+=g.index.array.byteLength;
  }
  return {
    legacyManualUv,
    programs:info.programs?.length??0,
    drawCalls:info.render.calls,
    triangles:info.render.triangles,
    geometries:info.memory.geometries,
    textures:info.memory.textures,
    manualVertexBytes:baked?.vertexBytes??0,
    manualIndexBytes:baked?.indexBytes??0,
    glassPaneCount:lastGlassStats.paneCount,
    glassTriangleCount:lastGlassStats.triangleCount,
    glassVertexBytes,
    glassIndexBytes,
    glassMaterialCount:1,
    glassIntersections:lastGlassStats.intersections,
    totalChildren:baked?.totalChildren??0,
  };
}
const cpToggle=$('cp-toggle'),cpAdjust=$('cp-adjust');
let experimentalPath=false;
on(cpToggle,'click',()=>{
  stroke.cancel();
  experimentalPath=!experimentalPath;
  cpToggle.setAttribute('aria-pressed',String(experimentalPath));
  cpToggle.textContent=experimentalPath?'B · 控制点实验':'A · 原连绘';
  cpAdjust.hidden=!experimentalPath;
  tell(experimentalPath?'实验 · 画直线或单折墙，可先调整控制点':'已切回原连绘');
  draw();
});
on(cpAdjust,'click',()=>{
  stroke.cancel();
  cpAdjust.setAttribute('aria-pressed',String(cpAdjust.getAttribute('aria-pressed')!=='true'));
});
const directAdjust=$('direct-adjust');
on(directAdjust,'click',()=>{
  stroke.cancel();
  directAdjust.setAttribute('aria-pressed',String(directAdjust.getAttribute('aria-pressed')!=='true'));
});
on($('legacy-point-place'),'change',()=>{
  stroke.cancel();
  if(placementRingPinned){placementRingPinned=false;clearPlacement();}
  updateToolUi();
  draw();
});
function floorSupport(spec,host){
  const [x,z]=spec.origin,w=spec.widthM/2,d=spec.depthM/2;
  const co=Math.cos(spec.yawRad??0),si=Math.sin(spec.yawRad??0);
  if(Math.abs(x)+Math.abs(co)*w+Math.abs(si)*d>5.00001||Math.abs(z)+Math.abs(si)*w+Math.abs(co)*d>5.00001)return false;
  if(host.kind==='platform')return true;
  const down=new T.Vector3(0,-1,0);
  const supportRay=new T.Raycaster(new T.Vector3(),down,0,.005);
  // Keep an elevated rectangle on the same actual horizontal baked face
  // owner. Tiny insets avoid testing precisely on an adjacent triangle edge.
  const sx=w-.00001,sz=d-.00001;
  for(const [dx,dz] of [[-sx,-sz],[sx,-sz],[-sx,sz],[sx,sz],[0,0]]){
    supportRay.ray.origin.set(x+co*dx+si*dz,host.topY+.002,z-si*dx+co*dz);
    if(!sameSurface(surfaceFromHit(supportRay.intersectObject(manual,false)[0]),host))return false;
  }
  return true;
}
let lastRatPlacementRevision=-1;
function confirmRatPlacement(record,committedHead) {
  // The only callers already hold a real creation receipt from the port.
  // A monotonic watermark suppresses repeats without a parallel history.
  const isCurrent=()=>!closed&&!document.hidden&&typeof committedHead==='symbol'&&
    board.revision===record.version&&board.historyHead===committedHead&&board.get(record.id)===record;
  if(record.version<=lastRatPlacementRevision||!isCurrent())return;
  lastRatPlacementRevision=record.version;
  ratView.confirm(isCurrent);
}
const stroke=bindStrokeInput({
  on,canvas,camera,controls,board,marker,markerOutline,previewGood,previewBad,hit,surfaceFromHit,
  mouseOnCanvas,rayAt,ray,clearPlacement,draw,tell,sound,legacyUV:()=>legacyManualUv,bakeParts:bakeCreativeParts,
  controlSettings:()=>{
    const direct=mouseDrawTool();
    return {direct,experimental:!['twig','room'].includes(direct)&&(!!direct||experimentalPath),adjust:!['twig','room'].includes(direct)&&(direct?directAdjust:cpAdjust).getAttribute('aria-pressed')==='true'};
  },
  readBake:()=>baked,floorSupport,
  controlUI:{handles:[...$('cp-handles').children],actions:$('cp-draft'),
    commit:$('cp-commit'),cancel:$('cp-cancel'),straighten:$('cp-straighten'),
    height:$('direct-height'),readout:$('direct-measure'),leaders:$('draft-leaders')},
  enabled:event=>!cameraMode&&(isBrush()||pathMode||!!mouseDrawTool()&&(!event||event.pointerType==='mouse')),
  ready:()=>firstPerson.canEdit()&&!closed&&placing&&!rotationOpen&&!resizing&&!move.enabled&&
    (!mouseDrawTool()||!$('menu').open&&!$('advanced').open&&!$('building-panel').open)&&
    board.revision===revision&&board.historyHead===head&&manual.geometry===baked.geometry,
  options:()=>{
    const mode=mouseDrawTool();
    const prefix=({wall:'墙',floor:'地板',twig:'枝栏',room:'小屋'})[mode]??'连绘';
    return {idPrefix:board.hostScope+'/'+prefix+' '+(board.revision+1),role:blueprintRole,construction:blueprintConstruction,
      height:mode?blueprintDims.height:$('path-height').valueAsNumber,
      depthM:mode?blueprintDims.depthM:$('path-depth').valueAsNumber,
      grainAxis:blueprintRole==='wood'?grainForTool(mode==='floor'?'slab':mode==='twig'?'twig-row':'wall',blueprintConstruction):undefined,
      color:blueprintColor??finishes.get(blueprintRole)[1],surfaceFinish:blueprintSurfaceFinish??undefined};
  },
  publish(records,next,direct,sizes){
    const committedHead=board.historyHead;
    if(direct){
      blueprintDims={...blueprintDims,height:sizes.height,depthM:sizes.depthM};
      directAdjust.setAttribute('aria-pressed','false');
    }
    const last=records.at(-1);
    // Release already ended the captured stroke; keep the draw tool armed
    // so the next press can begin an independent stroke without another click.
    selected=last.id;
    refresh(null,next);
    sound.afterPlacement(last,materialSound);
    confirmRatPlacement(last,committedHead);
    if(direct==='room')tell('四面墙已建好 · 选墙开门窗，房屋菜单生成屋顶');
    else if(direct==='twig')tell('枝栏已建好 · '+records.length+' 根 · 一次撤销整笔');
    else if(direct)tell((direct==='wall'?'墙已建好':'地板已铺好')+' · 可继续拖画 · 一次撤销');
    else tell('已建造 '+records.length+' 段 · 可继续连绘 · 一次撤销整笔');
  }
});
const cpConfigInputs='#construction-select,#wall-wood-recipe,#path-height,#path-depth,#surface-finish-select,#surface-color-input';
function cancelAdjustedDraft(){
  if(stroke.read().phase==='draft')stroke.cancel('构法或尺寸已改变 · 已取消控制点草稿');
}
on(document,'input',event=>{
  if(event.target.matches?.(cpConfigInputs))cancelAdjustedDraft();
},true);
on(document,'change',event=>{
  if(event.target.matches?.(cpConfigInputs))cancelAdjustedDraft();
},true);
on($('finish'),'click',cancelAdjustedDraft,true);
export function getGesturePreview(){return stroke.read();}
on($('draw-path'),'click',()=>{
  firstPerson.enterEdit();
  const wasDrawing=pathMode;
  cancel();
  if(wasDrawing){draw();tell('已退出连绘');return;}
  pathMode=placing=true;
  blueprint=catalog.find(item=>item.id==='wall');
  blueprintDims=dimsFrom(blueprint);
  blueprintRole=blueprint.role;
  blueprintConstruction=defaultConstruction('wall',blueprintRole);
  blueprintConstructionExplicit=false;
  blueprintAngle=blueprintTilt=0;
  blueprintSurfaceFinish=blueprintColor=hover=null;
  outline.visible=false;
  canvas.style.cursor='crosshair';
  $('select-mode').setAttribute('aria-pressed','false');
  updateToolUi();draw();
  tell('按住拖出墙线 · WASD 同时移动视角 · 松开建造 · Esc 取消');
});
// Hiding the rotation panel exposes canvas under a stationary cursor. That
// DOM-induced pointerenter is not an intent to move the world anchor.
on(document,'pointermove',e=>{if(e.pointerType!=='touch')lastScreenPointer={x:e.clientX,y:e.clientY};},true);
on(document,'pointerdown',e=>{if(e.pointerType!=='touch')lastScreenPointer={x:e.clientX,y:e.clientY};},true);
// A touch release can reveal a different button under the finger before
// Chromium delivers its compatibility click. Keep that click with its owner.
// A new physical press always starts a new interaction, including rapid taps.
let pressedTool=null;
on(window,'pointerdown',e=>{
  if(e.isPrimary)pressedTool=e.target.closest?.('#handles button,#touch-actions button,#tools button,#rotation-panel button');
},true);
on(window,'pointercancel',e=>{if(e.isPrimary)pressedTool=null;},true);
on(window,'click',e=>{
  if(!e.isTrusted||(!e.pointerType&&e.detail===0))return;
  const owner=pressedTool;pressedTool=null;
  if(owner&&!owner.contains(e.target)){
    e.preventDefault();e.stopImmediatePropagation();
  }
},true);
// UI-01~04: click-through guard prevents toolbar/handle pointer events from leaking into canvas placement/selection.
for(const overlayId of ['tools','selected-rotation-tools','ghost-tools','touch-actions']){
  const el=$(overlayId);if(!el)continue;
  on(el,'pointerdown',e=>{if(e.target!==el){pointer=null;overlayExitGuard={x:e.clientX,y:e.clientY};e.stopPropagation();}});
  on(el,'pointerup',e=>{if(e.target!==el){pointer=null;overlayExitGuard={x:e.clientX,y:e.clientY};e.stopPropagation();}});
}
on(canvas,'pointerenter',e=>{if(e.pointerType==='touch'||cameraMode||directRotation||directSize||sizePanelState||adoptedSuggestion||overlayPointer(e))return;updateHover(e);if(placing){refreshPlacement();draw();}});
on(canvas,'pointerdown',e=>{
  overlayExitGuard=null;
  if(cameraMode||selectedGesture||directRotation||directSize||sizePanelState){pointer=null;return;}
  if(adoptedSuggestion){releaseSuggestion();updateHover(e);refreshPlacement();draw();if(e.pointerType!=='touch'){pointer=null;return;}}
  if(placing&&e.pointerType==='touch'){e.preventDefault();e.stopImmediatePropagation();if(touchId!==null)return;placementRingPinned=false;touchPlacement=true;touchId=e.pointerId;controls.enabled=false;canvas.setPointerCapture(e.pointerId);updateHover(e);updateToolUi();refreshPlacement();draw();return;}
  updateHover(e);
  pointer=(e.button===0 || !placing&&e.button===2) && e.isPrimary?{id:e.pointerId,x:e.clientX,y:e.clientY,button:e.button,revision}:null;
},true);
on(canvas,'pointermove',e=>{
  if(cameraMode||selectedGesture||directRotation||directSize||sizePanelState||adoptedSuggestion||e.pointerType!=='touch'&&(overlayPointer(e)||towardGhostTools(e)))return;
  if(placing&&e.pointerType==='touch'){e.preventDefault();e.stopImmediatePropagation();if(touchId===e.pointerId){updateHover(e);refreshPlacement();draw();}return;}
  updateHover(e);lastGhostMotion=performance.now();
  if (pointer && Math.hypot(e.clientX-pointer.x,e.clientY-pointer.y)>4) pointer=null;
  if(!placing)return;
  if(e.buttons){if(!placementRingPinned)clearPlacement();draw();return;}
  refreshPlacement();draw();
},true);
// A mouse may enter the confirm button after a touch preview. Keep its anchor.
on(canvas,'pointerleave',e=>{if(!placing||pathMode||mouseDrawTool()||cameraMode||rotationOpen||directRotation||directSize||sizePanelState||adoptedSuggestion||placementRingPinned||e.relatedTarget?.closest?.('#ghost-tools,#suggest-mode,#touch-actions'))return;if(placing&&touchPlacement&&e.pointerType==='touch')return;hover=null;clearPlacement();draw();});
on(canvas,'pointercancel',e=>{if(cameraMode)return;if(placing&&touchPlacement&&e.pointerType==='touch'){touchId=null;controls.enabled=true;}hover=null;pointer=null;clearPlacement();draw();});
on(canvas,'contextmenu',e=>e.preventDefault());
function commitPlacement(next){
  if(cameraMode||directRotation||directSize||sizePanelState||!next?.valid||revision!==board.revision||head!==board.historyHead||next.revision!==board.revision||constructionOf(next.part)!==blueprintConstruction){tell('红色预览不可放置；请点真实水平顶面。',true);draw();return;}
  const verified=anchoredSupport(next);
  if(!verified.valid||!sameSurface(next.support,verified.support)){renderPlacement({...next,valid:false,reason:'原顶面已被遮挡或改变，请重新瞄准'});draw();return;}
  try{
    if(rotationOpen)closeRotation(true);
    finishAppearance();
    validateCreativeCandidate(next.part,baked);
    const r=createPartWithOptionalDefaults(board,next.spec,{expectedRevision:next.revision});selected=r.id;
    const committedHead=board.historyHead;
    placementRingPinned=false;clearPlacement();refresh(r.id);sound.afterPlacement(r,materialSound);
    confirmRatPlacement(r,committedHead);
    hover=null;lastPlacement=null;directReset=null;tiltReset=null;sizeReset=null;suggestion=null;adoptedSuggestion=null;updateToolUi();
    draw();tell(blueprint.label+(touchPlacement?'已建造 · 触摸地面或构件顶面预览下一块':'已放置 · 继续移动预览下一块，Esc 退出'));
  }catch{placementRingPinned=false;clearPlacement();refreshPlacement();draw();tell('无法放置；请检查当前构件。',true);}
}

const buttonActions=new Map([
    [$('confirm-placement'),()=>{
      if(placing&&(touchPlacement||adoptedSuggestion||placementRingPinned)&&touchId===null)commitPlacement(placement);
    }],
    [$('cancel-placement'),()=>{cancel();tell('已取消');draw();}],
    [$('rotation-apply'),()=>{if(rotationOpen){closeRotation(true);draw();}}],
    [$('rotation-cancel'),()=>{if(rotationOpen){closeRotation(false);draw();tell('已取消旋转');}}],
    [$('move-selected'),()=>{finishAppearance();move.toggle();}],
    [$('selected-move'),()=>{finishAppearance();move.toggle();}],
    [$('remove-selected'),removeSelected],
    [$('undo'),undo],
    [$('selected-remove'),removeSelected],
    [$('camera-tool'),toggleCameraMode]
  ]);
on($('sound'),'click',sound.toggle);
on($('material-sound'),'click',()=>{
  materialSound=!materialSound;
  $('material-sound').textContent=materialSound?'材质声音：开':'材质声音：关';
  $('material-sound').setAttribute('aria-pressed',String(materialSound));
});
on($('catalog'),'click',sound.activate,true);
on($('confirm-placement'),'pointerdown',sound.activate,true);
on(canvas,'pointerdown',e=>{if(placing&&e.pointerType!=='touch')sound.activate(e);},true);
on(canvas,'pointerup',e=>{
  if(cameraMode){pointer=null;return;}
  if(placing&&e.pointerType==='touch'){e.preventDefault();e.stopImmediatePropagation();if(touchId===e.pointerId){touchId=null;controls.enabled=true;updateHover(e);refreshPlacement();draw();}return;}
  const down=pointer;
  pointer=null; updateHover(e);
  const click=!overlayPointer(e)&&down&&down.id===e.pointerId&&down.revision===board.revision&&down.button===e.button&&
    Math.hypot(e.clientX-down.x,e.clientY-down.y)<=4&&mouseOnCanvas(e);
  if(!click){if(placing){refreshPlacement();draw();}return;}
  if(placing){
    commitPlacement(placementRingPinned?placement:showPlacement(e));
    return;
  }
  if(rotationOpen)closeRotation(false);
  const h=hit(e);
  if(h?.object===manual){
    move.cancel();
    selected=baked.memberAt(h);sync();tell('已选中'+selected.slice(board.hostScope.length+1));
  }else tell('点击手建构件选中，或先选下方建造工具');
},true);
on(window,'keydown',e=>{
  if (e.key==='Escape') { if(directSize){stopDirectSize(false);tell('已取消预览尺寸');return;} if(sizePanelState){closeSizePanel(false);tell('已取消精确尺寸');return;} if(directRotation){stopDirectRotation(false);tell('已取消预览旋转');return;} if(adoptedSuggestion){cancelSuggestion();return;} if(rotationOpen){closeRotation(false);tell('已取消旋转');draw();return;} cancel(); sync(); tell('已取消'); return; }
  if (e.target.matches('input,select,textarea') || e.target.isContentEditable || e.repeat) return;
  if (e.code==='KeyP'&&e.shiftKey&&!e.ctrlKey&&!e.metaKey&&!e.altKey) {
    e.preventDefault();
    quality.value=quality.value==='smooth'?'clear':'smooth';
    changeRenderQuality();
    return;
  }
  if ((e.ctrlKey||e.metaKey) && !e.shiftKey && e.key.toLowerCase()==='z') {e.preventDefault();undo();return;}
  if (!shouldIgnoreDeleteKey(e)) {e.preventDefault();removeSelected();}
});
on(quality,'change',changeRenderQuality);
on(window,'blur',()=>{ratView.resetMotion(); cancel(); tell(''); draw();});
on(document,'visibilitychange',()=>{if(document.hidden)ratView.resetMotion();});
function navigationAvailable(){
  return !closed&&!resizing&&!rotationOpen&&!selectedGesture&&
    !directRotation&&!directSize&&!sizePanelState&&touchId===null&&!move.enabled&&
    !adoptedSuggestion&&!$('menu').open&&!$('advanced').open&&!$('building-panel').open;
}
let walkSource=null,walkingWorld=null;
function getWalkWorld(){
 if(walkSource!==baked||!walkingWorld){
   walkingWorld=compileWalkWorld(baked,{floorY,extent:4.62});walkSource=baked;
 }
 return walkingWorld;
}
export function getWalkGeometryState(){const w=getWalkWorld();return {triangles:w.triangleCount,children:w.solids.length,convex:w.solids.every(x=>x.convex),body:RAT_WALK_BODY};}
const firstPerson=bindFirstPerson({
  on,canvas,camera,controls,floorY,extent:4.62,canNavigate:navigationAvailable,getWalkWorld,
  bindAction:(button,run)=>buttonActions.set(button,run),
  ui:{toggle:$('view-mode'),tools:$('fps-tools'),edit:$('fps-edit'),lock:$('fps-lock'),hint:$('fps-hint'),walk:$('fps-walk'),eye:$('fps-eye'),walkStatus:$('walk-contact')},
  onReset(){cancel();},
  onTravel:ratView.travel,onRest:ratView.rest,
  onChange(reason,e,observing){
    if(reason==='abort'){stroke.cancel();pointer=null;draw();return;}
    pointer=null;
    if(observing){
      stroke.observe();
      draw();
    }else if(stroke.read().active && (reason==='resume'||reason==='walk')){
      stroke.pan(reason==='resume'?e:undefined,true);
      draw();
    }else{
      if(reason==='mode')rotationUi();
      if(reason==='resume'&&e)updateHover(e);
      if(placing&&!pathMode)refreshPlacement();
      draw();
    }
  }
});
bindButtonActions({
  on,signal:subscription.signal,board,
  readSource:()=>[revision,head,selected,placing,placement,adoptedSuggestion,cameraMode,
    rotationOpen,rotationKind,rotationDraft,blueprintAngle,blueprintTilt,sizePanelState],
  actions:buttonActions,
});
export function getFirstPersonState(){return firstPerson.state();}
export function getPlayerPose(){return firstPerson.playerPose();}
export function setLogSurfaceDiagnostic({smooth=smoothLogWalls,material=!!logSurfaceMaterial.value}={}){
  if(typeof smooth!=='boolean'||typeof material!=='boolean')throw TypeError('INVALID_LOG_SURFACE_DIAGNOSTIC');
  if(closed||placing||resizing||selectedGesture||move.preview||stroke.read().active||rotationOpen)
    throw Error('LOG_SURFACE_EDIT_ACTIVE');
  const next=smooth===smoothLogWalls?null:bakeParts(board.list().map(r=>r.part),{
    legacyManualUv,bevelMeters:creativeBevel,smoothWallLogs:smooth,handcraftA});
  smoothLogWalls=smooth;
  logSideNormals.value=Number(smooth);
  logSurfaceMaterial.value=Number(material);
  if(next)refresh(null,next);
  else draw();
  return {smooth,material};
}
export function setWoodlandHouseShadowDiagnostic(enabled){
  woodlandHouseShadow.setEnabled(enabled);
  draw();
}
export function getWoodlandHouseShadowDiagnostic(){return woodlandHouseShadow.info();}
on(canvas,'webglcontextrestored',()=>{woodlandHouseShadow.invalidate();draw();});
export function captureWalkFrame(){draw();return renderer.domElement.toDataURL('image/png');}
export function getRatMotionState(){return ratView.motionState();}
function viewChanged(){if(stroke.read().active)return;if(placing&&!cameraMode){refreshPlacement();}draw();}
controls.addEventListener('change',viewChanged);
const cameraKeyboard=bindCameraKeyboard({on,win:window,doc:document,camera,controls,
  pointerNavigation:e=>e.pointerType==='mouse'&&e.target===canvas&&
    (e.button===0||e.button===2)&&!resizing&&!move.enabled&&!rotationOpen,
  onPan:()=>{pointer=null;stroke.pan();},
  canNavigate:()=>!firstPerson.state().active&&navigationAvailable()
});
export function getCameraTarget(){return controls.target.toArray();}
// Window resize precedes the expensive WebGL resize/render in some mobile
// browsers; update screen layout immediately so no stale offscreen target.
on(window,'resize',()=>{selectedLayout=null;updateHandles();});
// A menu can close without a WebGL draw. Reflow now, before the mouse
// reaches a projected handle. Never move the hit target on canvas leave.
function layoutTools(){
  if(closed)return;
  const bottom=innerHeight-$('tools').getBoundingClientRect().top;
  document.body.style.setProperty('--dock',Math.ceil(bottom)+'px');
  updateHandles();updateGhostTools();renderSelectedRings();
}
const dockObserver=new ResizeObserver(layoutTools);
dockObserver.observe($('tools'));
for(const id of ['menu','advanced'])on($(id),'toggle',layoutTools);
const observer=new ResizeObserver(size);
observer.observe(canvas);
export function close() {
  if (closed) return;
  cameraKeyboard.close();firstPerson.reset();
  stroke.cancel();
  move.close();
  stopDirectSize(false);closeSizePanel(false);stopDirectRotation(false);closeRotation(false);finishAppearance();
  closed=true;
  sound.close();
  subscription.abort();clearTimeout(statusTimer);
  dockObserver.disconnect();observer.disconnect();
  controls.removeEventListener('change',viewChanged);
  controls.dispose();
  stopResize(false);
  city.dispose();
  platform.material=cityPlatformMaterial;
  woodSwatch.dispose();
  woodlandHouseShadow.dispose();
  clearPlacement();
  placementGuides.dispose();
  for (const obj of [platform,manual,outline,ghost,ghostOutline,markerOutline]) {
    obj.geometry.dispose();
    if (obj !== manual) obj.material.dispose(); // manual shares the city-owned static shader
  }
  syncGlassPaneGroup(glassGroup,null,creativeGlass);
  marker.geometry.dispose(); previewGood.dispose(); previewBad.dispose();creativeOpaque.dispose();creativeGlass.dispose();hiddenGlassSlot.dispose();clearEdges();edgeGeometry.dispose();edgeDark.dispose();edgeBright.dispose();appearanceMesh.geometry.dispose();
  light.shadow.dispose();
  ratView.dispose();
  renderer.dispose();
}
on(window,'pagehide',e=>{ratView.resetMotion();if (!e.persisted) close();});
export function getDistrictEnvironment(){return {type:city.group.name,seed,lighting:look,environment:city.light?city.info():null};}
export {board,baked,city,camera,manual,glassGroup,renderer,selected,platform,marker as placementGhost,creativeGlass,copyPartWithMaterialAnchor,restoreMaterialAnchorBatch};
loadDistrict('11','woodland-clearing');
cancel();
size();
view();
refresh();
// Start with the editable cottage and the real daylight/shadow receiver, not a screenshot.
const starterPrior=baked;
const starter=importBoardState(board,JSON.stringify(woodlandSample),{
  expectedRevision:board.revision,legacyManualUv,bevelMeters:creativeBevel,smoothWallLogs:smoothLogWalls,handcraftA,
  publish(next,district,selection){
    selected=null;initialHead=board.historyHead;attachSnapshot(next);
  }
});
if(starter.ok){starterPrior.geometry.dispose();changeLighting('neutral_clear_day');lighting.value='neutral_clear_day';controls.target.set(0,1.55,0);camera.position.set(4.6,3.65,5.3);controls.update();draw();}
else tell('示例加载失败，仍可自由建造。',true);

