// Three.js only. Dismantle (解) is a moving edge; Cleave (捌) is contacts only.
// The combat authority decides whether, where and whom a skill actually hit.
import * as THREE from "three";

const NAMES = new Set(["dismantle", "cleave"]);
const KIND = new Set(["actor_hit", "terrain_hit", "blocked", "immune"]);
const MAX_CONTACTS = 7;
const Z_AXIS = new THREE.Vector3(0, 0, 1);
const ON_SCREEN_TIME = { dismantle: .19, cleave: .23 };
const coord = (a) => Array.isArray(a) && a.length === 3 && a.every(Number.isFinite);
const finite = (v, fallback) => Number.isFinite(v) ? v : fallback;

export const isNativeSlash = (skill) => NAMES.has(skill);
export const isTravelingSlash = (item) => item?.skill === "dismantle" && !item.world_slash_lock;

// A bright, short transverse front with an uncertain dark wake, never a
// caster-to-target span. Note the mesh width is not collision authority.
export function dismantleShape(radius, width = 1, depth = 1) {
  const halfWidth = Math.min(1.85, Math.max(.90, finite(radius, 1.5))) * width;
  const vertices = [], indices = [];
  for (let i = 0; i <= 14; i++) {
    const u = i / 7 - 1;
    const bow = Math.sin(Math.PI * i / 14);
    const x = halfWidth * u;
    const y = halfWidth * (.77 * u + .20 * bow);
    const z = .38 * bow;
    vertices.push(x, y, z, x - .16 * bow * depth, y - .32 * bow * depth, z - .58 * bow * depth);
    if (i) {
      const k = i * 2;
      indices.push(k - 2, k, k - 1, k - 1, k, k + 1);
    }
  }
  return { vertices, indices };
}

function surface({ vertices, indices }) {
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(vertices, 3));
  geo.setIndex(indices);
  return geo;
}

function ink(geometry, color, opacity, depthWrite = false) {
  return new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({
    color, side: THREE.DoubleSide, transparent: opacity < 1, opacity, depthWrite, toneMapped: true,
  }));
}

export function makeDismantleBlade(radius, color) {
  const group = new THREE.Group();
  group.name = "dismantle-traveling-blade";
  const edgeColor = new THREE.Color(color).lerp(new THREE.Color(0xfff4ef), .73);
  const spine = ink(surface(dismantleShape(radius, 1, 1.30)), 0x732638, .91);
  const edge = ink(surface(dismantleShape(radius, 1, .56)), edgeColor, 1, true);
  spine.position.z -= .037;
  edge.position.z += .015;
  group.add(spine, edge);
  return group;
}

export function shortDismantleTrail(item) {
  if (!coord(item?.pos) || !Array.isArray(item.trail)) return [];
  return item.trail.slice(-3).filter((p) => coord(p)
    && Math.hypot(p[0] - item.pos[0], p[1] - item.pos[1], p[2] - item.pos[2]) <= 2.7);
}

// Only a server-confirmed contact can enter the visual pool. A geometry hit
// or parry stays a separate quiet response, never victim recoil or HP inference.
export class SlashContactCursor {
  constructor() { this.reset(); }
  reset() { this.sequence = 0; }

  consume(items) {
    if (!Array.isArray(items)) return [];
    const accepted = [];
    const ordered = items.filter((e) => Number.isSafeInteger(e?.seq) && e.seq > this.sequence)
      .sort((a, b) => a.seq - b.seq);
    for (const e of ordered) {
      if (e.seq <= this.sequence || !isNativeSlash(e.skill) || !KIND.has(e.kind) || !coord(e.point)) continue;
      if (e.kind === "actor_hit" && (!Number.isFinite(e.damage) || e.damage <= 0 || !e.target_id)) continue;
      this.sequence = e.seq;
      accepted.push({
        seq: e.seq, skill: e.skill, kind: e.kind, point: e.point.slice(),
        direction: coord(e.direction) ? e.direction.slice() : [0, 0, 0],
        targetId: typeof e.target_id === "string" ? e.target_id : "",
        actorId: typeof e.actor_id === "string" ? e.actor_id : "",
        damage: finite(e.damage, 0),
      });
    }
    return accepted;
  }
}

function slashMarkGeometry(angle, span, bend, width) {
  const coords = [], indices = [];
  const cos = Math.cos(angle), sin = Math.sin(angle);
  for (let i = 0; i <= 8; i++) {
    const x = span * (i / 8 - .5);
    const bulge = Math.sin(Math.PI * i / 8);
    const y = bulge * bend;
    const w = bulge * width;
    coords.push(x * cos - (y - w) * sin, x * sin + (y - w) * cos, 0,
      x * cos - (y + w) * sin, x * sin + (y + w) * cos, 0);
    if (i) {
      const k = i * 2;
      indices.push(k - 2, k, k - 1, k - 1, k, k + 1);
    }
  }
  return surface({ vertices: coords, indices });
}

const MARKS = [
  [0, 2.55, .20, .102], // 解: one clear line across the real contact point
  [.62, 2.20, .16, .104], // 捌: crossed, unequal scores; no launch
  [-.89, 1.48, -.05, .081],
];

export class SlashContactFx {
  constructor(scene) {
    this.scene = scene;
    this.cursor = new SlashContactCursor();
    this.scratch = new THREE.Vector3();
    this.viewInverse = new THREE.Quaternion();
    this.points = new Map();
    this.casterContacts = new Map();
    const bodies = MARKS.map((args) => slashMarkGeometry(...args));
    const rims = MARKS.map(([angle, span, bend, width]) => slashMarkGeometry(angle, span * .97, bend, width * .41));
    this.pool = Array.from({ length: MAX_CONTACTS }, () => {
      const group = new THREE.Group();
      group.name = "native-slash-contact";
      group.visible = false;
      const marks = bodies.map((geometry, i) => {
        const body = ink(geometry, 0x381325, .89);
        const rim = ink(rims[i], 0xffecea, .92);
        rim.position.z = .032;
        body.renderOrder = 23;
        rim.renderOrder = 24;
        group.add(body, rim);
        return { body, rim };
      });
      scene.add(group);
      return { group, marks, event: null, age: 0, duration: 0, painted: false };
    });
    this.recent = null;
    this.next = 0;
  }

  reset() {
    this.cursor.reset();
    this.points.clear();
    this.casterContacts.clear();
    this.recent = null;
    for (const p of this.pool) {
      p.event = null;
      p.group.visible = false;
    }
  }

  sync(events) {
    for (const event of this.cursor.consume(events)) {
      const p = this.pool[this.next];
      this.next = (this.next + 1) % this.pool.length;
      p.group.position.set(...event.point);
      p.event = event;
      p.painted = false;
      p.age = 0;
      p.duration = event.kind === "actor_hit" ? ON_SCREEN_TIME[event.skill] : .105;
      this.recent = event;
    }
  }

  advance(dt, camera, visible = true, displayAnchor = null) {
    this.points.clear();
    this.casterContacts.clear();
    this.viewInverse.copy(camera.quaternion).invert();
    for (const pulse of this.pool) {
      const { group, marks, event, duration } = pulse;
      if (!event || !visible) {
        group.visible = false;
        continue;
      }
      // One actual draw then bounded cosmetic time; the network, damage
      // and actor root movement are never frozen or retimed.
      if (pulse.painted) pulse.age += Math.min(.061, Math.max(dt, 0));
      if (pulse.age >= duration) {
        pulse.event = null;
        group.visible = false;
        continue;
      }
      pulse.painted = true;
      group.visible = true;
      const local = pulse.age / duration;
      const actual = event.kind === "actor_hit";
      const cleave = event.skill === "cleave";
      if (cleave && event.actorId && event.targetId) {
        this.casterContacts.set(event.actorId, { skill: event.skill, progress: local });
      }
      const size = actual ? (.58 + .42 * Math.min(1, local * 4.5)) : (.42 + local * .26);
      group.scale.setScalar(size);
      group.quaternion.copy(camera.quaternion);
      this.scratch.set(...event.direction).applyQuaternion(this.viewInverse);
      const tilt = this.scratch.x < 0 ? -.43 : .43;
      group.rotateOnAxis(Z_AXIS, cleave ? tilt * .33 : tilt);
      // Voxel bodies and browser rigs use different art bounds. Keep the
      // exact world contact as event.point; a victim mark follows the visible
      // body, never the invisible height of a proxy collider. Terrain stays
      // at its original, authoritative world coordinate.
      const renderedPoint = event.targetId && displayAnchor ? displayAnchor(event.targetId) : null;
      if (renderedPoint === false) {
        // Never draw your own victim chest mark across the FPS camera.
        group.visible = false;
        continue;
      }
      group.position.set(...(coord(renderedPoint) ? renderedPoint : event.point));
      const enabled = actual && cleave ? [false, true, true] : [true, false, false];
      for (const [i, { body, rim }] of marks.entries()) {
        body.visible = rim.visible = enabled[i];
        const reveal = cleave && i === 2 ? Math.min(1, local * 4 + .82) : 1;
        const alpha = Math.pow(1 - local, 1.5) * reveal;
        body.material.opacity = alpha * (actual ? .92 : .54);
        rim.material.opacity = alpha * (actual ? .90 : .38);
        rim.material.color.setHex(actual ? 0xffecea : event.kind === "terrain_hit" ? 0xe3cdad : 0xb3d3e2);
      }
      if (actual && pulse.age < .12) {
        const weight = cleave ? 1 : .68;
        this.points.set(event.targetId, {
          hold: pulse.age < .052 ? weight : weight * (1 - (pulse.age - .052) / .068),
          direction: event.direction,
          skill: event.skill,
        });
      }
    }
  }

  impactFor(actorId) {
    return this.points.get(actorId) ?? null;
  }

  followThroughFor(actorId) {
    return this.casterContacts.get(actorId) ?? null;
  }

  get diagnostics() {
    return {
      sequence: this.cursor.sequence,
      recent: this.recent,
      active: this.pool.filter((p) => p.group.visible && p.event).map(({ group, event, marks, age }) => ({
        seq: event.seq, skill: event.skill, kind: event.kind, pos: group.position.toArray(), point: event.point,
        targetId: event.targetId, age, cuts: marks.filter(({ body }) => body.visible).length,
      })),
    };
  }
}
