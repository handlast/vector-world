/* An optional appearance pass for immutable 1 m TW samples only. No world writes. */
import * as THREE from 'three';

// Finish changes the response to light, NOT the albedo, which is the original
// author RGB in VEC1 (including per-sample palette overrides and trim accents).
const groups = [
  'wall_plaster shrine_wall bunting_a bunting_b',
  'wall_stone quoin foundation path_stone arch_voussoir rubble chimney',
  'timber roof_trim bridge_deck platform fence door window_frame pillar stair ladder bunting_rope',
  'roof_tile roof_slate shrine_roof',
  'window_glass',
  'terrain terrain_moss vine flower',
  'water',
  'drain_grate',
];
const finishes = new Map(groups.flatMap((s,i)=>s.split(' ').map(r=>[r,i])));
const steps = [[-1,0,0],[1,0,0],[0,-1,0],[0,1,0],[0,0,-1],[0,0,1]];
export function surfaceData(layer,item,table,verifiedSha) {
  const rec=table.samples[item.id], n=item.voxels;
  if (table.schema!==1 || rec?.sha256!==verifiedSha || item.sha256!==verifiedSha || rec.source!==item.source ||
      n!==layer.geometry.instanceCount) throw Error('材质角色与当前建筑帧不匹配');
  const labels=Uint8Array.from(atob(rec.labels),c=>c.charCodeAt(0));
  if(labels.length!==n) throw Error('角色数量不一致');
  const p=layer.posArray, xyz=i=>[p[3*i],p[3*i+1],p[3*i+2]];
  const occupied=new Set(), attrs=new Uint8Array(n*2);
  for(let i=0;i<n;i++){
    const pt=xyz(i), key=pt.join(','), finish=finishes.get(table.roles[labels[i]]);
    if(finish===undefined || !pt.every(Number.isSafeInteger) || occupied.has(key) || layer.colorArray[i*4+3]!==42)
      throw Error('非受支持的 TW 角色或 1m 单元，保留原版');
    occupied.add(key); attrs[2*i]=finish;
  }
  for(let i=0;i<n;i++){
    const [x,y,z]=xyz(i);
    for(let k=0;k<6;k++){
      const [a,b,c]=steps[k];
      if(occupied.has([x+a,y+b,z+c].join(','))) attrs[2*i+1]|=1<<k;
    }
  }
  return attrs;
}

const vertexTail = `
#undef main
attribute vec2 twFinishMask;
varying float twFinish;
void main() {
  twOriginalVertex();
  twFinish = twFinishMask.x;
  if(vVisible < .5) return;
  int mask = int(twFinishMask.y + .5);
  vec3 joint = vec3((mask & (position.x < 0. ? 1 : 2)) != 0 ? 1. : 0.,
                    (mask & (position.y < 0. ? 4 : 8)) != 0 ? 1. : 0.,
                    (mask & (position.z < 0. ? 16 : 32)) != 0 ? 1. : 0.);
  // The wire stores 42/255 * 6 m, i.e. 0.988235 m. Meet the neighbour at
  // its midpoint only on touching sides. No expansion into empty cells.
  vWorldPos += frameWorld(position * joint * (1.0-instanceColorScale.a*uMaxScale));
  gl_Position = projectionMatrix * viewMatrix * vec4(vWorldPos,1.);
}`;

const fragment = `
varying float vVisible;
varying float twFinish;
varying vec3 vColor;
varying vec3 vWorldPos;
varying vec3 vNormalWorld;
uniform float twPhase;
uniform vec3 uKeyDir;
float ih(vec3 p) {
 p=fract(p*.1031); p+=dot(p,p.yzx+33.33); return fract((p.x+p.y)*p.z);
}
// World-metre continuous noise: filtered out as a feature shrinks below a pixel.
float grain(vec3 p){
 vec3 q=floor(p), t=fract(p); t=t*t*(3.-2.*t);
 return mix(mix(mix(ih(q),ih(q+vec3(1,0,0)),t.x),mix(ih(q+vec3(0,1,0)),ih(q+vec3(1,1,0)),t.x),t.y),
            mix(mix(ih(q+vec3(0,0,1)),ih(q+vec3(1,0,1)),t.x),mix(ih(q+vec3(0,1,1)),ih(q+1.),t.x),t.y),t.z)-.5;
}
void main(){
 if(vVisible<.5) discard;
 int f=int(twFinish+.5);
 vec3 n=normalize(vNormalWorld), v=normalize(cameraPosition-vWorldPos), k=normalize(uKeyDir);
 vec3 p=vWorldPos + vec3(twPhase,twPhase*.3,twPhase*.7);
 vec3 scale=f==2 ? vec3(6.1,.57,2.7) : vec3(f==1 ? 3.4 : f==5 ? 4.8 : 2.1);
 float detail=grain(p*scale)*(1.-smoothstep(.15,.65,length(fwidth(p*scale))));
 float patina=grain(p*.29);
 float relief=f==1 ? .14 : f==2 ? .12 : f==5 ? .17 : .055;
 vec3 base=vColor*(1.+detail*relief+patina*.085);
 // The same stable tint falls on the whole building rather than on each block.
 base*=mix(vec3(1.012,.997,.973),vec3(.982,1.,1.018),fract(twPhase*.197));
 vec3 light=mix(vec3(.70,.73,.79),vec3(1.04,1.02,.96),max(0.,dot(n,k)));
 vec3 color=base*light;
 if(f==4 || f==6 || f==7){
    float edge=pow(1.-max(0.,dot(n,v)),3.);
    float shine=pow(max(0.,dot(n,normalize(v+k))),f==7 ? 24. : 48.);
    color=mix(color,vec3(.65,.78,.84),.11+.25*edge)+vec3(.22)*shine;
 }
 gl_FragColor=vec4(clamp(color,0.,1.),1.);
}`;

export function installSurface(layer,item,attrs,maxSamples=item.voxels){
  const original=layer.fillMaterial;
  const mesh=layer.fillMesh, outline=layer.outlineMesh, oldVisible=outline.visible;
  // prepareView uses a compacted draw stream; role i is NOT necessarily draw slot i.
  const slot=new Map();
  for(let i=0;i<item.voxels;i++) slot.set(layer.posArray.subarray(3*i,3*i+3).join(','),i);
  let enabled=false, lastPos=null, lastVersion=-1;
  const mat=new THREE.ShaderMaterial({uniforms:{...original.uniforms,
    twPhase:{value:(parseInt(item.source.slice(0,8),16)%4096)/64}},
    vertexShader:'#define main twOriginalVertex\n'+original.vertexShader+vertexTail,
    fragmentShader:fragment, side:original.side,depthWrite:original.depthWrite,depthTest:original.depthTest});
  return {
    set(on){ enabled=on; mesh.material=on?mat:original; outline.visible=on?false:oldVisible; },
    afterPrepare(){
      if(!enabled) return;
      const geom=mesh.geometry, pos=geom.getAttribute('instancePos');
      if(lastPos===pos && lastVersion===pos.version) return;
      let attr=geom.getAttribute('twFinishMask');
      if(!attr){
        attr=new THREE.InstancedBufferAttribute(new Uint8Array(maxSamples*2),2,false);
        geom.setAttribute('twFinishMask',attr.setUsage(THREE.DynamicDrawUsage));
      }
      if(geom.instanceCount>attr.count) throw Error('材质角色缓存不够');
      for(let j=0;j<geom.instanceCount;j++){
        const p=3*j, i=slot.get([pos.array[p],pos.array[p+1],pos.array[p+2]].join(','));
        if(i===undefined) throw Error('视锥剔除后的绘制位置不属于当前样板');
        attr.array[2*j]=attrs[i*2]; attr.array[2*j+1]=attrs[i*2+1];
      }
      attr.clearUpdateRanges(); if(geom.instanceCount) attr.addUpdateRange(0,geom.instanceCount*2);
      attr.needsUpdate=true; lastPos=pos; lastVersion=pos.version;
    },
    dispose(){ enabled=false; mesh.material=original; outline.visible=oldVisible; mat.dispose(); }
  };
}
