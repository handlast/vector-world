// Generic segmented panel + optional infill. Not a role-specific constructor.
// Every child is a genuine rectangle prism through the existing canonical
// vector validator and city bakeSector. Board/source remain immutable.
import {derivePanelFamily,bakePanelFamily} from './material_panel_family.mjs';
import {bakeSector} from '../../web/tw-buildings/city/bake.mjs';
import {validateManualPartState} from '../../research/vw_636/manualPartTransaction.mjs';
import {deepFreezeClone} from '../../research/vw_633_635_r5/manualVectorPartPort.mjs';

const MAX_CHILDREN=4096,EPS=1e-9;
const finite=n=>typeof n==='number'&&Number.isFinite(n);
const rectangle=(x0,x1,y0,y1)=>[[x0,y0],[x1,y0],[x1,y1],[x0,y1]];
function object(v,allowed,label){
  if(!v||typeof v!=='object'||Array.isArray(v)||Object.keys(v).some(k=>!allowed.includes(k)))throw Error('INVALID_FRAME_'+label);
}
function finish(v,source,defaultDepth,label){
  object(v,['role','color','depthM'],label);
  const role=v.role??source.role,color=v.color??source.color,depthM=v.depthM??defaultDepth;
  const depth=source.z[1]-source.z[0];
  if(typeof role!=='string'||!role||!Number.isInteger(color)||color<0||color>0xffffff||!finite(depthM)||!(depthM>0&&depthM<=depth+EPS))throw Error('INVALID_FRAME_'+label);
  return {role,color,depthM:Math.min(depthM,depth)};
}
/**
 * Frame/cell geometry is independent of material:
 * rows/columns fit the real source rectangle exactly; optional gaps separate
 * cells. Four disjoint strips lie within each cell. Infill, if supplied, is
 * independently colored/role-tagged/thick, inset from the strips by clearance.
 * Local z is centered within source thickness; no volume overlap or overhang.
 * This supports open metal frames, glazing, wooden lattice, framed opaque
 * infill, etc. Does not imply transparency in production shader.
 */
export function deriveFramedPanelFamily(source,recipe,{maxChildren=512}={}){
  object(recipe,['columns','rows','frameWidthM','gapXM','gapYM','frame','infill','infillClearanceM'],'RECIPE');
  const {columns,rows,frameWidthM}=recipe;
  if(!Number.isInteger(maxChildren)||maxChildren<1||maxChildren>MAX_CHILDREN||!Number.isInteger(columns)||columns<1||!Number.isInteger(rows)||rows<1)throw Error('INVALID_FRAME_BUDGET');
  if(columns>maxChildren||rows>maxChildren||columns*rows*(recipe.infill==null?4:5)>maxChildren)throw Error('FRAME_CHILD_BUDGET_EXCEEDED');
  const gx=recipe.gapXM??0,gy=recipe.gapYM??0,clearance=recipe.infillClearanceM??0;
  if(!finite(frameWidthM)||!(frameWidthM>0)||![gx,gy,clearance].every(v=>finite(v)&&v>=0)||recipe.infill==null&&clearance!==0)throw Error('INVALID_FRAME_DIMENSIONS');
  // Reuse base module's actual rectangle boundaries and canonical validation.
  const initial=derivePanelFamily(source,{unitWidthM:'span',unitHeightM:'span',gapXM:0,gapYM:0,staggerFraction:0},{maxChildren:1});
  const src=initial.source,whole=initial.children[0];
  const width=whole.x1-whole.x0,height=whole.y1-whole.y0,depth=src.z[1]-src.z[0];
  const w=(width-(columns-1)*gx)/columns,h=(height-(rows-1)*gy)/rows;
  if(!(w>2*frameWidthM&&h>2*frameWidthM)||recipe.infill!=null&&(!(w>2*(frameWidthM+clearance))||!(h>2*(frameWidthM+clearance))))throw Error('FRAME_APERTURE_COLLAPSE');
  const frame=finish(recipe.frame??{},src,depth,'FRAME_FINISH');
  const infill=recipe.infill==null?null:finish(recipe.infill,src,depth,'INFILL_FINISH');
  const cells=derivePanelFamily(src,{unitWidthM:w,unitHeightM:h,gapXM:gx,gapYM:gy,staggerFraction:0},{maxChildren:Math.max(columns*rows,1)});
  if(cells.children.length!==columns*rows)throw Error('FRAME_CELL_COUNT_MISMATCH');
  const zCenter=(src.z[0]+src.z[1])/2,children=[];
  function emit(cell,fragment,bounds,surface){
    const [x0,x1,y0,y1]=bounds;
    if(!(x1-x0>EPS&&y1-y0>EPS))throw Error('FRAME_COMPONENT_COLLAPSE');
    const id=src.id+'/derived/framed/r'+cell.row+'c'+cell.col+'/'+fragment;
    const childMeta={...src.meta,widthM:x1-x0,height:y1-y0,depthM:surface.depthM,baseY:y0,yawRad:src.yaw,origin:[...src.origin]};
    if(surface.role!==src.role)delete childMeta.surfaceFinish;
    const part={...src,id,role:surface.role,color:surface.color,poly:rectangle(x0,x1,y0,y1),
      z:[zCenter-surface.depthM/2,zCenter+surface.depthM/2],
      meta:childMeta};
    const validated=validateManualPartState(part,{owner:'material_framed_component'});
    children.push({sourceId:src.id,childId:id,fragment,row:cell.row,col:cell.col,x0,x1,y0,y1,part:validated});
  }
  for(const c of cells.children){
    const {x0,x1,y0,y1}=c,m=frameWidthM,l=x0+m,r=x1-m,b=y0+m,t=y1-m;
    emit(c,'left',[x0,l,y0,y1],frame);emit(c,'right',[r,x1,y0,y1],frame);
    emit(c,'bottom',[l,r,y0,b],frame);emit(c,'top',[l,r,t,y1],frame);
    if(infill)emit(c,'infill',[l+clearance,r-clearance,b+clearance,t-clearance],infill);
  }
  return deepFreezeClone({sourceId:src.id,source:src,recipe:{columns,rows,frameWidthM,gapXM:gx,gapYM:gy,frame,infill,infillClearanceM:clearance},children,
    budget:{maxChildren,childCount:children.length,triangleCount:children.length*12}});
}
export function bakeFramedPanelFamily(source,recipe,options={}){
  const family=deriveFramedPanelFamily(source,recipe,options);
  const baked=bakeSector(family.children.map(c=>c.part),{owner:'creative_framed_panel'});
  const map=new Map(family.children.map(c=>[c.childId,c]));
  if(baked.geometry.index.count!==family.budget.triangleCount*3){baked.geometry.dispose();throw Error('FRAME_TRIANGLE_MISMATCH');}
  function memberAt(hit){const child=map.get(baked.memberAt(hit));return child?{sourceId:family.sourceId,childId:child.childId,row:child.row,col:child.col,fragment:child.fragment}:null;}
  return {family,baked,geometry:baked.geometry,memberAt};
}
// Optional presets are only parameters. Any canonical role can use any
// recipe. A metal/wood/glass selection does NOT automatically pick shape.
export const MATERIAL_CONSTRUCTION_PRESETS=deepFreezeClone({
  slats:{kind:'panel',recipe:{unitWidthM:.14,unitHeightM:'span',gapXM:.16,gapYM:0,staggerFraction:0}},
  runningBond:{kind:'panel',recipe:{unitWidthM:.45,unitHeightM:.22,gapXM:.025,gapYM:.02,staggerFraction:.5}},
  precast:{kind:'panel',recipe:{unitWidthM:1.1,unitHeightM:.8,gapXM:.025,gapYM:.02,staggerFraction:0}},
  solid:{kind:'panel',recipe:{unitWidthM:'span',unitHeightM:'span',gapXM:0,gapYM:0,staggerFraction:0}},
  thinRibs:{kind:'panel',recipe:{unitWidthM:.07,unitHeightM:'span',gapXM:.2,gapYM:0,staggerFraction:0}},
  openFrame:{kind:'frame',recipe:{columns:4,rows:2,frameWidthM:.05,frame:{},infill:null}},
  glazedFrame:{kind:'frame',recipe:{columns:4,rows:2,frameWidthM:.055,frame:{role:'metal',color:0x535c61},infill:{role:'glass',color:0x90bfd2,depthM:.025},infillClearanceM:.006}},
});
export function bakeMaterialConstruction(source,config,options={}){
  object(config,['kind','recipe'],'CONSTRUCTION_CONFIG');
  if(config.kind==='panel')return bakePanelFamily(source,config.recipe,options);
  if(config.kind==='frame')return bakeFramedPanelFamily(source,config.recipe,options);
  throw Error('UNKNOWN_MATERIAL_CONSTRUCTION_KIND');
}
