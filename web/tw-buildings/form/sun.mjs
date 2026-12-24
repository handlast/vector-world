// Bake a preview-only orthographic directional depth map from the exact drawn triangles once.
// Y-up metres. This does not add light data to gameplay or run per display frame.
import * as THREE from 'three';
export function bakeSun(pos,idx,S=256){
 const L=new THREE.Vector3(-.55,.96,-.72).normalize(),U=new THREE.Vector3().crossVectors(new THREE.Vector3(0,1,0),L).normalize(),V=new THREE.Vector3().crossVectors(L,U);
 const p=new THREE.Vector3(), uv=[],lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity];
 for(let i=0;i<pos.length;i+=3){p.fromArray(pos,i);const q=[p.dot(U),p.dot(V),p.dot(L)];for(let j=0;j<3;j++){lo[j]=Math.min(lo[j],q[j]);hi[j]=Math.max(hi[j],q[j]);}uv.push(q)}
 lo.forEach((_,i)=>{lo[i]-=.15;hi[i]+=.15});const scale=hi.map((a,i)=>1/(a-lo[i]));
 for(const q of uv)q.forEach((n,i)=>q[i]=(n-lo[i])*scale[i]*(i===2?1:S));
 const d=new Float32Array(S*S),cross=(a,b,c,h)=>(b[0]-a[0])*(h-a[1])-(b[1]-a[1])*(c-a[0]);
 for(let t=0;t<idx.length;t+=3){
  const a=uv[idx[t]],b=uv[idx[t+1]],c=uv[idx[t+2]],A=cross(a,b,c[0],c[1]);if(Math.abs(A)<1e-8)continue;
  const x0=Math.max(0,Math.floor(Math.min(a[0],b[0],c[0]))),x1=Math.min(S-1,Math.ceil(Math.max(a[0],b[0],c[0]))),y0=Math.max(0,Math.floor(Math.min(a[1],b[1],c[1]))),y1=Math.min(S-1,Math.ceil(Math.max(a[1],b[1],c[1])));
  for(let y=y0;y<=y1;y++)for(let x=x0;x<=x1;x++){let u=cross(b,c,x+.5,y+.5)/A,v=cross(c,a,x+.5,y+.5)/A,w=1-u-v;if(Math.min(u,v,w)>=0)d[y*S+x]=Math.max(d[y*S+x],u*a[2]+v*b[2]+w*c[2]);}
 }
 const bytes=new Uint8Array(S*S*4);for(let i=0;i<d.length;i++){const n=Math.round(d[i]*65535);bytes[i*4]=n>>8;bytes[i*4+1]=n&255;bytes[i*4+3]=255}
 const tex=new THREE.DataTexture(bytes,S,S);tex.needsUpdate=true;
 return {uDepth:{value:tex},uSunU:{value:U},uSunV:{value:V},uSunL:{value:L},uSunMin:{value:new THREE.Vector3(...lo)},uSunScale:{value:new THREE.Vector3(...scale)}};
}
