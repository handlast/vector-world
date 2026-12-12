// The seam writes only a negative coverage value into scene alpha. The existing
// output pass uses this signed value *after* tone mapping and the sRGB transfer.
// It therefore inverts the displayed image, not a light/texture painted on a
// blade. No extra frame copy or fullscreen pass. Opaque foreground occludes it.
import * as THREE from "three";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";

export function preserveCutMask(bloom) {
  // Same non-premultiplied additive RGB as UnrealBloomPass; leave alpha alone.
  const m=bloom.blendMaterial;
  m.blending=THREE.CustomBlending; m.blendSrc=THREE.SrcAlphaFactor; m.blendDst=THREE.OneFactor;
  m.blendSrcAlpha=THREE.ZeroFactor; m.blendDstAlpha=THREE.OneFactor;
  return bloom;
}

export class WorldSlashOutputPass extends OutputPass {
  constructor() {
    super();
    // Keep the vendored OutputPass color operators intact. Its last brace ends
    // main(). The framebuffer is opaque, as it was before we carried coverage.
    this.material.fragmentShader=this.material.fragmentShader.replace(/}\s*$/, `
      float cutCoverage=clamp(-gl_FragColor.a,0.,1.);
      // A black-and-white film negative of the *displayed* image. Inverting
      // R/G/B independently would turn pink sky green. Keep the slit interior
      // strictly neutral even in reduced motion; only the feather mixes color.
      float sceneLuma=dot(clamp(gl_FragColor.rgb,0.,1.),vec3(.2126,.7152,.0722));
      float negativeLuma=mix(sceneLuma,1.-sceneLuma,cutCoverage);
      gl_FragColor.rgb=mix(gl_FragColor.rgb,vec3(negativeLuma),smoothstep(0.,.30,cutCoverage));
      gl_FragColor.a=1.;
    }`);
  }
}
const X_SECTIONS = 24;
const WORLD_Z = new THREE.Vector3(0, 0, 1);
const finite3 = p => Array.isArray(p) && p.length === 3 && p.every(Number.isFinite);
const VERTEX = `
  varying vec2 bladeUV;
  varying vec4 screenPos;
  varying vec4 centerPos;
  void main() {
    bladeUV = uv;
    vec4 center = modelViewMatrix*vec4(0.,0.,0.,1.);
    centerPos = projectionMatrix*center;
    screenPos = projectionMatrix*modelViewMatrix*vec4(position,1.);
    gl_Position = screenPos;
  }
`;
const FRAGMENT = `
  uniform float strength;
  varying vec2 bladeUV;
  varying vec4 screenPos;
  varying vec4 centerPos;
  void main() {
    // Prevent a near-plane intersection from ever inverting the entire viewport.
    if (centerPos.w < 0.8) discard;
    vec2 offset = screenPos.xy/screenPos.w-centerPos.xy/centerPos.w;
    float areaGate = 1.-smoothstep(.30,.47,length(offset));
    float mid = abs(bladeUV.y*2.-1.);
    float ink = 1.-smoothstep(.67,1.,mid);
    float k = ink*areaGate*strength;
    if (k < .008) discard;
    gl_FragColor=vec4(0.,0.,0.,-k);
  }
`;

function seamGeometry() {
  const vertices=[],uv=[],idx=[];
  for (let i=0;i<=X_SECTIONS;i++) {
    const t=i/X_SECTIONS, x=t*2-1;
    const aperture=Math.pow(Math.max(0,1-Math.abs(x)),.75)*(1.0+.24*x);
    const notch=(Math.sin(t*17.+.4)*.028+Math.sin(t*32.+1.5)*.012)*aperture;
    // A planar fracture in the blade plane, not a pipe pointing out of the palm.
    // Rear lip pulls away in depth so the silhouette also reads from the side.
    vertices.push(x, x*.40+notch-aperture*.13, -aperture*.16,
                  x, x*.40+notch+aperture*.11,  aperture*.04);
    uv.push(t,0,t,1);
    const j=i*2;
    if (i<X_SECTIONS) idx.push(j,j+1,j+2,j+1,j+3,j+2);
  }
  const g=new THREE.BufferGeometry();
  g.setAttribute('position',new THREE.Float32BufferAttribute(vertices,3));
  g.setAttribute('uv',new THREE.Float32BufferAttribute(uv,2));
  g.setIndex(idx);
  return g;
}

export function isWorldSlashShot(shot) {
  return !!(shot && shot.skill === "world_cutting_slash" && typeof shot.id === "string"
    && finite3(shot.pos) && finite3(shot.velocity) && shot.velocity.some(v=>Math.abs(v)>1e-5)
    && Array.isArray(shot.world_slash_lock) && shot.world_slash_lock.length === 2
    && shot.world_slash_lock.every(finite3));
}

export class WorldSlashNegative {
  constructor(reducedMotion=()=>globalThis.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches ?? false) {
    this.reducedMotion=reducedMotion;
    const mat=new THREE.ShaderMaterial({
      vertexShader:VERTEX,fragmentShader:FRAGMENT,uniforms:{strength:{value:0}},
      transparent:true,depthTest:true,depthWrite:false,side:THREE.DoubleSide,toneMapped:false,
      blending:THREE.CustomBlending,blendEquation:THREE.AddEquation,
      blendSrc:THREE.ZeroFactor,blendDst:THREE.OneFactor,
      blendSrcAlpha:THREE.OneFactor,blendDstAlpha:THREE.ZeroFactor
    });
    // Three's transparent double-sided default draws two passes, which would
    // invert a pixel twice. Our slit has one surface and one draw.
    mat.forceSinglePass=true;
    this.mesh=new THREE.Mesh(seamGeometry(),mat);
    this.mesh.name='world-slash-local-negative';
    this.mesh.renderOrder=8;
    this.direction=new THREE.Vector3();
    this.reset();
  }
  reset(){
    this.id=null;
    this.age=0;
    this.tail=null;
    this.mesh.visible=false;
    this.mesh.material.uniforms.strength.value=0;
  }
  sync(shot){
    if (!isWorldSlashShot(shot)){
      // A fast projectile may exist in just one WS snapshot. Expose its last
      // observed world-space position briefly even if two packets arrive
      // before the next draw. Never infer a destination or follow its victim.
      if (this.id && this.tail === null) this.tail=0;
      return;
    }
    if(this.id!==shot.id){this.id=shot.id;this.age=0;}
    this.tail=null;
    this.mesh.position.fromArray(shot.pos);
    this.mesh.quaternion.setFromUnitVectors(WORLD_Z,this.direction.fromArray(shot.velocity).normalize());
    const r=Number.isFinite(shot.radius)?shot.radius:2.6;
    this.mesh.scale.setScalar(Math.max(.1,Math.min(r,5.0)));
    this.update(0);
  }
  update(dt){
    if (!this.id) return;
    dt=Math.max(0,Number.isFinite(dt)?dt:0);
    this.age+=dt;
    if (this.tail!==null) {
      this.tail+=dt;
      if(this.tail>=.12){this.reset();return;}
    }
    // A single release beat with a gentle decay (no oscillations or strobe).
    const reduced=this.reducedMotion(), hold=reduced ? .07 : .16, end=reduced ? .18 : .36;
    const alpha=Math.max(0,Math.min(1,(end-this.age)/(end-hold)))*(reduced ? .32 : 1.0)
      *(this.tail===null?1:1-this.tail/.12);
    this.mesh.material.uniforms.strength.value=alpha;
    this.mesh.visible=alpha>.008;
  }
}
