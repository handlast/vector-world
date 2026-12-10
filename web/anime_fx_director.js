import { createCursedCore, createEnergyFlowMaterial, createSlashRibbonMaterial } from "/anime_shaders.js";
import * as THREE from "three";
import { ImpactFx } from "/impact_fx.js";
// Gojo's rig/FPS hand sockets are the sole source of charge geometry.
export const hasHandCharge = (chant) => chant?.caster_preset === "gojo_satoru"
  && ["lapse_blue","reversal_red","hollow_purple","unlimited_purple"].includes(chant.skill);

const BEAM_KINDS = new Set(["purple_beam", "red_blast", "blue_vortex", "world_slash"]);

const DOMAIN_EFFECTS = {
  clash_start: { radius: 7.8, duration: 0.72 },
  shell_hit: { radius: 3.8, duration: 0.48 },
  opening_hit: { radius: 3.1, duration: 0.52 },
  collapse: { radius: 8.6, duration: 0.76 },
};
const VOID_COLOR = "#61e7ff";
const SHRINE_COLOR = "#ff718f";

function isPoint(point) {
  return Array.isArray(point) && point.length === 3 && point.every(Number.isFinite);
}

function disposeEffect(root, group) {
  root.remove(group);
  group.traverse((child) => {
    child.geometry?.dispose();
    child.material?.dispose();
  });
}

/**
 * 3D Anime Chanting VFX + Manga Cut-In Overlay Director.
 * Renders converging Blue/Red orbs, cursed-seal rings, Hollow Purple beams,
 * World-Cutting Slash planes, Shunpo dash trails, and vertical manga chant cards.
 */

export class AnimeFxDirector {
  constructor(scene) {
    this.scene = scene;
    this.root = new THREE.Group();
    this.root.name = "anime-fx-director";
    this.scene.add(this.root);
    this.impacts = new ImpactFx(this.root);
    this.debrisTransform = new THREE.Object3D();
    this.domainOwners = new Map();
    this.lastDomainSeq = 0;
    this.domainEventsPlayed = 0;

    this.chantGroup = new THREE.Group();
    this.chantGroup.visible = false;
    this.root.add(this.chantGroup);

    // Rotating dual cursed-seal rings + levitation energy pillar
    const ringGeo = new THREE.TorusGeometry(3.2, 0.055, 10, 48);
    this.outerRingMat = new THREE.MeshBasicMaterial({
      color: 0x5cf4ff,
      transparent: true,
      opacity: 0.32,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    this.outerRing = new THREE.Mesh(ringGeo, this.outerRingMat);
    this.outerRing.rotation.x = Math.PI * 0.5;
    this.chantGroup.add(this.outerRing);

    const innerGeo = new THREE.TorusGeometry(2.0, 0.04, 8, 40);
    this.innerRingMat = new THREE.MeshBasicMaterial({
      color: 0xffffff,
      transparent: true,
      opacity: 0.50,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    this.innerRing = new THREE.Mesh(innerGeo, this.innerRingMat);
    this.innerRing.visible = false;
    this.chantGroup.add(this.innerRing);

    // Converging Blue (苍) & Red (赫) orbs for Hollow Purple chant
    const orbGeo = new THREE.SphereGeometry(0.42, 20, 20);
    this.blueOrb = new THREE.Mesh(
      orbGeo,
      new THREE.MeshBasicMaterial({
        color: new THREE.Color(0x4de8ff).multiplyScalar(1.05),
        transparent: true,
        opacity: 0.95,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      }),
    );
    this.redOrb = new THREE.Mesh(
      orbGeo,
      new THREE.MeshBasicMaterial({
        color: new THREE.Color(0xff2e5b).multiplyScalar(1.05),
        transparent: true,
        opacity: 0.95,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      }),
    );
    this.chantGroup.add(this.blueOrb, this.redOrb);

    // Vertical cursed aura pillar
    const pillarGeo = new THREE.CylinderGeometry(2.2, 3.6, 26, 20, 1, true);
    this.pillarMat = new THREE.MeshBasicMaterial({
      color: 0x5cf4ff,
      transparent: true,
      opacity: 0.0,
      side: THREE.DoubleSide,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    this.pillar = new THREE.Mesh(pillarGeo, this.pillarMat);
    this.pillar.position.y = 4.0;
    this.pillar.visible = false;
    this.chantGroup.add(this.pillar);

    // --- Per-Skill Iconic 3D Casting / Charge-Up VFX (attached to chantGroup) ---
    // Furnace charge lives on the hand rigs. Only the authoritative
    // projectile stream renders flight; no independently interpolated beam.
    // B) Sukuna World-Cutting Slash ("解·世界斩") Spatial Target-Lock Reticle + Black Crosshair
    this.worldCastGroup = new THREE.Group();
    this.worldCastGroup.visible = false;
    this.worldReticleRings = [];
    for (let i = 0; i < 2; i += 1) {
      const rr = new THREE.Mesh(
        new THREE.TorusGeometry(1.55 + i * 0.75, 0.045, 6, 32),
        new THREE.MeshBasicMaterial({ color: i === 0 ? 0xff1c42 : 0xffffff, transparent: true, opacity: 0.85, blending: THREE.AdditiveBlending, depthWrite: false }),
      );
      this.worldCastGroup.add(rr);
      this.worldReticleRings.push(rr);
    }
    for (const rotZ of [0, Math.PI * 0.5]) {
      const slit = new THREE.Mesh(
        new THREE.PlaneGeometry(4.8, 0.12),
        new THREE.MeshBasicMaterial({ color: 0x06020a, transparent: true, opacity: 0.96, side: THREE.DoubleSide, depthWrite: false }),
      );
      slit.rotation.z = rotZ;
      this.worldCastGroup.add(slit);
    }
    this.worldCastGroup.position.set(0, 2.6, 2.6);
    this.chantGroup.add(this.worldCastGroup);

    // C) Gojo Lapse Blue ("术式顺转·苍") Dark Gravitational Singularity + 6 Inward Suction Filaments
    this.blueCastGroup = new THREE.Group();
    this.blueCastGroup.visible = false;
    this.blueCastGroup.add(new THREE.Mesh(
      new THREE.SphereGeometry(0.95, 20, 16),
      new THREE.MeshBasicMaterial({ color: 0x04142c }),
    ));
    this.blueCastRing = new THREE.Mesh(
      new THREE.TorusGeometry(1.42, 0.055, 8, 36),
      new THREE.MeshBasicMaterial({ color: 0x3ce8ff, transparent: true, opacity: 0.90, blending: THREE.AdditiveBlending, depthWrite: false }),
    );
    this.blueCastGroup.add(this.blueCastRing);
    this.blueFilaments = [];
    for (let i = 0; i < 6; i += 1) {
      const fil = new THREE.Mesh(
        new THREE.PlaneGeometry(1.6, 0.065),
        new THREE.MeshBasicMaterial({ color: 0x62f2ff, transparent: true, opacity: 0.72, side: THREE.DoubleSide, blending: THREE.AdditiveBlending, depthWrite: false }),
      );
      const a = (i / 6) * Math.PI * 2;
      fil.position.set(Math.cos(a) * 2.1, Math.sin(a) * 2.1, 0);
      fil.rotation.z = a;
      this.blueCastGroup.add(fil);
      this.blueFilaments.push({ mesh: fil, angle: a });
    }
    this.blueCastGroup.position.set(0, 2.6, 2.4);
    this.chantGroup.add(this.blueCastGroup);

    // D) Gojo Reversal Red ("术式反转·赫") Compressed White-Crimson Core + Contracting Repulsion Rings
    this.redCastGroup = new THREE.Group();
    this.redCastGroup.visible = false;
    this.redCastCore = new THREE.Mesh(
      new THREE.SphereGeometry(0.62, 18, 14),
      new THREE.MeshBasicMaterial({ color: 0xffe4ec, transparent: true, opacity: 0.98, blending: THREE.AdditiveBlending, depthWrite: false }),
    );
    this.redCastGroup.add(this.redCastCore);
    this.redCastRings = [];
    for (let i = 0; i < 2; i += 1) {
      const cr = new THREE.Mesh(
        new THREE.TorusGeometry(1.3 + i * 0.65, 0.05, 6, 32),
        new THREE.MeshBasicMaterial({ color: 0xff1e46, transparent: true, opacity: 0.85, blending: THREE.AdditiveBlending, depthWrite: false }),
      );
      this.redCastGroup.add(cr);
      this.redCastRings.push(cr);
    }
    this.redCastGroup.position.set(0, 2.5, 2.4);
    this.chantGroup.add(this.redCastGroup);

    this.beamMeshes = new Map();
    this.orbMeshes = new Map();
    this.trailMeshes = new Map();
    this.lastChantKey = "";
    this.activeChant = null;

    this._buildOverlayDom();
  }

  _buildOverlayDom() {
    this.chantOverlay = document.createElement("div");
    this.chantOverlay.className = "anime-chant-overlay";
    this.chantOverlay.innerHTML = `
      <div class="chant-caster-badge">
        <span class="chant-jp"></span>
        <strong class="chant-caster"></strong>
      </div>
      <div class="chant-beats-stack"></div>
      <div class="chant-climax-banner">
        <small class="climax-jp"></small>
        <strong class="climax-cn"></strong>
      </div>
    `;
    document.body.append(this.chantOverlay);
    this.elJp = this.chantOverlay.querySelector(".chant-jp");
    this.elCaster = this.chantOverlay.querySelector(".chant-caster");
    this.elBeats = this.chantOverlay.querySelector(".chant-beats-stack");
    this.elClimax = this.chantOverlay.querySelector(".chant-climax-banner");
    this.elClimaxJp = this.chantOverlay.querySelector(".climax-jp");
    this.elClimaxCn = this.chantOverlay.querySelector(".climax-cn");
  }

  sync(payload, firstPersonCasterId = null) {
    const directorState = payload.director;
    this.impacts.sync(payload);
    if (!directorState) return;
    this.authoritativeSlash = Array.isArray(payload.world_slash_events);
    const chant = directorState.chant;
    this.activeChant = this.authoritativeSlash && chant?.skill === "world_cutting_slash"
      ? null : chant ?? null;

    // For the actual opening punish, stage the charge on the rig's hand.
    // Keep the current caption/audio and every other signature effect intact.
    this._syncChantVisuals(this.activeChant, {
      // The controlled caster already has an articulated, hand-mounted tell.
      // Opponents, released projectiles and hits remain in the world layer.
      localCharge: Boolean(firstPersonCasterId && chant?.caster_id === firstPersonCasterId)
        || chant?.skill === "fuga_flame" || hasHandCharge(chant),
    });
    this._syncDashTrails(directorState.dash_trails || []);
    this._syncSignatureBeams((directorState.signature_beams || []).filter((beam) => BEAM_KINDS.has(beam.kind) && !(this.authoritativeSlash && beam.kind === "world_slash")));
    this._syncLimitlessOrbs(directorState.limitless_orbs || []);
  }

  _syncChantVisuals(chant, { localCharge = false } = {}) {
    if (!chant) {
      this.chantGroup.visible = false;
      this.chantOverlay.classList.remove("active", "released");
      this.lastChantKey = "";
      return;
    }

    this.chantOverlay.classList.add("active");
    this.chantOverlay.classList.toggle("released", Boolean(chant.released));
    this.chantOverlay.style.setProperty("--chant-color", chant.color);
    this.chantOverlay.style.setProperty("--chant-accent", chant.accent);

    // Position 3D chanting aura & converging orbs around caster
    this.chantGroup.visible = !chant.released && !localCharge;
    this.chantGroup.position.set(chant.origin[0], chant.origin[1], chant.origin[2]);
    const mainColor = new THREE.Color(chant.color);
    const accentColor = new THREE.Color(chant.accent);
    this.outerRingMat.color.copy(mainColor);
    this.innerRingMat.color.copy(accentColor);
    this.pillarMat.color.copy(mainColor);

    // Aim chantGroup toward target so reticles and orbs face the opponent!
    if (Array.isArray(chant.target_pos)) {
      const dx = chant.target_pos[0] - chant.origin[0];
      const dz = chant.target_pos[2] - chant.origin[2];
      this.chantGroup.rotation.y = Math.atan2(dx, dz);
    }
    const p = Math.max(0, Math.min(1, chant.progress ?? 0));
    const kind = chant.vfx_kind || "";

    const isPurple = kind === "purple_beam";
    this.blueOrb.visible = isPurple;
    this.redOrb.visible = isPurple;
    if (isPurple) {
      const spread = 2.8 * Math.pow(1 - p, 1.4) + 0.12;
      const angle = p * Math.PI * 4.5;
      this.blueOrb.position.set(Math.cos(angle) * spread, 2.4, Math.sin(angle) * spread + 2.1);
      this.redOrb.position.set(-Math.cos(angle) * spread, 2.4, -Math.sin(angle) * spread + 2.1);
      const orbScale = 0.88 + p * 0.82;
      this.blueOrb.material.opacity = 0.76 + p * 0.18;
      this.redOrb.material.opacity = 0.76 + p * 0.18;
      this.blueOrb.scale.setScalar(orbScale);
      this.redOrb.scale.setScalar(orbScale);
    }

    this.worldCastGroup.visible = kind === "world_slash";
    if (this.worldCastGroup.visible) {
      const lock = 1.55 - p * 0.65;
      this.worldCastGroup.scale.setScalar(lock);
      this.worldReticleRings[0].rotation.z = p * 5.2;
      this.worldReticleRings[1].rotation.z = -p * 3.8;
    }

    this.blueCastGroup.visible = kind === "blue_vortex";
    if (this.blueCastGroup.visible) {
      const s = 0.75 + p * 0.85;
      this.blueCastGroup.scale.setScalar(s);
      this.blueCastRing.rotation.z = p * 8.0;
      this.blueCastRing.rotation.x = 0.65;
      for (const f of this.blueFilaments) {
        const pull = 2.6 - ((p * 2.5) % 1.0) * 1.5;
        f.mesh.position.set(Math.cos(f.angle + p * 3) * pull, Math.sin(f.angle + p * 3) * pull, 0);
        f.mesh.rotation.z = f.angle + p * 3;
      }
    }

    this.redCastGroup.visible = kind === "red_blast";
    if (this.redCastGroup.visible) {
      const pulse = 0.85 + Math.sin(p * Math.PI * 8) * 0.22;
      this.redCastCore.scale.setScalar((0.7 + p * 0.9) * pulse);
      this.redCastRings[0].scale.setScalar(1.5 - p * 0.75);
      this.redCastRings[1].scale.setScalar(1.9 - p * 1.0);
      this.redCastRings[0].rotation.y = p * 6.0;
      this.redCastRings[1].rotation.x = p * 5.0;
    }

    // Update Manga Cut-In typography when chant or beat advances
    const chantKey = `${chant.id}:${chant.beat_index}:${chant.released ? 1 : 0}`;
    if (chantKey !== this.lastChantKey) {
      this.lastChantKey = chantKey;
      this.elCaster.textContent = chant.caster_name;
      this.elJp.textContent = chant.title_jp;
      this.elClimaxJp.textContent = chant.title_jp;
      this.elClimaxCn.textContent = chant.title_cn;

      const shownBeats = chant.beats.slice(0, chant.beat_index + 1);
      this.elBeats.innerHTML = shownBeats
        .map((text, idx) => {
          const isLatest = idx === shownBeats.length - 1;
          return `<span class="chant-beat-chip ${isLatest ? "latest" : ""}">${text}</span>`;
        })
        .join("");
    }
  }

  _syncDashTrails(trails) {
    const wanted = new Set(trails.map((t) => t.id));
    for (const [id, mesh] of this.trailMeshes) {
      if (!wanted.has(id)) {
        disposeEffect(this.root, mesh);
        mesh.geometry.dispose();
        mesh.material.dispose();
        this.trailMeshes.delete(id);
      }
    }
    for (const trail of trails.slice(-2)) {
      let mesh = this.trailMeshes.get(trail.id);
      if (!mesh) {
        const start = new THREE.Vector3(...trail.origin);
        const end = new THREE.Vector3(...trail.target);
        const dir = end.clone().sub(start);
        const len = Math.max(0.5, dir.length());
        const geo = new THREE.CylinderGeometry(0.022, 0.055, len, 5, 1, true);
        geo.rotateX(Math.PI * 0.5);
        const mat = new THREE.MeshBasicMaterial({
          color: new THREE.Color(trail.color),
          transparent: true,
          opacity: 0.28,
          side: THREE.DoubleSide,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        });
        mesh = new THREE.Mesh(geo, mat);
        mesh.position.copy(start).lerp(end, 0.5);
        mesh.lookAt(end);
        this.root.add(mesh);
        this.trailMeshes.set(trail.id, mesh);
      }
      const ratio = Math.max(0, trail.remaining / Math.max(0.05, trail.duration));
      mesh.material.opacity = ratio * 0.28;
      mesh.scale.set(ratio, ratio, 1);
    }
  }

  _syncSignatureBeams(beams) {
    const wanted = new Set(beams.map((beam) => `${beam.kind}:${beam.id}`));
    for (const [id, group] of this.beamMeshes) {
      if (!wanted.has(id)) {
        disposeEffect(this.root, group);
        this.beamMeshes.delete(id);
      }
    }
    for (const beam of beams) {
      const key = `${beam.kind}:${beam.id}`;
      let group = this.beamMeshes.get(key);
      if (!group) {
        group = this._createBeamMesh(beam);
        this.root.add(group);
        this.beamMeshes.set(key, group);
      }
      const ratio = Math.max(0, beam.remaining / Math.max(0.05, beam.duration));
      const prog = 1.0 - ratio;
      const pulse = 0.9 + Math.sin(performance.now() * 0.04) * 0.1;
      if (beam.kind === "world_slash") {
        group.visible = prog >= 0.055;
        const cut = THREE.MathUtils.smoothstep(prog, 0.055, 0.17);
        const slip = THREE.MathUtils.smoothstep(prog, 0.22, 0.42);
        group.scale.set(0.14 + cut * 0.86, 0.95, 1);
        for (const [index, edge] of group.userData.cutEdges.entries()) {
          const side = index ? 1 : -1;
          edge.visible = slip > 0 && prog < 0.73;
          edge.position.y = side * (0.14 + slip * 0.62);
          edge.position.x = side * slip * 1.12;
        }
      } else if (beam.kind === "red_blast") {
        const hold = THREE.MathUtils.smoothstep(prog, 0, 0.16);
        const punch = THREE.MathUtils.smoothstep(prog, 0.16, 0.48);
        group.position.lerpVectors(group.userData.startPos, group.userData.endPos, punch);
        const { redCore, shockCone, ejecta } = group.userData;
        redCore.scale.setScalar(1.08 - hold * 0.60 + punch * 0.68);
        shockCone.visible = prog > 0.16 && prog < 0.78;
        shockCone.scale.set(0.4 + punch * 1.8, 0.4 + punch * 1.8, 0.57 + punch * 0.7);
        ejecta.visible = prog > 0.20 && prog < 0.82;
        ejecta.scale.setScalar(0.16 + punch * 1.65);
      } else if (beam.kind === "blue_vortex") {
        const arrival = THREE.MathUtils.smoothstep(prog, 0, 0.36);
        const implosion = THREE.MathUtils.smoothstep(prog, 0.37, 0.86);
        group.position.lerpVectors(group.userData.startPos, group.userData.endPos, arrival);
        const { blueCore, pull } = group.userData;
        blueCore.scale.setScalar(Math.max(0.12, (0.55 + 0.45 * arrival) * (1 - implosion)));
        pull.scale.setScalar(0.36 + (0.62 + 0.65 * arrival) * (1 - implosion));
        pull.rotation.z = -prog * 8.2;
        pull.rotation.x = 0.32 + 0.38 * prog;
      } else {
        // Hollow Purple twin-helix beam spins dynamically around its firing axis!
        const thick = (0.25 + Math.sqrt(ratio) * 0.78) * pulse;
        group.scale.set(thick, thick, 1.0);
        if (group.userData.helixGroup) {
          group.userData.helixGroup.rotation.z = prog * Math.PI * 5.0;
        }
      }
      const nowSec = performance.now() * 0.001;
      group.traverse((child) => {
        if (!child.isMesh || !child.material) return;
        const op = ratio * (child.userData.baseOpacity ?? 0.88);
        if (child.material.uniforms?.uTime) {
          child.material.uniforms.uTime.value = nowSec;
          if (child.material.uniforms.uOpacity) child.material.uniforms.uOpacity.value = op;
        } else if (child.material.transparent) {
          child.material.opacity = op;
        }
      });
    }
  }

  _createBeamMesh(beam) {
    const group = new THREE.Group();
    const start = new THREE.Vector3(...beam.origin);
    const target = new THREE.Vector3(...beam.target);
    const dir = target.clone().sub(start);
    const span = dir.length();
    if (span < 0.01) dir.set(0, 0, -1);
    dir.normalize();
    const length = beam.kind === "purple_beam" ? THREE.MathUtils.clamp(span + 5.5, 9, 72) : 92;
    const end = start.clone().addScaledVector(dir, length);

    if (beam.kind === "world_slash") {
      const cutLength = THREE.MathUtils.clamp(span * 0.86, 11, 42);
      const rift = new THREE.Mesh(
        new THREE.PlaneGeometry(cutLength, 0.52),
        createSlashRibbonMaterial({ coreColor: 0xfff4f5, edgeColor: 0xff3457, darkSlit: true, opacity: 0.98 }),
      );
      rift.userData.baseOpacity = 0.98;
      group.add(rift);
      const cutEdges = [];
      for (const [width, color] of [[cutLength * 0.83, 0xff4261], [cutLength * 0.93, 0xffe7ee]]) {
        const edge = new THREE.Mesh(
          new THREE.PlaneGeometry(width, 0.045),
          new THREE.MeshBasicMaterial({ color, transparent: true, side: THREE.DoubleSide, depthWrite: false }),
        );
        edge.userData.baseOpacity = 0.86;
        cutEdges.push(edge);
        group.add(edge);
      }
      group.userData.cutEdges = cutEdges;
      group.position.copy(target);
      group.rotation.set(0.18, Math.atan2(-dir.z, dir.x), -0.10);
      return group;
    }

    if (beam.kind === "red_blast") {
      // A held, dense core releases into a conical kick and fast ejecta.
      const rCore = new THREE.Mesh(
        new THREE.SphereGeometry(1.15, 20, 16),
        new THREE.MeshBasicMaterial({
          color: 0xffe6eb,
          transparent: true,
          opacity: 0.96,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        }),
      );
      rCore.userData.baseOpacity = 0.96;
      rCore.position.z = 0.33;
      group.add(rCore);

      const coneGeo = new THREE.ConeGeometry(2.6, 10.5, 16, 1, true);
      coneGeo.rotateX(-Math.PI * 0.5);
      const shockCone = new THREE.Mesh(
        coneGeo,
        createEnergyFlowMaterial({ coreColor: 0xffd0dc, edgeColor: 0xff1a42, speed: 4.2, scaleX: 3.5, scaleY: 5.0, opacity: 0.78, alphaClip: 0.24 }),
      );
      shockCone.userData.baseOpacity = 0.44;
      shockCone.position.z = -4.0;
      group.add(shockCone);

      const points = [];
      for (let index = 0; index < 9; index += 1) {
        const theta = index * Math.PI * 2 / 9;
        const x = Math.cos(theta), y = Math.sin(theta);
        const reach = 2.65 + (index % 3) * 0.48;
        points.push(x * 0.9, y * 0.9, 0.2, x * reach, y * reach, 0.75, x * 0.9 - y * 0.12, y * 0.9 + x * 0.12, 0.2);
      }
      const geo = new THREE.BufferGeometry();
      geo.setAttribute("position", new THREE.Float32BufferAttribute(points, 3));
      const ejecta = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({
        color: 0xff647e, transparent: true, side: THREE.DoubleSide, depthWrite: false,
      }));
      ejecta.userData.baseOpacity = 0.94;
      group.add(ejecta);
      Object.assign(group.userData, { redCore: rCore, shockCone, ejecta, startPos: start, endPos: target });
      group.position.copy(start);
      group.lookAt(end);
      return group;
    }

    if (beam.kind === "blue_vortex") {
      const blueCore = new THREE.Mesh(
        new THREE.SphereGeometry(1.45, 16, 12),
        new THREE.MeshBasicMaterial({ color: 0x031126, transparent: true }),
      );
      blueCore.userData.baseOpacity = 1;
      group.add(blueCore);
      const pull = new THREE.Group();
      for (let i = 0; i < 5; i += 1) {
        const points = [];
        for (let step = 0; step <= 12; step += 1) {
          const t = step / 12;
          const angle = i * Math.PI * 2 / 5 + t * 1.45;
          const radius = 0.85 + 3.9 * Math.pow(1 - t, 1.3);
          points.push(new THREE.Vector3(Math.cos(angle) * radius, Math.sin(angle) * radius, (1 - t) * (i % 2 ? -1.3 : 1.3)));
        }
        const streamline = new THREE.Mesh(
          new THREE.TubeGeometry(new THREE.CatmullRomCurve3(points), 15, 0.065, 4, false),
          new THREE.MeshBasicMaterial({ color: i % 2 ? 0x648cff : 0x66eaff, transparent: true, depthWrite: false }),
        );
        streamline.userData.baseOpacity = 0.90;
        pull.add(streamline);
      }
      group.add(pull);
      Object.assign(group.userData, { blueCore, pull, startPos: start, endPos: target });
      group.position.copy(start);
      group.lookAt(end);
      return group;
    }

    // Sculpted Gojo Hollow Purple: deep violet imaginary-mass core + braided Blue & Red twin helixes!
    const coreGeo = new THREE.CylinderGeometry(beam.radius * 0.08, beam.radius * 0.18, length, 10, 1, true);
    coreGeo.rotateX(Math.PI * 0.5);
    const core = new THREE.Mesh(
      coreGeo,
      new THREE.MeshBasicMaterial({
        color: 0xf4dcff,
        transparent: true,
        opacity: 0.92,
        side: THREE.DoubleSide,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      }),
    );
    core.userData.baseOpacity = 0.92;
    group.add(core);

    const shellGeo = new THREE.CylinderGeometry(beam.radius * 0.25, beam.radius * 0.43, length, 16, 1, true);
    shellGeo.rotateX(Math.PI * 0.5);
    const shell = new THREE.Mesh(
      shellGeo,
      createEnergyFlowMaterial({ coreColor: 0xe6b8ff, edgeColor: 0x7c1eff, speed: 3.8, scaleX: 3.0, scaleY: 7.5, opacity: 0.78, alphaClip: 0.22 }),
    );
    shell.userData.baseOpacity = 0.32;
    group.add(shell);

    // Braided Blue (苍) & Red (赫) twin-helix ribbons spiraling & rotating along Hollow Purple
    const helixGroup = new THREE.Group();
    for (const [phase, colHex] of [[0, 0x38d8ff], [Math.PI, 0xff2850]]) {
      const pts = [];
      const segs = 28;
      const rad = beam.radius * 0.48;
      for (let i = 0; i <= segs; i += 1) {
        const t = i / segs;
        const ang = phase + t * Math.PI * 6.0;
        const taper = 0.36 + Math.sin(t * Math.PI) * 0.64;
        pts.push(new THREE.Vector3(Math.cos(ang) * rad * taper, Math.sin(ang) * rad * taper, (t - 0.5) * length));
      }
      const helix = new THREE.Mesh(
        new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 32, 0.12, 5, false),
        new THREE.MeshBasicMaterial({
          color: colHex,
          transparent: true,
          opacity: 0.90,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        }),
      );
      helix.userData.baseOpacity = 0.90;
      helixGroup.add(helix);
    }
    group.add(helixGroup);
    group.userData.helixGroup = helixGroup;

    group.position.copy(start).lerp(end, 0.5);
    group.lookAt(end);
    return group;
  }


  _syncLimitlessOrbs(orbs) {
    const live = new Set();
    for (const orb of orbs) {
      live.add(orb.id);
      let entry = this.orbMeshes.get(orb.id);
      if (!entry) {
        const kind = orb.kind === "blue_persistent" ? "blue"
          : ["red_homing","red_blast"].includes(orb.kind) ? "red" : "purple";
        const group = new THREE.Group();
        const core = new THREE.Mesh(new THREE.SphereGeometry(.76,28,18),createCursedCore(kind));
        group.add(core);

        const auraHex = kind === "blue" ? 0x2288ff : kind === "red" ? 0xdd2222 : 0x9933dd;
        const hotHex = kind === "blue" ? 0x7ac8ff : kind === "red" ? 0xff7058 : 0xe070ff;
        const auraShell = new THREE.Mesh(
          new THREE.SphereGeometry(1.25, 22, 16),
          new THREE.ShaderMaterial({
            transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
            uniforms: { uColor: { value: new THREE.Color(auraHex) } },
            vertexShader: `varying vec3 vN,vE; void main(){ vec4 mv=modelViewMatrix*vec4(position,1.); vE=-mv.xyz; vN=normalize(normalMatrix*normal); gl_Position=projectionMatrix*mv; }`,
            fragmentShader: `varying vec3 vN,vE; uniform vec3 uColor; void main(){ float m=pow(max(0.,dot(normalize(vN),normalize(vE))),3.2)*0.34; gl_FragColor=vec4(uColor*m,m); }`,
          })
        );
        group.add(auraShell);

        const arcs = new THREE.Group();
        let spiralDisc1 = null, spiralDisc2 = null, redShards = null, redWave = null, redWave2 = null, redBlastDome = null;
        let purpleBlastDome = null, purpleShockRing = null, bezierLines = null, particlePts = null, particleSeeds = null;

        if (kind === "blue") {
          // 1. Spiral nebula sheet (inward swirl)
          const discMat = new THREE.ShaderMaterial({
            transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending,
            uniforms: { uTime: { value: 0 }, uCol: { value: new THREE.Color(0x2288ff) }, uHot: { value: new THREE.Color(0x88d4ff) } },
            vertexShader: `varying vec2 vP; void main(){ vP=position.xy; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`,
            fragmentShader: `varying vec2 vP; uniform float uTime; uniform vec3 uCol,uHot;
              void main(){
                float r=length(vP), a=atan(vP.y,vP.x);
                float sp=sin(a*4.-r*6.2+uTime*4.2)*.5+.5;
                float rad=smoothstep(.45,.88,r)*exp(-(r-.82)*2.1);
                float k=rad*(.22+.62*pow(sp,2.3));
                gl_FragColor=vec4(mix(uCol,uHot,pow(sp,3.)*.6)*k,clamp(k,0.,.68));
              }`,
          });
          spiralDisc1 = new THREE.Mesh(new THREE.RingGeometry(0.45, 2.25, 56, 4), discMat);
          spiralDisc1.rotation.set(Math.PI * 0.42, 0.16, 0.0);
          arcs.add(spiralDisc1);

          // 2. Preallocated inward-sucking particle pool (<= 180 cap: 140 pts)
          const PCOUNT = 140;
          const pPos = new Float32Array(PCOUNT * 3);
          const pCol = new Float32Array(PCOUNT * 3);
          particleSeeds = [];
          const cA = new THREE.Color(0x2288ff), cB = new THREE.Color(0x9ae0ff);
          for (let i = 0; i < PCOUNT; i++) {
            const seed = { angle: (i / PCOUNT) * Math.PI * 2 + (i % 7) * 0.4, phase: (i * 0.137) % 1, yTilt: ((i % 11) - 5) * 0.07 };
            particleSeeds.push(seed);
            const c = i % 3 === 0 ? cB : cA;
            pCol[i * 3] = c.r; pCol[i * 3 + 1] = c.g; pCol[i * 3 + 2] = c.b;
          }
          const pGeo = new THREE.BufferGeometry();
          pGeo.setAttribute("position", new THREE.BufferAttribute(pPos, 3));
          pGeo.setAttribute("color", new THREE.BufferAttribute(pCol, 3));
          particlePts = new THREE.Points(pGeo, new THREE.PointsMaterial({
            size: 0.085, vertexColors: true, transparent: true, opacity: 0.88,
            blending: THREE.AdditiveBlending, depthWrite: false,
          }));
          arcs.add(particlePts);

          // 3. 8 preallocated Bezier Line arcs (updated in-place, never rebuilt)
          bezierLines = [];
          for (let b = 0; b < 8; b++) {
            const bPos = new Float32Array(12 * 3);
            const bGeo = new THREE.BufferGeometry();
            bGeo.setAttribute("position", new THREE.BufferAttribute(bPos, 3));
            const bMat = new THREE.LineBasicMaterial({
              color: b % 2 === 0 ? 0x2288ff : 0x8ad8ff,
              transparent: true, opacity: 0.72, blending: THREE.AdditiveBlending, depthWrite: false,
            });
            const ln = new THREE.Line(bGeo, bMat);
            arcs.add(ln);
            bezierLines.push(ln);
          }
        } else if (kind === "red") {
          // Red (Reversal): Shattered outward-flying arc fragments + expanding shockwave ring + outward particles
          redShards = [];
          for (let s = 0; s < 6; s++) {
            const arcAngle = (s / 6) * Math.PI * 2;
            const shardGeo = new THREE.RingGeometry(0.92, 1.08, 12, 1, arcAngle, Math.PI * 0.22);
            const shardMat = new THREE.MeshBasicMaterial({
              color: s % 2 === 0 ? 0xdd2222 : 0xff6248,
              transparent: true, opacity: 0.72, side: THREE.DoubleSide,
              blending: THREE.AdditiveBlending, depthWrite: false,
            });
            const shard = new THREE.Mesh(shardGeo, shardMat);
            shard.rotation.set(0.75 + (s % 3) * 0.25, (s % 2 ? 0.35 : -0.35), s * 0.4);
            arcs.add(shard);
            redShards.push(shard);
          }
          redWave = new THREE.Mesh(
            new THREE.RingGeometry(1.15, 1.24, 48),
            new THREE.MeshBasicMaterial({
              color: 0xff4848, transparent: true, opacity: 0.55,
              side: THREE.DoubleSide, blending: THREE.AdditiveBlending, depthWrite: false,
            })
          );
          redWave.rotation.x = Math.PI * 0.45;
          arcs.add(redWave);
          redWave2 = new THREE.Mesh(
            new THREE.RingGeometry(1.05, 1.18, 48),
            new THREE.MeshBasicMaterial({
              color: 0xff9a52, transparent: true, opacity: 0.65,
              side: THREE.DoubleSide, blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false,
            })
          );
          redWave2.rotation.set(-Math.PI * 0.32, 0.42, 0.25);
          arcs.add(redWave2);
          redBlastDome = new THREE.Mesh(
            new THREE.IcosahedronGeometry(1.0, 2),
            new THREE.MeshBasicMaterial({
              color: 0xff5a3a, transparent: true, opacity: 0.32,
              blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false,
            })
          );
          arcs.add(redBlastDome);

          const PCOUNT = 80;
          const pPos = new Float32Array(PCOUNT * 3);
          const pCol = new Float32Array(PCOUNT * 3);
          particleSeeds = [];
          const cA = new THREE.Color(0xdd2222), cB = new THREE.Color(0xff7858);
          for (let i = 0; i < PCOUNT; i++) {
            particleSeeds.push({ theta: i * 2.399, phi: Math.acos(1 - 2 * ((i + 0.5) / PCOUNT)), phase: (i * 0.173) % 1 });
            const c = i % 3 === 0 ? cB : cA;
            pCol[i * 3] = c.r; pCol[i * 3 + 1] = c.g; pCol[i * 3 + 2] = c.b;
          }
          const pGeo = new THREE.BufferGeometry();
          pGeo.setAttribute("position", new THREE.BufferAttribute(pPos, 3));
          pGeo.setAttribute("color", new THREE.BufferAttribute(pCol, 3));
          particlePts = new THREE.Points(pGeo, new THREE.PointsMaterial({
            size: 0.08, vertexColors: true, transparent: true, opacity: 0.85,
            blending: THREE.AdditiveBlending, depthWrite: false,
          }));
          arcs.add(particlePts);
        } else {
          // Purple (Hollow Purple): Dual counter-rotating spiral rings + crackling purple/white sparks + shockwave
          const makePurpleDisc = (dir) => new THREE.ShaderMaterial({
            transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending,
            uniforms: { uTime: { value: 0 }, uDir: { value: dir }, uCol: { value: new THREE.Color(0x9933dd) }, uHot: { value: new THREE.Color(0xe070ff) } },
            vertexShader: `varying vec2 vP; void main(){ vP=position.xy; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`,
            fragmentShader: `varying vec2 vP; uniform float uTime,uDir; uniform vec3 uCol,uHot;
              void main(){
                float r=length(vP), a=atan(vP.y,vP.x);
                float sp=sin(a*4.*uDir-r*5.8+uTime*4.4)*.5+.5;
                float rad=smoothstep(.52,.92,r)*exp(-(r-.88)*2.0);
                float k=rad*(.24+.60*pow(sp,2.3));
                gl_FragColor=vec4(mix(uCol,uHot,pow(sp,3.)*.6)*k,clamp(k,0.,.68));
              }`,
          });
          spiralDisc1 = new THREE.Mesh(new THREE.RingGeometry(0.50, 2.25, 56, 4), makePurpleDisc(1.0));
          spiralDisc1.rotation.set(Math.PI * 0.42, 0.18, 0.0);
          spiralDisc2 = new THREE.Mesh(new THREE.RingGeometry(0.55, 2.05, 48, 2), makePurpleDisc(-1.0));
          spiralDisc2.rotation.set(-Math.PI * 0.36, -0.28, 0.35);
          arcs.add(spiralDisc1, spiralDisc2);
          purpleBlastDome = new THREE.Mesh(
            new THREE.IcosahedronGeometry(1.05, 2),
            new THREE.MeshBasicMaterial({
              color: 0xf088ff, transparent: true, opacity: 0.28,
              blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false,
            })
          );
          purpleShockRing = new THREE.Mesh(
            new THREE.RingGeometry(0.95, 1.25, 64),
            new THREE.MeshBasicMaterial({
              color: 0xf8c6ff, transparent: true, opacity: 0.72,
              side: THREE.DoubleSide, blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false,
            })
          );
          purpleShockRing.rotation.set(Math.PI * 0.44, 0.14, 0.0);
          arcs.add(purpleBlastDome, purpleShockRing);

          const PCOUNT = 100;
          const pPos = new Float32Array(PCOUNT * 3);
          const pCol = new Float32Array(PCOUNT * 3);
          particleSeeds = [];
          const cA = new THREE.Color(0x9933dd), cB = new THREE.Color(0xf2e0ff);
          for (let i = 0; i < PCOUNT; i++) {
            particleSeeds.push({ theta: i * 2.399, phi: Math.acos(1 - 2 * ((i + 0.5) / PCOUNT)), phase: (i * 0.191) % 1 });
            const c = i % 4 === 0 ? cB : cA;
            pCol[i * 3] = c.r; pCol[i * 3 + 1] = c.g; pCol[i * 3 + 2] = c.b;
          }
          const pGeo = new THREE.BufferGeometry();
          pGeo.setAttribute("position", new THREE.BufferAttribute(pPos, 3));
          pGeo.setAttribute("color", new THREE.BufferAttribute(pCol, 3));
          particlePts = new THREE.Points(pGeo, new THREE.PointsMaterial({
            size: 0.09, vertexColors: true, transparent: true, opacity: 0.90,
            blending: THREE.AdditiveBlending, depthWrite: false,
          }));
          arcs.add(particlePts);
        }
        group.add(arcs);
        let debris=null;
        if(kind==="blue"||kind==="red"||kind==="purple"){
          const dColor = kind==="red" ? 0x994848 : (kind==="purple" ? 0x86689c : 0x786d7b);
          const dCount = kind==="blue" ? 8 : 14;
          debris=new THREE.InstancedMesh(new THREE.DodecahedronGeometry(1,0),
            new THREE.MeshLambertMaterial({color:dColor,flatShading:true}),dCount);
          debris.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
          debris.frustumCulled=false;
          group.add(debris);
        }
        this.root.add(group);
        entry={group,core,arcs,kind,orbKind:orb.kind,spiralDisc1,spiralDisc2,redShards,redWave,redWave2,redBlastDome,purpleBlastDome,purpleShockRing,bezierLines,particlePts,particleSeeds,debris,phase:0,baseScale:1.5};
        this.orbMeshes.set(orb.id,entry);
      }
      entry.group.position.fromArray(orb.pos);
      entry.baseScale = Math.max(.6, orb.radius || 1.5);
      const pop = entry.phase < 0.16 ? 0.36 + 0.74 * Math.min(1, entry.phase / 0.16)
        : 1.0 + 0.10 * Math.max(0, 1.0 - (entry.phase - 0.16) / 0.14);
      entry.group.scale.setScalar(entry.baseScale * pop);
    }
    for(const [id,entry] of this.orbMeshes) {
      if(live.has(id))continue;
      entry.debris?.dispose();
      disposeEffect(this.root,entry.group);
      this.orbMeshes.delete(id);
    }
  }

  syncDomainEvents(events, domains, actors) {
    if (!Array.isArray(events)) return;
    for (const domain of domains) this.domainOwners.set(domain.owner, domain.id);
    const fresh = events
      .filter((event) => Number.isSafeInteger(event?.seq) && event.seq > this.lastDomainSeq)
      .sort((a, b) => a.seq - b.seq);
    for (const event of fresh) {
      if (event.seq <= this.lastDomainSeq) continue;
      this.lastDomainSeq = event.seq;
      const style = DOMAIN_EFFECTS[event.kind];
      if (!Object.hasOwn(DOMAIN_EFFECTS, event.kind)) continue;
      const owner = actors.find(({ id, preset }) => event.owner === id || event.owner === preset);
      const target = actors.find(({ id, preset }) => event.target === id || event.target === preset);
      const domain = domains.find(({ owner, id }) => event.owner === owner || event.owner === id);
      const point = [event.point, domain?.center, owner?.pos].find(isPoint);
      if (!point) continue;

      const domainId = domain?.id ?? this.domainOwners.get(event.owner);
      const voidSide = domainId === "unlimited_void" || owner?.preset === "gojo_satoru";
      const shrineSide = domainId === "malevolent_shrine" || owner?.preset === "ryomen_sukuna";
      const color = voidSide ? VOID_COLOR : shrineSide ? SHRINE_COLOR : "#cbb2f2";
      const opposite = event.kind === "clash_start" || event.reason === "mutual"
        ? (voidSide ? SHRINE_COLOR : VOID_COLOR) : color;
      const axis = isPoint(owner?.pos) && isPoint(target?.pos)
        ? new THREE.Vector3(...target.pos).sub(new THREE.Vector3(...owner.pos)) : null;
      this.impacts.play(point, {
        ...style, color, opposite, axis, kind: `domain-${event.kind}`,
      });
      this.domainEventsPlayed += 1;
    }
  }

  clear() {
    this.impacts.clear();
    this.domainOwners.clear();
    this.lastDomainSeq = 0;
    this.domainEventsPlayed = 0;
    this._syncChantVisuals(null);
    this._syncDashTrails([]);
    this._syncSignatureBeams([]);
    this._syncLimitlessOrbs([]);
  }

  get diagnostics() {
    return {
      activeImpacts: this.impacts.activeCount,
      lastDomainSeq: this.lastDomainSeq,
      domainEventsPlayed: this.domainEventsPlayed,
      impactKind: this.impacts.lastKind,
      impactPhase: this.impacts.phase,
      activeBeams: this.beamMeshes.size,
      charging: this.chantGroup.visible,
    };
  }

  update(dt) {
    this.impacts.update(dt);
    for (const orb of this.orbMeshes.values()) {
      orb.phase += dt;
      const t = orb.phase;
      const pop = t < 0.16 ? 0.36 + 0.74 * Math.min(1, t / 0.16)
        : 1.0 + 0.10 * Math.max(0, 1.0 - (t - 0.16) / 0.14);
      orb.group.scale.setScalar((orb.baseScale || 1.5) * pop);
      orb.core.material.uniforms.uTime.value = t;
      if (orb.spiralDisc1) orb.spiralDisc1.material.uniforms.uTime.value = t;
      if (orb.spiralDisc2) orb.spiralDisc2.material.uniforms.uTime.value = t;

      if (orb.kind === "blue") {
        orb.arcs.rotation.set(0.22, t * 1.4, 0.14);
        // Inward-sucking particle pool (accelerates & shrinks as r -> 0)
        if (orb.particlePts && orb.particleSeeds) {
          const arr = orb.particlePts.geometry.attributes.position.array;
          for (let i = 0; i < orb.particleSeeds.length; i++) {
            const s = orb.particleSeeds[i];
            const prog = (s.phase + t * 0.72) % 1;
            const r = 2.35 * Math.pow(1.0 - prog, 1.35) + 0.22;
            const ang = s.angle + prog * 4.5;
            arr[i * 3] = Math.cos(ang) * r;
            arr[i * 3 + 1] = s.yTilt * r;
            arr[i * 3 + 2] = Math.sin(ang) * r;
          }
          orb.particlePts.geometry.attributes.position.needsUpdate = true;
        }
        // In-place Bezier arc control point updates + pulsing flicker
        if (orb.bezierLines) {
          for (let b = 0; b < orb.bezierLines.length; b++) {
            const ln = orb.bezierLines[b];
            const pulse = Math.sin(t * 14.0 + b * 2.1);
            ln.material.opacity = pulse > -0.2 ? 0.35 + 0.55 * Math.max(0, pulse) : 0.08;
            const arr = ln.geometry.attributes.position.array;
            const baseA = b * (Math.PI / 4) + t * 0.9;
            const p0x = Math.cos(baseA) * 2.1, p0y = Math.sin(b * 1.7 + t * 2.0) * 0.55, p0z = Math.sin(baseA) * 2.1;
            const p1x = Math.cos(baseA + 0.9) * 1.25, p1y = Math.cos(b * 2.3 + t * 4.0) * 0.45, p1z = Math.sin(baseA + 0.9) * 1.25;
            const p2x = Math.cos(baseA + 1.8) * 0.28, p2y = 0.0, p2z = Math.sin(baseA + 1.8) * 0.28;
            for (let k = 0; k < 12; k++) {
              const u = k / 11, iu = 1 - u;
              arr[k * 3] = iu * iu * p0x + 2 * iu * u * p1x + u * u * p2x;
              arr[k * 3 + 1] = iu * iu * p0y + 2 * iu * u * p1y + u * u * p2y;
              arr[k * 3 + 2] = iu * iu * p0z + 2 * iu * u * p1z + u * u * p2z;
            }
            ln.geometry.attributes.position.needsUpdate = true;
          }
        }
      } else if (orb.kind === "red") {
        // Opposite breathing phase to Blue + outward shattered fragments & shockwave
        const breath = 1.0 + 0.09 * Math.sin(t * 7.5);
        orb.core.scale.setScalar(breath);
        orb.arcs.rotation.set(0.18, -t * 1.1, 0.12);
        if (orb.redShards) {
          for (let s = 0; s < orb.redShards.length; s++) {
            const prog = (t * 1.25 + s * 0.16) % 1;
            const sh = orb.redShards[s];
            sh.scale.setScalar(0.85 + prog * 1.35);
            sh.material.opacity = (1.0 - prog) * 0.78;
          }
        }
        if (orb.redWave) {
          const wProg = (t * 1.4) % 1;
          orb.redWave.scale.setScalar(0.75 + wProg * 2.15);
          orb.redWave.material.opacity = (1.0 - wProg) * 0.72;
        }
        if (orb.redWave2) {
          const wProg2 = (t * 1.4 + 0.38) % 1;
          orb.redWave2.scale.setScalar(0.65 + wProg2 * 2.45);
          orb.redWave2.material.opacity = (1.0 - wProg2) * 0.68;
        }
        if (orb.redBlastDome) {
          const bProg = (t * 1.15) % 1;
          const flash = bProg < 0.25 ? (bProg / 0.25) : Math.max(0, 1.0 - (bProg - 0.25) / 0.75);
          orb.redBlastDome.scale.setScalar(0.9 + bProg * 1.75);
          orb.redBlastDome.material.opacity = flash * 0.48;
        }
        if (orb.particlePts && orb.particleSeeds) {
          const arr = orb.particlePts.geometry.attributes.position.array;
          for (let i = 0; i < orb.particleSeeds.length; i++) {
            const s = orb.particleSeeds[i];
            const prog = (s.phase + t * 1.35) % 1;
            const r = 0.55 + prog * 2.05;
            arr[i * 3] = Math.sin(s.phi) * Math.cos(s.theta + t * 0.8) * r;
            arr[i * 3 + 1] = Math.cos(s.phi) * r;
            arr[i * 3 + 2] = Math.sin(s.phi) * Math.sin(s.theta + t * 0.8) * r;
          }
          orb.particlePts.geometry.attributes.position.needsUpdate = true;
        }
      } else {
        // Purple: two-stage suck-in like Blue (0..0.72s) -> collapse & omnidirectional explosion (>0.72s)
        const cycle = t % 1.8;
        const isExploding = cycle > 0.72;
        const expFrac = isExploding ? Math.min(1.0, (cycle - 0.72) / 1.08) : 0.0;
        if (orb.spiralDisc1) orb.spiralDisc1.rotation.z = t * 2.2;
        if (orb.spiralDisc2) orb.spiralDisc2.rotation.z = -t * 2.5;
        if (orb.purpleBlastDome) {
          if (isExploding) {
            const burst = expFrac < 0.2 ? (expFrac / 0.2) : Math.max(0, 1.0 - (expFrac - 0.2) / 0.8);
            orb.purpleBlastDome.scale.setScalar(0.85 + expFrac * 2.2);
            orb.purpleBlastDome.material.opacity = burst * 0.55;
          } else {
            orb.purpleBlastDome.scale.setScalar(0.65);
            orb.purpleBlastDome.material.opacity = 0.08;
          }
        }
        if (orb.purpleShockRing) {
          if (isExploding) {
            orb.purpleShockRing.scale.setScalar(0.9 + expFrac * 2.9);
            orb.purpleShockRing.material.opacity = (1.0 - expFrac) * 0.82;
          } else {
            orb.purpleShockRing.scale.setScalar(1.4 - (cycle / 0.72) * 0.6);
            orb.purpleShockRing.material.opacity = 0.28;
          }
        }
        if (orb.particlePts && orb.particleSeeds) {
          const arr = orb.particlePts.geometry.attributes.position.array;
          for (let i = 0; i < orb.particleSeeds.length; i++) {
            const s = orb.particleSeeds[i];
            const prog = (s.phase + t * 1.45) % 1;
            const r = isExploding ? (0.45 + prog * 2.55) : (2.45 * Math.pow(1.0 - prog, 1.2) + 0.2);
            arr[i * 3] = Math.sin(s.phi) * Math.cos(s.theta - t * 1.6) * r;
            arr[i * 3 + 1] = Math.cos(s.phi) * r * 0.85;
            arr[i * 3 + 2] = Math.sin(s.phi) * Math.sin(s.theta - t * 1.6) * r;
          }
          orb.particlePts.geometry.attributes.position.needsUpdate = true;
        }
      }
      if (!orb.debris) continue;
      for(let i=0;i<orb.debris.count;i++){
        const df=(orb.phase*.62+i*.137)%1;
        const angle=i*2.4+df*4.8;
        let radius = 2.6 - 1.86 * df;
        if (orb.kind === "red") {
          radius = 0.7 + df * 2.4;
        } else if (orb.kind === "purple") {
          const cyc = orb.phase % 1.8;
          radius = cyc > 0.72 ? (0.65 + df * 2.65) : (2.75 - 2.15 * df);
        }
        const rock=this.debrisTransform;
        rock.position.set(Math.cos(angle)*radius,Math.sin(angle*1.7+i)*.58,Math.sin(angle)*radius);
        rock.rotation.set(angle,df*6,angle*.43);
        rock.scale.setScalar((.06+.05*(i%3))*Math.sin(Math.PI*df));
        rock.updateMatrix();
        orb.debris.setMatrixAt(i,rock.matrix);
      }
      orb.debris.instanceMatrix.needsUpdate=true;
    }
    if (this.chantGroup.visible) {
      this.outerRing.rotation.z += dt * 3.2;
      this.innerRing.rotation.x += dt * 4.5;
      this.innerRing.rotation.y += dt * 2.8;
      this.pillar.rotation.y -= dt * 1.8;
    }
  }
}
