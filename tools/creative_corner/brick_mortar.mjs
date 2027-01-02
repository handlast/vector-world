// One canonical running-bond wall -> original true bricks + recessed real
// mortar joints. Not a flat replacement panel, texture, or second ledger.
// The horizontal beds and vertical heads partition exactly the complement of
// the actual authored brick rectangles, prior to genuine opening subtraction.
import {validateManualPartState} from '../../research/vw_636/manualPartTransaction.mjs';
import {derivePanelFamily} from './material_panel_family.mjs';
import {defaultSurfaceFinish} from '../../web/tw-buildings/city/material_local.mjs';
const EPS=1e-7;
const blend=c=>[16,8,0].reduce((a,s,i)=>a|(Math.round(((c>>s)&255)*.18+[149,139,122][i]*.82)<<s),0);
export function deriveBrickMortar(source,bricks,{maxChildren=256}={}){
 if(source.role!=='tile'||source.meta?.construction!=='runningBond')throw Error('MORTAR_REQUIRES_RUNNING_BOND_TILE');
 if(!Array.isArray(bricks)||!bricks.length||!Number.isSafeInteger(maxChildren)||maxChildren<1||maxChildren>256)throw Error('MORTAR_INVALID_BUDGET');
 const [x0,y0]=source.poly[0],[x1,y1]=source.poly[2],depth=source.z[1]-source.z[0];
 // True recessed grout on both faces; retain positive depth even for thin walls.
 const recess=Math.min(.008,depth*.13),z=[source.z[0]+recess,source.z[1]-recess];
 const rows=new Map();
 for(const c of bricks){
  if(c.sourceId!==source.id||!Number.isSafeInteger(c.row)||![c.x0,c.x1,c.y0,c.y1].every(Number.isFinite)||c.x0<x0-EPS||c.x1>x1+EPS||c.y0<y0-EPS||c.y1>y1+EPS)throw Error('MORTAR_INVALID_BRICK');
  if(!rows.has(c.row))rows.set(c.row,[]);
  rows.get(c.row).push(c);
 }
 const out=[];
 function add(name,xa,xb,ya,yb){
  if(xb-xa<=EPS||yb-ya<=EPS)return;
  if(out.length+bricks.length>=maxChildren)throw Error('CREATIVE_PARENT_CHILD_BUDGET');
  const id=source.id+'/derived/mortar/'+name,poly=[[xa,ya],[xb,ya],[xb,yb],[xa,yb]];
  const part=validateManualPartState({...source,id,role:'concrete',color:blend(source.color),poly,z,
   meta:{...source.meta,construction:'solid',isSubpart:true,sourceId:source.id,materialChildId:id,
    surfaceFinish:defaultSurfaceFinish('concrete'),widthM:xb-xa,height:yb-ya,depthM:z[1]-z[0],baseY:ya,uvAnchorMode:'local',
    uvFrameSource:{poly:source.poly,z:source.z,origin:source.origin,yaw:source.yaw,meta:{widthM:x1-x0}}}},
   {owner:'creative_mortar_joint'});
  out.push({sourceId:source.id,childId:id,part,masonryMortar:true});
 }
 let prev=y0;
 for(const [row,cells] of [...rows.entries()].sort((a,b)=>a[0]-b[0])){
  cells.sort((a,b)=>a.x0-b.x0);
  const ya=cells[0].y0,yb=cells[0].y1;
  if(ya<prev-EPS||cells.some(c=>Math.abs(c.y0-ya)>EPS||Math.abs(c.y1-yb)>EPS))throw Error('MORTAR_INVALID_ROW');
  add('bed_'+row,x0,x1,prev,ya);
  let edge=x0;
  for(const c of cells){
   if(c.x0<edge-EPS)throw Error('MORTAR_OVERLAPPING_BRICKS');
   add('head_'+row+'_'+c.col,edge,c.x0,ya,yb);
   edge=c.x1;
  }
  add('end_'+row,edge,x1,ya,yb);prev=yb;
 }
 add('bed_top',x0,x1,prev,y1);
 return out;
}

// Maintain a hard cap. Very large existing wall records can be recompiled
// with larger courses rather than silently dropping mortar. Normal-scale
// walls use exactly the existing unit pitch and child identity.
export function deriveBondWithMortar(source,recipe,{maxChildren=256,finish=parts=>parts}={}){
 for(const scale of [1,1.25,1.5,2,2.5,3,4]){
  try{
   const f=derivePanelFamily(source,{...recipe,unitWidthM:recipe.unitWidthM*scale,unitHeightM:recipe.unitHeightM*scale},{maxChildren});
   const mortar=deriveBrickMortar(source,f.children,{maxChildren});
   return finish([...f.children.map(c=>({...c,masonryBrick:true,...(scale>1?{masonryCoarse:scale}:{})})),...mortar.map(c=>({...c,...(scale>1?{masonryCoarse:scale}:{})}))]);
  }catch(e){if(!/^(?:PANEL_CHILD_BUDGET_EXCEEDED|CREATIVE_PARENT_CHILD_BUDGET)$/.test(e.message))throw e;}
 }
 throw Error('CREATIVE_PARENT_CHILD_BUDGET');
}
