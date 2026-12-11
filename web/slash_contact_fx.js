// Three.js only. Dismantle (解) is a moving edge; Cleave (捌) is contacts only.
// The combat authority decides whether, where and whom a skill actually hit.
import * as THREE from "three";

const NAMES = new Set(["dismantle", "cleave"]);
const KIND = new Set(["actor_hit", "terrain_hit", "blocked", "immune", "spiderweb_actor_contact"]);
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
  const r = Math.min(2.6, Math.max(1.1, finite(radius, 1.8))) * width;
  const bow = Math.max(0, 1 - u * u);
  // Long, razor-thin sweeping slash arc rather than a stubby crescent.
  const x = r * u * 1.55;
  const y = r * (.12 * u + .26 * bow + .04 * u * u * u);
  return [x * .82 - y * .57, x * .57 + y * .82, .12 * bow];
}

export function dismantleShape(radius, width = 1, depth = 1) {
  const vertices = [], uvs = [], indices = [];
  for (let i = 0; i <= 20; i++) {
    const t = i / 20;
    const u = i / 10 - 1;
    const [x, y, z] = bladePoint(radius, u, width);
    const skin = Math.max(0, 1 - u * u) ** 1.6;
    vertices.push(x, y, z, x + .12 * skin * depth, y - .18 * skin * depth, z - .14 * skin * depth);
    uvs.push(t, 0, t, 1);
    if (i) {
      const k = i * 2;
      indices.push(k - 2, k, k - 1, k - 1, k, k + 1);
    }
  }
  return { vertices, uvs, indices };
}

function surface({ vertices, uvs, indices }) {
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(vertices, 3));
  if (uvs) geo.setAttribute("uv", new THREE.Float32BufferAttribute(uvs, 2));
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
  const auraColor = new THREE.Color(0x5a0614);
  const edgeColor = new THREE.Color(color).lerp(new THREE.Color(0xff4262), 0.55);
  const slashMat = new THREE.ShaderMaterial({
    side: THREE.DoubleSide,
    transparent: true,
    depthWrite: false,
    uniforms: { uEdge: { value: edgeColor }, uBody: { value: auraColor } },
    vertexShader: `
      varying vec2 vUv;
      void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }`,
    fragmentShader: `
      varying vec2 vUv;
      uniform vec3 uEdge, uBody;
      void main(){
        float arcFade = smoothstep(0.0, 0.22, vUv.x) * (1.0 - smoothstep(0.78, 1.0, vUv.x));
        float erosion = 0.72 + 0.28 * sin(vUv.x * 34.0 + vUv.y * 8.0);
        float edgeMask = exp(-vUv.y * 6.5);
        float trailFade = (1.0 - smoothstep(0.15, 1.0, vUv.y)) * erosion;
        vec3 col = mix(uBody, uEdge, edgeMask);
        float alpha = clamp(arcFade * (edgeMask * 0.92 + trailFade * 0.45), 0.0, 0.90);
        gl_FragColor = vec4(col, alpha);
      }`,
  });
  const spine = new THREE.Mesh(surface(dismantleShape(radius, 1.12, 1.25)), slashMat);
  const edge = new THREE.Mesh(
    surface(dismantleShape(radius, 1.02, 0.24)),
    new THREE.ShaderMaterial({
      side: THREE.DoubleSide, transparent: true, depthWrite: false,
      blending: THREE.AdditiveBlending, toneMapped: false,
      uniforms: { uEdge: { value: edgeColor } },
      vertexShader: `varying vec2 vUv; void main(){ vUv=uv; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`,
      fragmentShader: `varying vec2 vUv; uniform vec3 uEdge;
        void main(){
          float arc = smoothstep(0.0, 0.20, vUv.x) * (1.0 - smoothstep(0.80, 1.0, vUv.x));
          float core = exp(-vUv.y * 8.0);
          gl_FragColor = vec4(uEdge * 1.65 * core, arc * core * 0.92);
        }`,
    }),
  );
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
  const tCount = 36;
  const tPos = new Float32Array(tCount * 3);
  for (let i = 0; i < tCount; i++) {
    const u = (i / (tCount - 1)) * 2 - 1;
    const [bx, by, bz] = bladePoint(radius, u, 1.0);
    tPos[i * 3] = bx + 0.18 + (i % 5) * 0.08;
    tPos[i * 3 + 1] = by - 0.15 - (i % 3) * 0.07;
    tPos[i * 3 + 2] = bz - 0.25 - (i % 4) * 0.12;
  }
  const tGeo = new THREE.BufferGeometry();
  tGeo.setAttribute("position", new THREE.BufferAttribute(tPos, 3));
  const tailPts = new THREE.Points(tGeo, new THREE.PointsMaterial({
    color: 0xff3333, size: 0.07, transparent: true, opacity: 0.72,
    blending: THREE.AdditiveBlending, depthWrite: false,
  }));
  group.add(wake, spine, edge, tailPts);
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
      const bodyUV=coord(e.body_uv)&&e.body_uv.every(u=>u>=0&&u<=1)?e.body_uv.slice():null;
      const credibleNormal=coord(e.body_normal)&&e.body_normal.filter(x=>Math.abs(x)===1).length===1&&
        e.body_normal.every(x=>x===0||Math.abs(x)===1);
      const bodyPart=bodyUV&&credibleNormal&&typeof e.body_part==="string"?e.body_part:null;
      if(e.kind==="spiderweb_actor_contact" && (e.skill!=="cleave"||!bodyPart||
          typeof e.target_id!=="string"||!e.target_id||!Number.isSafeInteger(e.web_seq)))continue;
      this.sequence = e.seq;
      accepted.push({
        seq: e.seq, skill: e.skill, kind: e.kind, point: e.point.slice(),
        variant: e.skill === "dismantle" && e.variant === "point_blank" ? "point_blank" : null,
        direction: coord(e.direction) ? e.direction.slice() : [0, 0, 0],
        targetId: typeof e.target_id === "string" ? e.target_id : "",
        actorId: typeof e.actor_id === "string" ? e.actor_id : "",
        damage: finite(e.damage, 0),
        charge: THREE.MathUtils.clamp(finite(e.charge,0),0,1),
        ...(bodyPart?{bodyPart,bodyUV,bodyNormal:e.body_normal.slice()}:{}),
      });
    }
    return accepted;
  }
}

function slashMarkGeometry(angle, span, width) {
  const coords = [], indices = [], cutProgress = [];
  const cos = Math.cos(angle), sin = Math.sin(angle);
  for (let i = 0; i <= 8; i++) {
    const x = span * (i / 8 - .5);
    cutProgress.push(i/8,i/8);
    const bulge = Math.sin(Math.PI * i / 8);
    const y = 0;
    const w = bulge * width;
    coords.push(x * cos - (y - w) * sin, x * sin + (y - w) * cos, 0,
      x * cos - (y + w) * sin, x * sin + (y + w) * cos, 0);
    if (i) {
      const k = i * 2;
      indices.push(k - 2, k, k - 1, k - 1, k, k + 1);
    }
  }
  const g=surface({ vertices: coords, indices });
  return g.setAttribute("cutProgress",new THREE.Float32BufferAttribute(cutProgress,1));
}

const CL_SCORES = [
  [-.83, -.24,  .55, .28, .044],
  [-.68, -.38,  .68, .09, .034],
  [-.40, -.25,  .78, .49, .036],
  [-.49,  .28,  .19, -.20, .022],
  [-.02,  .39,  .53, -.24, .025],
  [-.61,  .12, -.19, -.26, .017],
];

// One ink-card, six fine tapered strokes, two material layers. The smaller
// cross-grain marks pinch the denser parallel grain near the actual impact;
// no pair forms a large, perfectly symmetrical X. Shared by all pooled hits.
function cleaveInkGeometry(edge = false) {
  const vertices = [], indices = [], cutProgress = [];
  for (const [x0, y0, x1, y1, w] of CL_SCORES) {
    const dx = x1 - x0, dy = y1 - y0, length = Math.hypot(dx, dy);
    const nx = -dy / length, ny = dx / length;
    for (let i = 0; i <= 6; i++) {
      const u = i / 6;
      const alternate = (cutProgress.length / 14 | 0) % 2;
      cutProgress.push(alternate ? 1-u : u,alternate ? 1-u : u);
      const taper = Math.sin(Math.PI * u);
      const shift = edge ? w * .28 : 0;
      const x = x0 + dx * u + nx * shift, y = y0 + dy * u + ny * shift;
      const width = w * taper * (edge ? .42 : 1);
      const k = vertices.length / 3;
      vertices.push(x - nx * width, y - ny * width, 0, x + nx * width, y + ny * width, 0);
      if (i) indices.push(k - 2, k, k - 1, k - 1, k, k + 1);
    }
  }
  const g=surface({ vertices, indices });
  return g.setAttribute("cutProgress",new THREE.Float32BufferAttribute(cutProgress,1));
}

function markSweep(material,lip,groundedInk){
  const u={age:{value:0},reverse:{value:0},lip:{value:lip?1:0},trail:{value:groundedInk ? .15 : 0}};
  material.customProgramCacheKey=()=>"slash-contact-sweep";
  material.onBeforeCompile=s=>{
    s.uniforms.uKnifeAge=u.age;s.uniforms.uKnifeReverse=u.reverse;s.uniforms.uKnifeLip=u.lip;s.uniforms.uKnifeTrail=u.trail;
    s.vertexShader="attribute float cutProgress; varying float vKnife;\n"+s.vertexShader.replace("#include <begin_vertex>","#include <begin_vertex>\n vKnife=cutProgress;");
    s.fragmentShader="varying float vKnife; uniform float uKnifeAge,uKnifeReverse,uKnifeLip,uKnifeTrail;\n"+s.fragmentShader.replace("#include <opaque_fragment>",`
      float knifePos=mix(vKnife,1.-vKnife,uKnifeReverse);
      float knifeHead=uKnifeAge/.052;
      float knifeTrace=smoothstep(-.038,.065,knifeHead-knifePos);
      float glint=exp(-abs(knifeHead-knifePos)*22.)*(1.-smoothstep(1.,1.18,knifeHead));
      diffuseColor.a*=mix(knifeTrace,uKnifeTrail*knifeTrace+(1.-uKnifeTrail)*glint,uKnifeLip);
      #include <opaque_fragment>
    `);
  };
  return u;
}

export class SlashContactFx {
  constructor(scene) {
    this.scene = scene;
    this.cursor = new SlashContactCursor();
    this.scratch = new THREE.Vector3();
    this.viewInverse = new THREE.Quaternion();
    this.points = new Map();
    this.casterContacts = new Map();
    const bodies = [slashMarkGeometry(0, 2.16, .051), cleaveInkGeometry(), slashMarkGeometry(0, 1.48, .042)];
    const rims = [slashMarkGeometry(0, 2.11, .014), cleaveInkGeometry(true), slashMarkGeometry(0, 1.48, .012)];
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
        return { body, rim, sweeps:[markSweep(body.material,false,i===1),markSweep(rim.material,true,i===1)] };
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
      p.duration = event.bodyPart&&(event.kind==="actor_hit"||event.kind==="spiderweb_actor_contact") ? .93 :
        (event.kind === "actor_hit" ? (event.variant ? .14 : ON_SCREEN_TIME[event.skill]) : .105);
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
      if (event.kind === "blocked" || event.kind === "immune") {
        group.visible = false; // A stopped hand does not leave a wound.
        continue;
      }
      if(event.bodyPart && (actual||event.kind==="spiderweb_actor_contact")){
        // A bound part owns both the knife sign and blood; no free-space
        // fallback is allowed for these confirmed volume hits.
        pulse.roll=cleave?(pulse.cleaveBaseHeading??.11):[-.44,.37,.07,1.05][event.seq%4];
        const ink=.99*(1-THREE.MathUtils.smoothstep(pulse.age,.38,.93));
        pulse.onSkin=Boolean(surface?.(event,pulse.roll,pulse.age,ink,.97));
        group.visible=false;
        if(actual && pulse.age<.118){
          const hold=cleave?1.3*(1-THREE.MathUtils.smoothstep(pulse.age,.028,.118)) :
            .68*(pulse.age<.052?1:1-(pulse.age-.052)/.068);
          this.points.set(event.targetId,{hold,direction:event.direction,skill:event.skill});
        }
        continue;
      }
      const size = actual && cleave ? 1 : actual ? (.58 + .42 * Math.min(1, local * 4.5)) : (.42 + local * .26);
      // Area tier should read in the contact silhouette, not a laser width.
      group.scale.setScalar(size * (1 + event.charge * (cleave ? .23 : .32)));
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
      const renderedPoint = event.targetId && displayAnchor ? displayAnchor(event.targetId, event) : null;
      if (renderedPoint === false) {
        // Never draw your own victim chest mark across the FPS camera.
        group.visible = false;
        continue;
      }
      group.position.set(...(coord(renderedPoint) ? renderedPoint : event.point));
      if (actual && coord(renderedPoint)) {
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
      for (const [i, { body, rim, sweeps }] of marks.entries()) {
        body.visible = rim.visible = i === mark;
        if (i !== mark) continue;
        for(const sweep of sweeps){sweep.age.value=pulse.age+.006; sweep.reverse.value=event.seq%2;}
        if (cleanCleave) {
          // All scratches snap together, then the chalk goes gray and the
          // ink dies down. There are never multiple punctuations or hits.
          body.scale.set(.67 + .39 * snap - .23 * relax, .84 + .20 * snap - .29 * relax, 1);
          rim.scale.copy(body.scale);
          const tail = Math.pow(1 - local, 1.18);
          body.material.opacity = .97 * tail;
          rim.material.opacity = .10 * tail + .64 * bite;
          rim.material.color.setHex(bite > .35 ? 0xc9b29a : 0x82716a);
          if (mark === 1 && surface && surface(event,pulse.roll,pulse.age,body.material.opacity,Math.max(.7,bite))){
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
          rim.material.opacity = alpha ** 2 * (actual ? .64 : .31);
          rim.material.color.setHex(actual ? 0xbba89a : event.kind === "terrain_hit" ? 0xe3cdad : 0xb3d3e2);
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
      active: this.pool.filter((p) => (p.group.visible || p.onSkin) && p.event).map(({ group, event, marks, age, roll, onSkin, cleaveBaseHeading }) => ({
        seq: event.seq, skill: event.skill, kind: event.kind, charge:event.charge, pos: group.position.toArray(), point: event.point,
        targetId: event.targetId, bodyPart:event.bodyPart, variant:event.variant, age, cuts:onSkin ? 1 : marks.filter(({ body }) => body.visible).length, onSkin:Boolean(onSkin),
        ...(cleaveBaseHeading === null ? {} : {
          roll, baseHeading: cleaveBaseHeading,
          bite: age < CLEAVE_BITE_TIME, scores: CL_SCORES.length + (event.bodyPart==="Torso"||event.bodyPart==="Hips"?3:0), edgeOpacity: marks[1].rim.material.opacity,
          edgeSpan: marks[1].rim.scale.x * (CL_SCORES[2][2] - CL_SCORES[0][0]),
        }),
      })),
    };
  }
}
