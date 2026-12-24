import * as THREE from 'three';
import {bakeSun} from './sun.mjs';
// Single batched render-only surface. The part ranges share the same indexed triangles
// used by rayPick and the GL draw. No VEC1 extension, simulation or physics registration.
export function bake(parts,{clay=false}={}){
 const pos=[],norm=[],col=[],idx=[],ranges=[];
 for(const p of parts){
  const co=Math.cos(p.yaw),si=Math.sin(p.yaw),[ox,oz]=p.origin;
  const v=(a,z)=>[ox+co*a[0]+si*z,a[1],oz-si*a[0]+co*z], n=p.poly.length;
  const a=p.poly.map(u=>v(u,p.z[0])),b=p.poly.map(u=>v(u,p.z[1]));
  const color=clay?0xc9bda8:p.color, rgb=[16,8,0].map(n=>(color>>n&255)/255),begin=idx.length;
  function face(points){
   const [a,b,c]=points,e=b.map((x,i)=>x-a[i]),f=c.map((x,i)=>x-a[i]),n=[e[1]*f[2]-e[2]*f[1],e[2]*f[0]-e[0]*f[2],e[0]*f[1]-e[1]*f[0]],len=Math.hypot(...n);
   if(len<1e-8)throw Error('degenerate '+p.id);
   const base=pos.length/3;
   for(const pt of points){pos.push(...pt);norm.push(...n.map(x=>x/len));col.push(...rgb)}
   for(let i=1;i<points.length-1;i++)idx.push(base,base+i,base+i+1);
  }
  face([...a].reverse());face(b);for(let i=0;i<n;i++){let k=(i+1)%n;face([a[i],a[k],b[k],b[i]])}
  ranges.push({id:p.id,start:begin,end:idx.length});
 }
 const geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.Float32BufferAttribute(pos,3));geometry.setAttribute('normal',new THREE.Float32BufferAttribute(norm,3));
 geometry.setAttribute('partTint',new THREE.Float32BufferAttribute(col,3));geometry.setIndex(idx);
 geometry.computeBoundingBox();geometry.computeBoundingSphere();
 const material=new THREE.ShaderMaterial({uniforms:bakeSun(pos,idx),vertexShader:`attribute vec3 partTint;varying vec3 vColor;varying vec3 vNormal;varying vec3 vWorld;
 void main(){vColor=partTint;vNormal=normal;vWorld=position;gl_Position=projectionMatrix*viewMatrix*vec4(position,1.);}`,
 fragmentShader:`varying vec3 vColor;varying vec3 vNormal;varying vec3 vWorld;
 uniform sampler2D uDepth; uniform vec3 uSunU,uSunV,uSunL,uSunMin,uSunScale;
 void main(){vec3 n=normalize(vNormal);vec3 uv=(vec3(dot(vWorld,uSunU),dot(vWorld,uSunV),dot(vWorld,uSunL))-uSunMin)*uSunScale;
 float diffuse=max(dot(n,uSunL),0.);float visibility=0.;
 for(int i=-1;i<=1;i++)for(int j=-1;j<=1;j++){vec2 center=(floor(uv.xy*256.)+vec2(float(i)+.5,float(j)+.5))/256.;vec2 rg=texture2D(uDepth,center).rg;float dep=dot(rg,vec2(65280.,255.))/65535.;vec2 delta=(center-uv.xy)/uSunScale.xy;float dz=-dot(delta,vec2(dot(n,uSunU),dot(n,uSunV)))/max(.10,dot(n,uSunL));visibility+=step(dep,uv.z+(dz+.033)*uSunScale.z)/9.;}
 float sky=.51+.09*n.y;vec3 c=vColor*(sky+.48*diffuse*visibility)+vec3(.018,.022,.030);
 gl_FragColor=vec4(c,1.);}`});
 material.addEventListener("dispose",()=>material.uniforms.uDepth.value.dispose());const mesh=new THREE.Mesh(geometry,material);mesh.userData.ranges=ranges;return mesh;
}
export function memberOnHit(mesh,h){let i=h.faceIndex*3;return mesh.userData.ranges.find(r=>r.start<=i&&i<r.end)?.id??null}
