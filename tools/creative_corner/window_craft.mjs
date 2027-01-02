// Optional original handcrafted timber casing, derived from the ONE canonical
// rectangular window. Each visible piece is a real convex extruded solid.
import {stableSubpartSeed,defaultSurfaceFinish} from '../../web/tw-buildings/city/material_local.mjs';
import {compileWalkWorld} from './walk_collision.mjs';
import {checkDoorLeafSweep} from './door_leaf.mjs';
const E=2e-5, M=.09;
const stoneSkin=p=>p.role==='stone'&&p.meta?.construction==='stoneWall';
const supportedHost=p=>p.role==='stone'
 ? ['solid','stoneWall'].includes(p.meta?.construction??'solid')
 : ['wood','tile'].includes(p.role)&&['solid','runningBond','logWall'].includes(p.meta?.construction??'solid');
export const hasWindowCraft=p=>(p?.meta?.openings??[]).some(o=>o.craft!==undefined);
export function normalizeWindowCraft(part,op,b,raw){
 if(raw!=='timber')throw Error('WINDOW_CRAFT_INVALID_STYLE');
 if(op.kind!=='window'||['arch','circle'].includes(op.shape)||op.shared||op.leaf||b.tilted||!supportedHost(part)||b.depth<.07||b.depth>.55)throw Error('WINDOW_CRAFT_UNSUPPORTED_HOST');
 if(op.u1-op.u0<.38||op.v1-op.v0<.32||op.u0<M||op.u1>b.width-M||op.v0<M||op.v1>b.height-M)throw Error('WINDOW_CRAFT_EDGE_OR_SIZE');
 return raw;
}
export function assertWindowCraftNeighbors(openings){
 for(const a of openings)if(a.craft)for(const b of openings)if(a!==b){
  const bm=b.craft?M:0;
  if(Math.min(a.u1+M,b.u1+bm)-Math.max(a.u0-M,b.u0-bm)>E&&Math.min(a.v1+M,b.v1+bm)-Math.max(a.v0-M,b.v0-bm)>E)throw Error('WINDOW_CRAFT_NEIGHBOR');
 }
}
const tint=(c,k)=>[16,8,0].reduce((n,s)=>n|(Math.max(0,Math.min(255,Math.round(((c>>s)&255)*k)))<<s),0);
export function windowCraftChildren(part,op,b,maxRemaining){
 if(!op.craft)return [];
 normalizeWindowCraft(part,op,b,op.craft);
 if(!Number.isSafeInteger(maxRemaining)||maxRemaining<8)throw Error('CREATIVE_PARENT_CHILD_BUDGET');
 const {u0,u1,v0,v1}=op,out=[];
 const rand=n=>stableSubpartSeed(part.id,'window-craft/'+op.id+'/'+n,'timber');
 for(const side of [-1,1]){
  const face=side<0?part.z[0]:part.z[1],tag=side<0?'back':'front';
  function add(n,u,v,w,h,depth,grain,color,clip){
   const name=tag+'_'+n,id=part.id+'/opening/'+op.id+'/craft/'+name;
   // Stone facings recess up to 7% thickness (12 mm cap), and a
   // convex chisel facet retreats a further bounded amount. Seat the
   // casing beneath this maximum envelope plus 6 mm, limited to the
   // facing zone; actual solid-stone intersection is checked below.
   const seat=stoneSkin(part)?Math.min(b.depth*.28,Math.min(b.depth*.07,.012)+Math.min(b.depth*.28*.32,.035)+.006):part.meta?.construction==='logWall'?b.depth*.30:.006;
   const z=[face-side*seat,face+side*depth].sort((a,b)=>a-b);
   const x=u+w,y=v+h, k=Math.max(stoneSkin(part)?.0065:0,clip*(.7+.6*rand(name+'-edge'))),l=k*(.8+.35*rand(name+'-end'));
   const poly=[[u+k,v],[x-l,v],[x,v+l],[x,y-k],[x-k,y],[u+l,y],[u,y-l],[u,v+k]].map(([u,v])=>b.toLocalXY(u,v));
   out.push({sourceId:part.id,childId:id,openingId:op.id,windowCraft:name,trimPart:'craft_'+name,part:{id,role:'wood',color:tint(color,.95+.10*rand(name+'-pigment')),poly,z,origin:[...part.origin],yaw:part.yaw,lod:part.lod,seedVal:part.seedVal,
    meta:{widthM:w,height:h,baseY:poly[0][1],depthM:z[1]-z[0],yawRad:part.yaw,origin:[...part.origin],construction:'solid',surfaceFinish:defaultSurfaceFinish('wood'),grainAxis:grain,uvAnchorMode:'local',isSubpart:true,sourceId:part.id,materialChildId:'window_craft/'+op.id+'/'+name}}});
  }
  // Low horizontal sill and upper cap have real overhangs. The trims never
  // encroach into the authored aperture (only sit outside its rectangular boundary).
  add('sill',u0-.078,v0-.062,u1-u0+.156,.062,side===1?.092:.081,'x',0xb58552,.006);
  add('head',u0-.073,v1,u1-u0+.146,.058,side===1?.068:.046,'x',0x997047,.004);
  add('left',u0-.054,v0,.054,v1-v0,.033,'y',0xb18a5a,.004);
  add('right',u1,v0,.055,v1-v0,.034,'y',0xac8050,.004);
 }
 return out;
}
const dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0),cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
function overlaps(a,b){
 if([0,1,2].some(i=>Math.min(a.box.hi[i],b.box.hi[i])-Math.max(a.box.lo[i],b.box.lo[i])<=E))return false;
 if(!a.convex||!b.convex)throw Error('WINDOW_CRAFT_COMPLEX_CLEARANCE_WAIT');
 const axes=[...a.faces,...b.faces];for(const x of a.edges)for(const y of b.edges){const q=cross(x,y),n=Math.hypot(...q);if(n>1e-8)axes.push(q.map(v=>v/n));}
 for(const n of axes){const p=a.vertices.map(v=>dot(v,n)),q=b.vertices.map(v=>dot(v,n));if(Math.min(Math.max(...p),Math.max(...q))-Math.max(Math.min(...p),Math.min(...q))<=E)return false;}return true;
}
export function validateWindowCraftClearance(parts,baked){
 const trim=baked.children.filter(c=>c.windowCraft);if(!trim.length)return;
 if(new Set(baked.children.map(c=>c.childId)).size!==baked.children.length)throw Error('WINDOW_CRAFT_DUPLICATE_CHILD');
 const stoneHosts=new Set(parts.filter(stoneSkin).map(p=>p.id));
 const world=compileWalkWorld(baked),byId=new Map(baked.children.map(c=>[c.childId,c])),solidById=new Map(world.solids.map(s=>[s.id,s])),ids=new Set(trim.map(c=>c.childId));
 for(const c of trim){const a=solidById.get(c.childId);if(!a?.convex)throw Error('WINDOW_CRAFT_BAD_SOLID');
  let mounted=false;
  for(const b of world.query(a.box.lo[0],a.box.lo[2],a.box.hi[0],a.box.hi[2])){
   // Real seated joint within host thickness, never through the far face.
   // Other source openings were already checked by their authored rects.
   const owner=byId.get(b.id);
   if(owner?.sourceId===c.sourceId){if(!owner.openingId&&!owner.windowCraft&&(!stoneHosts.has(c.sourceId)||owner.stoneBlock)&&b.convex&&overlaps(a,b))mounted=true;continue;}
   if(overlaps(a,b))throw Error('WINDOW_CRAFT_BLOCKED:'+b.id);
  }
  if(!mounted)throw Error('WINDOW_CRAFT_UNSUPPORTED_SEAT:'+c.childId);
 }
 // Test every existing door's original continuous sweep against *only* the
 // new actual trim solids. Other preexisting door clearance is unmodified.
 const trimWorld={...world,query:(...args)=>world.query(...args).filter(s=>ids.has(s.id))};
 for(const p of parts)for(const o of p.meta?.openings??[])if(o.leaf)checkDoorLeafSweep(p,o,trimWorld);
}
