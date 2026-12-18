import * as THREE from "three";

const POOL_SIZE = 3;
const LIFE_MS = 670;
export const DAMAGE_AGGREGATE_WINDOW_MS = 420;
const HEIGHT = 24;
const MAX_WIDTH = 180;
const LANES = [0, -HEIGHT, HEIGHT];
const FONT = 'italic 900 16px Impact, "Arial Black", sans-serif';
const clamp = (x, lo, hi) => Math.max(lo, Math.min(hi, x));
const formatDamage = new Intl.NumberFormat("zh-CN", {maximumFractionDigits:1});
const prioritize = (a,b) => b.priority-a.priority || b.item.id-a.item.id;
const validPoint = (p) => Array.isArray(p) && p.length === 3 && p.every(Number.isFinite);

// Screen offsets are strokes of the animation, not substitute anchor points.
// No edge snapping: if the real anchor has left the view, so has the cue.
export function calloutLayout({x, y, depth, width, height, labelWidth, age, firstPerson, placed}, out = {}) {
  if (!Number.isFinite(depth) || depth <= 0 || Math.abs(x) >= 1 || Math.abs(y) >= 1) return null;
  const px = (x + 1) * width / 2, py = (1 - y) * height / 2;
  const ty = py - 5 - clamp(age / LIFE_MS, 0, 1) * 11;
  const half = labelWidth / 2;
  if (px - half < 4 || px + half > width - 4) return null;
  lanes: for (const dy of LANES) {
    const yy = ty+dy;
    if (yy < HEIGHT/2+4 || yy > height-HEIGHT/2-4) continue;
    if (firstPerson && Math.abs(px-width/2) < half+25 && Math.abs(yy-height/2) < HEIGHT) continue;
    for (const box of placed) if (Math.abs(box.x-px) < box.half+half+3 && Math.abs(box.y-yy) < HEIGHT) continue lanes;
    out.x = px;
    out.y = yy;
    out.half = half;
    return out;
  }
  return null;
}

export class CalloutLifetimes {
  constructor() { this.reset(); }
  reset() {
    this.entries = new Map();
    this.latest = -1;
  }
  sync(items, now) {
    const active = new Set();
    for (const item of items) {
      if (!Number.isSafeInteger(item.id) || !validPoint(item.pos) || !(item.remaining > 0)
          || typeof item.text !== "string") continue;
      active.add(item.id);
      if (this.entries.has(item.id)) continue;
      if (item.id <= this.latest) continue;
      const life = Math.min(LIFE_MS, item.remaining * 1000);
      if (item.duration - item.remaining <= LIFE_MS / 1000 && life > 20) {
        let merged = false;
        if (item.damage > 0 && item.target_id) {
          for (const [prevId, prev] of this.entries) {
            const elapsed = now - prev.at;
            if (prev.item.target_id === item.target_id && prev.item.damage > 0
                && elapsed > 0 && elapsed <= DAMAGE_AGGREGATE_WINDOW_MS) {
              const total = (prev.damageSum ?? prev.item.damage) + item.damage;
              this.entries.delete(prevId);
              this.entries.set(item.id, {
                item,
                damageSum: total,
                label: `−${formatDamage.format(total)}`,
                at: now,
                end: now + life,
              });
              merged = true;
              break;
            }
          }
        }
        if (!merged) {
          const label = item.damage > 0 ? `−${formatDamage.format(item.damage)}` : item.text;
          this.entries.set(item.id, {item, damageSum: item.damage || 0, label, at: now, end: now + life});
        }
      }
      this.latest = item.id;
    }
    for (const id of this.entries.keys()) if (!active.has(id)) this.entries.delete(id);
  }
  cut() { this.entries.clear(); } // Never replay the current snapshot on the next camera.
  candidates(now, fpsActor, leadIds, out = []) {
    out.length = 0;
    for (const [id, event] of this.entries) {
      if (event.end <= now) this.entries.delete(id);
      else if (!fpsActor || event.item.target_id !== fpsActor) {
        event.priority = (event.item.damage > 0 ? 4 : 0) + Number(leadIds?.includes(event.item.target_id) ?? false);
        out.push(event);
      }
    }
    return out.sort(prioritize);
  }
}

// Render in the *world* color/depth pass (including when the compositor is
// active). The billboard's real depth, not a DOM z-index or an approximate
// wall list, decides if current building fragments occlude it. No readback.
export class CombatCalloutBillboards {
  constructor(scene) {
    this.timeline = new CalloutLifetimes();
    this.root = new THREE.Group();
    this.root.name = "combat-callouts";
    scene.add(this.root);
    this.cameraPos = new THREE.Vector3();
    this.cameraRotation = new THREE.Quaternion();
    this.anchor = new THREE.Vector3();
    this.ndc = new THREE.Vector3();
    this.sorted = [];
    this.layout = {placed:[]};
    this.slot = Array.from({length:POOL_SIZE}, () => this.slotForText());
  }
  slotForText() {
    const canvas = document.createElement("canvas");
    canvas.width = MAX_WIDTH * 2;
    canvas.height = HEIGHT * 2;
    const ctx = canvas.getContext("2d");
    ctx.scale(2, 2);
    ctx.textBaseline = "middle";
    ctx.font = FONT;
    ctx.lineJoin = "round";
    const map = new THREE.CanvasTexture(canvas);
    map.colorSpace = THREE.SRGBColorSpace;
    map.generateMipmaps = false;
    map.minFilter = THREE.LinearFilter;
    const mat = new THREE.SpriteMaterial({map, transparent:true, depthWrite:false, depthTest:true, toneMapped:false, fog:false});
    const sprite = new THREE.Sprite(mat);
    sprite.visible = false;
    sprite.renderOrder = 20;
    this.root.add(sprite);
    return {sprite, mat, map, ctx, rect:{}};
  }
  reset() {
    this.timeline.reset();
    this.view = null;
    this.root.visible = false;
  }
  sync(items, now) { this.timeline.sync(items ?? [], now); }
  paint(slot, text, color) {
    const key = text + "|" + color;
    if (key === slot.key) return;
    const ctx = slot.ctx;
    slot.key = key;
    slot.labelWidth = Math.min(MAX_WIDTH, Math.ceil(ctx.measureText(text).width) + 10);
    ctx.clearRect(0, 0, MAX_WIDTH, HEIGHT);
    ctx.fillStyle = color || "#fff";
    ctx.strokeStyle = "#120f1d";
    ctx.lineWidth = 3;
    ctx.textAlign = "center";
    ctx.strokeText(text, MAX_WIDTH/2, HEIGHT/2, MAX_WIDTH-8);
    ctx.fillText(text, MAX_WIDTH/2, HEIGHT/2, MAX_WIDTH-8);
    slot.map.needsUpdate = true;
  }
  update({camera, width, height, now, view, fpsActor, leadIds, actorAt, disabled}) {
    const fps = Boolean(fpsActor);
    for (const s of this.slot) s.sprite.visible = false;
    if (disabled || (this.view != null && (this.view !== view || this.fpsActor !== fpsActor ||
        Math.abs(this.cameraRotation.dot(camera.quaternion)) < .93 || Math.abs(this.fov - camera.fov) > 12
        || this.cameraPos.distanceToSquared(camera.position) > 64))) this.timeline.cut();
    this.view = view;
    this.fov = camera.fov;
    this.fpsActor = fpsActor;
    this.cameraPos.copy(camera.position);
    this.cameraRotation.copy(camera.quaternion);
    this.root.visible = !disabled;
    if (disabled || !this.timeline.entries.size) return;
    camera.updateMatrixWorld();
    const {placed} = this.layout;
    placed.length = 0;
    this.layout.width = width;
    this.layout.height = height;
    this.layout.firstPerson = fps;
    for (const event of this.timeline.candidates(now, fpsActor, leadIds,this.sorted)) {
      if (placed.length === (fps ? 2 : POOL_SIZE)) break;
      const {item, label, at, end} = event;
      if (item.target_id) {
        const actor = actorAt(item.target_id);
        if (!actor || !Number.isFinite(actor.height)) continue;
        this.anchor.copy(actor.position);
        this.anchor.y += actor.height * 1.02;
      } else this.anchor.fromArray(item.pos);
      const depth = -this.ndc.copy(this.anchor).applyMatrix4(camera.matrixWorldInverse).z;
      // Tiny close projections and very remote cross-city events cannot read
      // as a cue on this actor. Never substitute the viewport center for them.
      if (depth < Math.max(.55, camera.near) || depth > (fps ? 85 : 125)) continue;
      this.ndc.copy(this.anchor).project(camera);
      if (Math.abs(this.ndc.z) >= 1) continue;
      const s = this.slot[placed.length];
      this.paint(s, label, item.color);
      this.layout.x = this.ndc.x;
      this.layout.y = this.ndc.y;
      this.layout.depth = depth;
      this.layout.labelWidth = s.labelWidth;
      this.layout.age = now-at;
      const layout = calloutLayout(this.layout,s.rect);
      if (!layout) continue;
      s.sprite.position.set(layout.x/width*2-1, 1-layout.y/height*2, this.ndc.z).unproject(camera);
      const metresPerPixel = 2 * depth / (camera.projectionMatrix.elements[5] * height);
      s.sprite.scale.set(MAX_WIDTH*metresPerPixel, HEIGHT*metresPerPixel, 1);
      s.mat.opacity = clamp((end-now)/170, 0, 1);
      s.sprite.visible = true;
      placed.push(layout);
    }
  }
}
