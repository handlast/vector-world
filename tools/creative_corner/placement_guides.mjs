import {Box3,DynamicDrawUsage} from 'three';
import {manualTiltFrame} from './manual_tilt.mjs';
import {buildLocalGridLines,computeSurfaceBasis,createNonPickableGridVisual,GRID_VISUAL_LAYER} from './grid_host_adapter.mjs';

const STEP=.5;
const EXTENT=1.5;
const OFFSET=.003;
const UP=[0,1,0];
const EPS=1e-7;

// Derive display limits from the same platform or upright baked child as the
// app's placement hit. Tilted or beveled member tops have no rectangle here.
export function placementGuideFrame(platform,baked,support,bevelMeters){
  if(!support)return null;
  if(support.kind==='platform'){
    const {min,max}=new Box3().setFromObject(platform);
    return {origin:[(min.x+max.x)/2,support.topY,(min.z+max.z)/2],
      half:[(max.x-min.x)/2,(max.z-min.z)/2],...computeSurfaceBasis(UP)};
  }
  if(support.kind!=='member'||bevelMeters!==0)return null;
  const child=baked.children.find(c=>c.childId===support.childId&&c.sourceId===support.id);
  if(!child)return null;
  let frame;
  // Real shaft-cut or hand-carved polygons can be valid support geometry
  // without a rectangular frame for this optional visual-only grid.
  try{frame=manualTiltFrame(child.part);}catch(e){if(e?.message==='INVALID_TILT_SOURCE'||e?.message==='NON_RECTANGULAR_TILT_SOURCE')return null;throw e;}
  if(Math.abs(frame.axis.y[1]-1)>EPS||Math.abs(frame.topY-support.topY)>EPS)return null;
  return {origin:frame.topCenter,half:[frame.dimensions.widthM/2,frame.dimensions.depthM/2],
    ...computeSurfaceBasis(UP,{preferAxisU:frame.axis.x})};
}

const local=(p,f)=>[f.u,f.v].map(axis=>(p[0]-f.origin[0])*axis[0]+(p[2]-f.origin[2])*axis[2]);
const world=([u,v],f,lift)=>[f.origin[0]+u*f.u[0]+v*f.v[0],f.origin[1]+lift,f.origin[2]+u*f.u[2]+v*f.v[2]];
const fits=(p,f)=>p.every((x,i)=>Math.abs(x)<=f.half[i]+EPS);

export function boundedLocalGrid(frame,anchor){
  if(!frame?.ok||!fits(local(anchor,frame),frame))return null;
  const center=local(anchor,frame).map(x=>Math.round(x/STEP)*STEP);
  const {u,v,n}=frame;
  const grid=buildLocalGridLines({origin:world(center,frame,0),u,v,n,stepM:STEP,halfExtentM:EXTENT,normalOffsetM:OFFSET});
  if(!grid.ok)return null;
  const clip=coordinate=>coordinate.map((x,i)=>Math.max(-frame.half[i],Math.min(frame.half[i],x)));
  const segments=[];
  for(const [p,q] of grid.segments){
    const a=local(p,frame),b=local(q,frame);
    if(a.some((x,i)=>Math.min(x,b[i])>frame.half[i]+EPS||Math.max(x,b[i])<-frame.half[i]-EPS))continue;
    const ca=clip(a),cb=clip(b);
    if(Math.hypot(ca[0]-cb[0],ca[1]-cb[1])>EPS)segments.push([world(ca,frame,OFFSET),world(cb,frame,OFFSET)]);
  }
  return {center,segments};
}

function alignmentLines(anchor,next,frame){
  if(!next)return [];
  const target=[next[0],frame.origin[1],next[1]];
  const a=local(anchor,frame),b=local(target,frame);
  if(!fits(a,frame)||!fits(b,frame))return [];
  const [u,v]=b,[h,k]=frame.half,bar=.085;
  return [[a,b],[[Math.max(-h,u-bar),v],[Math.min(h,u+bar),v]],[[u,Math.max(-k,v-bar)],[u,Math.min(k,v+bar)]]]
    .map(line=>line.map(p=>world(p,frame,OFFSET+.002)));
}

function reusableLines(name,capacity,color,opacity){
  const empty=Array.from({length:capacity},()=>[[0,0,0],[0,0,0]]);
  const mesh=createNonPickableGridVisual({ok:true,segments:empty},{color,opacity});
  mesh.name=name;
  mesh.visible=false;
  mesh.frustumCulled=false;
  mesh.geometry.attributes.position.setUsage(DynamicDrawUsage);
  return mesh;
}
function paintLines(mesh,segments){
  const g=mesh.geometry,pos=g.attributes.position;
  let index=0;
  for(const line of segments)for(const [x,y,z] of line)pos.setXYZ(index++,x,y,z);
  g.setDrawRange(0,index);
  if(index)pos.needsUpdate=true;
  mesh.visible=index>0;
}

export function createPlacementGuides(scene,camera){
  const grid=reusableLines('creative-local-grid',14,0x557b73,.38);
  const guide=reusableLines('creative-alignment-guide',3,0xb36726,.45);
  guide.renderOrder=2;
  scene.add(grid,guide);
  camera.layers.enable(GRID_VISUAL_LAYER);
  let current=null;
  return {
    update(frame,anchor,neighbor){
      if(!frame){current=null;grid.visible=guide.visible=false;return;}
      const patch=boundedLocalGrid(frame,anchor);
      if(!patch){current=null;grid.visible=guide.visible=false;return;}
      const lines=alignmentLines(anchor,neighbor?.origin,frame);
      const gridKey=[...frame.origin,...frame.u,...frame.half,...patch.center].join('/');
      if(current?.gridKey!==gridKey)paintLines(grid,patch.segments);
      const guideKey=JSON.stringify(lines);
      if(current?.guideKey!==guideKey)paintLines(guide,lines);
      current={gridKey,guideKey,planeY:frame.origin[1],center:patch.center,
        lines:patch.segments.length,guideLines:lines.length,sourceId:lines.length?neighbor.sourceId:null};
    },
    read:()=>current?{planeY:current.planeY,center:current.center.slice(),lines:current.lines,
      guideLines:current.guideLines,sourceId:current.sourceId}:null,
    dispose(){
      for(const mesh of [grid,guide]){scene.remove(mesh);mesh.geometry.dispose();mesh.material.dispose();}
    },
  };
}
