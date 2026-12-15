import * as THREE from "three";
import { CITY_OUTER_CELL_WIDTH } from "./city_floor_layout.js";

// A single batch of copies of surviving VEC1 faces. Never bridge empty space,
// re-sculpt the terrain, or invent a second set of collision / support bodies.
const LIMIT = 192;
const profiles = new Map([["dent",0],["groove",1],["spall",2],["lift",3]]);
const vertexShader = /* glsl */ `
  attribute vec3 cell, extent;
  attribute vec4 originRadius, style;
  varying vec3 delta, n;
  varying vec4 fx;
  void main() {
    vec3 world = cell + extent * position;
    delta = (world - originRadius.xyz) / originRadius.w;
    n = normal;
    fx = style;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(world,1.);
  }
`;
const fragmentShader = /* glsl */ `
  varying vec3 delta, n;
  varying vec4 fx;
  float hash(float x) { return fract(sin(x*43.735)*256.57); }
  void main() {
    bool ground = fx.y > .5;
    // Carry the fracture continuously over exposed steps in the bowl.
    // Hidden faces stay depth-tested; never paint the underside.
    bool flank = ground && abs(n.y)<.5;
    if (ground && (n.y<-.5 || (flank && (fx.x==1. || fx.x==3.)))) discard;
    vec2 p = (ground || abs(n.y)>.5) ? delta.xz : abs(n.x)>.5 ? delta.zy : delta.xy;
    float t = length(p);
    float r = ground ? t : length(delta);
    if (r > 1.62) discard;
    // Faceted wedges with a broken, forked seam. Coordinates are shared
    // through all cells, including across height steps on a deformed road.
    float a = (atan(p.y,p.x+.00001)/6.2831853+.5)*11.;
    float seed = fx.w;
    float band = t*7.;
    float bend = mix(hash(floor(band)+seed),hash(floor(band)+1.+seed),fract(band))-.5;
    float ray = a + .28*bend + .035*abs(fract(t*13.)-.5);
    float sector = floor(ray);
    float stone = hash(sector+seed);
    float ridge = .65 + .17*stone + .19*abs(fract(ray)-.5);
    float fork = abs(fract(ray)-.5-(t-.41)*.77);
    float edge = min(abs(fract(ray)-.5),t>.41 ? fork+.014 : 1.);
    float dist = min(t*edge*.57,abs(r-ridge)*.8);
    float chip = 1.-smoothstep(.004,.017+fwidth(t)*.45,dist);
    float bowl = (1.-smoothstep(.22,ridge+.13,r))*(.95-.66*stone);
    float lip = (1.-smoothstep(.012,.095,abs(r-ridge-.047)))*(.28+.39*stone);
    if (fx.x == 1.) {
      // Match the authoritative ground cut normal / trench direction.
      vec2 along = vec2(cos(seed),sin(seed));
      float side = dot(p,vec2(-along.y,along.x));
      float d = abs(side + .008*sin(30.*dot(p,along)));
      chip = 1.-smoothstep(.013,.032,d);
      bowl = (1.-smoothstep(.04,.23,d))*.65;
      lip = (1.-smoothstep(.0,.05,abs(side-.07)))*.69;
    } else if (fx.x == 2.) {
      bowl = (1.-smoothstep(.54,1.02,r))*.8;
      lip *= .5;
    } else if (fx.x == 3.) {
      lip = (1.-smoothstep(.16,.8,r))*.47;
      bowl = (1.-smoothstep(.0,.22,abs(r-.87)))*.56;
    }
    if (ground && (fx.x==0. || fx.x==2.)) {
      // A pressure bowl shows crushed radial facets. The erased core
      // instead reads as a clean hollow with a narrow fractured shoulder.
      float bevel = smoothstep(.32,.80,r)*(1.-smoothstep(.80,1.,r));
      float key = dot(normalize(p+vec2(.001)),vec2(-.8,.6));
      lip += bevel*max(0.,key)*(.27+.21*stone);
      bowl += bevel*max(0.,-key)*.32;
      if (fx.x==2.) chip *= smoothstep(.32,.74,r);
      if (flank) { bowl=max(bowl,.54); lip*=.35; }
    }
    float fade = 1.-smoothstep(ground?.91:1.12,ground?1.17:1.58,r);
    float shadow = max(bowl,chip*.98);
    vec3 color = mix(vec3(.014,.012,.023),vec3(.79,.73,.62),lip*(1.-chip));
    gl_FragColor=vec4(color, max(shadow,lip)*fade*min(1.,fx.z+.22));
    #include <colorspace_fragment>
  }
`;

export class VectorSurfaceRelief {
  constructor(layer) {
    this.layer=layer;
    const geo = new THREE.InstancedBufferGeometry().copy(new THREE.BoxGeometry());
    this.attrs = [3,3,4,4].map(n=>new THREE.InstancedBufferAttribute(new Float32Array(LIMIT*n),n).setUsage(THREE.DynamicDrawUsage));
    ["cell","extent","originRadius","style"].forEach((key,i)=>geo.setAttribute(key,this.attrs[i]));
    this.mesh = new THREE.Mesh(geo,new THREE.ShaderMaterial({
      vertexShader, fragmentShader, transparent:true, depthWrite:false,
      polygonOffset:true, polygonOffsetFactor:-1, polygonOffsetUnits:-1,
    }));
    this.mesh.name="vector-contact-relief";
    this.mesh.frustumCulled=false;
    this.mesh.renderOrder=10;
    layer.group.add(this.mesh);
    this.clear();
  }
  clear() {
    this.signature="";
    this.mesh.visible=false;
    this.mesh.geometry.instanceCount=0;
  }
  sync(rows) {
    if (!rows?.length) return this.clear();
    const layer=this.layer;
    // A scale-only deletion need not move the instance. Do not leave
    // floating relief after a color/scale delta or a full scene reset.
    const signature=layer.posAttr.version+":"+(layer.colorAttr?.version ?? 0)+":"+
      layer.geometry.instanceCount+":"+JSON.stringify(rows);
    if (this.signature === signature) return;
    this.signature=signature;
    const [cell,extent,origin,style]=this.attrs;
    const uniforms=layer.fillMaterial.uniforms;
    const seen=new Set();
    let count=0;
    for (const [shape,point,r,ground,gain,angle,ids] of rows.slice(0,8)) {
      if (!profiles.has(shape) || !(r>0 && r<=24)) continue;
      // All cells from a hit share a spatially stable seed, including replays.
      const seed=shape==="groove" ? angle : (point[0]*.37+point[2]*.23+point[1]*.51)%6;
      for (const i of ids) {
        if (count>=LIMIT) break;
        if (i<0 || i>=layer.geometry.instanceCount || seen.has(i) || layer.surveyCovered?.[i]) continue;
        const s=layer.colorArray[4*i+3]*uniforms.uMaxScale.value/255;
        if (!s) continue;
        const y=layer.posArray[3*i+1];
        const outer=layer.outerFloorArray[i];
        const flat=uniforms.uFlattenGround.value>.5;
        const w=flat && outer ? (outer>1.5 ? 11.90 : CITY_OUTER_CELL_WIDTH) : s;
        const h=flat && (outer || (y>-.35 && y<.45)) ? s*.28 : s;
        cell.setXYZ(count,layer.posArray[3*i],y,layer.posArray[3*i+2]);
        extent.setXYZ(count,w,h,w);
        origin.setXYZW(count,...point,r);
        style.setXYZW(count,profiles.get(shape),Number(ground),gain,seed);
        seen.add(i);
        ++count;
      }
    }
    for (const a of this.attrs) a.needsUpdate=true;
    this.mesh.geometry.instanceCount=count;
    this.mesh.visible=count>0;
  }
}
