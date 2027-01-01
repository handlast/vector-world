// Material-driven geometry experiment: canonical source rectangle -> independently
// baked rectangular components. Pure derivative, not a transaction, collider, or LOD.
import {bakeSector} from '../../web/tw-buildings/city/bake.mjs';
import {validateManualPartState} from '../../research/vw_636/manualPartTransaction.mjs';
import {deepFreezeClone} from '../../research/vw_633_635_r5/manualVectorPartPort.mjs';

const MAX_CHILDREN=4096, EPS=1e-9;
const finite=v=>typeof v==='number'&&Number.isFinite(v);
const pair=v=>Array.isArray(v)&&v.length===2&&v.every(finite);
const equal=(a,b)=>Math.abs(a-b)<=EPS*Math.max(1,Math.abs(a),Math.abs(b));
const rectangle=(x0,x1,y0,y1)=>[[x0,y0],[x1,y0],[x1,y1],[x0,y1]];
function sourceRect(source){
  if(!source||typeof source.id!=='string'||!source.id||!Array.isArray(source.poly)||source.poly.length!==4||!source.poly.every(pair)||!pair(source.z)||!(source.z[1]>source.z[0]))throw Error('INVALID_PANEL_SOURCE');
  const [x0,y0]=source.poly[0],[x1,y1]=source.poly[2],shape=rectangle(x0,x1,y0,y1);
  if(!(x1>x0&&y1>y0)||!source.poly.every((p,i)=>p.every((v,k)=>equal(v,shape[i][k]))))throw Error('PANEL_REQUIRES_UPRIGHT_RECTANGLE');
  // Reuse actual source/geometry validation: rejects nonfinite world data,
  // unrecognized role, invalid volume and Float32 collapsed coordinates.
  const panel=validateManualPartState(source,{owner:'material_panel_source'});
  return {source:panel,x0,x1,y0,y1,width:x1-x0,height:y1-y0,depth:panel.z[1]-panel.z[0]};
}
function unit(value,extent,label){
  if(value==='span')return extent;
  if(!finite(value)||value<=0||value>500)throw Error('INVALID_PANEL_UNIT:'+label);
  return value;
}
function gap(value,label){
  if(!finite(value)||value<0||value>500)throw Error('INVALID_PANEL_GAP:'+label);
  return value;
}
function openingRect(value,r){
  if(value===undefined||value===null)return null;
  if(!value||!['x0','x1','y0','y1'].every(k=>finite(value[k]))||!(value.x1>value.x0&&value.y1>value.y0)||value.x0<r.x0||value.x1>r.x1||value.y0<r.y0||value.y1>r.y1)throw Error('INVALID_PANEL_OPENING');
  return {x0:value.x0,x1:value.x1,y0:value.y0,y1:value.y1};
}
// Subtract an optional genuine local rectangle from each unit (not a Boolean
// solids engine): left/right strips across full height; then bottom/top in
// intersecting width. Pieces are disjoint and boundary clipping deterministic.
function clipOpening(r,o){
  if(!o||o.x0>=r.x1||o.x1<=r.x0||o.y0>=r.y1||o.y1<=r.y0)return [{...r,fragment:'whole'}];
  const x0=Math.max(r.x0,o.x0),x1=Math.min(r.x1,o.x1),y0=Math.max(r.y0,o.y0),y1=Math.min(r.y1,o.y1);
  return [
    {...r,x1:x0,fragment:'left'}, {...r,x0:x1,fragment:'right'},
    {...r,x0,x1,y1:y0,fragment:'bottom'}, {...r,x0,x1,y0:y1,fragment:'top'}
  ].filter(k=>k.x1-k.x0>EPS&&k.y1-k.y0>EPS);
}
/**
 * Pure family derivation from a real upright canonical rectangle. World yaw
 * and arbitrary local bounds respected; material and thickness inherited.
 * Options are shape recipes, not implicit role rules:
 * - unitWidthM/HeightM: positive metres or 'span' (full panel dimension)
 * - gapXM/YM: nonnegative metre gaps
 * - staggerFraction: [0,1), alternating odd rows offset by fraction of x pitch
 * - opening: optional local rectangle fully contained within source bounds
 * All IDs are derived locally and stable for the same record/recipe. Budget
 * applies before child baking. No new identity authority or board writes.
 */
export function derivePanelFamily(source,recipe,{maxChildren=512}={}){
  if(!recipe||typeof recipe!=='object'||Array.isArray(recipe)||!Number.isInteger(maxChildren)||maxChildren<1||maxChildren>MAX_CHILDREN)throw Error('INVALID_PANEL_BUDGET');
  const allowed=['unitWidthM','unitHeightM','gapXM','gapYM','staggerFraction','opening'];
  if(Object.keys(recipe).some(k=>!allowed.includes(k)))throw Error('UNKNOWN_PANEL_RECIPE_FIELD');
  const r=sourceRect(source),w=unit(recipe.unitWidthM,r.width,'width'),h=unit(recipe.unitHeightM,r.height,'height');
  const gx=gap(recipe.gapXM??0,'x'),gy=gap(recipe.gapYM??0,'y'),stagger=recipe.staggerFraction??0;
  if(!finite(stagger)||stagger<0||stagger>=1)throw Error('INVALID_PANEL_STAGGER');
  const px=w+gx,py=h+gy,opening=openingRect(recipe.opening,r);
  if(!(px>0&&py>0&&finite(px)&&finite(py)))throw Error('INVALID_PANEL_PITCH');
  const rows=Math.ceil(r.height/py),cols=Math.ceil(r.width/px)+1;
  if(!Number.isSafeInteger(rows)||!Number.isSafeInteger(cols)||rows>maxChildren||cols>maxChildren+1||rows*cols>maxChildren*2+2)throw Error('PANEL_CHILD_BUDGET_EXCEEDED');
  const pieces=[];
  for(let row=0;row<rows;row++){
    const y0=r.y0+row*py,y1=Math.min(r.y1,y0+h);
    if(y1-y0<=EPS)continue;
    const shift=row%2?stagger*px:0;
    const count=Math.ceil((r.width+shift)/px);
    for(let col=0;col<count;col++){
      const rawX=r.x0-shift+col*px,x0=Math.max(r.x0,rawX),x1=Math.min(r.x1,rawX+w);
      if(x1-x0<=EPS)continue;
      for(const piece of clipOpening({x0,x1,y0,y1},opening)){
        if(pieces.length>=maxChildren)throw Error('PANEL_CHILD_BUDGET_EXCEEDED');
        pieces.push({...piece,row,col,leftClipped:x0>rawX+EPS,rightClipped:x1<rawX+w-EPS,topClipped:y1<y0+h-EPS});
      }
    }
  }
  // An empty result can be an intentionally empty permitted opening/large
  // gaps, but must not masquerade as valid visible/colliding geometry.
  if(!pieces.length)throw Error('EMPTY_PANEL_FAMILY');
  const children=pieces.map(p=>{
    const id=r.source.id+'/derived/panel/r'+p.row+'c'+p.col+'/'+p.fragment;
    const part={...r.source,id,poly:rectangle(p.x0,p.x1,p.y0,p.y1),z:[...r.source.z],
      meta:{...r.source.meta,widthM:p.x1-p.x0,height:p.y1-p.y0,depthM:r.depth,baseY:p.y0,yawRad:r.source.yaw,origin:[...r.source.origin]}};
    // Existing source validator also proves nondegenerate baked Float32 12
    // triangles; no silently collapsed sliver or invented min wall size.
    const child=validateManualPartState(part,{owner:'material_panel_child'});
    return {sourceId:r.source.id,childId:id,...p,part:child};
  });
  return deepFreezeClone({sourceId:r.source.id,source:r.source,recipe:{unitWidthM:w,unitHeightM:h,gapXM:gx,gapYM:gy,staggerFraction:stagger,opening},children,budget:{maxChildren,childCount:children.length,triangleCount:children.length*12}});
}

/** Actual existing city baker, not a fake render path. Caller owns geometry
 * disposal. Per triangle preserves true child ownership + parent source ID.
 */
export function bakePanelFamily(source,recipe,options={}){
  const family=derivePanelFamily(source,recipe,options);
  const baked=bakeSector(family.children.map(c=>c.part),{owner:'creative_material_panel'});
  const lookup=new Map(family.children.map(c=>[c.childId,c]));
  if(baked.geometry.index.count!==family.budget.triangleCount*3){baked.geometry.dispose();throw Error('PANEL_TRIANGLE_MISMATCH');}
  function memberAt(hit){
    const childId=baked.memberAt(hit),child=lookup.get(childId);
    return child?{sourceId:family.sourceId,childId,row:child.row,col:child.col,fragment:child.fragment}:null;
  }
  return {family,baked,geometry:baked.geometry,memberAt};
}
