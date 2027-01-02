// Scene decor is a deterministic projection of the existing Board, never a
// second editable/physical world. The current flat 10m platform remains support.
import {buildEnv,GROUND_TOP} from '../../web/tw-buildings/finish/env.mjs';
import {unit,fbm2} from '../../web/tw-buildings/finish/rng.mjs';
import {extractPartFootprint} from './connection_advisor.mjs';
import {detectClosedWallLoops} from './roof_generator.mjs';
import {detectDomeWallLoops} from './roof_dome.mjs';
import {wallLocalBasis} from './wall_openings.mjs';
import {validateSharedOpeningGroups} from './round_aperture.mjs';
export const DISTRICT_TYPES=Object.freeze(['tokyo-city','woodland-clearing']);
export const WOODLAND_FLOOR=.18, TERRAIN_SIZE=28, GROUND_TEX_SIZE=256, MAX_GRASS=9000;
export const normalizeDistrictType=(value,fallback='tokyo-city')=>{
 const type=value===undefined?fallback:value;
 if(!DISTRICT_TYPES.includes(type))throw Error('UNSUPPORTED_DISTRICT_TYPE');
 return type;
};
export function validateWoodlandSeed(seed){if(!Number.isSafeInteger(seed)||seed<1)throw Error('INVALID_DISTRICT_SEED');return seed;}
const clamp=(x,a,b)=>Math.min(b,Math.max(a,x));
const mix=(a,b,t)=>a+(b-a)*t;
const smooth=(a,b,x)=>{const t=clamp((x-a)/(b-a),0,1);return t*t*(3-2*t);};
function segmentDist(x,z,a,b){const dx=b[0]-a[0],dz=b[1]-a[1],t=clamp(((x-a[0])*dx+(z-a[1])*dz)/(dx*dx+dz*dz||1),0,1);return Math.hypot(x-a[0]-dx*t,z-a[1]-dz*t);}
function polygonInside(x,z,p){
 let inside=false;
 for(let i=0,j=p.length-1;i<p.length;j=i++){
  const a=p[i],b=p[j];if((a[1]>z)!==(b[1]>z)&&x<(b[0]-a[0])*(z-a[1])/(b[1]-a[1])+a[0])inside=!inside;
 }
 return inside;
}
function area(poly,margin){
 return {poly,margin,minX:Math.min(...poly.map(p=>p[0]))-margin,maxX:Math.max(...poly.map(p=>p[0]))+margin,minZ:Math.min(...poly.map(p=>p[1]))-margin,maxZ:Math.max(...poly.map(p=>p[1]))+margin};
}
function areaContains(a,x,z){
 if(x<a.minX||x>a.maxX||z<a.minZ||z>a.maxZ)return false;
 return polygonInside(x,z,a.poly)||a.poly.some((p,i)=>segmentDist(x,z,p,a.poly[(i+1)%a.poly.length])<=a.margin);
}
export function woodlandClearance(records,floorY=WOODLAND_FLOOR){
 if(!Array.isArray(records)||!Number.isFinite(floorY))throw Error('WOODLAND_CLEARANCE_INPUT');
 const areas=[],doors=[],loops=[],seenLoops=new Set();
 // The existing topology solver searches 4/6-wall cycles. Gate its input to
 // bounded local candidates; in very dense scenes clear each actual footprint
 // instead of attempting an unbounded combinatorial loop search.
 const ground=[];
 for(const r of records){const fp=extractPartFootprint(r);if(!fp||fp.isRoof||fp.baseY>floorY+.32)continue;
  areas.push(area(fp.corners,.17));ground.push(r);
 }
 const candidateWalls=ground.filter(r=>{const p=r.part,fp=extractPartFootprint(r);return p.meta?.construction!=='rawLog'&&fp.height>=.4&&Math.max(fp.widthM,fp.depthM)>=Math.min(fp.widthM,fp.depthM)*1.25;});
 const collectLoops=walls=>{for(const loop of detectClosedWallLoops(walls)){const polygon=loop.eavePolygon,key=[...loop.wallIds].sort().join('|');if(!polygon?.length||seenLoops.has(key))continue;seenLoops.add(key);
  const a=area(polygon,.13);areas.push(a);loops.push({ids:loop.wallIds,area:a});
 }};
 if(candidateWalls.length<=12)collectLoops(candidateWalls);
 else {
  // Authored roof bindings and room-brush groups are *hints only*: actual
  // current geometry must re-prove closure before suppressing interior grass.
  const sets=new Map(),byId=new Map(candidateWalls.map(r=>[r.id,r]));
  for(const r of records){const ids=r.part?.meta?.roof?.wallIds;
   if(ids?.length>=4&&ids.length<=6)sets.set(ids.slice().sort().join('|'),ids.map(id=>byId.get(id)).filter(Boolean));
  }
  const groups=new Map();for(const r of candidateWalls){const m=r.id.match(/^(.*)-(南墙|北墙|东墙|西墙)$/);if(!m)continue;let group=groups.get(m[1]);if(!group)groups.set(m[1],group=[]);group.push(r);}
  for(const [name,items] of groups)if(items.length===4)sets.set(name,items);
  for(const list of sets.values())if(list.length>=4)collectLoops(list);
 }
 // A true near-round perimeter is a second topology case, not a roof
 // metadata shortcut. Reuse the exact live dome detector and preserve the
 // existing four/six-wall path above, including its dense-scene behavior.
 // Its endpoint search has its own hard 256-wall bound. No closed ring is
 // inferred from an open stroke, AABB, detached roof or elevated geometry.
 const currentIds=new Map(),grounded=new Set();
 for(const r of records){
  if(typeof r?.id!=='string')continue;
  currentIds.set(r.id,(currentIds.get(r.id)??0)+1);
  const fp=extractPartFootprint(r);
  // The flat platform supports the actual wall at ground height. The wider
  // .32m individual decoration footprint above is not evidence for a room.
  if(fp&&!fp.isRoof&&fp.baseY<=floorY+.005&&fp.topY>=floorY+.40)grounded.add(r.id);
 }
 for(const loop of detectDomeWallLoops(records)){
  if(!loop.wallIds.every(id=>currentIds.get(id)===1&&grounded.has(id)))continue;
  const key=[...loop.wallIds].sort().join('|'),polygon=loop.eavePolygon;
  if(seenLoops.has(key)||!polygon?.length)continue;
  seenLoops.add(key);
  const a=area(polygon,.13);areas.push(a);loops.push({ids:loop.wallIds,area:a});
 }
 // Two real door slices represent one threshold, so project one path
 // from their true shared seam, using the world net width. No new path is
 // inferred from detached or unvalidated group metadata.
 const sharedPaths=new Map();try{for(const p of validateSharedOpeningGroups(records))sharedPaths.set(p.id,p);}catch{}
 const seenSharedPaths=new Set();
 for(const r of ground){
  const p=r.part,ops=p.meta?.openings;
  if(!ops?.some(o=>o.kind==='door'))continue;
  const b=wallLocalBasis(p);if(b.tilted||Math.abs(b.frame.lowestY-floorY)>.07)continue;
  const co=Math.cos(p.yaw),si=Math.sin(p.yaw),d=(p.z[0]+p.z[1])/2;
  const loop=loops.find(l=>l.ids.includes(r.id));
  for(const o of ops){
   if(o.kind!=='door'||o.v0>.025)continue;
   if(o.shared){
    const plan=sharedPaths.get(o.shared.id);if(!plan||seenSharedPaths.has(plan.id))continue;
    seenSharedPaths.add(plan.id);const [nx,nz]=plan.normal,[x,z]=plan.seam;
    const start=[x+nx*b.depth*.48,z+nz*b.depth*.48],len=4.2,bend=(unit(plan.id,'shared-trail')-.5)*.7;
    const points=[start,[start[0]+nx*1.2,start[1]+nz*1.2],[start[0]+nx*2.9+nz*bend,start[1]+nz*2.9-nx*bend],[start[0]+nx*len+nz*bend*1.4,start[1]+nz*len-nx*bend*1.4]];
    doors.push({id:plan.id,host:r.id,points,normal:[nx,nz],width:clamp(plan.netWidthM*.5+.14,.44,.93)});continue;
   }
   const u=b.toLocalXY((o.u0+o.u1)/2,0)[0];
   const x=p.origin[0]+co*u+si*d,z=p.origin[1]-si*u+co*d;
   let nx=si,nz=co;
   if(loop&&polygonInside(x+nx*(b.depth+.3),z+nz*(b.depth+.3),loop.area.poly)){nx=-nx;nz=-nz;}
   const start=[x+nx*b.depth*.48,z+nz*b.depth*.48],len=4.2;
   const bend=(unit(r.id,o.id,'trail')-.5)*.7;
   const points=[start,[start[0]+nx*1.2,start[1]+nz*1.2],[start[0]+nx*2.9+nz*bend,start[1]+nz*2.9-nx*bend],[start[0]+nx*len+nz*bend*1.4,start[1]+nz*len-nx*bend*1.4]];
   doors.push({id:o.id,host:r.id,points,normal:[nx,nz],width:clamp((o.u1-o.u0)/2+.14,.44,.93)});
  }
 }
 const paths=doors.length?doors:[{id:'clearing-trail',host:null,points:[[.30,4.1],[.25,5.5],[-.20,7.1],[-.8,9.3]],width:.58}];
 const pathDistance=(x,z)=>{let d=Infinity;for(const p of paths)for(let i=1;i<p.points.length;i++)d=Math.min(d,segmentDist(x,z,p.points[i-1],p.points[i])-p.width);return d;};
 const footprint=(x,z)=>areas.some(a=>areaContains(a,x,z));
 return {areas,loops,doors,paths,pathDistance,footprint,clear:(x,z)=>footprint(x,z)||pathDistance(x,z)<.20};
}
export function buildWoodlandSeed(seed){
 validateWoodlandSeed(seed);
 const R=(...k)=>unit('woodland',seed,...k);
 const land=[];for(let z=-13;z<=13;z++)for(let x=-13;x<=13;x++)land.push([x,z,'terrain']);
 // Reuse existing real deterministic meadow output (not copied visual assets).
 const env=buildEnv({src:{land,layers:[]},composed:{owner:'woodland'},openings:[],fin:{planters:[]},seed});
 const grass=[];
 for(let i=0;i<env.grass.length;i+=8){
  const v=Array.from(env.grass.subarray(i,i+8)),x=v[0],z=v[2];
  if(Math.max(Math.abs(x),Math.abs(z))>12.8||R('grass-thin',i)<.11)continue;
  v[1]+=WOODLAND_FLOOR-GROUND_TOP;v[4]*=Math.max(Math.abs(x),Math.abs(z))<5?.71:1.08;
  grass.push(v);
 }
 // Extra close tufts create a denser meadow perimeter without a huge per-object budget.
 for(let z=-7;z<=7;z++)for(let x=-7;x<=7;x++)for(let i=0;i<5;i++){
  const wx=x+R('near',x,z,i,'x')-.5,wz=z+R('near',x,z,i,'z')-.5,noise=fbm2(seed,wx*.38,wz*.38,2);
  if(R('near',x,z,i,'p')>.40+noise*.43)continue;
  grass.push([wx,WOODLAND_FLOOR-.008,wz,R('near',x,z,i,'yaw')*6.28,.085+R('near',x,z,i,'h')*.15,.8+R('near',x,z,i,'w')*.55,R('near',x,z,i,'t'),0]);
 }
 const flowers=[];
 for(let i=0;i<env.blobs.length;i+=12){const v=Array.from(env.blobs.subarray(i,i+12));if(v[11]!==2)continue;v[1]+=WOODLAND_FLOOR-GROUND_TOP;flowers.push(v);}
 // Flower patches at natural clearing edge, not uniform sprinkle.
 for(let c=0;c<15;c++){
  const a=(c+.13+R(c,'a')*.7)/15*Math.PI*2,rad=3.7+R(c,'rad')*3.0,px=Math.cos(a)*rad,pz=Math.sin(a)*rad;
  const colors=[[.80,.69,.25],[.42,.30,.73],[.86,.83,.64],[.81,.35,.39]],col=colors[Math.floor(R(c,'col')*colors.length)];
  for(let i=0;i<8+Math.floor(R(c,'num')*7);i++){const x=px+(R(c,i,'x')-.5)*.95,z=pz+(R(c,i,'z')-.5)*.95,h=.105+R(c,i,'h')*.16;
   flowers.push([x,WOODLAND_FLOOR+h,z,.029+R(c,i,'r')*.028,1,.62,1,R(c,i,'yaw')*6.28,...col,2]);
  }
 }
 const trees=[],rocks=[];
 // Irregular, two rings plus distant forest; solids remain outside actual
 // editable/walkable square. No environmental off-platform physical claim.
 for(let ring=0;ring<3;ring++){
  const n=[17,25,28][ring],r0=[10,18,29][ring];
  for(let i=0;i<n;i++){
   const a=(i+R(ring,i,'a')*.74)/n*6.283+ring*.19,rad=r0+R(ring,i,'r')*(ring===0?3.8:8.8);
   const x=Math.cos(a)*rad,z=Math.sin(a)*rad,h=3.0+R(ring,i,'h')*3.1+ring*.28;
   const radius=.14+R(ring,i,'trunk')*.16,kind=R(ring,i,'kind')<.28?'conifer':'broadleaf';
   if(Math.max(Math.abs(x),Math.abs(z))-radius<5.35)continue;
   trees.push({id:'tree/'+ring+'/'+i,x,z,h,radius,kind,ring,yaw:R(ring,i,'yaw')*6.28,variant:R(ring,i,'variant')});
  }
 }
 for(let i=0;i<24;i++){
  const a=R(i,'rock-a')*6.28,rad=7+R(i,'rock-d')*7,x=Math.cos(a)*rad,z=Math.sin(a)*rad,r=.12+R(i,'rock-r')*.31;
  if(Math.max(Math.abs(x),Math.abs(z))-r*1.6<5.28)continue;
  rocks.push({x,z,r,yaw:R(i,'rock-yaw')*6.28});
 }
 // Deterministic stratified truncation rather than clipping a whole edge when capped.
 const bounded=grass.length<=MAX_GRASS?grass:grass.filter((v,i)=>Math.floor((i+1)*MAX_GRASS/grass.length)>Math.floor(i*MAX_GRASS/grass.length));
 return {seed,grass:bounded,flowers,trees,rocks,sourceReport:env.report};
}
export function projectWoodland(seedData,clearance){
 const {grass,flowers}=seedData;
 return {grass:grass.filter(v=>!clearance.clear(v[0],v[2])),flowers:flowers.filter(v=>!clearance.clear(v[0],v[2]))};
}
// Low frequency chromatic ground transitions + tiny short-grass marks. This is
// diffuse earth pigment, not a fake projection of light or wall geometry.
export function createGroundPigment(seed,size=GROUND_TEX_SIZE){
 validateWoodlandSeed(seed);if(!Number.isInteger(size)||size<16||size>512)throw Error('WOODLAND_PIGMENT_SIZE');
 const data=new Uint8Array(size*size*4),detail=new Float32Array(size*size);
 for(let z=0;z<size;z++)for(let x=0;x<size;x++){const wx=((x+.5)/size-.5)*TERRAIN_SIZE,wz=((z+.5)/size-.5)*TERRAIN_SIZE;
  const a=fbm2(seed,wx*.24+5,wz*.24-7,3),b=fbm2('woodland-detail:'+seed,wx*1.5,wz*1.5,2),grain=unit(seed,x,z,'pigment'),n=.63*a+.30*b+.07*grain;
  const edge=smooth(5.2,12,Math.max(Math.abs(wx),Math.abs(wz)));
  const c=[mix(105,164,n),mix(153,198,n),mix(48,86,n)].map((v,i)=>v-edge*[16,18,5][i]);
  const j=(z*size+x)*4;data.set([...c.map(Math.round),255],j);detail[z*size+x]=b;
 }
 return {size,data,detail};
}
export function colorGround(base,clearance){
 const {size,data,detail}=base,out=data.slice();
 for(let z=0;z<size;z++)for(let x=0;x<size;x++){const wx=((x+.5)/size-.5)*TERRAIN_SIZE,wz=((z+.5)/size-.5)*TERRAIN_SIZE;
  if(Math.max(Math.abs(wx),Math.abs(wz))>10.5)continue;
  const i=z*size+x,j=i*4,b=detail[i];
  const path=1-smooth(-.13,.25,clearance.pathDistance(wx,wz)+(b-.5)*.22),inHouse=clearance.footprint(wx,wz);
  const mud=Math.max(path,inHouse?.82:0);
  const fleck=(unit('path-coarse',x,z)-.5)*8;
  for(let c=0;c<3;c++)out[j+c]=Math.round(mix(data[j+c],[181+35*b+fleck,153+31*b+fleck,95+28*b+fleck][c],mud));
 }
 return out;
}
