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
const WORLD_Z = new THREE.Vector3(0, 0, 1);
const finite3 = p => Array.isArray(p) && p.length === 3 && p.every(Number.isFinite);
const VERTEX = `
  uniform vec2 resolution;
  varying vec2 bladeUV;
  varying vec2 screenOffset;
  varying float halfWidth;
  void main() {
    // Same centerline as SweptBlade. Only the thickness faces the eye: using
    // a billboard for the whole cut would let it swivel when the camera moves.
    vec4 center = projectionMatrix * modelViewMatrix * vec4(0., 0., 0., 1.);
    vec4 axis = projectionMatrix * modelViewMatrix * vec4(1., .4, 0., 0.);
    // The visual tips extend beyond the physical blade. Shorten that extra
    // reach symmetrically if one tip would cross the eye; the actual core
    // retains its own near gate below. Never stretch forward along velocity.
    float safeSpan = (center.w - .85) / max(.0001, abs(axis.w));
    float span = clamp(safeSpan, 1., abs(position.x));
    vec4 clip = center + sign(position.x) * span * axis;
    vec2 tangent = (axis.xy * center.w - center.xy * axis.w) * resolution;
    float arc = length(tangent);
    vec2 normal = vec2(-tangent.y, tangent.x) / max(arc, .0001);
    // A fully edge-on or camera-crossing cut must not become a fullscreen quad.
    float halfLength = .5 * arc / max(.0001, center.w * center.w);
    float nearGate = smoothstep(.25, .85, center.w - abs(axis.w));
    float areaGate = nearGate * smoothstep(1., 6., halfLength);
    // More reach, not a thicker beam. Preserve a legible hairline at distance.
    halfWidth = clamp(.018 * span * halfLength, 2.20, 6.) * areaGate;
    clip.xy += normal * (2. * uv.y - 1.) * (2. * halfWidth) * clip.w / resolution;
    gl_Position = clip;
    bladeUV = uv;
    // Interpolate in homogeneous space. A perspective-correct varying of an
    // already divided offset would shift the fade *off* the center obliquely.
    screenOffset = clip.xy - clip.w * center.xy / max(.001, center.w);
  }
`;
const FRAGMENT = `
  uniform float strength;
  uniform float front;
  varying vec2 bladeUV;
  varying vec2 screenOffset;
  varying float halfWidth;
  void main() {
    // The tip crosses once, leaving a thinner incision. The two edges share
    // one width function, keeping their midpoint on the exact physical axis.
    float t = bladeUV.x;
    float behind = front - t;
    float tip = 1. - smoothstep(.035, .34, behind);
    float taper = smoothstep(0., .30, t) * smoothstep(0., .24, 1. - t);
    float width = halfWidth * sqrt(taper) * (.65 + .35 * tip)
      * smoothstep(0., .060, behind);
    float edge = abs(2. * bladeUV.y - 1.) * halfWidth;
    float ink = 1. - smoothstep(max(0., width - .72), width + .20, edge);
    float areaGate = 1. - smoothstep(.68, .93, length(screenOffset) * gl_FragCoord.w);
    float k = ink * areaGate * strength * smoothstep(0., .45, width);
    if (k < .008) discard;
    gl_FragColor = vec4(0.,0.,0.,-k);
  }
`;

function seamGeometry() {
  // Duplicate the centerline only for signed screen-width extrusion in VERTEX.
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute([
    -1,-.4,0, -1,-.4,0, 1,.4,0, 1,.4,0
  ], 3));
  g.setAttribute("uv", new THREE.Float32BufferAttribute([0,0, 0,1, 1,0, 1,1], 2));
  g.setIndex([0,1,2, 1,3,2]);
  // Expand the visual silhouette only. This also gives Three the correct
  // culling bounds; shot.radius, the lock and contact receipts are untouched.
  return g.scale(2.5, 2.5, 1);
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
      vertexShader:VERTEX,fragmentShader:FRAGMENT,
      uniforms:{strength:{value:0},front:{value:0},resolution:{value:new THREE.Vector2(1,1)}},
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
    const viewport = new THREE.Vector4();
    this.mesh.onBeforeRender = renderer => {
      renderer.getCurrentViewport(viewport);
      mat.uniforms.resolution.value.set(Math.max(1, viewport.z), Math.max(1, viewport.w));
    };
    this.direction=new THREE.Vector3();
    this.reset();
  }
  reset(){
    this.id=null;
    this.age=0;
    this.tail=null;
    this.mesh.visible=false;
    this.mesh.material.uniforms.strength.value=0;
    this.mesh.material.uniforms.front.value=0;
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
    const reduced=this.reducedMotion(), hold=reduced ? .07 : .115, end=reduced ? .18 : .30;
    // Start slightly open so even the first observed sample has a visible tip.
    // Same-shot WS packets update the pose without restarting the reveal.
    this.mesh.material.uniforms.front.value = reduced ? 1.4 : Math.min(1.4, .13 + this.age / .085);
    const alpha=Math.max(0,Math.min(1,(end-this.age)/(end-hold)))*(reduced ? .32 : 1.0)
      *(this.tail===null?1:1-this.tail/.12);
    this.mesh.material.uniforms.strength.value=alpha;
    this.mesh.visible=alpha>.008;
  }
}
