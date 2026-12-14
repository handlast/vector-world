import * as THREE from "three";
import { makeBlueCompression, updateBlueCompression } from "./blue_compression_fx.js";

const PINCH = .13, SNAP = .49, FADE = .40;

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
        a = mix(a,.31*tear*tear,nearEye);
        gl_FragColor = vec4(col,a*(1.-smoothstep(.25,1.,phase)));
      }`,
  }));
  shell.name = "blue-fractured-wavefront";
  return shell;
}

// Tapered splinters on a Fibonacci sphere, submitted in one draw.
function makeSplinters() {
  const count = 34;
  const mesh = new THREE.InstancedMesh(new THREE.OctahedronGeometry(1),
    new THREE.MeshBasicMaterial({ transparent: true, depthWrite: false, toneMapped: false }), count);
  const axis = new THREE.Vector3(0, 0, 1), dir = new THREE.Vector3();
  const transform = new THREE.Object3D(), tint = new THREE.Color();
  for (let i = 0; i < count; ++i) {
    const y = (2 * i + 1) / count - 1, r = Math.sqrt(1 - y*y), a = 2.399963*i;
    dir.set(Math.sin(a)*r, y, Math.cos(a)*r);
    const length = .07 + .15*Math.sin(a*1.55)**2;
    transform.position.copy(dir).multiplyScalar(.72 + .28*Math.cos(a*4.1)**2 - length);
    transform.quaternion.setFromUnitVectors(axis, dir);
    transform.scale.set(.022, .011, length);
    transform.updateMatrix();
    mesh.setMatrixAt(i, transform.matrix);
    mesh.setColorAt(i, tint.setHex([0x136aff, 0xeafcff, 0x48cbff][i%3]));
  }
  mesh.name = "blue-snap-splinters";
  return mesh;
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
    this.active.length = this.lastSeq = this.detonated = this.expired = 0;
    this.lastKind = null;
  }

  sync(receipts, orbs) {
    // Never synthesize a blast from an absent field. Fusion, punch, reset
    // and omitted snapshots can all remove a mesh without a detonation.
    if (!Array.isArray(receipts)) return;
    for (const e of receipts) {
      if (!Number.isSafeInteger(e?.seq) || e.seq <= this.lastSeq ||
          !Array.isArray(e.point) || e.point.length !== 3 || !e.point.every(Number.isFinite)) continue;
      const burst = e.kind === "detonated";
      if (burst ? !(Number.isFinite(e.radius) && e.radius > 0)
                : e.kind !== "expired" || !(Number.isFinite(e.field_radius) && e.field_radius > 0)) continue;
      this.lastSeq = e.seq;
      this.lastKind = e.kind;
      if (burst) ++this.detonated;
      else ++this.expired;
      if (this.active.length >= 8) retire(this.active.shift());
      const prev = orbs.get(e.field_id)?.flow;
      const flow = prev?.kind === "blue" ? prev : makeBlueCompression(true);
      if (prev === flow) orbs.delete(e.field_id);
      const group = new THREE.Group();
      group.name = burst ? "blue-detonation" : "blue-expiry";
      group.position.fromArray(e.point);
      flow.root.position.set(0, 0, 0);
      const scale = e.field_radius > 0 ? e.field_radius : e.radius * .4;
      flow.root.scale.setScalar(scale);
      group.add(flow.root);
      const fx = { group, flow, scale, age: 0, phase: burst ? "pinch" : "collapse" };
      if (burst) {
        fx.front = makeFront();
        fx.shards = makeSplinters();
        fx.radius = e.radius;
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
      if (fx.age >= (fx.front ? PINCH + SNAP : FADE)) {
        retire(fx);
        this.active.splice(i, 1);
        continue;
      }
      if (!fx.front || fx.age < PINCH) {
        const t = fx.age / (fx.front ? PINCH : FADE);
        fx.flow.elapsed += Math.max(0, dt) * (1 + 2*t);
        updateBlueCompression(fx.flow);
        fx.flow.root.scale.setScalar(fx.scale * (1 - t*t));
      } else {
        const t = (fx.age - PINCH) / SNAP;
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

  get diagnostics() {
    return {active: this.active.length, detonated: this.detonated, expired: this.expired,
      lastKind: this.lastKind, phase: this.active.at(-1)?.phase ?? null};
  }
}
