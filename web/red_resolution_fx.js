import * as THREE from "three";
import { makeBurstSplinters } from "./orb_burst_splinters.js";

// One reusable, depth-tested quad per active receipt, not an emitter per spark.
// Work in view space so the closed annulus never goes edge-on in first person.
const vertexShader = `
  varying vec2 v;
  void main(){
    v = position.xy;
    vec4 center = modelViewMatrix * vec4(0.,0.,0.,1.);
    float radius = length(modelMatrix[0].xyz);
    // At melee range leave the periphery clear instead of a full-screen flash.
    // A small convex crown brings the hot edge out of a contacted face,
    // while depth testing still hides the far side behind intact geometry.
    float width = min(radius, max(.1, -center.z * .54));
    center.xy += v * width;
    center.z += width * .085 * max(0., 1.-dot(v,v));
    gl_Position = projectionMatrix * center;
  }
`;

const fragmentShader = `
  varying vec2 v;
  uniform float age;
  uniform float phase;
  uniform bool decay;
  void main(){
    float r = length(v);
    if (r > 1.) discard;
    float a = atan(v.y, v.x + 1.e-6);
    float aa = clamp(fwidth(r), .003, .055);
    float fade = 1. - smoothstep(.38, 1., age);
    float spin = a + phase + .5 * age;
    float zig = sin(7.*spin + 5.*age) + .45*sin(17.*spin) + .26*sin(39.*spin);
    float front = decay ? .56 - .38 * age : .16 + .62*(1.-pow(1.-age, 3.));
    float d = abs(r - front * (1. + .043*zig));
    float arc = (1. - smoothstep(.005, .019 + aa, d))
               * smoothstep(-.6, .27, sin(spin*4.+.95*zig));
    float ring = 1. - smoothstep(.004, .023 + aa, abs(r-front));
    float core = 1. - smoothstep(.085, .23 + aa, r / max(.05, 1.-age));
    float bloom = exp(-4.8*r) + .45 * exp(-18.*d);
    float shards = 0.;
    if (!decay) {
      // Tapered radial teeth tear free as the pressure front clears the core.
      float lane = fract(15.*a/6.283185 + phase + .16*sin(7.*a+phase)) - .5;
      float tip = max(.46, front + .089 + .13 * sin(8.*a+phase));
      float base = min(tip-.09, .045 + .65 * age);
      float along = smoothstep(base,tip,r);
      float width = .16 + .13 * sin(5.*a-phase) + .06 * sin(9.*a);
      shards = smoothstep(base,base+.12,r) * (1. - along)
             * (1. - smoothstep(.012, max(.04,width)*(1.-along)+.02, abs(lane+.09*zig+.06*sin(r*17.))));
      float shell = abs(r-front*(.75+.12*zig));
      float flare = smoothstep(-.6,.4,cos(3.*spin-3.*age+.63*zig));
      shards += flare*(1.-smoothstep(.005, .072+aa, shell));
      bloom += .55 * (1.-smoothstep(0., front, r)) + flare*.45*exp(-13.*shell);
      // A small hot shell stays above street level while the outer wave meets the ground.
      float skin = r / (.156 + .078*smoothstep(0.,.31,age));
      float rim = 1. - smoothstep(.022,.11+aa*4.,abs(skin-1.));
      float ball = 1. - smoothstep(.77,1.,skin);
      float glare = 1. - smoothstep(.015,.12,length(v-vec2(-.048,.042)));
      float life = 1.-smoothstep(.3,.66,age);
      shards += (.58*rim + .24*ball + .36*glare) * life;
      bloom += .53 * ball * life;
    }
    // A spent orb folds into broken arcs. No outgoing wave or white hit flash.
    float energy = decay ? .38*core+.8*arc : core + .68*arc + .37*ring + .82*shards;
    float alpha = decay ? .78*arc + .7*core + .22*bloom
                        : core + .9*arc + .74*ring + shards + .66*bloom;
    vec3 red = vec3(.98, .016, .15);
    vec3 hot = mix(red,vec3(1.,.36,.5),smoothstep(.12,.64,energy));
    hot = mix(hot,vec3(1.,.96,.91),smoothstep(.64,1.,energy));
    gl_FragColor = vec4(hot, min(1.,alpha) * fade);
  }
`;

const modes = new Map([
  ["red_impact", {radius: 4.8, duration: .52, counter: "impacts"}],
  ["red_pierce", {radius: 2.7, duration: .32, counter: "pierces"}],
  ["red_expire", {radius: 2.3, duration: .44, counter: "expiries"}],
]);
const capacity = 6;

export class RedResolutionFx {
  constructor(scene) {
    this.scene = scene;
    this.geometry = new THREE.PlaneGeometry(2, 2, 8, 8);
    this.pool = [];
    this.reset();
  }

  reset(history = []) {
    for (const fx of this.pool) fx.mesh.visible = false;
    // A reconnect snapshot includes the previous session's rolling event log.
    this.seq = 0;
    for (const e of history ?? []) if (Number.isInteger(e.seq)) this.seq = Math.max(this.seq, e.seq);
    this.counts = {impacts: 0, pierces: 0, expiries: 0};
    this.last = null;
  }

  makeSlot() {
    const uniforms = {age: {value: 0}, phase: {value: 0}, decay: {value: false}};
    const mesh = new THREE.Mesh(this.geometry, new THREE.ShaderMaterial({
      vertexShader, fragmentShader, uniforms, depthWrite: false, depthTest: true,
      transparent: true, toneMapped: false,
    }));
    mesh.name = "red-pressure-release";
    mesh.renderOrder = 5;
    this.scene.add(mesh);
    // Unlike the view-facing core, debris streaks occupy the volume around
    // contact. They remain visible from beside the hit or inside the wave.
    const shards = makeBurstSplinters("red");
    shards.renderOrder = 6;
    mesh.add(shards);
    const slot = {mesh, uniforms, shards, seq: 0, eventId: null, kind: null};
    this.pool.push(slot);
    return slot;
  }

  sync(events) {
    for (const e of events ?? []) {
      if (e?.skill !== "reversal_red" || !Number.isInteger(e.seq) || e.seq <= this.seq) continue;
      const mode = modes.get(e.kind);
      if (!mode || !Array.isArray(e.point) || e.point.length !== 3 || !e.point.every(Number.isFinite)) continue;
      this.seq = e.seq;
      this.last = {id: e.id, kind: e.kind, point: [...e.point], seq: e.seq};
      this.counts[mode.counter]++;
      const fx = this.pool.find(f => !f.mesh.visible) ?? (this.pool.length < capacity
        ? this.makeSlot() : this.pool.reduce((a,b) => a.seq < b.seq ? a : b));
      fx.seq = e.seq;
      fx.eventId = e.id;
      fx.kind = e.kind;
      fx.mode = mode;
      fx.mesh.visible = true;
      fx.mesh.position.fromArray(e.point);
      fx.mesh.scale.setScalar(mode.radius);
      fx.shards.visible = e.kind !== "red_expire";
      fx.shards.scale.setScalar(.06);
      fx.shards.material.opacity = 1;
      fx.shards.rotation.y = e.seq * .78;
      fx.uniforms.age.value = 0;
      fx.uniforms.phase.value = e.seq % 13 * .77;
      fx.uniforms.decay.value = e.kind === "red_expire";
    }
  }

  update(dt) {
    let pulse = null;
    for (const fx of this.pool) {
      if (!fx.mesh.visible) continue;
      const t = fx.uniforms.age.value += dt / fx.mode.duration;
      if (t >= 1) { fx.mesh.visible = false; continue; }
      if (fx.shards.visible) {
        fx.shards.scale.setScalar(1 - .94*(1-t)**4);
        fx.shards.material.opacity = 1 - t*t;
        if (!pulse || pulse.seq < fx.seq) pulse = fx;
      }
    }
    return pulse;
  }

  get diagnostics() {
    return {...this.counts, last: this.last, active: this.pool.filter(f => f.mesh.visible).length};
  }
}
