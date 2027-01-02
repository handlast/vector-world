// Original restrained hand-forged strap and pull shapes on a real five-board
// leaf. These are derived geometry wholly from the existing leaf pose, NOT a
// new persistent object, decal, physics proxy, or separate animation system.
import {stableSubpartSeed,defaultSurfaceFinish} from '../../web/tw-buildings/city/material_local.mjs';
const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
const tint=(c,t)=>[16,8,0].reduce((o,s)=>o|(clamp(Math.round(((c>>s)&255)*t),0,255)<<s),0);
// Bounds describe the exact extruded polygon's conservative local sweep box.
// Corners are real convex truncated geometry, not normal-map illusion.
export function doorHardwareSpecs(part,op,p){
 const out=[],w=p.width,h=p.height,outer=op.leaf.swing;
 const random=id=>stableSubpartSeed(part.id,'door-hardware/'+op.id+'/'+id,'hardware');
 function add(name,role,color,u,v,du,dv,side,start,depth,clip=.002){
  const z0=side*(p.depth/2+start),z1=side*(p.depth/2+start+depth);
  const x0=u-du/2,x1=u+du/2,y0=v-dv/2,y1=v+dv/2;
  if(!(x0>0&&x1<w&&y0>0&&y1<h&&du>0&&dv>0&&depth>0))throw Error('DOOR_HARDWARE_DIMENSIONS');
  const nick=clamp(clip*(.65+.7*random(name+'-nick')),0,Math.min(du,dv)*.23);
  out.push(Object.freeze({name,role,color:tint(color,.94+.12*random(name+'-pigment')),u,v,du,dv,
   z:[Math.min(z0,z1),Math.max(z0,z1)],nick}));
 }
 // Two broad dark timber battens on the outside/away face. Their unequal
 // lengths, corner cuts and pigment are tied to the authored opening identity.
 for(const [i,v] of [[0,h*.29],[1,h*.71]]){
  const wd=w*(.80+.035*random('batten'+i)),ht=Math.min(.082,h*.105);
  add('batten_'+i,'wood',0x855a38,w*.50,v,wd,ht,outer,-.0006,.019,.006);
 }
 // Two genuine moving hinge plates, small knuckle blocks and pins/rivets.
 // The mechanical axis remains the already existing exact door pivot.
 for(const [i,v] of [[0,h*.14],[1,h*.86]]){
  const wide=Math.min(.148,w*.26),ht=Math.min(.044,h*.075),u0=.009;
  add('hinge_'+i+'_strap','metal',0x4a4037,u0+wide/2,v,wide,ht,outer,-.0004,.009,.004);
  add('hinge_'+i+'_knuckle','metal',0x514940,.020,v,.022,ht*1.36,outer,.0082,.013,.004);
  add('hinge_'+i+'_rivet','metal',0x685d50,u0+wide*.76,v,.016,.016,outer,.0082,.005,.004);
 }
 // A slim double-ended U-pull on each face. The two real standoffs and grip
 // enclose an actual gap, so this is visibly a pull rather than a painted dot.
 for(const side of [-1,1]){
  const tag=side===outer?'outer':'inner',u=w*.83,v=h*.53,span=Math.min(.152,h*.29),width=Math.min(.046,w*.095);
  add('pull_'+tag+'_plate','metal',0x443e38,u,v,width,span+.024,side,-.0004,.006,.007);
  for(const [i,dy] of [[0,-span*.35],[1,span*.35]])add('pull_'+tag+'_mount_'+i,'metal',0x51463b,u,v+dy,width*.62,.027,side,.0052,.021,.003);
  add('pull_'+tag+'_grip','metal',0x51453b,u,v,width*.57,span,side,.0254,.013,.004);
 }
 return out;
}
export function hardwareBoxAt(p,s,margin=0){
 const z=(s.z[0]+s.z[1])/2;
 return {center:[p.hinge[0]+p.x[0]*s.u+p.z[0]*z,p.baseY+s.v,p.hinge[1]+p.x[2]*s.u+p.z[2]*z],
  axes:[p.x,[0,1,0],p.z],half:[s.du/2+margin,s.dv/2,(s.z[1]-s.z[0])/2+margin]};
}
export function hardwareChild(part,op,p,s){
 const {center}=hardwareBoxAt(p,s),origin=[p.hinge[0]+p.x[0]*s.u,p.hinge[1]+p.x[2]*s.u];
 const x=s.du/2,y0=center[1]-s.dv/2,y1=center[1]+s.dv/2,n=s.nick,id=part.id+'/opening/'+op.id+'/hardware/'+s.name;
 const poly=[[-x+n,y0],[x-n,y0],[x,y0+n],[x,y1-n],[x-n,y1],[-x+n,y1],[-x,y1-n],[-x,y0+n]];
 return {sourceId:part.id,childId:id,openingId:op.id,doorLeaf:true,doorHardware:s.name,part:{id,role:s.role,color:s.color,poly,z:[...s.z],origin,yaw:p.yaw,lod:part.lod,seedVal:part.seedVal,
  meta:{widthM:s.du,height:s.dv,baseY:y0,depthM:s.z[1]-s.z[0],yawRad:p.yaw,origin,construction:'solid',surfaceFinish:s.role==='metal'?'bead_blasted':defaultSurfaceFinish('wood'),grainAxis:'x',uvAnchorMode:'local',isSubpart:true,sourceId:part.id,materialChildId:'door_hardware/'+op.id+'/'+s.name}}};
}
