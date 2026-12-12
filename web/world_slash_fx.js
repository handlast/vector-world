import * as THREE from "three";

import { WorldSlashNegative, isWorldSlashShot } from "./world_slash_negative.js";

const Y = new THREE.Vector3(0, 1, 0);
const CYAN = "#55e6ff";
const AMBER = "#ffc880";

function mesh(geometry, color, opacity, depthTest = true) {
  return new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({
    color, opacity, transparent: opacity < 1, side: THREE.DoubleSide, depthTest, depthWrite: false,
  }));
}

export class WorldSlashFx {
  constructor(scene) {
    this.root = new THREE.Group();
    scene.add(this.root);
    this.guide = mesh(new THREE.CylinderGeometry(0.062, 0.062, 1, 6), AMBER, 0.82, false);
    this.lock = mesh(new THREE.RingGeometry(0.66, 0.79, 4), AMBER, 0.9, false);
    this.lock.rotation.x = -Math.PI / 2;
    this.step = mesh(new THREE.CylinderGeometry(0.10, 0.19, 1, 7), CYAN, 0.76, false);
    this.landing = mesh(new THREE.RingGeometry(0.72, 0.87, 28), CYAN, 0.9, false);
    this.landing.rotation.x = -Math.PI / 2;
    this.negative = new WorldSlashNegative();
    this.flight = this.negative.mesh;
    const fragments = [];
    for (let index = 0; index < 14; index++) {
      const angle = index * 2.4;
      const length = .75 + (index % 6) * .32;
      const x = Math.cos(angle), y = Math.sin(angle), z = Math.sin(index * 5.) * .45;
      fragments.push(x*.23,y*.23,0, x*length,y*length,z, x*.39-y*.08,y*.39+x*.08,z*.15);
    }
    const sparks = new THREE.BufferGeometry();
    sparks.setAttribute("position", new THREE.Float32BufferAttribute(fragments, 3));
    this.burst = mesh(sparks, "#ffc792", .88);
    this.burst.material.forceSinglePass = true;
    this.root.add(this.guide, this.lock, this.step, this.landing, this.flight, this.burst);
    this.readout = document.querySelector("#world-slash-readout");
    this.start = new THREE.Vector3();
    this.end = new THREE.Vector3();
    this.direction = new THREE.Vector3();
    this.reset();
  }

  reset() {
    for (const child of this.root.children) child.visible = false;
    this.readout.hidden = true;
    this.negative.reset();
    this.lastSeq = 0;
    this.stage = "";
    this.labelAge = 0;
    this.burstAge = 0;
    this.stepAge = 0;
    this.pending = false;
    this.laneY = null;
    this.activeShot = false;
  }

  mark(stage, text) {
    this.stage = stage;
    this.readout.dataset.stage = stage;
    this.readout.textContent = text;
    this.readout.hidden = false;
    this.labelAge = 1.7;
  }

  span(object, start, end, y) {
    this.start.set(start[0], y, start[2]);
    this.end.set(end[0], y, end[2]);
    this.direction.copy(this.end).sub(this.start);
    const length = this.direction.length();
    object.visible = length > 0.01;
    if (!object.visible) return;
    object.position.copy(this.start).lerp(this.end, 0.5);
    object.quaternion.setFromUnitVectors(Y, this.direction.normalize());
    object.scale.y = length;
  }

  sync({ world_slash_windup: windup, world_slash_events: events, projectiles, actors }) {
    if (!Array.isArray(events)) { this.negative.reset(); return; }
    const shot = projectiles.find(isWorldSlashShot);
    const line = windup ? [windup.origin, windup.aim] : shot?.world_slash_lock;
    const target = actors.find(({ id, preset }) => windup ? id === windup.target : preset === "gojo_satoru");
    if (windup && !this.pending) this.laneY = (target?.pos[1] ?? 0) + 0.16;
    const y = this.laneY ?? ((target?.pos[1] ?? 0) + 0.16);
    this.guide.visible = this.lock.visible = Boolean(line);
    if (line) {
      this.span(this.guide, ...line, y);
      this.lock.position.set(line[1][0], y, line[1][2]);
      this.guide.material.opacity = windup ? 0.75 : 0.40;
    }
    if (windup && !this.pending) {
      this.mark("lock", "世界斩 · 锁定旧位");
      this.stepAge = 0;
    }
    if (shot && !this.activeShot) this.mark("release", "世界斩 · 沿锁线释放");
    this.pending = Boolean(windup);
    this.activeShot = Boolean(shot);
    this.negative.sync(shot);

    for (const event of events) {
      if (event.seq <= this.lastSeq) continue;
      this.lastSeq = event.seq;
      if (event.kind === "blue_step") {
        this.span(this.step, event.start, event.end, y + 0.05);
        this.landing.position.set(event.end[0], y + 0.05, event.end[2]);
        this.landing.visible = true;
        this.stepAge = 1.5;
        this.mark("step", "苍 · 横移出斩线");
      } else if (event.kind === "passed") {
        this.mark("passed", "世界斩 · 掠过锁点");
      } else if (event.kind === "miss") {
        this.mark("miss", "未命中 · 斩线掠过");
      } else if (event.kind === "hit") {
        this.mark("hit", event.damage > 0 ? `世界斩命中 · −${Math.round(event.damage)}` : "世界斩 · 接触");
        if (!(event.damage > 0)) continue;
        this.burst.position.fromArray(event.point);
        this.burst.visible = true;
        this.burstAge = 0.28;
      }
    }
  }

  update(dt) {
    this.negative.update(dt);
    this.labelAge = Math.max(0, this.labelAge - dt);
    if (this.stepAge > 0) this.stepAge = Math.max(this.pending ? 0.42 : 0, this.stepAge - dt);
    this.burstAge = Math.max(0, this.burstAge - dt);
    this.readout.hidden = this.labelAge <= 0 && !this.pending && !this.activeShot;
    this.step.visible = this.landing.visible = this.stepAge > 0;
    this.step.material.opacity = Math.min(0.76, this.stepAge * 0.72);
    this.landing.material.opacity = this.step.material.opacity;
    this.burst.visible = this.burstAge > 0;
    this.burst.scale.setScalar(0.55 + (1 - this.burstAge / 0.28) * 1.6);
    this.burst.material.opacity = this.burstAge / 0.28;
  }
}
