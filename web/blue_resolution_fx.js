import * as THREE from "three";
import { makeBlueCompression, updateBlueCompression } from "./blue_compression_fx.js";

import { makeBurstSplinters } from "./orb_burst_splinters.js";

const PINCH = .13, SNAP = .61, FADE = .40;

// A broken cobalt wavefront, not a full-screen flash or an extra damage zone.
// Its maximum distance is the radius of this particular authoritative burst.
function makeFront() {
  const shell = new THREE.Mesh(new THREE.SphereGeometry(1, 40, 24), new THREE.ShaderMaterial({
    uniforms: { phase: { value: 0 } },
    depthTest: true, depthWrite: false, transparent: true, toneMapped: false,
    side: THREE.DoubleSide, forceSinglePass: true,
    vertexShader: `
      varying vec3 n, eye, local;
      varying float nearEye;
      void main() {
        float dist = length(modelViewMatrix[3].xyz) / max(.001,length(modelMatrix[0].xyz));
        nearEye = 1. - smoothstep(1.,1.6,dist);
        vec4 p = modelViewMatrix * vec4(position, 1.);
        n = normalMatrix * normal;
        eye = -p.xyz;
        local = normal;
        gl_Position = projectionMatrix * p;
      }`,
    fragmentShader: `
      varying vec3 n, eye, local;
      varying float nearEye;
      uniform float phase;
      void main() {
        if (!gl_FrontFacing && nearEye < .999) discard;
        float v = abs(dot(normalize(n),normalize(eye)));
        float rim = 1. - smoothstep(.05,.55,v);
        float roll = sin(dot(local,vec3(9.,15.,5.))-phase*11.)
                   + .66*sin(dot(local,vec3(-24.,3.,18.))+phase*13.);
        float tear = smoothstep(-.7,.7,roll);
        float edge = 1.-smoothstep(.014,.065,abs(v-.22-.051*roll));
        float snap = 1.-smoothstep(.0,.21,phase);
        vec3 col = mix(vec3(.02,.08,.68),vec3(.02,.56,1.),rim*.75+.25*tear);
        col = mix(col,vec3(.78,.98,1.),max(snap,edge*tear));
        float a = max(snap*.83, max(rim*(.28+.68*tear),edge*(.38+.62*tear)));
        // If the player is inside, show faint torn filaments instead of
        // either a blank frame or a bright, opaque solid filling the view.
        float corona = 1.-smoothstep(.015,.07,abs(v-.72+.085*roll));
        a = max(a,.58*corona*tear);
        a = mix(a,.24*tear*tear,nearEye);
        gl_FragColor = vec4(col,a*(1.-smoothstep(.25,1.,phase)));
      }`,
  }));
  shell.name = "blue-fractured-wavefront";
  return shell;
}

function retire(fx) {
  fx.group.removeFromParent();
  fx.group.traverse(obj => {
    if (obj.isInstancedMesh) obj.dispose();
    obj.geometry?.dispose();
    obj.material?.dispose();
  });
}

export class BlueResolutionFx {
  constructor(root) {
    this.root = root;
    this.active = [];
    this.clear();
  }

  clear() {
    this.active.forEach(retire);
    this.active.length = this.lastSeq = this.detonated = this.expired = this.contacts = 0;
    this.lastKind = null;
  }

  sync(receipts, orbs) {
    // Never synthesize a blast from an absent field. Fusion, punch, reset
    // and omitted snapshots can all remove a mesh without a detonation.
    if (!Array.isArray(receipts)) return;
    for (const e of receipts) {
      if (!Number.isSafeInteger(e?.seq) || e.seq <= this.lastSeq ||
          !Array.isArray(e.point) || e.point.length !== 3 || !e.point.every(Number.isFinite)) continue;
      const contact = e.kind === "impact" || e.kind === "pierce";
      const burst = contact || e.kind === "detonated";
      if (burst ? !(Number.isFinite(e.radius) && e.radius > 0)
                : e.kind !== "expired" || !(Number.isFinite(e.field_radius) && e.field_radius > 0)) continue;
      this.lastSeq = e.seq;
      this.lastKind = e.kind;
      if (contact) ++this.contacts;
      else if (burst) ++this.detonated;
      else ++this.expired;
      if (this.active.length >= 8) retire(this.active.shift());
      const prev = contact ? null : orbs.get(e.field_id)?.flow;
      const flow = prev?.kind === "blue" ? prev : makeBlueCompression(true);
      if (prev === flow) orbs.delete(e.field_id);
      const group = new THREE.Group();
      group.name = contact ? "blue-carrier-" + e.kind : burst ? "blue-detonation" : "blue-expiry";
      group.position.fromArray(e.point);
      flow.root.position.set(0, 0, 0);
      const radius = e.kind === "pierce" ? e.radius * .46 : e.radius;
      const scale = e.field_radius > 0 ? e.field_radius : radius * .4;
      flow.root.scale.setScalar(scale);
      group.add(flow.root);
      const fx = { group, flow, scale, age: 0, phase: burst ? "pinch" : "collapse" };
      if (burst) {
        fx.front = makeFront();
        fx.shards = makeBurstSplinters("blue");
        fx.radius = radius;
        fx.pinch = contact ? .055 : PINCH;
        fx.snap = e.kind === "pierce" ? .31 : SNAP;
        fx.shards.visible = fx.front.visible = false;
        group.add(fx.front, fx.shards);
      }
      this.root.add(group);
      this.active.push(fx);
    }
  }

  update(dt) {
    for (let i = this.active.length - 1; i >= 0; --i) {
      const fx = this.active[i];
      fx.age += THREE.MathUtils.clamp(dt, 0, .08);
      if (fx.age >= (fx.front ? fx.pinch + fx.snap : FADE)) {
        retire(fx);
        this.active.splice(i, 1);
        continue;
      }
      if (!fx.front || fx.age < fx.pinch) {
        const t = fx.age / (fx.front ? fx.pinch : FADE);
        fx.flow.elapsed += Math.max(0, dt) * (1 + 2*t);
        updateBlueCompression(fx.flow);
        fx.flow.root.scale.setScalar(fx.scale * (1 - t*t));
      } else {
        const t = (fx.age - fx.pinch) / fx.snap;
        fx.phase = "burst";
        fx.flow.root.visible = false;
        fx.shards.visible = fx.front.visible = true;
        fx.front.material.uniforms.phase.value = t;
        fx.front.scale.setScalar(fx.radius * (1 - .94*(1 - t)**3));
        fx.shards.scale.setScalar(fx.radius * (1 - .92*(1 - t)**5));
        fx.shards.material.opacity = 1 - t*t;
      }
    }
  }

  get lightPulse() {
    // Reuse the arena's one dynamic light. No lights per shard or receipt.
    for (let i = this.active.length - 1; i >= 0; --i) {
      if (this.active[i].phase === "burst") return this.active[i];
    }
    return null;
  }

  get diagnostics() {
    return {active: this.active.length, detonated: this.detonated, contacts: this.contacts, expired: this.expired,
      lastKind: this.lastKind, phase: this.active.at(-1)?.phase ?? null};
  }
}
