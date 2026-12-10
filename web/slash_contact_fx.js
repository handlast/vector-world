// Three.js only. Dismantle (解) is a moving edge; Cleave (捌) is contacts only.
// The combat authority decides whether, where and whom a skill actually hit.
import * as THREE from "three";

const NAMES = new Set(["dismantle", "cleave"]);
const KIND = new Set(["actor_hit", "terrain_hit", "blocked", "immune"]);
const MAX_CONTACTS = 7;
const Z_AXIS = new THREE.Vector3(0, 0, 1);
const ON_SCREEN_TIME = { dismantle: .19, cleave: .17 };
const CLEAVE_ACTION_TIME = .12;
const CLEAVE_TURN_TIME = .07;
const CLEAVE_BITE_TIME = .055;
const CLEAVE_HEADINGS = [0, Math.PI / 2, Math.PI / 4, -Math.PI / 4];
const coord = (a) => Array.isArray(a) && a.length === 3 && a.every(Number.isFinite);
const finite = (v, fallback) => Number.isFinite(v) ? v : fallback;

export const isNativeSlash = (skill) => NAMES.has(skill);
export const isTravelingSlash = (item) => item?.skill === "dismantle" && item.variant !== "point_blank" && !item.world_slash_lock;

// A bright, short transverse front with an uncertain dark wake, never a
// caster-to-target span. Note the mesh width is not collision authority.
function bladePoint(radius, u, width = 1) {
  const r = Math.min(1.85, Math.max(.90, finite(radius, 1.5))) * width;
  const bow = Math.max(0, 1 - u * u);
  // Deep planar bow and asymmetric hooks survive almost head-on views.
  const x = r * u;
  const y = r * (.19 * u + .65 * bow + .07 * u * u * u);
  return [x * .78 - y * .625, x * .625 + y * .78, .23 * bow];
}

export function dismantleShape(radius, width = 1, depth = 1) {
  const vertices = [], indices = [];
  for (let i = 0; i <= 18; i++) {
    const u = i / 9 - 1;
    const [x, y, z] = bladePoint(radius, u, width);
    const skin = Math.max(0, 1 - u * u) ** 1.3;
    vertices.push(x, y, z, x + .19 * skin * depth, y - .27 * skin * depth, z - .17 * skin * depth);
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
  const edgeColor = new THREE.Color(color).lerp(new THREE.Color(0xfff4ef), .64);
  const spine = ink(surface(dismantleShape(radius, 1, 1.15)), 0x240f21, .96);
  const edge = ink(surface(dismantleShape(radius, 1, .28)), edgeColor, 1, true);
  const wakeShape = dismantleShape(radius, .84, .84);
  for (const [index, u] of [-.69,-.40,-.22,.25,.54,.69].entries()) {
    const [x,y,z] = bladePoint(radius,u,.84);
    const drift = (index % 3 - 1) * .18;
    const start = wakeShape.vertices.length / 3;
    wakeShape.vertices.push(x,y,z, x+drift,y-.20,z-.12, x+drift*.32,y-.055,z-.10);
    wakeShape.indices.push(start,start+1,start+2);
  }
  const wake = ink(surface(wakeShape), edgeColor, .32);
  wake.name = "dismantle-aftercut";
  wake.position.set(.19, -.24, -.72);
  wake.rotation.z = -.13;
  wake.material.forceSinglePass = true;
  spine.position.z -= .03;
  edge.position.z += .015;
  group.add(wake, spine, edge);
  return group;
}

export function projectileArtTraits(item) {
  const payloads = Array.isArray(item?.loadout?.payloads) ? item.loadout.payloads : [];
  return {
    fire: payloads.some((p) => p?.attribute === "thermal"),
    electric: payloads.some((p) => p?.attribute === "electric"),
  };
}

// Tiny silhouettes riding the live projectile, not another damage volume.
// Fire beads are backward-pointing knife flames; electricity is a thin fork
// tree, not a second bolt along the flight axis. Both can render together.
export function makeProjectileElementArt(radius, traits, cuttingEdge) {
  if (!traits.fire && !traits.electric) return null;
  const group = new THREE.Group();
  group.name = "projectile-element-art";
  const r = Math.min(2, Math.max(.35, finite(radius, 1)));
  const at = (u) => cuttingEdge ? bladePoint(radius, u) : [u * r * .59, .28 * r, .19 * r];
  if (traits.fire) {
    const vertices = [], indices = [];
    for (const [u, size] of [[-.67, .67], [-.33, 1], [.13, .8], [.49, .68]]) {
      const [x, y, z] = at(u);
      const d = r * size;
      const i = vertices.length / 3;
      vertices.push(x-.08*d,y-.04*d,z+.03, x+.1*d,y+.03*d,z+.03,
        x+.15*d,y-.08*d,z-.24*d, x+.29*d,y-.24*d,z-.54*d);
      indices.push(i,i+1,i+2,i,i+2,i+3);
    }
    const tongues = ink(surface({ vertices, indices }), 0xff9c32, .9);
    tongues.name = "element-flame-tongues";
    group.add(tongues);
  }
  if (traits.electric) {
    const points = [];
    for (const u of [-.45, .27]) {
      const [x,y,z] = at(u);
      const base = [x,y,z+.035], elbow = [x-.15*r,y+.17*r,z-.09*r];
      const crook = [x+.025*r,y+.22*r,z-.145*r];
      points.push(...base,...elbow, ...elbow,...crook,
        ...crook,x-.115*r,y+.38*r,z-.23*r,
        ...elbow,x-.28*r,y+.27*r,z-.16*r);
    }
    const geo = new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(points, 3));
    const forks = new THREE.LineSegments(geo, new THREE.LineBasicMaterial({ color: 0xa3eeff, transparent: true, opacity: .93, depthWrite: false }));
    forks.name = "element-electric-forks";
    group.add(forks);
  }
  return group;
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
        variant: e.skill === "dismantle" && e.variant === "point_blank" ? "point_blank" : null,
        direction: coord(e.direction) ? e.direction.slice() : [0, 0, 0],
        targetId: typeof e.target_id === "string" ? e.target_id : "",
        actorId: typeof e.actor_id === "string" ? e.actor_id : "",
        damage: finite(e.damage, 0),
      });
    }
    return accepted;
  }
}

function slashMarkGeometry(angle, span, bend, width, centered = false) {
  const coords = [], indices = [];
  const cos = Math.cos(angle), sin = Math.sin(angle);
  for (let i = 0; i <= 8; i++) {
    const x = span * (i / 8 - .5);
    const bulge = Math.sin(Math.PI * i / 8);
    const y = (bulge - (centered ? 1 : 0)) * bend;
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

const CL_SCORES = [
  [-.83, -.24,  .55, .28, .030],
  [-.68, -.38,  .68, .09, .023],
  [-.40, -.25,  .78, .49, .024],
  [-.49,  .28,  .19, -.20, .022],
  [-.02,  .39,  .53, -.24, .025],
  [-.61,  .12, -.19, -.26, .017],
];

// Victim-local skin overlay: map the cuts to the actual curved cel mesh so
// they cannot float in front of a hand or protrude beyond a shoulder.
export function bindCleaveSurface(mat) {
  const u = { tip:{value:new THREE.Vector4()}, alpha:{value:new THREE.Vector2()} };
  const strokes = CL_SCORES.map(s => "scar(p,vec2("+s.slice(0,2).join(",")+"),vec2("+s.slice(2,4).join(",")+"),"+s[4]+",m);").join("\n");
  mat.onBeforeCompile = shader=>{
    shader.uniforms.uCleavePose=u.tip; shader.uniforms.uCleaveInk=u.alpha;
    shader.vertexShader="varying vec3 vCutSkin;\n"+shader.vertexShader.replace("#include <begin_vertex>","#include <begin_vertex>\n vCutSkin=position;");
    shader.fragmentShader=`varying vec3 vCutSkin;
uniform vec4 uCleavePose;
uniform vec2 uCleaveInk;
void scar(vec2 p,vec2 a,vec2 b,float w,inout vec2 m){
 vec2 d=b-a; float u=clamp(dot(p-a,d)/dot(d,d),0.,1.);
 vec2 n=normalize(vec2(-d.y,d.x)); vec2 delta=p-mix(a,b,u);
 float t=sin(u*3.14159); float noise=sin(u*28.+a.x)*.0035*t;
 float sd=dot(delta,n)-noise;
 float dist=length(delta-n*noise), aa=clamp(fwidth(sd),.004,.04);
 m.x=max(m.x,1.-smoothstep(-aa,aa,dist-w*t));
 m.y=max(m.y,1.-smoothstep(-aa,aa,length(delta-n*(noise+w*.30*t))-w*.52*t));
}
`+shader.fragmentShader.replace("#include <opaque_fragment>",`#include <opaque_fragment>
if (uCleaveInk.x>0.001) {
 float ang=atan(vCutSkin.x/1.06,vCutSkin.z/.68)-uCleavePose.x;
 float arc=atan(sin(ang),cos(ang));
 vec2 v=vec2(arc*.78,(vCutSkin.y-.54)*2.05);
 float r=uCleavePose.y;
 vec2 p=vec2(cos(r)*v.x+sin(r)*v.y,-sin(r)*v.x+cos(r)*v.y)/max(uCleavePose.zw,vec2(.01));
 vec2 m=vec2(0.);
 ${strokes}
 gl_FragColor.rgb=mix(gl_FragColor.rgb,vec3(.010,.006,.012),m.x*uCleaveInk.x);
 gl_FragColor.rgb=mix(gl_FragColor.rgb,vec3(1.,.91,.80),m.y*uCleaveInk.y);
}`);
  };
  mat.customProgramCacheKey=()=>"cleave-surface-v1";
  return u;
}

// One ink-card, six fine tapered strokes, two material layers. The smaller
// cross-grain marks pinch the denser parallel grain near the actual impact;
// no pair forms a large, perfectly symmetrical X. Shared by all pooled hits.
function cleaveInkGeometry(edge = false) {
  const vertices = [], indices = [];
  for (const [x0, y0, x1, y1, w] of CL_SCORES) {
    const dx = x1 - x0, dy = y1 - y0, length = Math.hypot(dx, dy);
    const nx = -dy / length, ny = dx / length;
    for (let i = 0; i <= 6; i++) {
      const u = i / 6;
      const taper = Math.sin(Math.PI * u);
      const dryEdge = [0, -.008, .016, -.01, .012, -.006, 0][i];
      const shift = dryEdge + (edge ? w * .28 * taper : 0);
      const x = x0 + dx * u + nx * shift, y = y0 + dy * u + ny * shift;
      const width = w * taper * (edge ? .42 : 1);
      const k = vertices.length / 3;
      vertices.push(x - nx * width, y - ny * width, 0, x + nx * width, y + ny * width, 0);
      if (i) indices.push(k - 2, k, k - 1, k - 1, k, k + 1);
    }
  }
  return surface({ vertices, indices });
}

export class SlashContactFx {
  constructor(scene) {
    this.scene = scene;
    this.cursor = new SlashContactCursor();
    this.scratch = new THREE.Vector3();
    this.viewInverse = new THREE.Quaternion();
    this.points = new Map();
    this.casterContacts = new Map();
    const bodies = [slashMarkGeometry(0, 2.55, .20, .102), cleaveInkGeometry(), slashMarkGeometry(0, 1.48, .016, .042, true)];
    const rims = [slashMarkGeometry(0, 2.55 * .97, .20, .102 * .43), cleaveInkGeometry(true), slashMarkGeometry(0, 1.48, .016, .012, true)];
    this.pool = Array.from({ length: MAX_CONTACTS }, () => {
      const group = new THREE.Group();
      group.name = "native-slash-contact";
      group.visible = false;
      const marks = bodies.map((geometry, i) => {
        const body = ink(geometry, i === 1 ? 0x211821 : 0x381325, .89);
        const rim = ink(rims[i], 0xffecea, .92);
        body.name = i === 2 ? "point-blank-ink" : i === 1 ? "cleave-interlaced-ink" : "dismantle-contact-ink";
        rim.name = i === 2 ? "point-blank-chalk" : i === 1 ? "cleave-interlaced-chalk" : "dismantle-contact-edge";
        rim.position.z = .031;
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
    this.nextCleaveHeading = 0;
  }

  reset() {
    this.cursor.reset();
    this.nextCleaveHeading = 0;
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
      // Accepted actor hits alone move the deterministic pattern forward.
      // A blocked hit, unrelated slash, or repeated network frame does not.
      p.cleaveBaseHeading = null;
      if (event.kind === "actor_hit" && event.skill === "cleave") {
        p.cleaveBaseHeading = CLEAVE_HEADINGS[this.nextCleaveHeading];
        this.nextCleaveHeading = (this.nextCleaveHeading + 1) % CLEAVE_HEADINGS.length;
      }
      p.roll = 0;
      p.duration = event.kind === "actor_hit" ? (event.variant ? .14 : ON_SCREEN_TIME[event.skill]) : .105;
      this.recent = event;
    }
  }

  advance(dt, camera, visible = true, displayAnchor = null, surface = null) {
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
      pulse.onSkin = false;
      group.visible = true;
      const local = pulse.age / duration;
      const actual = event.kind === "actor_hit";
      const cleave = event.skill === "cleave";
      if (actual && cleave && event.actorId && event.targetId && pulse.age < CLEAVE_ACTION_TIME) {
        this.casterContacts.set(event.actorId, { skill: event.skill, progress: pulse.age / CLEAVE_ACTION_TIME });
      }
      const touch = event.variant === "point_blank";
      if (actual && touch && event.actorId && pulse.age < .11)
        this.casterContacts.set(event.actorId,{skill:"dismantle",variant:"point_blank",progress:pulse.age/.11});
      if ((cleave || touch) && (event.kind === "blocked" || event.kind === "immune")) {
        group.visible = false; // A stopped hand does not leave a wound.
        continue;
      }
      const size = actual && cleave ? 1 : actual ? (.58 + .42 * Math.min(1, local * 4.5)) : (.42 + local * .26);
      group.scale.setScalar(size);
      group.quaternion.copy(camera.quaternion);
      this.scratch.set(...event.direction).applyQuaternion(this.viewInverse);
      const tilt = this.scratch.x < 0 ? -.43 : .43;
      // Roll the same cut around its center and let it settle; never spawn a
      // second wound or drag the center along the flight/attack direction.
      const pivot = Math.max(0, 1 - pulse.age / CLEAVE_TURN_TIME);
      pulse.roll = pulse.cleaveBaseHeading === null
        ? tilt : pulse.cleaveBaseHeading - Math.sign(tilt) * .25 * pivot * pivot;
      group.rotateOnAxis(Z_AXIS, pulse.roll);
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
      if (actual && (cleave || touch) && coord(renderedPoint)) {
        // Expose the same score in front of the visible wrist/forearm, not
        // by drawing through the whole scene. Moving along the view ray
        // does not move its screen center or the authoritative hit point.
        this.scratch.copy(camera.position).sub(group.position);
        const distance = this.scratch.length();
        if (distance > .75) group.position.addScaledVector(this.scratch, .34 / distance);
      }
      const cleanCleave = actual && cleave;
      const mark = cleanCleave ? 1 : actual && touch ? 2 : 0;
      const snap = THREE.MathUtils.smoothstep(pulse.age, 0, .029);
      const relax = THREE.MathUtils.smoothstep(pulse.age, .029, .13);
      const bite = Math.max(0, 1 - pulse.age / CLEAVE_BITE_TIME);
      for (const [i, { body, rim }] of marks.entries()) {
        body.visible = rim.visible = i === mark;
        if (i !== mark) continue;
        if (cleanCleave) {
          // All scratches snap together, then the chalk goes gray and the
          // ink dies down. There are never multiple punctuations or hits.
          body.scale.set(.71 + .37 * snap - .24 * relax, .91 + .17 * snap - .30 * relax, 1);
          rim.scale.copy(body.scale);
          const tail = Math.pow(1 - local, 1.18);
          body.material.opacity = .97 * tail;
          rim.material.opacity = .42 * tail + .52 * bite;
          rim.material.color.setHex(bite > .35 ? 0xf8eee0 : 0xd1b9b7);
          if (surface && surface(event,pulse.roll,body.scale,body.material.opacity,rim.material.opacity)){
            pulse.onSkin=true;
            body.visible=rim.visible=false;
          }
        } else if (actual && touch) {
          const cut = .59 + .41*THREE.MathUtils.smoothstep(pulse.age,0,.033);
          body.scale.set(cut,1,1);
          // The short incision opens outward from one end, not a miniature X.
          body.position.x = (cut - 1)*.74;
          rim.position.x=body.position.x; rim.scale.copy(body.scale);
          body.material.opacity=.96*Math.pow(1-local,.72);
          rim.material.opacity=.95*Math.pow(1-local,2);
          rim.material.color.setHex(0xfff6dd);
        } else {
          const alpha = Math.pow(1 - local, 1.5);
          body.material.opacity = alpha * (actual ? .92 : .54);
          rim.material.opacity = alpha * (actual ? .90 : .38);
          rim.material.color.setHex(actual ? 0xffecea : event.kind === "terrain_hit" ? 0xe3cdad : 0xb3d3e2);
        }
      }
      if (actual && pulse.age < .12) {
        const recoil = cleave
          // Short sharp flinch, not a longer stun. Uses existing chest
          // deflection; no animation, camera, or simulation is actually frozen.
          ? 1.47 * (1 - THREE.MathUtils.smoothstep(pulse.age, .028, .118))
          : .68 * (pulse.age < .052 ? 1 : 1 - (pulse.age - .052) / .068);
        this.points.set(event.targetId, {
          hold: recoil,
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
      active: this.pool.filter((p) => p.group.visible && p.event).map(({ group, event, marks, age, roll, onSkin, cleaveBaseHeading }) => ({
        seq: event.seq, skill: event.skill, kind: event.kind, pos: group.position.toArray(), point: event.point,
        targetId: event.targetId, variant:event.variant, age, cuts:onSkin ? 1 : marks.filter(({ body }) => body.visible).length, onSkin:Boolean(onSkin),
        ...(cleaveBaseHeading === null ? {} : {
          roll, baseHeading: cleaveBaseHeading,
          bite: age < CLEAVE_BITE_TIME, scores: CL_SCORES.length, edgeOpacity: marks[1].rim.material.opacity,
          edgeSpan: marks[1].rim.scale.x * (CL_SCORES[2][2] - CL_SCORES[0][0]),
        }),
      })),
    };
  }
}
