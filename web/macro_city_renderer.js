import * as THREE from "three";

const MACRO_VERTEX = /* glsl */ `
  attribute vec3 aPos;
  attribute vec3 aSize;
  attribute vec3 aMeta; // x=zoneId (0..6), y=seed (0..1), z=beaconFlag (0 or 1)

  varying vec3 vWorldPos;
  varying vec3 vLocalPos;
  varying vec3 vNormal;
  varying vec3 vSize;
  varying vec3 vMeta;
  varying float vFog;

  void main() {
    vec3 local = position * aSize;
    vec3 worldPos = vec3(aPos.x + local.x, aPos.y + local.y + aSize.y * 0.5, aPos.z + local.z);
    vWorldPos = worldPos;
    vLocalPos = position + 0.5;
    vNormal = normalize(normal);
    vSize = aSize;
    vMeta = aMeta;
    float dist = length(cameraPosition - worldPos);
    vFog = smoothstep(520.0, 5600.0, dist);
    gl_Position = projectionMatrix * viewMatrix * vec4(worldPos, 1.0);
  }
`;

const MACRO_FRAGMENT = /* glsl */ `
  uniform float uTime;
  varying vec3 vWorldPos;
  varying vec3 vLocalPos;
  varying vec3 vNormal;
  varying vec3 vSize;
  varying vec3 vMeta;
  varying float vFog;

  float hash21(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
  }

  void main() {
    float zone = floor(vMeta.x + 0.5);
    float seed = vMeta.y;
    float isRoof = step(0.5, vNormal.y);

    vec3 wallCol = vec3(0.08, 0.10, 0.15);
    vec3 litCol  = vec3(0.95, 0.80, 0.52);
    vec3 neonCol = vec3(0.92, 0.30, 0.34);
    float litProb = 0.30;

    if (zone < 0.5) {
      wallCol = mix(vec3(0.07, 0.11, 0.18), vec3(0.14, 0.16, 0.21), seed);
      litCol  = mix(vec3(0.76, 0.88, 1.0), vec3(0.98, 0.88, 0.68), fract(seed * 7.3));
      litProb = 0.42;
    } else if (zone < 1.5) {
      wallCol = vec3(0.10, 0.08, 0.13);
      litCol  = mix(vec3(1.0, 0.52, 0.28), vec3(0.96, 0.24, 0.44), fract(seed * 5.1));
      neonCol = fract(seed * 3.7) < 0.5 ? vec3(1.0, 0.22, 0.36) : vec3(0.24, 0.82, 1.0);
      litProb = 0.52;
    } else if (zone < 2.5) {
      wallCol = vec3(0.14, 0.13, 0.14);
      litCol  = vec3(0.98, 0.84, 0.56);
      litProb = 0.38;
    } else if (zone < 5.5) {
      wallCol = vec3(0.15, 0.14, 0.13);
      litCol  = vec3(0.92, 0.86, 0.72);
      litProb = 0.30;
    } else {
      wallCol = mix(vec3(0.16, 0.10, 0.09), vec3(0.14, 0.13, 0.12), seed);
      litCol  = vec3(0.96, 0.76, 0.44);
      litProb = 0.24;
    }

    vec3 col = wallCol * (0.68 + 0.32 * max(0.0, dot(vNormal, normalize(vec3(-0.4, 0.8, -0.3)))));

    if (isRoof < 0.5) {
      float u = abs(vNormal.x) > 0.5 ? vWorldPos.z : vWorldPos.x;
      vec2 bay = vec2(u / 3.2, vWorldPos.y / 3.6);
      vec2 uv = fract(bay);
      vec2 aa = clamp(fwidth(bay), 0.004, 0.22);
      float fl = floor(bay.y);
      float colIdx = floor(bay.x);
      float rnd = hash21(vec2(colIdx + seed * 31.0, fl + seed * 17.0));
      // Deep nocturnal Tokyo glass backing with fine horizontal floor light-lines (no chunky pixel checkerboard)
      col *= 0.42;
      float fineLine = (1.0 - smoothstep(0.04, 0.04 + aa.y, abs(uv.y - 0.18)))
                     * smoothstep(0.08, 0.08 + aa.x, uv.x) * (1.0 - smoothstep(0.92 - aa.x, 0.92, uv.x));
      float litBand = smoothstep(1.0 - litProb * 0.55, 0.98, rnd);
      col = mix(col, litCol * (0.72 + 0.22 * rnd), fineLine * litBand * 0.85);

      // Subtle thin architectural crown/mid-rise accent line instead of thick colored blocks
      if (zone > 0.5 && zone < 2.5 && vLocalPos.y > 0.16 && vLocalPos.y < 0.26) {
        float thinTrim = 1.0 - smoothstep(0.025, 0.025 + aa.y, abs(uv.y - 0.5));
        col = mix(col, neonCol * 0.92, thinTrim * 0.55);
      }
      if (vWorldPos.y < 6.5) {
        float baseTrim = 1.0 - smoothstep(0.04, 0.04 + aa.y, abs(uv.y - 0.22));
        col = mix(col, vec3(0.92, 0.72, 0.44), baseTrim * 0.35);
      }
    } else {
      col = wallCol * 0.72;
      if (vMeta.z > 0.5) {
        vec2 rc = abs(vLocalPos.xz - 0.5);
        float beacon = step(max(rc.x, rc.y), 0.14);
        float pulse = 0.55 + 0.45 * sin(uTime * 3.2 + seed * 12.0);
        col = mix(col, vec3(1.0, 0.16, 0.22) * (1.25 + 0.5 * pulse), beacon);
      }
    }

    vec3 Vm = normalize(cameraPosition - vWorldPos);
    float fM = pow(1.0 - max(dot(vNormal, Vm), 0.0), 3.6);
    col += mix(vec3(0.18, 0.14, 0.10), vec3(0.10, 0.18, 0.28), step(0.5, zone)) * fM * (isRoof < 0.5 ? 0.36 : 0.14);
    col = clamp((col * (2.51 * col + 0.03)) / (col * (2.43 * col + 0.59) + 0.14), 0.0, 1.0);
    vec3 horizonFog = vec3(0.034, 0.046, 0.082);
    col = mix(col, horizonFog, vFog * 0.88);
    gl_FragColor = vec4(col, 1.0);
  }
`;

export class MacroCityRenderer {
  constructor(scene) {
    this.scene = scene;
    this.root = new THREE.Group();
    this.root.name = "macro-shinjuku-10km-metropolis";
    this.scene.add(this.root);
    this.baseBox = new THREE.BoxGeometry(1, 1, 1);
    this.material = new THREE.ShaderMaterial({
      vertexShader: MACRO_VERTEX,
      fragmentShader: MACRO_FRAGMENT,
      uniforms: { uTime: { value: 0 } },
      depthWrite: true,
      depthTest: true,
    });
    this.skylineMesh = null;
    this._skylineRaw = [];
    this.chunkMeshes = new Map();
    this._chunkRawData = new Map();
    this._promotedIds = new Set();
    this._damagedMap = new Map();
    this.groundGroup = null;
    this.buildingCount = 0;
    this.landmarks = [];
    this.extent = 5000;
    this._builtKey = "";
  }

  _buildInstancedMesh(list, name) {
    const count = list.length;
    if (count === 0) return null;
    const geom = new THREE.InstancedBufferGeometry();
    geom.index = this.baseBox.index.clone();
    geom.attributes.position = this.baseBox.attributes.position.clone();
    geom.attributes.normal = this.baseBox.attributes.normal.clone();

    const aPos = new Float32Array(count * 3);
    const aSize = new Float32Array(count * 3);
    const aMeta = new Float32Array(count * 3);
    const bounds = new THREE.Box3();
    const corner = new THREE.Vector3();
    for (let i = 0; i < count; i += 1) {
      const b = list[i]; // [x, z, w, d, h, zoneId, seed, optionalBaseY]
      aPos[i * 3] = b[0];
      aPos[i * 3 + 1] = b.length > 7 && Number.isFinite(b[7]) ? b[7] : -0.5;
      aPos[i * 3 + 2] = b[1];
      aSize[i * 3] = b[2];
      aSize[i * 3 + 1] = b[4];
      aSize[i * 3 + 2] = b[3];
      aMeta[i * 3] = b[5];
      aMeta[i * 3 + 1] = b[6];
      aMeta[i * 3 + 2] = b[4] >= 140.0 ? 1.0 : 0.0;
      // Shader uses world-space instance coordinates, so unit-cube bounds
      // would mis-cull. Bound the actual shader output, including rounding.
      const j = i * 3;
      const x = aPos[j], y = aPos[j + 1], z = aPos[j + 2];
      const w = aSize[j], h = aSize[j + 1], d = aSize[j + 2];
      bounds.expandByPoint(corner.set(x-w/2, y, z-d/2));
      bounds.expandByPoint(corner.set(x+w/2, y+h, z+d/2));
    }
    geom.setAttribute("aPos", new THREE.InstancedBufferAttribute(aPos, 3));
    geom.setAttribute("aSize", new THREE.InstancedBufferAttribute(aSize, 3));
    geom.setAttribute("aMeta", new THREE.InstancedBufferAttribute(aMeta, 3));
    geom.instanceCount = count;
    geom.boundingBox = bounds.expandByScalar(.01);
    geom.boundingSphere = bounds.getBoundingSphere(new THREE.Sphere());

    const mesh = new THREE.Mesh(geom, this.material);
    mesh.name = name;
    return mesh;
  }

  _macroId(b) {
    return `macro:${Number(b[0]).toFixed(1)}:${Number(b[1]).toFixed(1)}:${Number(b[2]).toFixed(1)}:${Number(b[3]).toFixed(1)}:${Number(b[4]).toFixed(1)}`;
  }

  _filterUnpromoted(list) {
    if (!Array.isArray(list) || list.length === 0) return [];
    if (this._promotedIds.size === 0 && this._damagedMap.size === 0) return list;
    const out = [];
    for (const b of list) {
      const id = this._macroId(b);
      if (this._promotedIds.has(id)) continue;
      const dmg = this._damagedMap.get(id);
      if (!dmg) {
        out.push(b);
        continue;
      }
      // Partially breached demoted building: never redraw the intact full-height shell,
      // and never erase intact ground-floor neighbor walls beside the breach.
      const bx = Number(b[0] || 0);
      const bz = Number(b[1] || 0);
      const bw = Number(b[2] || 0);
      const bd = Number(b[3] || 0);
      const h = Number(b[4] || 0);
      const rawOpenings = Array.isArray(dmg.openings) ? dmg.openings : [];
      let maxOpeningY = 0;
      for (const o of rawOpenings) {
        if (Array.isArray(o) && o.length >= 5) {
          const oy = Number(o[4]);
          if (Number.isFinite(oy) && oy > maxOpeningY) maxOpeningY = oy;
        }
      }
      const rawCutY = Math.max(Number(dmg.breach_top || 0), maxOpeningY) || 4.0;
      const cutY = Math.min(Math.max(2.4, rawCutY), Math.max(2.4, h - 1.5));
      const upperH = h - cutY;
      if (upperH > 1.0) {
        out.push([bx, bz, bw, bd, upperH, b[5], b[6], cutY]);
      }
      // Slice [0..cutY] by each opening's individual height o[4] and carve only the
      // openings active in each vertical band so shorter openings keep their intact lintel
      // wall above o[4] instead of being over-carved to the tallest opening's height.
      if (rawOpenings.length > 0 && bw > 2.0 && bd > 2.0) {
        const bx0 = bx - bw * 0.5;
        const bx1 = bx + bw * 0.5;
        const bz0 = bz - bd * 0.5;
        const bz1 = bz + bd * 0.5;
        const minEdge = 0.4;
        const parsed = [];
        for (const o of rawOpenings) {
          if (!Array.isArray(o) || o.length < 4) continue;
          const gx0 = Math.max(bx0, Number(o[0]));
          const gx1 = Math.min(bx1, Number(o[1]));
          const gz0 = Math.max(bz0, Number(o[2]));
          const gz1 = Math.min(bz1, Number(o[3]));
          if (!(gx1 > gx0 && gz1 > gz0)) continue;
          const rawY = o.length >= 5 && Number.isFinite(Number(o[4])) ? Number(o[4]) : cutY;
          const y1 = Math.min(cutY, Math.max(0.0, rawY));
          if (y1 <= 0.05) continue;
          parsed.push([gx0, gx1, gz0, gz1, y1]);
        }
        const rawLevels = [0, cutY];
        for (const o of parsed) {
          if (o[4] > 0.05 && o[4] < cutY - 0.05) rawLevels.push(o[4]);
        }
        rawLevels.sort((a, bVal) => a - bVal);
        const yLevels = [rawLevels[0]];
        for (let li = 1; li < rawLevels.length; li += 1) {
          if (rawLevels[li] - yLevels[yLevels.length - 1] >= 0.02) {
            yLevels.push(rawLevels[li]);
          }
        }
        if (yLevels[yLevels.length - 1] < cutY) yLevels.push(cutY);

        for (let bi = 0; bi < yLevels.length - 1; bi += 1) {
          const bandY0 = yLevels[bi];
          const bandY1 = yLevels[bi + 1];
          const bandMid = (bandY0 + bandY1) * 0.5;
          let rects = [[bx0, bx1, bz0, bz1]];
          for (const [gx0, gx1, gz0, gz1, y1] of parsed) {
            if (y1 <= bandMid) continue;
            const next = [];
            for (const r of rects) {
              const [rx0, rx1, rz0, rz1] = r;
              if (gx1 <= rx0 || gx0 >= rx1 || gz1 <= rz0 || gz0 >= rz1) {
                next.push(r);
                continue;
              }
              const cx0 = Math.max(rx0, gx0);
              const cx1 = Math.min(rx1, gx1);
              const cz0 = Math.max(rz0, gz0);
              const cz1 = Math.min(rz1, gz1);
              if (cz0 - rz0 >= minEdge) next.push([rx0, rx1, rz0, cz0]);
              if (rz1 - cz1 >= minEdge) next.push([rx0, rx1, cz1, rz1]);
              if (cx0 - rx0 >= minEdge) next.push([rx0, cx0, cz0, cz1]);
              if (rx1 - cx1 >= minEdge) next.push([cx1, rx1, cz0, cz1]);
            }
            rects = next;
            if (rects.length === 0) break;
          }
          const baseY = bi === 0 ? -0.5 : bandY0;
          const bandH = bandY1 - baseY;
          for (const [rx0, rx1, rz0, rz1] of rects) {
            const rw = rx1 - rx0;
            const rd = rz1 - rz0;
            if (rw >= minEdge && rd >= minEdge && bandH > 0.01) {
              out.push([(rx0 + rx1) * 0.5, (rz0 + rz1) * 0.5, rw, rd, bandH, b[5], b[6], baseY]);
            }
          }
        }
      }
    }
    return out;
  }

  setDamagedShells(damagedObj) {
    const next = new Map();
    if (damagedObj && typeof damagedObj === "object") {
      for (const [id, info] of Object.entries(damagedObj)) {
        if (info && typeof info === "object") next.set(id, info);
      }
    }
    const changed = new Set();
    for (const [id, prev] of this._damagedMap.entries()) {
      const cur = next.get(id);
      if (
        !cur ||
        cur.breach_top !== prev.breach_top ||
        cur.damaged_ratio !== prev.damaged_ratio ||
        JSON.stringify(cur.openings || []) !== JSON.stringify(prev.openings || [])
      ) {
        changed.add(id);
      }
    }
    for (const id of next.keys()) {
      if (!this._damagedMap.has(id)) changed.add(id);
    }
    if (changed.size === 0) return;
    this._damagedMap = next;
    if (this._skylineRaw.some((b) => changed.has(this._macroId(b)))) {
      this._rebuildSkyline();
    }
    for (const [key, list] of this._chunkRawData.entries()) {
      if (list.some((b) => changed.has(this._macroId(b)))) {
        this._rebuildChunk(key, list);
      }
    }
    this._recount();
  }

  _rebuildSkyline() {
    if (this.skylineMesh) {
      this.root.remove(this.skylineMesh);
      this.skylineMesh.geometry.dispose();
      this.skylineMesh = null;
    }
    const filtered = this._filterUnpromoted(this._skylineRaw);
    this.skylineMesh = this._buildInstancedMesh(filtered, "macro-shinjuku-skyline-10km");
    if (this.skylineMesh) this.root.add(this.skylineMesh);
  }

  _rebuildChunk(key, list) {
    const prev = this.chunkMeshes.get(key);
    if (prev) {
      this.root.remove(prev);
      prev.geometry.dispose();
      this.chunkMeshes.delete(key);
    }
    const filtered = this._filterUnpromoted(list);
    const mesh = this._buildInstancedMesh(filtered, `macro-chunk-${key}`);
    if (mesh) {
      this.chunkMeshes.set(key, mesh);
      this.root.add(mesh);
    }
  }

  setPromotedIds(ids) {
    const next = new Set(Array.isArray(ids) ? ids : []);
    if (next.size === this._promotedIds.size) {
      let same = true;
      for (const id of next) {
        if (!this._promotedIds.has(id)) {
          same = false;
          break;
        }
      }
      if (same) return;
    }
    const changed = new Set();
    for (const id of this._promotedIds) if (!next.has(id)) changed.add(id);
    for (const id of next) if (!this._promotedIds.has(id)) changed.add(id);
    this._promotedIds = next;

    if (this._skylineRaw.some((b) => changed.has(this._macroId(b)))) {
      this._rebuildSkyline();
    }
    for (const [key, list] of this._chunkRawData.entries()) {
      if (list.some((b) => changed.has(this._macroId(b)))) {
        this._rebuildChunk(key, list);
      }
    }
    this._recount();
  }

  _recount() {
    let total = this.skylineMesh ? this.skylineMesh.geometry.instanceCount : 0;
    for (const m of this.chunkMeshes.values()) total += m.geometry.instanceCount;
    this.buildingCount = total;
  }

  loadManifest(manifest) {
    if (!manifest) return;
    const key = `${manifest.extent || 5000}:${manifest.seed || 0}:${manifest.total_buildings || 0}`;
    if (key === this._builtKey) return;
    this.clear();
    this._builtKey = key;
    this.extent = Number(manifest.extent || 5000);
    this.landmarks = Array.isArray(manifest.landmarks) ? manifest.landmarks : [];

    // 1) 10km x 10km Macro Ground + Yoyogi Park + Shinjuku Gyoen + Arterial Roads & JR Yamanote
    const gg = new THREE.Group();
    const basePlane = new THREE.Mesh(
      new THREE.PlaneGeometry(this.extent * 2.2, this.extent * 2.2),
      new THREE.MeshBasicMaterial({ color: 0x101725, fog: false }),
    );
    basePlane.rotation.x = -Math.PI * 0.5;
    basePlane.position.y = -0.85;
    gg.add(basePlane);

    const parkMat = manifest.parks?.length ? new THREE.MeshBasicMaterial({ color: 0x193e30, fog: false }) : null;
    for (const pk of manifest.parks || []) {
      const m = new THREE.Mesh(new THREE.PlaneGeometry(pk.w, pk.d), parkMat);
      m.rotation.x = -Math.PI * 0.5;
      m.position.set(pk.x, -0.52, pk.z);
      gg.add(m);
    }

    const corridorMaterials = new Map();
    const corridorColors = { rail: 0x50816a, expressway: 0x50617b, road: 0x354357 };
    for (const cor of manifest.corridors || []) {
      const kind = cor.kind === "rail" || cor.kind === "expressway" ? cor.kind : "road";
      if (!corridorMaterials.has(kind)) {
        corridorMaterials.set(kind, new THREE.MeshBasicMaterial({ color: corridorColors[kind], fog: false }));
      }
      const mat = corridorMaterials.get(kind);
      const m = new THREE.Mesh(new THREE.PlaneGeometry(cor.w, cor.d), mat);
      m.rotation.x = -Math.PI * 0.5;
      m.position.set(cor.x, cor.y ?? -0.45, cor.z);
      gg.add(m);
    }
    this.groundGroup = gg;
    this.root.add(gg);

    // 2) Permanent 10km Skyline Mesh
    const skylineList = Array.isArray(manifest.skyline) ? manifest.skyline : (manifest.buildings || []);
    this._skylineRaw = skylineList;
    this._rebuildSkyline();

    // 3) Initial 5x5 Active District Chunks around player
    if (manifest.chunks && typeof manifest.chunks === "object") {
      this.applyChunkDelta({ add: manifest.chunks, remove: [] });
    }
    this._recount();
  }

  applyChunkDelta(delta) {
    if (!delta) return;
    for (const key of delta.remove || []) {
      this._chunkRawData.delete(key);
      const old = this.chunkMeshes.get(key);
      if (old) {
        this.root.remove(old);
        old.geometry.dispose();
        this.chunkMeshes.delete(key);
      }
    }
    if (delta.add && typeof delta.add === "object") {
      for (const [key, list] of Object.entries(delta.add)) {
        this._chunkRawData.set(key, list);
        this._rebuildChunk(key, list);
      }
    }
    this._recount();
  }

  update(timeSeconds) {
    this.material.uniforms.uTime.value = timeSeconds;
  }

  clear() {
    if (this.skylineMesh) {
      this.root.remove(this.skylineMesh);
      this.skylineMesh.geometry.dispose();
      this.skylineMesh = null;
    }
    for (const m of this.chunkMeshes.values()) {
      this.root.remove(m);
      m.geometry.dispose();
    }
    this.chunkMeshes.clear();
    this._chunkRawData.clear();
    this._skylineRaw = [];
    this._promotedIds.clear();
    this._damagedMap.clear();
    if (this.groundGroup) {
      const materials = new Set();
      this.groundGroup.traverse(m => {
        m.geometry?.dispose();
        if (m.material) materials.add(m.material);
      });
      for (const material of materials) material.dispose();
      this.root.remove(this.groundGroup);
      this.groundGroup = null;
    }
    this.buildingCount = 0;
    this.landmarks = [];
    this._builtKey = "";
  }
}
