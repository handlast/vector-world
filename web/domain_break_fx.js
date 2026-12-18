import { instanceKey } from "./domain_presentation.js";
import * as THREE from "three";
import { fracturedShell, placeFracture } from "./domain_shell_panels.js";

const SHRINE = "malevolent_shrine";
const BREAK_CAUSES = new Set(["caster_broken", "owner_down", "shell_broken", "tier_suppression"]);
const smooth = THREE.MathUtils.smoothstep;

// The server keeps a rolling history. A newly joined observer wants the current
// fields, not a burst for every domain that ever opened before they connected.
export function liveDomainEvents(events, cursor, time) {
  const fresh = [];
  let seq = cursor ?? 0;
  for (const e of Array.isArray(events) ? events : []) {
    if (!Number.isSafeInteger(e?.seq) || e.seq <= seq) continue;
    seq = e.seq;
    if (cursor == null) continue;
    if (Number.isFinite(time) && (!Number.isFinite(e.at) || time - e.at > .75 || e.at - time > .05)) continue;
    fresh.push(e);
  }
  return {seq, fresh};
}

export function collapseCause(e) {
  return e.reason === "mutual" ? e.cause : e.reason;
}

// Sample the nine *actual* architecture batches, including their local colours.
// One instanced draw per broken field. No world fragments or collision proxies.
function breakChips(obj, shrine) {
  const {body, radius} = obj.userData;
  const n = shrine ? 90 : 72;
  const chips = new THREE.InstancedMesh(new THREE.BoxGeometry(1,1,1),
    new THREE.MeshBasicMaterial({transparent:true, depthWrite:false, toneMapped:false}), n);
  chips.name = shrine ? "shrine-eave-and-bone-fragments" : "void-shell-splinters";
  chips.frustumCulled = false;
  chips.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
  chips.renderOrder = 6;
  if (shrine) chips.position.copy(body.position);
  obj.add(chips);
  const seeds = [];
  for (let i=0; i<n; i++) {
    const a = i * 2.39996, x = Math.cos(a), z = Math.sin(a);
    const start = new THREE.Vector3(), color = new THREE.Color();
    if (shrine) {
      const batch = body.children[i % body.children.length];
      const verts = batch.geometry.attributes.position;
      start.fromBufferAttribute(verts, (i*227+43) % verts.count);
      color.copy(batch.material.color).multiplyScalar(1.7);
      if (i%4===0) color.setHex(0xff7249);
    } else {
      // An open domain has no second sphere. Only the closed shell sheds glass.
      const y = (i+.5)/n, r = Math.sqrt(1-y*y);
      start.set(x*r,y,z*r).multiplyScalar(radius);
      color.setHex([0xa8edff,0x638cfa,0xff7790,0xf2ffff][i%4]);
    }
    chips.setColorAt(i,color);
    seeds.push({start, a, dx:x, dz:z, k:((i*73)%97)/97});
  }
  return {chips,seeds};
}

const pose = new THREE.Object3D();
function updateChips({chips, seeds, shrine}, t) {
  chips.material.opacity = (1-smooth(t,.53,1))*.98;
  for (let i=0; i<seeds.length; i++) {
    const {start,a,dx,dz,k} = seeds[i];
    const out = t*(2+4*k);
    pose.position.set(start.x+out*dx, Math.max(.08, start.y+(4+6*k)*t-14*t*t), start.z+out*dz);
    pose.rotation.set(a+t*6, a*.13+t*4, a*.7-t*7);
    const size = (shrine ? .24 : .65)*(.52+k)*(1-smooth(t,.45,1));
    pose.scale.set(size*(i%4===0 ? 3.6 : 1.6), size*.30, size*.88);
    pose.updateMatrix();
    chips.setMatrixAt(i,pose.matrix);
  }
  chips.instanceMatrix.needsUpdate = true;
}

// Keep the last visible footing/yaw across the transition. The domain is already
// gone from gameplay, sky, ground and targeting; only its short outro remains.
export class DomainBreakFx {
  constructor(dispose) {
    this.dispose = dispose;
    this.tails = new Map();
  }
  prepare(renderer,camera,scene) {
    // Compile just the new pane program on the normal direct-to-screen path.
    // Transfer this mesh to the first fracture so no dummy draw is needed.
    this.firstPanels = fracturedShell();
    renderer.compile(this.firstPanels,camera,scene);
  }
  remove(key) {
    const tail = this.tails.get(key);
    if (!tail) return;
    tail.obj.removeFromParent();
    tail.chips?.dispose();
    this.dispose(tail.obj);
    this.tails.delete(key);
  }
  removePrevious(owner,kind) {
    for(const [key,t] of this.tails) {
      const u=t.obj.userData;
      if(u.owner===owner && u.kind===kind)this.remove(key);
    }
  }
  shatterShell(root,event,last=null) {
    const kind = event.shell_id ?? last?.userData.kind, cause = collapseCause(event);
    if(!kind || (event.shell_id && last && event.shell_id!==last.userData.kind))return;
    if(!last && (event.shell_type ?? (kind==="unlimited_void" ? "closed_barrier" : null))!=="closed_barrier")return;
    const owner=event.owner??last?.userData.owner;
    const openedAt=event.shell_opened_at??last?.userData.openedAt;
    const key=instanceKey({owner,id:kind,opened_at:openedAt});
    if (!root || event.kind !== "collapse" || !BREAK_CAUSES.has(cause) ||
        this.tails.get(key)?.seq === event.seq) return;
    const geometrySent = event.shell_id === kind && Number.isFinite(event.shell_radius) &&
      event.shell_radius > 0 && Array.isArray(event.shell_center) &&
      event.shell_center.length === 3 && event.shell_center.every(Number.isFinite);
    if (!geometrySent && !last) return;
    const obj = new THREE.Group();
    Object.assign(obj.userData,{kind,owner,openedAt});
    obj.userData.radius = geometrySent ? event.shell_radius : last.userData.radius;
    if (geometrySent) obj.position.fromArray(event.shell_center);
    else obj.position.copy(last.position);
    const panels = this.firstPanels ?? fracturedShell();
    this.firstPanels = null;
    placeFracture(panels,obj.userData.radius,obj.position,event);
    obj.add(panels);
    this.remove(key);
    root.add(obj);
    const tail = {obj, shrine:false, cause, broken:true, age:0, seq:event.seq, panels,
                  ...breakChips(obj,false)};
    this.tails.set(key,tail);
    this.updateTail(tail,0);
  }
  retire(obj, event) {
    const u = obj.userData, shrine = u.kind===SHRINE;
    const key=instanceKey({owner:u.owner,id:u.kind,opened_at:u.openedAt});
    const cause = event && collapseCause(event);
    const broken = BREAK_CAUSES.has(cause);
    if (!shrine && broken) {
      // The opening and terminal snapshots may arrive before one render.
      // Do not gate a confirmed fracture on the last rendered "opened" value.
      this.shatterShell(obj.parent,event,obj);
      obj.removeFromParent();
      this.dispose(obj);
      return;
    }
    if(u.profile==="shell"){
      if(cause!=="expired"){obj.removeFromParent();this.dispose(obj);return;}
      this.remove(key);
      this.tails.set(key,{obj,age:0,cause,broken:false,reveal:u.body.material.opacity});
      return;
    }
    if ((!broken && cause!=="expired") || (shrine ? !u.body.visible : !u.body.material.uniforms.opened.value)) {
      obj.removeFromParent();
      this.dispose(obj);
      return;
    }
    this.remove(key);
    const tail = {obj, shrine, cause, broken, age:0, seq:event.seq,
      reveal:shrine ? u.body.userData.condense.value : u.body.material.uniforms.opened.value};
    if (shrine) u.fog.visible=false;
    else u.lens.visible=false;
    if (broken) Object.assign(tail, breakChips(obj,shrine));
    this.tails.set(key,tail);
    this.updateTail(tail,0);
  }
  updateTail(tail,t) {
    const {obj, shrine, broken, reveal} = tail, u = obj.userData;
    if (tail.panels) {
      tail.panels.material.uniforms.progress.value=t;
      updateChips(tail,t);
      return;
    }
    const left = reveal*(1-smooth(t,0,broken ? .53 : 1));
    u.body.visible=left>.001;
    if(u.profile==="shell"){u.body.material.opacity=left;return;}
    if (shrine) {
      u.body.userData.condense.value = left;
      u.body.userData.fracture.value = broken ? 1 : 0;
      if (broken) {
        u.body.rotation.z = -.19*t;
        u.body.scale.y = 1-.58*t;
      }
    } else {
      u.outerShell.visible=u.body.visible;
      for (const surface of [u.body,u.outerShell]) {
        surface.material.uniforms.opened.value=left;
      }
    }
    if (broken) updateChips(tail,t);
  }
  update(dt) {
    for (const [key,tail] of this.tails) {
      tail.age+=dt;
      const t=tail.age/(tail.broken ? .94 : .4);
      if(t>=1) this.remove(key);
      else this.updateTail(tail,t);
    }
  }
  clear() { for (const key of this.tails.keys()) this.remove(key); }
}
