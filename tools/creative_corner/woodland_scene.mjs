// Original woodland environment for the existing creative game. Independent
// resource owner and shader uniforms: no city meshes or urban shadow volumes.
import * as T from 'three';
import {createCityUniforms} from '../../web/tw-buildings/city/render.mjs';
import {CITY_SKY_VS,CITY_SKY_FS} from '../../web/tw-buildings/city/shaders.mjs';
import {previewPreset} from '../../web/tw-buildings/city/preview.mjs';
import {bakeSunDepth} from '../../web/tw-buildings/finish/volumes.mjs';
import {unit} from '../../web/tw-buildings/finish/rng.mjs';
import {woodlandLeafCluster} from './woodland_leaf_cluster.mjs';
import {buildWoodlandSeed,woodlandClearance,projectWoodland,createGroundPigment,colorGround,WOODLAND_FLOOR,TERRAIN_SIZE} from './woodland_layout.mjs';

// Only the woodland's independent static map is changed. City and native
// ground/house-depth receivers retain their existing textures and samplers.
export const WOODLAND_SHADOW_PROFILES=Object.freeze({
 legacy:Object.freeze({mode:0,size:512,reads:6}),
 resolution:Object.freeze({mode:1,size:1024,reads:6}),
 soft4:Object.freeze({mode:2,size:1024,reads:16}),
 soft8:Object.freeze({mode:5,size:1024,reads:32}),
 soft12:Object.freeze({mode:3,size:1024,reads:48}),
 off:Object.freeze({mode:4,size:512,reads:0}),
});
export const DEFAULT_WOODLAND_SHADOW='soft8';
const CEL={realistic:0,cel_soft:1,cel_crisp:2};
const V=(...v)=>new T.Vector3(...v);
export function woodlandLight(key){
 const p=previewPreset(key),night=key==='night',dusk=key==='dusk'||key==='warm_oblique_dusk';
 const atmosphere=night?{sky:[.009,.021,.052],horizon:[.035,.068,.10],fog:[.033,.056,.081],ground:[.042,.061,.045],fogDen:.013}
  :dusk?{sky:[.26,.36,.57],horizon:[.84,.65,.45],fog:[.63,.64,.52],ground:[.31,.37,.19],fogDen:.010}
  :{sky:[.30,.54,.78],horizon:[.72,.84,.88],fog:[.57,.71,.67],ground:[.28,.39,.15],fogDen:.012};
 return {...p,sharedSky:true,skyCol:atmosphere.sky,horCol:atmosphere.horizon,fogCol:atmosphere.fog,gndCol:atmosphere.ground,fogDen:atmosphere.fogDen,
  sunCol:night?p.sunCol:dusk?[2.80,1.62,.86]:[2.68,2.44,1.99],
  ambI:night?.75:dusk?.98:.99,exposure:night?p.exposure:1.08,urbanGlow:[0,0,0],lampOn:0,signOn:0,wetness:0};
}
function colors(hex){return hex.map(h=>new T.Color(h));}
function tint(v,mask=1){return v.clone().multiplyScalar(mask);}
function matrixFor(x,y,z,sx,sy,sz,yaw=0){return new T.Matrix4().compose(V(x,y,z),new T.Quaternion().setFromAxisAngle(V(0,1,0),yaw),V(sx,sy,sz));}
function instanced(geo,mat,rows,name,shadow=false){
 const m=new T.InstancedMesh(geo,mat,Math.max(1,rows.length));m.name=name;m.castShadow=shadow;m.receiveShadow=true;
 rows.forEach((r,i)=>{m.setMatrixAt(i,r.matrix);m.setColorAt(i,r.color);});m.count=rows.length;
 m.instanceMatrix.needsUpdate=true;if(m.instanceColor)m.instanceColor.needsUpdate=true;m.computeBoundingSphere();return m;
}
function tuftGeometry(){
 // Same sparse blade tuft convention as finish environment. Actual leaf
 // triangles with shaded root/tip, rather than cards with an opaque image.
 const pos=[],col=[],idx=[];
 for(let b=0;b<6;b++){
  const a=unit('blade',b,'a')*6.28,rad=.035+unit('blade',b,'r')*.072,ox=Math.cos(a)*rad,oz=Math.sin(a)*rad;
  const w=.029+unit('blade',b,'w')*.030,h=.57+unit('blade',b,'h')*.43,lean=.045+unit('blade',b,'l')*.14;
  const off=pos.length/3;
  for(const [x,y] of [[-.5,0],[.5,0],[-.35,.51],[.35,.51],[0,1]]){
   pos.push(ox+Math.cos(a+1.57)*x*w+Math.cos(a)*lean*y*y,h*y,oz+Math.sin(a+1.57)*x*w+Math.sin(a)*lean*y*y);
   const c=.72+.28*y;col.push(c,c,c*.97);
  }
  idx.push(off,off+1,off+2,off+1,off+3,off+2,off+2,off+3,off+4);
 }
 const g=new T.BufferGeometry();g.setAttribute('position',new T.Float32BufferAttribute(pos,3));g.setAttribute('color',new T.Float32BufferAttribute(col,3));g.setIndex(idx);g.computeVertexNormals();return g;
}
function leafyGeometry(detail=2){
 const g=new T.IcosahedronGeometry(1,detail),a=g.attributes.position,vs=[];
 for(let i=0;i<a.count;i++){const x=a.getX(i),y=a.getY(i),z=a.getZ(i),h=.5+.24*Math.sin(5*x+2*y)*Math.cos(4*z-2*y)+.18*Math.sin(7*y+3*z)*Math.cos(5*x),s=.88+h*.25;
  a.setXYZ(i,x*s,y*s,z*s);const v=.73+.20*(y+1)/2+.13*h;vs.push(v,v,.96*v);}
 a.needsUpdate=true;g.setAttribute('color',new T.Float32BufferAttribute(vs,3));g.computeBoundingSphere();return g;
}
function pineGeometry(){
 const p=[],idx=[],n=13;
 const r=[1,.71,.33,.08],y=[-.5,-.24,.17,.5];
 for(let j=0;j<4;j++)for(let i=0;i<n;i++){const t=i/n*6.28+(.10*j),err=.80+.27*unit('pine',j,i,'r');p.push(Math.cos(t)*r[j]*err,y[j]+(j===0?unit('pine',i,'y')*.12:0),Math.sin(t)*r[j]*err);}
 for(let j=0;j<3;j++)for(let i=0;i<n;i++){const a=j*n+i,b=j*n+(i+1)%n,c=b+n,d=a+n;idx.push(a,d,b,b,d,c);}
 // The tip is intentionally close but closed; bottom fan prevents hollow cutoff.
 p.push(0,-.49,0,0,.515,0);for(let i=0;i<n;i++){idx.push(4*n,(i+1)%n,i);idx.push(4*n+1,3*n+i,3*n+(i+1)%n);}
 const g=new T.BufferGeometry();g.setAttribute('position',new T.Float32BufferAttribute(p,3));g.setIndex(idx);g.computeVertexNormals();return g;
}
function flowerGeometry(){
 // Petals make a small readable five-lobed silhouette at rat-eye scale.
 const p=[],idx=[];for(let i=0;i<5;i++){const a=i*Math.PI*2/5,off=p.length/3;
 for(const [x,z,y] of [[0,0,0],[.62,-.30,.15],[1,.0,.22],[.62,.30,.15]])p.push(Math.cos(a)*x-Math.sin(a)*z,y,Math.sin(a)*x+Math.cos(a)*z);
 idx.push(off,off+1,off+2,off,off+2,off+3);}
 const g=new T.BufferGeometry();g.setAttribute('position',new T.Float32BufferAttribute(p,3));g.setIndex(idx);g.computeVertexNormals();return g;
}
const meadowColors=colors([0x739d35,0x92bb44,0x84b43a,0xb0c85a,0x619340,0xa5b950]);
const canopyColors=colors([0x77a446,0x85ab4d,0x99b957,0x649347,0xa1b85e,0x558346,0x8caa52]);
const coniferColors=colors([0x4f8353,0x689a58,0x60944e]);
function paintLeaves(m){
 m.onBeforeCompile=shader=>{
  shader.vertexShader='varying vec3 vWoodlandPoint;\n'+shader.vertexShader.replace('#include <project_vertex>',
   'vec4 wpWoodland=vec4(transformed,1.);\n#ifdef USE_INSTANCING\n wpWoodland=instanceMatrix*wpWoodland;\n#endif\n vWoodlandPoint=(modelMatrix*wpWoodland).xyz;\n#include <project_vertex>');
  shader.fragmentShader='varying vec3 vWoodlandPoint;\nfloat leafHash(vec2 v){return fract(sin(dot(v,vec2(127.1,311.7)))*43758.5453);}\nfloat leafNoise(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(leafHash(i),leafHash(i+vec2(1.,0.)),f.x),mix(leafHash(i+vec2(0.,1.)),leafHash(i+vec2(1.,1.)),f.x),f.y);}\n'+shader.fragmentShader.replace('#include <color_fragment>',
   '#include <color_fragment>\nvec2 lp=vWoodlandPoint.xz*3.0+vec2(vWoodlandPoint.y*2.15,vWoodlandPoint.y*3.1);float broad=leafNoise(lp*.48),dabs=leafNoise(lp*1.12);float pigment=smoothstep(.30,.76,broad*.68+dabs*.32);diffuseColor.rgb*=mix(vec3(.81,.87,.79),vec3(1.12,1.08,.91),pigment);');
 };
 m.customProgramCacheKey=()=>'woodland-leaf-pigment-v1';
 return m;
}
function groundMaterial(texture){
 const m=new T.MeshStandardMaterial({map:texture,roughness:1,metalness:0});
 // World-metric XZ map shared by the real 10m platform and exterior meadow.
 // Old city platform retains its original separate material and geometry.
 m.onBeforeCompile=shader=>{shader.vertexShader=shader.vertexShader.replace('#include <uv_vertex>',
  '#include <uv_vertex>\n#ifdef USE_MAP\n vMapUv=(modelMatrix*vec4(position,1.)).xz/'+TERRAIN_SIZE.toFixed(1)+'+.5;\n#endif');};
 m.customProgramCacheKey=()=>'woodland-world-ground-v1';return m;
}
function ringGeometry(inner,outer){
 const p=[],i=[];for(const [x0,z0,x1,z1] of [[-outer,-outer,outer,-inner],[-outer,inner,outer,outer],[-outer,-inner,-inner,inner],[inner,-inner,outer,inner]]){
  const n=p.length/3;p.push(x0,0,z0,x0,0,z1,x1,0,z1,x1,0,z0);i.push(n,n+1,n+2,n,n+2,n+3);}
 const g=new T.BufferGeometry();g.setAttribute('position',new T.Float32BufferAttribute(p,3));g.setAttribute('uv',new T.Float32BufferAttribute(new Array(p.length/3*2).fill(0),2));g.setIndex(i);g.computeVertexNormals();return g;
}
function collectTriangles(geo,matrix,out){
 const a=geo.attributes.position,ix=geo.index,n=ix?.count??a.count,v=new T.Vector3();
 for(let i=0;i<n;i++){v.fromBufferAttribute(a,ix?ix.getX(i):i).applyMatrix4(matrix);out.push(v.x,v.y,v.z);}
}
function makeTrees(seedData,group,owned){
 const {seed,trees,rocks}=seedData,trunks=[],boughs=[],leaves=[],farLeaves=[],conifers=[],stones=[],shadowTris=[];
 const trunkGeo=new T.CylinderGeometry(.58,1,1,8,1,false),leafGeo=woodlandLeafCluster(),farLeafGeo=leafyGeometry(1),coneGeo=pineGeometry(),rockGeo=new T.DodecahedronGeometry(1,0);
 const bark=new T.MeshStandardMaterial({roughness:.94}),foliage=paintLeaves(new T.MeshStandardMaterial({vertexColors:true,roughness:1})),pineMat=paintLeaves(new T.MeshStandardMaterial({roughness:1})),rockMat=new T.MeshStandardMaterial({roughness:.92});
 owned.geos.push(trunkGeo,leafGeo,farLeafGeo,coneGeo,rockGeo);owned.mats.push(bark,foliage,pineMat,rockMat);
 const R=(...k)=>unit(seed,'tree',...k);
 const stem=new T.Color(0x816849),stemDark=new T.Color(0x675039);
 for(const t of trees){
  const y=WOODLAND_FLOOR;
  const height=t.kind==='conifer'?t.h*.87:t.h*.76,root=matrixFor(t.x,y+height/2,t.z,t.radius,height,t.radius,t.yaw);
  trunks.push({matrix:root,color:tint(stem,.77+.31*t.variant)});
  if(t.ring===0)collectTriangles(trunkGeo,root,shadowTris);
  if(t.kind==='conifer'){
   for(let i=0;i<4;i++){const r=(.78+t.h*.15)*(1-i*.20)*(1+(R(t.id,i,'pine')-.5)*.15),h=t.h*.44,py=y+t.h*(.40+i*.17);
    const m=matrixFor(t.x,py,t.z,r,h,r,t.yaw+i*.31);
    conifers.push({matrix:m,color:tint(coniferColors[(i+Math.floor(t.variant*3))%3],.88+i*.07)});
    if(t.ring===0)collectTriangles(coneGeo,m,shadowTris);
   }
  }else{
   const radius=.70+t.h*.21,n=t.ring===2?5:t.ring===1?8:13;
   for(let i=0;i<n;i++){
    const a=R(t.id,i,'a')*.62+i/n*6.28+t.yaw,ring=i===0?0:(.46+.44*R(t.id,i,'d'))*radius,r=radius*(i===0?.89:.36+.39*R(t.id,i,'r'));
    const x=t.x+Math.cos(a)*ring,z=t.z+Math.sin(a)*ring,py=y+t.h*(i===0?.96:.73+.30*R(t.id,i,'y'));
    const m=matrixFor(x,py,z,r*(.90+.12*R(t.id,i,'sx')),r*(.74+.28*R(t.id,i,'sy')),r,t.yaw+i*.81);
    const c=tint(canopyColors[(Math.floor(t.variant*canopyColors.length)+i%3)%canopyColors.length],.80+.27*R(t.id,i,'col'));
    (t.ring===0?leaves:farLeaves).push({matrix:m,color:c});
    if(t.ring===0)collectTriangles(leafGeo,m,shadowTris);
    if(t.ring===0&&i>0&&i<=3){const from=V(t.x,y+t.h*.49,t.z),to=V(x,py-r*.35,z),delta=to.clone().sub(from),center=from.add(to).multiplyScalar(.5);
      const branch=new T.Matrix4().compose(center,new T.Quaternion().setFromUnitVectors(V(0,1,0),delta.clone().normalize()),V(t.radius*.56,delta.length(),t.radius*.56));boughs.push({matrix:branch,color:stemDark});collectTriangles(trunkGeo,branch,shadowTris);}
   }
  }
 }
 // Low, irregular fern-like brush clusters break the bare horizon under trees.
 for(const t of trees.filter(t=>t.ring<2)){for(let j=0;j<3;j++){const a=R(t.id,j,'brush-a')*6.28,d=.9+R(t.id,j,'brush-d')*1.5,x=t.x+Math.cos(a)*d,z=t.z+Math.sin(a)*d,r=.28+R(t.id,j,'brush-r')*.42;
  if(Math.max(Math.abs(x),Math.abs(z))-r<5.25)continue;
  const m=matrixFor(x,WOODLAND_FLOOR+r*.52,z,r*1.2,r*.68,r,t.yaw+j);farLeaves.push({matrix:m,color:tint(canopyColors[Math.floor(R(t.id,j,'brush-c')*canopyColors.length)],.81)});
 }}
 for(const r of rocks){const m=matrixFor(r.x,WOODLAND_FLOOR+r.r*.32,r.z,r.r*1.42,r.r*.68,r.r,r.yaw);stones.push({matrix:m,color:tint(new T.Color(0x979588),.78+unit(seed,r.x,'stone')*.25)});}
 for(const [geo,mat,rows,name] of [[trunkGeo,bark,[...trunks,...boughs],'woodland-trunks'],[leafGeo,foliage,leaves,'woodland-canopy-near'],[farLeafGeo,foliage,farLeaves,'woodland-canopy-far'],[coneGeo,pineMat,conifers,'woodland-conifers'],[rockGeo,rockMat,stones,'woodland-stones']])group.add(instanced(geo,mat,rows,name,true));
 return {shadowTris:new Float32Array(shadowTris),counts:{trunks:trunks.length,boughs:boughs.length,canopy:leaves.length+farLeaves.length,nearCanopy:leaves.length,farCanopy:farLeaves.length,conifers:conifers.length,rocks:stones.length}};
}
export function createWoodlandScene({seed=11,presetKey='day'}={}){
 const seedData=buildWoodlandSeed(seed),base=createGroundPigment(seed),group=new T.Group();group.name='woodland-clearing';
 const owned={geos:[],mats:[],tex:[]},U=createCityUniforms(),state={preset:null,celMode:'cel_crisp',ablation:{hSuppress:.35,albFlatten:.10,macroBands:true,softSpec:true,procTex:true},sun:null,treeShadow:DEFAULT_WOODLAND_SHADOW,bakes:0};
 const texture=new T.DataTexture(base.data.slice(),base.size,base.size,T.RGBAFormat);texture.colorSpace=T.SRGBColorSpace;texture.magFilter=texture.minFilter=T.LinearFilter;texture.needsUpdate=true;owned.tex.push(texture);
 const ground=groundMaterial(texture);owned.mats.push(ground);
 const nearGeo=ringGeometry(5,14),near=new T.Mesh(nearGeo,ground);near.name='woodland-meadow';near.receiveShadow=true;near.position.y=WOODLAND_FLOOR;group.add(near);owned.geos.push(nearGeo);
 const farGeo=ringGeometry(14,85),farMat=new T.MeshStandardMaterial({color:0x82a052,roughness:1}),far=new T.Mesh(farGeo,farMat);far.position.y=WOODLAND_FLOOR;far.receiveShadow=true;far.name='woodland-outer-meadow';group.add(far);owned.geos.push(farGeo);owned.mats.push(farMat);
 // Distant non-playable layered hills with low-frequency organic silhouettes.
 const hillGeo=new T.SphereGeometry(1,26,13),hillMat=new T.MeshStandardMaterial({roughness:1}),hills=[];
 owned.geos.push(hillGeo);owned.mats.push(hillMat);
 const hillside=colors([0x94a783,0x8ba48b,0xa1b28d,0x70977d]);
 for(let ring=0;ring<2;ring++)for(let i=0;i<11;i++){
  const a=(i+unit(seed,ring,i,'hill')*.58)/11*6.28+ring*.22,rad=44+ring*25;
  const x=Math.cos(a)*rad,z=Math.sin(a)*rad,r=15+unit(seed,i,'hill-r')*12,h=5.2+unit(seed,i,ring,'hill-h')*6.3;
  hills.push({matrix:matrixFor(x,WOODLAND_FLOOR-h*.6,z,r,h,r*.82,a),color:hillside[(i+ring)%hillside.length]});
 }
 group.add(instanced(hillGeo,hillMat,hills,'woodland-distant-hills'));
 const tree=makeTrees(seedData,group,owned);
 const grassGeo=tuftGeometry(),grassMat=new T.MeshStandardMaterial({side:T.DoubleSide,vertexColors:true,roughness:1}),flowerGeo=flowerGeometry(),flowerMat=new T.MeshStandardMaterial({side:T.DoubleSide,roughness:.93}),stemGeo=new T.CylinderGeometry(.006,.008,1,4),stemMat=new T.MeshStandardMaterial({color:0x587d31,roughness:1});
 owned.geos.push(grassGeo,flowerGeo,stemGeo);owned.mats.push(grassMat,flowerMat,stemMat);
 const grassMesh=new T.InstancedMesh(grassGeo,grassMat,Math.max(1,seedData.grass.length));grassMesh.name='woodland-grass';grassMesh.receiveShadow=true;
 const flowerMesh=new T.InstancedMesh(flowerGeo,flowerMat,Math.max(1,seedData.flowers.length));flowerMesh.name='woodland-flowers';flowerMesh.receiveShadow=true;
 const stemMesh=new T.InstancedMesh(stemGeo,stemMat,Math.max(1,seedData.flowers.length));stemMesh.name='woodland-flower-stems';stemMesh.receiveShadow=true;
 group.add(grassMesh,flowerMesh,stemMesh);
 const skyGeo=new T.BufferGeometry();skyGeo.setAttribute('position',new T.Float32BufferAttribute([-1,-1,0,3,-1,0,-1,3,0],3));
 const skyMat=new T.ShaderMaterial({uniforms:U,vertexShader:CITY_SKY_VS,fragmentShader:CITY_SKY_FS,depthWrite:false,depthTest:true,depthFunc:T.LessEqualDepth,side:T.DoubleSide});
 const sky=new T.Mesh(skyGeo,skyMat);sky.name='woodland-sky';sky.renderOrder=999;sky.frustumCulled=false;group.add(sky);owned.geos.push(skyGeo);owned.mats.push(skyMat);
 // Explicit, neutral independent textures for shader slots inactive in forest.
 const ao=new T.Data3DTexture(new Uint8Array(8),2,2,2);ao.format=T.RedFormat;ao.needsUpdate=true;
 const field=new T.DataTexture(new Float32Array(16),2,2,T.RGBAFormat,T.FloatType);field.needsUpdate=true;
 owned.tex.push(ao,field);U.uAO.value=ao;U.uLightField.value=field;U.uLFRect.value.set(-1,-1,2,2);U.uAOMin.value.set(-40,0,-40);U.uAOInv.value.set(.01,.01,.01);
 U.uFa.value.set(1,1,1,1);U.uFb.value.set(1,0,0,0);U.uFc.value.set(0,1,1,2);
 const fog=new T.FogExp2(0xffffff,.045);let disposed=false,clearance=null,plantStats={},lastRevision=null,projectionCount=0;
 function setPreset(key){
  if(disposed)throw Error('WOODLAND_DISPOSED');const p=woodlandLight(key);
  // Actual near-tree branch/canopy triangles, no urban AO/shadow or fake wall.
  const profile=WOODLAND_SHADOW_PROFILES[state.treeShadow];
  const next=bakeSunDepth(tree.shadowTris,p.sunDir,profile.size),old=state.sun;
  U.uWoodlandShadowMode.value=profile.mode;state.bakes++;
  for(const [k,v] of Object.entries({uSunDir:p.sunDir,uSunCol:p.sunCol,uSkyCol:p.skyCol,uHorCol:p.horCol,uGndCol:p.gndCol,uFogCol:p.fogCol,uUrbanGlow:p.urbanGlow}))U[k].value.fromArray(v);
  for(const [k,v] of Object.entries({uSharedSky:1,uFogDen:p.fogDen,uExposure:p.exposure,uNight:p.night,uAmbI:p.ambI,uLampOn:0,uSignOn:0,uWetness:0,uMoon:p.moon}))U[k].value=v;
  U.uShadow.value=next.tex;U.uShU.value.copy(next.U);U.uShV.value.copy(next.V);U.uShMin.value.copy(next.min);U.uShScale.value.copy(next.scale);U.uShTexel.value=next.texelWorld;
  fog.color.setRGB(...p.fogCol);fog.density=key==='night'?.039:.027;state.sun=next;state.preset=key;old?.tex.dispose();return {ok:true};
 }
 function setTreeShadowProfile(key){
  if(disposed)throw Error('WOODLAND_DISPOSED');
  if(typeof key!=='string'||!Object.hasOwn(WOODLAND_SHADOW_PROFILES,key))throw Error('UNKNOWN_WOODLAND_SHADOW_PROFILE');
  if(key===state.treeShadow)return false;
  const previous=state.treeShadow,before=WOODLAND_SHADOW_PROFILES[previous],after=WOODLAND_SHADOW_PROFILES[key];
  state.treeShadow=key;
  try{
   if(before.size!==after.size)setPreset(state.preset);
   else U.uWoodlandShadowMode.value=after.mode;
  }catch(e){state.treeShadow=previous;throw e;}
  return true;
 }
 function treeShadowInfo(){
  return {profile:state.treeShadow,size:state.sun?.S,bytes:state.sun?.bytes,bakeMs:state.sun?.ms,bakes:state.bakes,reads:WOODLAND_SHADOW_PROFILES[state.treeShadow].reads,mode:U.uWoodlandShadowMode.value};
 }
 function setCelMode(mode,redraw){if(!Object.hasOwn(CEL,mode))throw Error('UNKNOWN_CEL_MODE');const old=state.celMode;state.celMode=mode;U.uFc.value.w=CEL[mode];try{redraw?.();}catch(e){state.celMode=old;U.uFc.value.w=CEL[old];throw e;}}
 function setCelAblation(patch={}){const a={...state.ablation,...patch};for(const k of ['hSuppress','albFlatten'])if(!Number.isFinite(a[k])||a[k]<0||a[k]>1)throw Error('INVALID_ABLATION');for(const k of ['macroBands','softSpec','procTex'])if(typeof a[k]!=='boolean')throw Error('INVALID_ABLATION');state.ablation=a;U.uAblate.value.set(a.hSuppress,a.albFlatten,+a.macroBands,+a.softSpec);U.uProcTex.value=+a.procTex;return {...a};}
 function sync(records,revision){
  if(disposed)throw Error('WOODLAND_DISPOSED');if(revision===lastRevision&&clearance)return false;
  clearance=woodlandClearance(records);const result=projectWoodland(seedData,clearance);
  result.grass.forEach((v,i)=>{const [x,y,z,yaw,h,w,t]=v;grassMesh.setMatrixAt(i,matrixFor(x,y,z,w,h,w,yaw));grassMesh.setColorAt(i,meadowColors[Math.min(meadowColors.length-1,Math.floor(t*meadowColors.length))]);});grassMesh.count=result.grass.length;
  result.flowers.forEach((v,i)=>{const [x,y,z,r,sx,sy,sz,yaw,R,G,B]=v;flowerMesh.setMatrixAt(i,matrixFor(x,y,z,r*sx,r*sy,r*sz,yaw));flowerMesh.setColorAt(i,new T.Color().setRGB(R,G,B));const h=Math.max(.035,y-WOODLAND_FLOOR);stemMesh.setMatrixAt(i,matrixFor(x,WOODLAND_FLOOR+h/2,z,1,h,1,yaw));});
  flowerMesh.count=stemMesh.count=result.flowers.length;
  for(const m of [grassMesh,flowerMesh,stemMesh]){m.instanceMatrix.needsUpdate=true;if(m.instanceColor)m.instanceColor.needsUpdate=true;m.computeBoundingSphere();}
  texture.image.data.set(colorGround(base,clearance));texture.needsUpdate=true;
  plantStats={grass:result.grass.length,flowers:result.flowers.length,doors:clearance.doors.length,paths:clearance.paths.length,loops:clearance.loops.length};lastRevision=revision;projectionCount++;return true;
 }
 function update(cam,time){U.uCam.value.copy(cam.position);U.uTime.value=time;const e=cam.matrixWorld.elements;U.uCamR.value.set(e[0],e[1],e[2]);U.uCamU.value.set(e[4],e[5],e[6]);U.uCamF.value.set(-e[8],-e[9],-e[10]);const t=Math.tan(T.MathUtils.degToRad(cam.fov)/2);U.uTan.value.set(t*cam.aspect,t);}
 function dispose(){if(disposed)return;disposed=true;group.traverse(o=>{if(o.isInstancedMesh)o.dispose();});for(const g of owned.geos)g.dispose();for(const m of owned.mats)m.dispose();for(const t of owned.tex)t.dispose();state.sun?.tex.dispose();group.clear();}
 function info(){return {seed,type:group.name,...plantStats,...tree.counts,shadowTriangles:tree.shadowTris.length/9,shadowBytes:state.sun?.bytes,urbanAO:false,urbanLights:U.uLCount.value,projectionCount,disposed,resources:{geometries:owned.geos.length,materials:owned.mats.length,textures:owned.tex.length+1},footY:WOODLAND_FLOOR};}
 try{setPreset(presetKey);sync([],null);}catch(e){dispose();throw e;}
 return {group,uniforms:U,state,groundMaterial:ground,fog,blockBatches:[],buildings:[],setPreset,setCelMode,setCelAblation,setTreeShadowProfile,treeShadowInfo,update,sync,dispose,info,light:woodlandLight,clearance:()=>clearance,seedData};
}
