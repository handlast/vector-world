import {deriveDeskBook} from './desk_book.mjs';
import {deriveFurnitureTable,isFurnitureRecipe} from './furniture_table.mjs';
import {deriveFloorWithShaft} from './floor_shaft.mjs';
import {deriveFittedFloor} from './floor_door_fit.mjs';
import {validateWindowCraftClearance} from './window_craft.mjs';
import {deriveCeiling,validateCeilingClearance} from './ceiling.mjs';
import {deriveStair,validateStairGroups} from './direct_stair.mjs';
import {deriveRoundFloor} from './round_floor.mjs';
import {hasSharedDoor,validateSharedOpeningGroups} from './round_aperture.mjs';
// Editor-only derivative of one canonical source record. No additional ledger
// or production collision changes. Parent identity remains the selectable item.
import {deriveStoneFloor} from './floor_stone.mjs';
import {deriveStoneWall} from './stone_wall.mjs';
import {compileWalkWorld} from './walk_collision.mjs';
import {deriveBondWithMortar} from './brick_mortar.mjs';
import {derivePanelFamily} from './material_panel_family.mjs';
import {deriveFramedPanelFamily,MATERIAL_CONSTRUCTION_PRESETS as P} from './framed_panel_family.mjs';
import {applyRealBevelToCreativeBake} from './bevel_real_geometry.mjs';
import {craftDecorativeChildren} from './handcraft_geometry.mjs';
import {appendExposedRafters,validateExposedRafters,hasTimberRoofRecipe,assertRafterRecipe} from './eave_timber.mjs';
import {timberRoofFinish,timberRoofReserve} from './timber_roof_finish.mjs';
import {manualTiltFrame} from './manual_tilt.mjs';
import {validateManualPartState} from '../../research/vw_636/manualPartTransaction.mjs';
import {deriveSolidWallWithOpenings,clipDerivedChildrenToOpenings,validateOpeningsForPart} from './wall_openings.mjs';
import {deriveCeramicFloor} from './floor_ceramic.mjs';
import {deriveFloorPlanks} from './floor_planks.mjs';
import {deriveLogWall} from './log_wall.mjs';
import {applyRoofClayFinish} from './roof_clay_finish.mjs';
import {deriveRoofParts,planShedTimberClosure} from './roof_generator.mjs';
import {bakeSector} from '../../web/tw-buildings/city/bake.mjs';

export const CONSTRUCTION_LABELS=Object.freeze({solid:'实体／整板',woodTable:'小木桌',woodStool:'矮木凳',deskBook:'桌上小书',stair:'直楼梯',ceiling:'室内吊顶',roundFloor:'室内贴合厚地板',floorPlanks:'错缝木地板',ceramicFloor:'错缝陶砖地板',stoneFloor:'天然石板铺地',rawLog:'天然圆木',logWall:'天然横木墙',roof:'可编辑屋顶',slats:'木条／竖栏',runningBond:'错缝砌块',stoneWall:'天然粗凿石墙',precast:'预制板',thinRibs:'薄肋条',openFrame:'透空框架',glazedFrame:'边框＋面板'});
export const MAX_CREATIVE_BEVEL_METERS=.02;
export const MAX_PARENT_CHILDREN=256,MAX_BOARD_CHILDREN=1024;
export function constructionOf(part){const id=part.meta?.construction??(part.meta?.roof?'roof':'solid');if(!Object.hasOwn(CONSTRUCTION_LABELS,id))throw Error('UNKNOWN_CONSTRUCTION');return id;}
export function defaultConstruction(tool,role){
  if(tool==='desk-book'&&role==='wood')return 'deskBook';
  if(tool==='wood-stool'&&role==='wood')return 'woodStool';
  if(tool==='wood-table'&&role==='wood')return 'woodTable';
  if((tool==='raw-log'||tool==='twig-row')&&role==='wood')return 'rawLog';
  if(tool==='slab'&&role==='wood')return 'floorPlanks';
  if(tool==='slab'&&role==='tile')return 'ceramicFloor';
  if(tool==='slab'&&role==='stone')return 'stoneFloor';
  if(tool!=='wall')return 'solid';
  return ({wood:'slats',tile:'runningBond',stone:'stoneWall',concrete:'precast',metal:'openFrame',glass:'glazedFrame'})[role]??'solid';
}
function configFor(part,id){
  if(id==='openFrame'||id==='glazedFrame'){
    const w=part.meta.widthM,h=part.meta.height,d=part.z[1]-part.z[0],columns=Math.max(1,Math.min(4,Math.round(w/.65))),rows=Math.max(1,Math.min(3,Math.round(h/.75)));
    const cell=Math.min(w/columns,h/rows),frameWidthM=Math.min(.055,cell*.19);
    const frame=id==='glazedFrame'?{role:'metal',color:0x535c61,depthM:d}:{depthM:Math.min(d,.08)};
    const infill=id==='glazedFrame'?{role:part.role,color:part.color,depthM:Math.min(.025,d*.45)}:null;
    return {kind:'frame',recipe:{columns,rows,frameWidthM,frame,infill,infillClearanceM:infill?Math.min(.006,cell*.03):0}};
  }
  return P[id];
}
// Existing family modules work on upright rectangles. For non-upright source
// local XY, derive in its true rectangular basis, then map each real child
// polygon back into source-local XY. Z/yaw/origin are unchanged. All children
// independently validated/rebaked, never an object transform.
export function deriveCreativeParts(part,{roofReserve=0,contextParts=[],shedClosure=undefined}={}){
  const id=constructionOf(part);
  if(part.meta?.surfaceFinish==='fieldstone'&&(part.role!=='stone'||id!=='stoneWall'))throw Error('FIELDSTONE_REQUIRES_STONE_WALL');
  assertRafterRecipe(part);
  const hasOpenings=Array.isArray(part.meta?.openings)&&part.meta.openings.length>0;
  if(id==='roof'||part.meta?.roof){
    if(id!=='roof'||hasOpenings)throw Error('ROOF_RECIPE_CONFLICT');
    return deriveRoofParts(part,{maxChildren:MAX_PARENT_CHILDREN-roofReserve,contextParts,shedClosure});
  }
  if(part.meta?.floorFit)return deriveFittedFloor(part,{maxChildren:MAX_PARENT_CHILDREN});
  if(id==='deskBook')return deriveDeskBook(part);
  if(isFurnitureRecipe(id))return deriveFurnitureTable(part);
  if(id==='stair')return deriveStair(part);
  if(id==='ceiling')return deriveCeiling(part);
  if(id==='roundFloor')return deriveRoundFloor(part);
  if(id==='stoneFloor')return deriveStoneFloor(part,{maxChildren:MAX_PARENT_CHILDREN});
  if(id==='ceramicFloor')return deriveCeramicFloor(part,{maxChildren:MAX_PARENT_CHILDREN});
  if(part.meta?.floorShaft)return deriveFloorWithShaft(part,{maxChildren:MAX_PARENT_CHILDREN});
  if(id==='floorPlanks')return deriveFloorPlanks(part,{maxChildren:MAX_PARENT_CHILDREN});
  if(id==='stoneWall')return deriveStoneWall(part,{maxChildren:MAX_PARENT_CHILDREN});
  if(id==='logWall')return deriveLogWall(part,{maxChildren:MAX_PARENT_CHILDREN});
  if(id==='rawLog'){
    if(hasOpenings)throw Error('RAWLOG_OPENING_UNSUPPORTED');
    return [{sourceId:part.id,childId:part.id,part}];
  }
  if(id==='solid')return hasOpenings?deriveSolidWallWithOpenings(part,{maxChildren:MAX_PARENT_CHILDREN}):[{sourceId:part.id,childId:part.id,part}];
  const frame=manualTiltFrame(part),w=frame.dimensions.widthM,h=frame.dimensions.height;
  const [a,b,,d]=part.poly,u=[(b[0]-a[0])/w,(b[1]-a[1])/w],v=[(d[0]-a[0])/h,(d[1]-a[1])/h];
  const tilted=Math.abs(u[0]-1)>1e-10||Math.abs(u[1])>1e-10||Math.abs(v[0])>1e-10||Math.abs(v[1]-1)>1e-10;
  const src=tilted?{...part,poly:[[0,0],[w,0],[w,h],[0,h]],meta:{...part.meta,widthM:w,height:h,baseY:0}}:part;
  const config=configFor(part,id);
  if(!config)throw Error('UNKNOWN_CONSTRUCTION');
  const opts={maxChildren:MAX_PARENT_CHILDREN};
  function finalize(children){
    const mapped=children.map(c=>{
      if(!tilted)return c;
      const poly=c.part.poly.map(([x,y])=>[a[0]+x*u[0]+y*v[0],a[1]+x*u[1]+y*v[1]]);
      const next={...c.part,poly,meta:{...c.part.meta,baseY:poly[0][1],
        ...(c.masonryMortar?{uvFrameSource:{poly:part.poly,z:part.z,origin:part.origin,yaw:part.yaw,meta:{widthM:w}}}:{})}};
      return {...c,part:validateManualPartState(next,{owner:'creative_tilted_material_child'})};
    });
    return hasOpenings?clipDerivedChildrenToOpenings(part,mapped,{maxChildren:MAX_PARENT_CHILDREN}):mapped;
  }
  if(id==='runningBond'&&part.role==='tile')return deriveBondWithMortar(src,config.recipe,{...opts,finish:finalize});
  const family=config.kind==='frame'?deriveFramedPanelFamily(src,config.recipe,opts):derivePanelFamily(src,config.recipe,opts);
  return finalize(family.children);
}
/** Actual geometry and ownership map. Caller owns geometry disposal.
 * memberAt() returns authored parent ID; childAt() gives exact child and role.
 * Geometry groups cover every index (no gaps) and use 0=city opaque shader,
 * 1=creative-only glass alpha material. Only set groups if glass present, to
 * keep old single-material meshes exact for existing solid geometry.
 */
export function bakeCreativeParts(parts,{owner='corner',legacyManualUv=false,bevelMeters=0,keyColors=null,smoothWallLogs=true,handcraftA=false,contextParts=parts}={}){
  if(!Number.isFinite(bevelMeters)||bevelMeters<0||bevelMeters>MAX_CREATIVE_BEVEL_METERS)throw RangeError('INVALID_CREATIVE_BEVEL');
  if(parts.some(hasSharedDoor)){
    if(new Set(parts.map(p=>p.id)).size!==parts.length)throw Error('SHARED_DOOR_DUPLICATE_RECORD');
    // The real app deliberately concatenates prior context and current
    // candidate parts for roof derivation. Deduplicate in that established
    // order, then unconditionally let the actual baked parts override.
    const context=new Map(contextParts.map(p=>[p.id,p]));for(const p of parts)context.set(p.id,p);
    validateSharedOpeningGroups([...context.values()].map((part,i)=>({id:part.id,part,version:1,generation:i+1})));
  }
  if(parts.some(p=>p.meta?.stair)){const context=new Map(contextParts.map(p=>[p.id,p]));for(const p of parts)context.set(p.id,p);validateStairGroups([...context.values()].map(part=>({id:part.id,part})));}
  let children=[];const counts=new Map(),shedClosures=new Map();
  for(const part of parts){const shedClosure=part.meta?.roof?.style==='shed'?planShedTimberClosure(part,contextParts):undefined;if(shedClosure)shedClosures.set(part.id,{ok:shedClosure.ok,reason:shedClosure.reason});const c=deriveCreativeParts(part,{roofReserve:handcraftA?timberRoofReserve(part,contextParts,shedClosure):0,contextParts,shedClosure});if(children.length+c.length>MAX_BOARD_CHILDREN)throw Error('CREATIVE_BOARD_CHILD_BUDGET');counts.set(part.id,c.length);children.push(...c);}
  children=craftDecorativeChildren(children,handcraftA);
  if(handcraftA){children=timberRoofFinish(children,contextParts,MAX_BOARD_CHILDREN,MAX_PARENT_CHILDREN);children=appendExposedRafters(children,contextParts,MAX_BOARD_CHILDREN,MAX_PARENT_CHILDREN);counts.clear();for(const c of children)counts.set(c.sourceId,(counts.get(c.sourceId)??0)+1);}
  if(!handcraftA&&parts.some(hasTimberRoofRecipe))throw Error('RAFTERS_REQUIRES_TIMBER_CRAFT');
  const craftPlanes=children.some(c=>c.openingTrimPlane||c.stoneFacet)||handcraftA?new Map(children.filter(c=>c.openingTrimPlane||c.stoneFacet||(handcraftA&&c.craftPlane)).map(c=>[c.childId,c.openingTrimPlane??c.stoneFacet??c.craftPlane])):null;
  const baked=bakeSector(children.map(c=>c.part),{owner,legacyManualUv,keyColors,smoothWallLogs,craftPlanes}),lookup=new Map(children.map(c=>[c.childId,c]));
  const childAt=hit=>lookup.get(baked.memberAt(hit))??null;
  const memberAt=hit=>childAt(hit)?.sourceId??null;
  const hasGlass=children.some(c=>c.part.role==='glass');
  if(hasGlass){
    const g=baked.geometry;g.clearGroups();let start=0,last=-1;
    for(let t=0;t<g.drawRange.count/3;t++){
      const group=childAt({faceIndex:t})?.part.role==='glass'?1:0;
      if(group!==last){if(last!==-1)g.addGroup(start,t*3-start,last);start=t*3;last=group;}
    }
    if(last!==-1)g.addGroup(start,g.drawRange.count-start,last);
  }
  applyRoofClayFinish(baked,children);
  baked.geometry.setAttribute('color',baked.geometry.attributes.aCol);
  const result={...baked,memberAt,childAt,children,counts,shedClosures,hasGlass,totalChildren:children.length};
  const authored=new Set(parts.map(p=>p.id)),ceilings=parts.filter(p=>p.meta?.ceiling&&p.meta.ceiling.wallIds.every(id=>authored.has(id))).map(part=>({id:part.id,part}));
  const verifyCeilings=r=>{if(ceilings.length){try{validateCeilingClearance(ceilings,r);}catch(e){r.geometry.dispose();throw e;}}return r;};
  const verify=r=>{try{validateWindowCraftClearance(parts,r);validateExposedRafters(r);const fieldIds=new Set(r.children.filter(c=>c.stoneField).map(c=>c.childId));if(fieldIds.size&&compileWalkWorld(r).solids.some(s=>fieldIds.has(s.id)&&!s.convex))throw Error('FIELDSTONE_ACTUAL_MESH_UNSAFE');}catch(e){r.geometry.dispose();throw e;}return verifyCeilings(r);};
  if(!bevelMeters||!children.length)return verify(result);
  try{
    const beveled=applyRealBevelToCreativeBake(result,{bevelMeters});
    const {attributes,index}=beveled.geometry;
    beveled.vertexBytes=['position','normal','aCol','aUv','aSem','aLogSurface'].reduce((bytes,key)=>bytes+(attributes[key]?.array.byteLength??0),0);
    beveled.indexBytes=index.array.byteLength;
    return verify(beveled);
  }finally{
    result.geometry.dispose();
  }
}
export function validateCreativeCandidate(part,currentBake){
  const count=deriveCreativeParts(part).length;
  if(currentBake&&currentBake.totalChildren-(currentBake.counts.get(part.id)??0)+count>MAX_BOARD_CHILDREN)throw Error('CREATIVE_BOARD_CHILD_BUDGET');
  return count;
}
