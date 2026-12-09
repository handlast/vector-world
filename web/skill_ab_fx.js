import * as THREE from "three";
import {
  advanceSlashVisualTime, compileSlashPath, laneGeometry, lanesForComparison, sampleSlashBlade, sampleSlashPath,
  SLASH_BLADE_TRAVEL_MS,
} from "./skill_ab_view.js";

const cyan = 0x72e3ef;
const pale = 0xbaf5ed;
const reducedMotion = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
const localForward = new THREE.Vector3(0, 0, 1);
const direction = new THREE.Vector3();
const edgeBound = new THREE.Vector3();

function xyzGeometry(positions) {
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  return geometry;
}

function makeTelegraph(lane, groundY) {
  const { fill, distances, outside } = laneGeometry(lane, groundY);
  const group = new THREE.Group();
  group.name = `skill-ab-telegraph:${lane.id}`;
  const bodyGeometry = xyzGeometry(fill);
  bodyGeometry.setAttribute("along", new THREE.Float32BufferAttribute(distances, 1));
  const bodyMaterial = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    uniforms: { progress: { value: 0 }, color: { value: new THREE.Color(cyan) } },
    vertexShader: /* glsl */`
      attribute float along;
      varying float path;
      void main() {
        path = along;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }`,
    fragmentShader: /* glsl */`
      uniform float progress;
      uniform vec3 color;
      varying float path;
      void main() {
        float swept = smoothstep(0.0, 0.055, progress - path);
        gl_FragColor = vec4(color, 0.035 + swept * 0.065);
      }`,
  });
  const body = new THREE.Mesh(bodyGeometry, bodyMaterial);
  body.renderOrder = 60;
  const rail = new THREE.LineSegments(xyzGeometry(outside), new THREE.LineDashedMaterial({
    color: cyan, dashSize: 0.33, gapSize: 0.23,
    transparent: true, opacity: 0.55, depthWrite: false, toneMapped: false,
  }));
  rail.computeLineDistances();
  rail.position.y = 0.006;
  rail.renderOrder = 61;
  group.add(body, rail);
  return { group, bodyMaterial, rail };
}

function makeCrescent(radius, wake = false) {
  const positions = [], bladeDepth = [], tips = [], indexes = [];
  // A diagonally tilted, tapered crescent with paired curved edges; no
  // geometry extends along an entire lane. The tiny wake is a separate strip.
  const columns = 24;
  const bevels = wake ? [0, 1] : [0, 0.13, 0.32, 0.73, 1];
  const span = wake ? 0.78 : 1;
  const width = wake ? 0.094 : 0.91;
  for (let i = 0; i <= columns; i += 1) {
    const u = (i / columns) * 2 - 1;
    const q = Math.max(0, 1 - u * u);
    const bow = 1.50 * q + 0.28 * u - 0.57;
    const cuttingWidth = width * Math.pow(q, 0.82) * (0.84 + 0.16 * u);
    for (const bevel of bevels) {
      positions.push(
        u * span * radius,
        (0.86 * u * span + 0.13 * q + 0.12 * q * bevel) * radius,
        (bow - cuttingWidth * bevel) * radius,
      );
      bladeDepth.push(bevel);
      tips.push(q);
    }
    if (!i) continue;
    for (let j = 0; j < bevels.length - 1; j += 1) {
      const a = (i - 1) * bevels.length + j;
      const b = a + bevels.length;
      indexes.push(a, b, a + 1, a + 1, b, b + 1);
    }
  }
  const geometry = xyzGeometry(positions);
  geometry.setIndex(indexes);
  geometry.setAttribute("bladeDepth", new THREE.Float32BufferAttribute(bladeDepth, 1));
  geometry.setAttribute("tip", new THREE.Float32BufferAttribute(tips, 1));
  geometry.computeBoundingBox();
  return geometry;
}

function makeBladeMesh(lane, wake = false) {
  const geometry = makeCrescent(lane.radius, wake);
  const material = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    uniforms: {
      opacity: { value: 0 },
      energyColor: { value: new THREE.Color(cyan) },
      edgeColor: { value: new THREE.Color(pale) },
    },
    vertexShader: /* glsl */`
      attribute float bladeDepth;
      attribute float tip;
      varying float depth;
      varying float taper;
      void main() {
        depth = bladeDepth;
        taper = tip;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }`,
    fragmentShader: /* glsl */`
      uniform float opacity;
      uniform vec3 energyColor;
      uniform vec3 edgeColor;
      varying float depth;
      varying float taper;
      void main() {
        float edge = 1.0 - smoothstep(0.09, 0.25, depth);
        float face = 1.0 - smoothstep(0.25, 1.0, depth);
        vec3 color = mix(energyColor * (0.08 + 0.92 * face), edgeColor, edge);
        float shape = smoothstep(0.0, 0.24, taper) * (0.52 + 0.48 * face);
        gl_FragColor = vec4(color, opacity * shape);
      }`,
  });
  const mesh = new THREE.Mesh(geometry, material);
  mesh.name = `skill-ab-${wake ? "wake" : "blade"}:${lane.id}`;
  mesh.renderOrder = wake ? 64 : 65;
  mesh.visible = false;
  return mesh;
}

function setBladePose(mesh, pose, opacity) {
  mesh.visible = Boolean(pose && opacity > 0.015);
  if (!mesh.visible) return;
  mesh.position.set(...pose.center);
  direction.set(...pose.forward);
  mesh.quaternion.setFromUnitVectors(localForward, direction);
  mesh.material.uniforms.opacity.value = opacity;
}

function impactTime(lanes, targetPosition, hitLanes) {
  let nearest = Infinity;
  let impact = 0;
  for (const { id, path } of lanes) {
    if (!hitLanes?.includes(id)) continue;
    for (const { start, delta, span, offset } of path.segments) {
      const [dx, , dz] = delta;
      const x = targetPosition[0] - start[0], z = targetPosition[2] - start[2];
      const box = dx * dx + dz * dz;
      const t = box ? Math.min(1, Math.max(0, (x * dx + z * dz) / box)) : 0;
      const distance = Math.hypot(x - dx * t, z - dz * t);
      if (distance < nearest) {
        nearest = distance;
        impact = SLASH_BLADE_TRAVEL_MS * (offset + span * t) / path.length;
      }
    }
  }
  return impact;
}

export class SkillComparisonFx {
  constructor(scene) {
    this.root = new THREE.Group();
    this.root.name = "skill-ab-fx";
    this.root.visible = false;
    scene.add(this.root);
    this.key = "";
    this.lanes = [];
    this.phase = "";
    this.playingRelease = false;
    this.lastBladeFrameAt = null;
    this.reduceVisual = false;
    this.bladeAgeMs = null;
    this.impactAt = 0;
    this.demo = null;
    this.hit = null;
  }

  clear() {
    this.root.traverse((node) => {
      node.geometry?.dispose();
      node.material?.dispose();
    });
    this.root.clear();
    this.root.visible = false;
    this.key = "";
    this.lanes = [];
    this.phase = "";
    this.playingRelease = false;
    this.lastBladeFrameAt = null;
    this.reduceVisual = false;
    this.bladeAgeMs = null;
    this.impactAt = 0;
    this.demo = null;
    this.hit = null;
  }

  sync(demo, actorStates, reset = false) {
    if (!demo) {
      if (this.root.visible) this.clear();
      return;
    }
    const lanes = lanesForComparison(demo.lanes);
    const groundY = Number.isFinite(demo.view?.ground_y) ? demo.view.ground_y + 0.055 : 0.08;
    const key = JSON.stringify([groundY, ...lanes]);
    if (reset || key !== this.key) {
      this.clear();
      this.key = key;
      this.lanes = lanes.map((lane) => ({
        id: lane.id, path: compileSlashPath(lane.points),
        telegraph: makeTelegraph(lane, groundY),
        blade: makeBladeMesh(lane), wake: makeBladeMesh(lane, true), pose: null,
      }));
      for (const { telegraph, blade, wake } of this.lanes) this.root.add(telegraph.group, blade, wake);
      this.root.visible = true;
    }
    this.demo = demo;
    if (this.phase === "windup" && demo.phase === "resolved") {
      this.playingRelease = true;
      this.reduceVisual = reducedMotion();
      if (demo.result?.target === "hit") {
        const target = actorStates.find(({ id }) => id === demo.target_id);
        if (target?.pos) {
          const [x, , z] = target.pos;
          this.impactAt = impactTime(this.lanes, target.pos, demo.result.hit_lanes);
          const material = new THREE.MeshBasicMaterial({ color: pale, transparent: true,
            side: THREE.DoubleSide, depthWrite: false, toneMapped: false, opacity: 0 });
          this.hit = new THREE.Mesh(new THREE.RingGeometry(0.74, 0.80, 40), material);
          this.hit.rotation.x = -Math.PI / 2;
          this.hit.position.set(x, groundY + 0.02, z);
          this.hit.renderOrder = 63;
          this.hit.visible = false;
          this.root.add(this.hit);
        }
      }
    }
    this.phase = demo.phase;
    for (const { telegraph } of this.lanes) {
      telegraph.group.visible = this.phase === "ready" || this.phase === "windup";
      telegraph.bodyMaterial.uniforms.progress.value = this.phase === "windup" && Number.isFinite(demo.progress)
        ? Math.min(1, Math.max(0, demo.progress)) : 0;
      telegraph.rail.material.opacity = this.phase === "windup" ? 0.73 : 0.55;
    }
  }

  update(now) {
    const released = this.phase === "resolved" && this.playingRelease;
    if (released) {
      // This clock starts on the first actual drawing frame, not at network
      // receipt. A software renderer or brief long frame cannot skip the
      // entire visual cut. No game time, damage or world state is delayed.
      this.bladeAgeMs = advanceSlashVisualTime(this.bladeAgeMs, this.lastBladeFrameAt, now);
      this.lastBladeFrameAt = now;
    }
    const age = this.bladeAgeMs ?? -Infinity;
    for (const lane of this.lanes) {
      lane.pose = released ? sampleSlashBlade(lane.path, age) : null;
      if (lane.pose && this.reduceVisual) {
        // Keep a readable cut cue without a flying streak or wake.
        const progress = 0.62;
        lane.pose = { ...lane.pose, ...sampleSlashPath(lane.path, progress), progress };
      }
      setBladePose(lane.blade, lane.pose, lane.pose?.opacity ?? 0);
      const wakeOpacity = lane.pose && age > 24 && !this.reduceVisual ? lane.pose.opacity * 0.18 : 0;
      const wake = wakeOpacity ? sampleSlashPath(lane.path, lane.pose.trailProgress) : null;
      setBladePose(lane.wake, wake, wakeOpacity);
    }
    if (this.hit) {
      const impactAge = age - this.impactAt;
      if (impactAge >= 225) {
        this.root.remove(this.hit);
        this.hit.geometry.dispose();
        this.hit.material.dispose();
        this.hit = null;
      } else if (impactAge >= 0) {
        this.hit.visible = true;
        this.hit.scale.setScalar(this.reduceVisual ? 1 : 1 + impactAge / 370);
        this.hit.material.opacity = 0.64 * (1 - impactAge / 225);
      }
    }
  }

  actionFor(actorId) {
    const demo = this.demo;
    if (!demo) return null;
    if (demo.phase === "windup" && actorId === demo.caster_id) {
      return { action: "cast_spatial_slash", progress: demo.progress };
    }
    if (demo.phase !== "resolved" || this.bladeAgeMs === null) return null;
    const elapsed = this.bladeAgeMs;
    if (actorId === demo.caster_id && elapsed < 320) {
      return { action: "cast_spatial_slash_release", progress: Math.max(0, elapsed / 320) };
    }
    const impactAge = elapsed - this.impactAt;
    if (actorId === demo.target_id && demo.result?.target === "hit" && impactAge >= 0 && impactAge < 240) {
      return { action: "hit_heavy", progress: impactAge / 240 };
    }
    return null;
  }

  get visibleLaneCount() {
    return this.root.visible ? this.lanes.filter(({ telegraph }) => telegraph.group.visible).length : 0;
  }

  get bladeFronts() {
    return this.lanes.map(({ id, blade, path, pose }) => {
      const visible = this.root.visible && blade.visible;
      const bounds = blade.geometry.boundingBox;
      const endpoint = (z) => edgeBound.set(0, 0, z).applyQuaternion(blade.quaternion).add(blade.position).toArray();
      return {
        id, visible, pathLength: path.length,
        progress: visible ? pose.progress : null,
        spanAlongPath: visible ? bounds.max.z - bounds.min.z : 0,
        start: visible ? endpoint(bounds.min.z) : null,
        end: visible ? endpoint(bounds.max.z) : null,
      };
    });
  }
}
