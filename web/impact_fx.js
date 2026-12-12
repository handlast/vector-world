import * as THREE from "three";

const Z_AXIS = new THREE.Vector3(0, 0, 1);
const BOLT_AXIS = new THREE.Vector3(0, 1, 0);
const CYAN = "#61e7ff";
const ROSE = "#ff718f";
const MAX_PULSES = 6;

// The neutral uproot shock is emitted by the shared destruction path. Recolor
// only exact same-centre active Blue uproots, not other golden impacts.
export function isBlueUprootRing(ring, orbs) {
  return ring.color==="#ffd278" && Math.abs(ring.duration-.55)<.001 && (orbs??[]).some(o=>
    o.kind==="blue_persistent" && o.remaining>0 && Array.isArray(o.pos) &&
    Math.hypot(o.pos[0]-ring.center[0],o.pos[1]-ring.center[1],o.pos[2]-ring.center[2])<.12);
}

function shardFan() {
  const vertices = [];
  for (let i = 0; i < 12; i += 1) {
    const angle = i * Math.PI / 6 + Math.sin(i * 2.4) * 0.12;
    const x = Math.cos(angle), y = Math.sin(angle);
    const reach = 0.78 + (i % 5) * 0.065;
    const start = 0.35 + (i % 3) * 0.10;
    vertices.push(
      x * start, y * start, 0,
      x * reach, y * reach, 0,
      (x + y * 0.17) * start, (y - x * 0.17) * start, 0,
    );
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.Float32BufferAttribute(vertices, 3));
  return geometry;
}

function ink(geometry, color) {
  return new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({
    color, transparent: true, depthWrite: false, side: THREE.DoubleSide,
  }));
}

function purpleShock(geometry) {
  return new THREE.Mesh(geometry, new THREE.ShaderMaterial({
    uniforms: { progress: { value: 0 } },
    transparent: true, depthWrite: false, side: THREE.DoubleSide, forceSinglePass: true,
    vertexShader: `
      varying vec2 field;
      void main() {
        field = uv * 2. - 1.;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.);
      }`,
    fragmentShader: `
      varying vec2 field;
      uniform float progress;
      void main() {
        float r = length(field);
        float angle = atan(field.y,field.x);
        float fade = 1. - progress;
        float shell = .19 + .71 * (1. - pow(fade, 3.));
        float dust = sin(angle*7. + r*19.) * sin(angle*3. - r*32.);
        float wave = r - shell - dust*.034;
        float rim = exp(-abs(wave)*85.);
        float smoke = exp(-abs(wave+.07)*10.) * (.46 + .43*dust) * (1.-smoothstep(.84,1.,r));
        float core = (1. - smoothstep(.10,.22,r)) * (1. - smoothstep(0.,.30,progress));
        vec3 hue = mix(vec3(.10,.64,1.),vec3(1.,.06,.32),smoothstep(-.35,.44,cos(angle*2.+r*9.)));
        vec3 color = mix(vec3(.16,.11,.23), hue + vec3(.34,.18,.38), rim);
        color = mix(color,vec3(.020,.004,.040),core);
        gl_FragColor = vec4(color, clamp(rim*.98*fade+smoke*.64*fade+core*.92,0.,1.));
      }`,
  }));
}

export class ImpactFx {
  constructor(root) {
    const arcs = [
      new THREE.RingGeometry(0.84, 1, 28, 1, Math.PI * 0.56, Math.PI * 0.88),
      new THREE.RingGeometry(0.88, 1, 28, 1, Math.PI * 1.56, Math.PI * 0.88),
    ];
    const shards = shardFan();
    const core = new THREE.RingGeometry(0.38, 1, 4);
    const shockPlane = new THREE.PlaneGeometry(2, 2);
    const bolt = new THREE.CylinderGeometry(0.13, 0.43, 1, 6);
    this.pulses = Array.from({ length: MAX_PULSES }, () => {
      const group = new THREE.Group();
      group.visible = false;
      const shapes = [ink(arcs[0], CYAN), ink(arcs[1], ROSE), ink(shards, CYAN), ink(core, "#fff2f7")];
      const bolts = [
        { mesh: ink(bolt, CYAN), origin: new THREE.Vector3(), delta: new THREE.Vector3() },
        { mesh: ink(bolt, ROSE), origin: new THREE.Vector3(), delta: new THREE.Vector3() },
      ];
      const burst = purpleShock(shockPlane);
      group.add(burst, ...shapes, ...bolts.map(({ mesh }) => mesh));
      root.add(group);
      return { group, shapes, bolts, burst, purple: false, age: 0, duration: 0, radius: 1, lead: 0 };
    });
    this.rings = new Map();
    this.lastClash = "";
    this.lastServerTime = 0;
    this.nextPulse = 0;
    this.lastKind = "";
  }

  clear() {
    this.rings.clear();
    this.lastClash = "";
    this.lastServerTime = 0;
    this.lastKind = "";
    for (const pulse of this.pulses) pulse.group.visible = false;
  }

  play(center, { axis, radius, color, opposite = color, kind, duration = 0.64, age = 0, sources, winner = -1 }) {
    const pulse = this.pulses[this.nextPulse];
    this.nextPulse = (this.nextPulse + 1) % this.pulses.length;
    const { group, shapes } = pulse;
    group.position.set(...center);
    group.position.y += 0.06;
    group.quaternion.identity();
    if (axis && axis.lengthSq() > 0.001) {
      group.quaternion.setFromUnitVectors(Z_AXIS, axis.normalize());
      // The contact plane is tilted so its silhouette reads in an edge-on duel shot.
      group.rotateY(0.88);
      group.rotateX(0.24);
    } else {
      group.rotateX(-Math.PI * 0.39);
    }
    shapes[0].material.color.set(color);
    shapes[1].material.color.set(opposite);
    shapes[2].material.color.set(color);
    pulse.radius = THREE.MathUtils.clamp(radius, 1.6, 9.5);
    pulse.purple = kind === "purple-impact";
    pulse.duration = duration;
    pulse.age = age;
    pulse.lead = sources ? 0.16 : 0;
    pulse.winner = winner;
    if (sources) {
      group.updateMatrixWorld(true);
      for (const [i, bolt] of pulse.bolts.entries()) {
        group.worldToLocal(bolt.origin.set(...sources[i]));
        bolt.delta.copy(bolt.origin).negate();
        if (bolt.delta.lengthSq() > 0.001) {
          bolt.mesh.quaternion.setFromUnitVectors(BOLT_AXIS, bolt.delta.clone().normalize());
        }
      }
    }
    group.visible = age < duration;
    this.lastKind = kind;
    this.paint(pulse);
  }

  sync(payload) {
    const { shock_rings: rings, actors, director, vector_rules: rules, server_time: time } = payload;
    if (time < this.lastServerTime) this.clear();
    this.lastServerTime = time;
    const shots = director?.signature_beams ?? [];
    const duel = ["gojo_satoru", "ryomen_sukuna"]
      .map((preset) => actors.find((actor) => actor.preset === preset)).filter(Boolean);
    const clash = [...(rules?.recent ?? [])].reverse().find((entry) => (
      ["cancelled", "fused_singularity", "deflected", "a_wins", "b_wins"].includes(entry.outcome)
    ));
    const clashKey = clash ? `${clash.t}:${clash.rule}:${clash.outcome}` : "";
    const duelAxis = () => duel.length >= 2
      ? new THREE.Vector3(...duel[1].pos).sub(new THREE.Vector3(...duel[0].pos))
      : null;

    const purpleHits = payload.floating_texts.filter(({text}) => /^(HOLLOW|UNLIMITED) PURPLE\b/.test(text));
    const active = new Map();
    let illustratedClash = false;
    for (const ring of rings) {
      const key = `${ring.center}:${ring.max_radius}:${ring.color}:${ring.duration}`;
      active.set(key, ring.remaining);
      if (ring.remaining <= (this.rings.get(key) ?? -1)) continue;
      const age = Math.max(0, ring.duration - ring.remaining);
      const duration = Math.min(0.78, ring.duration);
      if (age >= duration) continue;
      const vectorClash = ring.color === "#c87eff" && Boolean(clashKey && clashKey !== this.lastClash);
      const shot = shots.find(({ target, color }) => (
        color === ring.color && target.every((v, index) => Math.abs(v - ring.center[index]) < 1)
      ));
      const purple = ring.color === "#d966ff" || purpleHits.some(({pos}) =>
        Math.hypot(pos[0] - ring.center[0], pos[1] - ring.center[1], pos[2] - ring.center[2]) < 2);
      const blue=isBlueUprootRing(ring,director?.limitless_orbs);
      const axis = vectorClash || purple ? duelAxis() : shot
        ? new THREE.Vector3(...shot.target).sub(new THREE.Vector3(...shot.origin))
        : null;
      this.play(ring.center, {
        axis, duration, age,
        radius: ring.max_radius * (vectorClash ? .54 : blue ? .33 : .44),
        color: vectorClash ? CYAN : purple ? "#ddb5ff" : blue ? "#3575f6" : ring.color,
        opposite: vectorClash ? ROSE : blue ? "#89c6ff" : ring.color,
        kind: vectorClash ? "vector-clash" : purple ? "purple-impact" : shot?.kind ?? "shock",
        sources: vectorClash && duel.length >= 2
          ? duel.map(({ pos }) => [pos[0], Math.max(ring.center[1], pos[1] - 1.2), pos[2]])
          : undefined,
        winner: vectorClash && clash.outcome === "a_wins" ? 0
          : vectorClash && clash.outcome === "b_wins" ? 1 : -1,
      });
      illustratedClash ||= vectorClash;
    }
    this.rings = active;
    if (clashKey && clashKey !== this.lastClash && !illustratedClash) {
      const contact = payload.floating_texts.find(({ text, remaining }) => remaining > 0.8
        && /VECTOR (CANCEL|FUSION|DEFLECT)|DOMINATES!/.test(text));
      if (contact) {
        this.play(contact.pos, {
          axis: duelAxis(), radius: 5, color: CYAN, opposite: ROSE, kind: "vector-clash",
        });
        illustratedClash = true;
      }
    }
    if (illustratedClash || !clashKey) this.lastClash = clashKey;
  }

  paint({ group, shapes, bolts, burst, purple, age, duration, radius, lead, winner }) {
    if (age >= duration) {
      group.visible = false;
      return;
    }
    const traveling = lead > 0 && age < lead;
    const follow = lead > 0 && age < lead + 0.13;
    for (const [index, { mesh, origin, delta }] of bolts.entries()) {
      const breakthrough = winner === index && !traveling && age < lead + 0.21;
      mesh.visible = traveling || follow || breakthrough;
      if (!mesh.visible) continue;
      const progress = Math.min(1, age / lead);
      const residual = breakthrough ? (age - lead) / 0.21 : 0;
      const head = progress * progress + residual * 0.35;
      const tail = Math.max(0, head - (breakthrough ? 0.21 : 0.38));
      mesh.position.copy(origin).addScaledVector(delta, (head + tail) * 0.5);
      const thickness = breakthrough ? 0.78 - residual * 0.48 : 0.8 + progress * 0.48;
      mesh.scale.set(thickness, Math.max(0.02, delta.length() * (head - tail)), thickness);
      mesh.material.opacity = traveling ? 0.76 + progress * 0.24
        : breakthrough ? 0.92 * (1 - residual) : 1 - (age - lead) / 0.13;
    }
    for (const shape of shapes) shape.visible = !traveling;
    burst.visible = purple && !traveling;
    if (traveling) return;
    const t = THREE.MathUtils.clamp((age - lead) / (duration - lead), 0, 1);
    if (purple) {
      burst.scale.setScalar(radius * 1.35);
      burst.material.uniforms.progress.value = t;
      shapes[0].visible = shapes[1].visible = shapes[3].visible = false;
    }
    const crest = 1 - Math.pow(1 - t, 3);
    shapes[0].scale.setScalar(radius * (0.20 + crest * 0.80));
    shapes[1].scale.setScalar(radius * (0.10 + crest * 0.76));
    shapes[2].scale.setScalar(radius * (0.38 + t * 0.95));
    shapes[3].scale.setScalar(radius * (0.20 + crest * 0.14));
    shapes[0].material.opacity = (1 - t) * 0.96;
    shapes[1].material.opacity = (1 - t) * 0.90;
    shapes[2].material.opacity = Math.pow(1 - t, 1.6) * 0.9;
    shapes[3].material.opacity = Math.max(0, 1 - t * 5) * 0.92;
  }

  update(dt) {
    for (const pulse of this.pulses) {
      if (!pulse.group.visible) continue;
      pulse.age += dt;
      this.paint(pulse);
    }
  }

  get phase() {
    const pulse = this.pulses[(this.nextPulse + this.pulses.length - 1) % this.pulses.length];
    if (!pulse.group.visible) return "idle";
    if (pulse.age < pulse.lead) return "approach";
    return pulse.age < pulse.lead + 0.13 ? "contact" : "aftershock";
  }

  get activeCount() {
    return this.pulses.filter(({ group }) => group.visible).length;
  }
}
