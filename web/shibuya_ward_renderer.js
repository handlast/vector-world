import * as THREE from "three";
import { buildScrambleSurfaces } from "./previews/shibuya-scramble/scramble_surfaces.js";
import { computePartFingerprint } from "./previews/shibuya-scramble/facades/part_fingerprint_browser.js";

const WARD_VERTEX = /* glsl */ `
  attribute vec3 aPos;
  attribute vec3 aSize;   // x=length(X), y=height(Y), z=width(Z)
  attribute vec4 aMeta;   // x=yawRad, y=styleId(0..7), z=seed(0..1), w=damageScale(1=intact, 0=hidden, <1=scarred)

  varying vec3 vWorldPos;
  varying vec3 vLocalPos;
  varying vec3 vNormal;
  varying vec4 vMeta;
  varying float vFog;

  void main() {
    float dmgScale = aMeta.w;
    if (dmgScale <= 0.001) {
      gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
      vWorldPos = vec3(0.0);
      vLocalPos = vec3(0.0);
      vNormal = vec3(0.0, 1.0, 0.0);
      vMeta = aMeta;
      vFog = 1.0;
      return;
    }
    float yaw = aMeta.x;
    float cy = cos(yaw);
    float sy = sin(yaw);
    vec3 sz = vec3(aSize.x, aSize.y * dmgScale, aSize.z);
    vec3 local = position * sz;
    // Rotate around +Y (CCW from +X toward -Z)
    vec3 rot = vec3(local.x * cy + local.z * sy, local.y + sz.y * 0.5, -local.x * sy + local.z * cy);
    vec3 worldPos = aPos + rot;
    vec3 rotN = normalize(vec3(normal.x * cy + normal.z * sy, normal.y, -normal.x * sy + normal.z * cy));
    vWorldPos = worldPos;
    vLocalPos = position + 0.5;
    vNormal = rotN;
    vMeta = aMeta;
    float dist = length(cameraPosition - worldPos);
    vFog = smoothstep(420.0, 4600.0, dist);
    gl_Position = projectionMatrix * viewMatrix * vec4(worldPos, 1.0);
  }
`;

const WARD_FRAGMENT = /* glsl */ `
  uniform float uTime;
  varying vec3 vWorldPos;
  varying vec3 vLocalPos;
  varying vec3 vNormal;
  varying vec4 vMeta;
  varying float vFog;

  float hash21(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
  }

  void main() {
    float style = floor(vMeta.y + 0.5);
    float seed = vMeta.z;
    float dmgScale = vMeta.w;
    float isRoof = step(0.55, vNormal.y);

    // District-differentiated architectural palettes (dark-base + fine light lines)
    vec3 wallCol = vec3(0.16, 0.16, 0.17);
    vec3 roofCol = vec3(0.13, 0.14, 0.16);
    vec3 litCol  = vec3(0.94, 0.84, 0.62);
    vec3 accentCol = vec3(0.90, 0.64, 0.36);
    float litProb = 0.28;
    float floorH = 3.4;

    if (style < 1.5) {
      // Landmark tower
      wallCol = mix(vec3(0.08, 0.12, 0.19), vec3(0.13, 0.16, 0.22), seed);
      roofCol = vec3(0.11, 0.14, 0.20);
      litCol  = vec3(0.80, 0.92, 1.0);
      accentCol = vec3(0.32, 0.78, 0.98);
      litProb = 0.48;
      floorH = 3.8;
    } else if (style < 2.5) {
      // Shrine / Temple (Meiji Jingu precinct: dark cedar timber & copper-green roof)
      wallCol = mix(vec3(0.16, 0.11, 0.08), vec3(0.21, 0.15, 0.10), seed);
      roofCol = vec3(0.14, 0.24, 0.20);
      litCol  = vec3(1.0, 0.78, 0.42);
      accentCol = vec3(0.86, 0.56, 0.24);
      litProb = 0.18;
      floorH = 4.2;
    } else if (style < 3.5) {
      // Station / Transit hall (steel fascia + continuous concourse glazing)
      wallCol = vec3(0.20, 0.22, 0.25);
      roofCol = vec3(0.18, 0.20, 0.23);
      litCol  = vec3(0.92, 0.96, 1.0);
      accentCol = vec3(0.42, 0.82, 0.58);
      litProb = 0.56;
      floorH = 4.4;
    } else if (style < 4.5) {
      // Park pavilion (Yoyogi / Miyashita)
      wallCol = vec3(0.18, 0.20, 0.17);
      roofCol = vec3(0.16, 0.22, 0.18);
      litCol  = vec3(0.95, 0.88, 0.68);
      litProb = 0.26;
      floorH = 3.6;
    } else if (style < 5.5) {
      // Commercial retail (Center-gai / Dogenzaka / Omotesando / Harajuku / Ebisu)
      wallCol = mix(vec3(0.11, 0.11, 0.15), vec3(0.16, 0.14, 0.16), seed);
      roofCol = vec3(0.12, 0.13, 0.16);
      litCol  = mix(vec3(0.98, 0.82, 0.52), vec3(0.96, 0.42, 0.52), fract(seed * 5.3));
      accentCol = fract(seed * 3.1) < 0.5 ? vec3(0.96, 0.34, 0.44) : vec3(0.28, 0.82, 0.96);
      litProb = 0.46;
      floorH = 3.5;
    } else if (style < 6.5) {
      // Office high-rise (curtain-wall glass + crisp horizontal floor light lines)
      wallCol = mix(vec3(0.08, 0.11, 0.17), vec3(0.13, 0.15, 0.20), seed);
      roofCol = vec3(0.10, 0.12, 0.16);
      litCol  = mix(vec3(0.78, 0.89, 1.0), vec3(0.98, 0.90, 0.72), fract(seed * 7.1));
      litProb = 0.38;
      floorH = 3.7;
    } else {
      // Residential (Shoto / Yoyogi-Uehara / Hatagaya / Hiroo)
      wallCol = mix(vec3(0.20, 0.19, 0.18), vec3(0.17, 0.16, 0.15), seed);
      roofCol = vec3(0.15, 0.15, 0.16);
      litCol  = vec3(0.96, 0.82, 0.56);
      litProb = 0.22;
      floorH = 3.0;
    }

    vec3 sunDir = normalize(vec3(-0.38, 0.82, -0.32));
    float ndl = 0.62 + 0.38 * max(0.0, dot(vNormal, sunDir));
    vec3 col = (isRoof > 0.5 ? roofCol : wallCol) * ndl;

    if (isRoof < 0.5) {
      float u = abs(vNormal.x) > 0.5 ? vWorldPos.z : vWorldPos.x;
      vec2 bay = vec2(u / 3.2, vWorldPos.y / floorH);
      vec2 uv = fract(bay);
      vec2 aa = clamp(fwidth(bay), 0.004, 0.22);
      float fl = floor(bay.y);
      float colIdx = floor(bay.x);
      float rnd = hash21(vec2(colIdx + seed * 31.0, fl + seed * 17.0));
      col *= (style < 2.5 && style > 1.5) ? 0.78 : 0.48;
      float fineLine = (1.0 - smoothstep(0.045, 0.045 + aa.y, abs(uv.y - 0.22)))
                     * smoothstep(0.08, 0.08 + aa.x, uv.x) * (1.0 - smoothstep(0.92 - aa.x, 0.92, uv.x));
      float litBand = smoothstep(1.0 - litProb * 0.65, 0.98, rnd);
      col = mix(col, litCol * (0.74 + 0.22 * rnd), fineLine * litBand * 0.86);

      // Ground-floor retail shopfront glow for commercial/station buildings
      if ((style > 4.5 && style < 5.5) || (style > 2.5 && style < 3.5)) {
        if (vWorldPos.y < 5.2) {
          float shopGlow = (1.0 - smoothstep(0.06, 0.06 + aa.y, abs(uv.y - 0.35))) * 0.55;
          col = mix(col, accentCol * 0.95, shopGlow);
        }
      }
    }

    // Battle-scarred darkening for damaged buildings viewed from outer ring
    if (dmgScale < 0.99) {
      col *= 0.45;
    }

    vec3 V = normalize(cameraPosition - vWorldPos);
    float rim = pow(1.0 - max(dot(vNormal, V), 0.0), 3.4);
    col += vec3(0.11, 0.16, 0.24) * rim * (isRoof < 0.5 ? 0.30 : 0.12);
#ifdef WARD_NIGHT_BOUNCE
    col=nightBounce(col,(isRoof>.5?roofCol:wallCol),vWorldPos,vNormal);
#endif
    col = clamp((col * (2.51 * col + 0.03)) / (col * (2.43 * col + 0.59) + 0.14), 0.0, 1.0);
    vec3 horizonFog = vec3(0.036, 0.048, 0.084);
    col = mix(col, horizonFog, vFog * 0.86);
    gl_FragColor = vec4(col, 1.0);
  }
`;

// Distinct architectural finishes for featured Shibuya Ward landmarks
const LANDMARK_PROFILES = {
  scramble_square:      { wall: 0x384d62, roof: 0x263848, emissive: 0x102438, roughness: 0.28, metalness: 0.45 },
  hikarie:              { wall: 0x5c5852, roof: 0x3b3a38, emissive: 0x1d1810, roughness: 0.46, metalness: 0.22 },
  shibuya_stream:       { wall: 0x3f4e5c, roof: 0x2a343d, emissive: 0x101c28, roughness: 0.36, metalness: 0.35 },
  cerulean_tower:       { wall: 0x4b5c6e, roof: 0x2f3b47, emissive: 0x121922, roughness: 0.34, metalness: 0.38 },
  mark_city:            { wall: 0x5f5a56, roof: 0x413e3b, emissive: 0x181512, roughness: 0.55, metalness: 0.18 },
  nhk_center:           { wall: 0x6a6e72, roof: 0x4c5054, emissive: 0x0e1216, roughness: 0.62, metalness: 0.12 },
  harajuku_station:     { wall: 0x7a8086, roof: 0x49535c, emissive: 0x1e2428, roughness: 0.48, metalness: 0.25 },
  meiji_jingu_treasure: { wall: 0x5e4938, roof: 0x315447, emissive: 0x120d08, roughness: 0.72, metalness: 0.08 },
  meiji_jingu_museum:   { wall: 0x584536, roof: 0x335246, emissive: 0x140e08, roughness: 0.68, metalness: 0.10 },
  ntt_docomo_yoyogi:    { wall: 0x505c6b, roof: 0x333c48, emissive: 0x161c26, roughness: 0.38, metalness: 0.32 },
  tokyo_opera_city:     { wall: 0x525761, roof: 0x373c44, emissive: 0x12151c, roughness: 0.40, metalness: 0.30 },
  ebisu_garden_place:   { wall: 0x7a5746, roof: 0x4a352c, emissive: 0x18100a, roughness: 0.58, metalness: 0.14 },
  ebisu_station:        { wall: 0x6e7378, roof: 0x484d52, emissive: 0x181b1e, roughness: 0.52, metalness: 0.20 },
  yoyogi_station:       { wall: 0x6d747a, roof: 0x464d52, emissive: 0x161a1e, roughness: 0.52, metalness: 0.20 },
};

function ringToShape(ring) {
  const pts = ring.map(([x, z]) => new THREE.Vector2(x, -z));
  return new THREE.Shape(pts);
}

function buildPolygonLayerMesh(rings, y, material, name) {
  if (!rings || !rings.length) return null;
  const positions = [];
  for (const ring of rings) {
    if (!ring || ring.length < 3) continue;
    const contour = ring.map(([x, z]) => new THREE.Vector2(x, -z));
    const tris = THREE.ShapeUtils.triangulateShape(contour, []);
    for (const [a, b, c] of tris) {
      const pa = ring[a], pb = ring[b], pc = ring[c];
      if (!pa || !pb || !pc) continue;
      positions.push(pa[0], y, pa[1], pb[0], y, pb[1], pc[0], y, pc[1]);
    }
  }
  if (!positions.length) return null;
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  geo.computeVertexNormals();
  const mesh = new THREE.Mesh(geo, material);
  mesh.name = name;
  return mesh;
}

export class ShibuyaWardRenderer {
  constructor(scene, surfaceNormals = null) {
    this.surfaceNormals = surfaceNormals;
    this.scene = scene;
    this.root = new THREE.Group();
    this.root.name = "shibuya-ward-2025-root";
    this.scene.add(this.root);

    this.baseBox = new THREE.BoxGeometry(1, 1, 1);
    this.material = new THREE.ShaderMaterial({
      vertexShader: WARD_VERTEX,
      fragmentShader: WARD_FRAGMENT,
      uniforms: { uTime: { value: 0 } },
      depthWrite: true,
      depthTest: true,
    });
    this.groundMats = {
      base: new THREE.MeshBasicMaterial({ color: 0x121824, fog: false }),
      roads: new THREE.MeshBasicMaterial({ color: 0x353e46, side: THREE.DoubleSide }),
      parks: new THREE.MeshBasicMaterial({ color: 0x1e4432, side: THREE.DoubleSide }),
      water: new THREE.MeshBasicMaterial({ color: 0x1b3d57, side: THREE.DoubleSide }),
      rail: new THREE.MeshBasicMaterial({ color: 0x455852, side: THREE.DoubleSide }),
      boundary: new THREE.LineBasicMaterial({ color: 0xd99b38 }),
    };

    this.baseGroup = null;
    this.skylineGroup = null;
    this.scrambleGroup = null;
    this.scrambleMeshesById = new Map();
    this.landmarkMeshesById = new Map();
    this.chunkGroups = new Map();          // chunkKey -> { group, instancedMesh, idToIndex }
    this.bldgIndex = new Map();            // bldg_id -> [{ chunkKey, mesh, idx }]
    this.damagedMap = new Map();           // bldg_id -> ratio
    this.activeExposed = new Set();        // bldg_id currently exposed as VEC1 voxels
    this.manifest = null;
    this.scrambleLoaded = false;
  }

  async _mountScrambleCore() {
    if (this.scrambleLoaded || !this.manifest) return;
    this.scrambleLoaded = true;
    const generation = this.manifest;
    try {
      const base = new URL("./previews/shibuya-scramble/", import.meta.url);
      const [layout, curb, fronts] = await Promise.all([
        fetch(new URL("scramble_source_layout.json", base)).then(r => r.json()),
        fetch(new URL("street_curb_preview_geometry.json", base)).then(r => r.json()),
        fetch(new URL("facades/exported_frontage_allocations.json", base)).then(r => r.json()),
      ]);
      if (this.manifest !== generation) return;
      const g = new THREE.Group();
      g.name = "shibuya-ward-scramble-core";
      const { blockGroup, decorated } = buildScrambleSurfaces(g, layout, curb, fronts, this.surfaceNormals);
      for (const { mesh, styled } of decorated) mesh.material = styled;
      this.scrambleGroup = g;
      this.scrambleMeshesById.clear();
      layout.buildings.forEach((b, i) => {
        const pid = computePartFingerprint(b);
        const mesh = blockGroup.children[i];
        if (mesh) {
          this.scrambleMeshesById.set(pid, mesh);
          if (this.activeExposed.has(pid) || this.damagedMap.has(pid)) {
            mesh.visible = false;
          }
        }
      });
      this.nightLighting?.bindGroup(g);
      this.root.add(g);
    } catch (err) {
      console.warn("Scramble core surfaces unavailable inside Shibuya Ward:", err);
    }
  }

  _buildChunkBuildings(chunkKey, buildings) {
    const regular = [];
    const exactMeshes = [];
    for (const b of buildings || []) {
      if (b.lm && b.r && b.r.length >= 3) {
        // Rendered by dedicated exact-footprint landmark mesh in skylineGroup
        continue;
      }
      regular.push(b);
    }
    const count = regular.length;
    if (count === 0) return { mesh: null, idToIndex: new Map() };

    const geom = new THREE.InstancedBufferGeometry();
    geom.index = this.baseBox.index.clone();
    geom.attributes.position = this.baseBox.attributes.position.clone();
    geom.attributes.normal = this.baseBox.attributes.normal.clone();

    const aPos = new Float32Array(count * 3);
    const aSize = new Float32Array(count * 3);
    const aMeta = new Float32Array(count * 4);
    const idToIndex = new Map();
    const bounds = new THREE.Box3();
    const pt = new THREE.Vector3();

    for (let i = 0; i < count; i += 1) {
      const b = regular[i];
      const seed = (((Math.abs(Math.round(b.x * 13)) ^ Math.abs(Math.round(b.z * 29))) % 997) / 997);
      const dmg = this._computeShellScale(b.id);
      aPos[i * 3] = b.x;
      aPos[i * 3 + 1] = -0.2;
      aPos[i * 3 + 2] = b.z;
      aSize[i * 3] = b.l;
      aSize[i * 3 + 1] = b.h;
      aSize[i * 3 + 2] = b.w;
      aMeta[i * 4] = (b.yaw * Math.PI) / 180.0;
      aMeta[i * 4 + 1] = b.s;
      aMeta[i * 4 + 2] = seed;
      aMeta[i * 4 + 3] = dmg;
      idToIndex.set(b.id, i);
      const r = Math.hypot(b.l, b.w) * 0.55;
      bounds.expandByPoint(pt.set(b.x - r, -0.2, b.z - r));
      bounds.expandByPoint(pt.set(b.x + r, b.h + 0.5, b.z + r));
    }

    geom.setAttribute("aPos", new THREE.InstancedBufferAttribute(aPos, 3));
    geom.setAttribute("aSize", new THREE.InstancedBufferAttribute(aSize, 3));
    geom.setAttribute("aMeta", new THREE.InstancedBufferAttribute(aMeta, 4));
    geom.instanceCount = count;
    geom.boundingBox = bounds.expandByScalar(1.0);
    geom.boundingSphere = bounds.getBoundingSphere(new THREE.Sphere());
    const mesh = new THREE.Mesh(geom, this.material);
    mesh.name = `ward-bldg-chunk-${chunkKey}`;
    return { mesh, idToIndex };
  }

  _computeShellScale(bldgId) {
    if (this.activeExposed.has(bldgId)) return 0.0;
    const ratio = this.damagedMap.get(bldgId);
    if (ratio == null || ratio <= 0.0) return 1.0;
    if (ratio >= 0.45) return 0.0;
    return Math.max(0.35, 1.0 - ratio * 0.9);
  }

  _registerIndex(bldgId, entry) {
    let list = this.bldgIndex.get(bldgId);
    if (!list) {
      list = [];
      this.bldgIndex.set(bldgId, list);
    }
    list.push(entry);
  }

  loadManifest(data) {
    if (!data) return;
    this.clear();
    this.manifest = data;
    this.damagedMap.clear();
    for (const [id, ratio] of Object.entries(data.damaged || {})) {
      this.damagedMap.set(id, Number(ratio));
    }

    // 1) Ward base plane, overview parks/water/rail, and N03 boundary line
    const bg = new THREE.Group();
    bg.name = "shibuya-ward-base-ground";
    const [bx0, bz0, bx1, bz1] = data.ward_bounds || [-3600, -3700, 2200, 2100];
    const spanX = (bx1 - bx0) + 1800;
    const spanZ = (bz1 - bz0) + 1800;
    const basePlane = new THREE.Mesh(new THREE.PlaneGeometry(spanX, spanZ), this.groundMats.base);
    basePlane.rotation.x = -Math.PI * 0.5;
    basePlane.position.set((bx0 + bx1) * 0.5, -0.36, (bz0 + bz1) * 0.5);
    bg.add(basePlane);

    const ov = data.overview_ground || {};
    const ovParks = buildPolygonLayerMesh(ov.parks, -0.18, this.groundMats.parks, "ward-overview-parks");
    if (ovParks) bg.add(ovParks);
    const ovWater = buildPolygonLayerMesh(ov.water, -0.15, this.groundMats.water, "ward-overview-water");
    if (ovWater) bg.add(ovWater);
    const ovRail = buildPolygonLayerMesh(ov.rail, -0.12, this.groundMats.rail, "ward-overview-rail");
    if (ovRail) bg.add(ovRail);

    if (Array.isArray(data.ward_boundary_ring) && data.ward_boundary_ring.length >= 3) {
      const pts = data.ward_boundary_ring.map(([x, z]) => new THREE.Vector3(x, 0.28, z));
      const bGeo = new THREE.BufferGeometry().setFromPoints(pts);
      const bLine = new THREE.LineLoop(bGeo, this.groundMats.boundary);
      bLine.name = "shibuya-ward-n03-boundary";
      bg.add(bLine);
    }
    this.baseGroup = bg;
    this.root.add(bg);

    // 2) Permanent ward skyline & exact-footprint featured landmarks
    const sg = new THREE.Group();
    sg.name = "shibuya-ward-skyline";
    const skylineBoxes = [];
    for (const s of data.skyline || []) {
      if (s.lm && s.r && s.r.length >= 3) {
        const prof = LANDMARK_PROFILES[s.lm] || LANDMARK_PROFILES.scramble_square;
        const shape = ringToShape(s.r);
        const geo = new THREE.ExtrudeGeometry(shape, { depth: s.h, bevelEnabled: false });
        geo.rotateX(-Math.PI * 0.5);
        const wallMat = new THREE.MeshStandardMaterial({
          color: prof.wall,
          emissive: prof.emissive,
          roughness: prof.roughness,
          metalness: prof.metalness,
        });
        const roofMat = new THREE.MeshStandardMaterial({
          color: prof.roof,
          roughness: Math.min(0.9, prof.roughness + 0.2),
          metalness: prof.metalness * 0.5,
        });
        const mesh = new THREE.Mesh(geo, [roofMat, wallMat]);
        mesh.name = `ward-landmark-${s.lm}`;
        mesh.visible = this._computeShellScale(s.id) > 0.01;
        sg.add(mesh);
        this.landmarkMeshesById.set(s.id, mesh);
      } else {
        skylineBoxes.push(s);
      }
    }
    const skyInst = this._buildChunkBuildings("skyline", skylineBoxes);
    if (skyInst.mesh) {
      sg.add(skyInst.mesh);
      for (const [id, idx] of skyInst.idToIndex.entries()) {
        this._registerIndex(id, { chunkKey: "skyline", mesh: skyInst.mesh, idx });
      }
    }
    this.skylineGroup = sg;
    this.nightLighting?.bindGroup(sg);
    this.root.add(sg);

    // 3) Mount authored Shibuya Scramble Crossing (8 detailed facades + 5 crosswalks + curbs)
    this._mountScrambleCore();

    // 4) Initial 5x5 visual chunks
    if (data.chunks) {
      this.applyDelta({ add: data.chunks, remove: [], damaged: data.damaged });
    }
  }

  applyDelta(delta) {
    if (!delta) return;
    if (delta.damaged) {
      for (const [id, ratio] of Object.entries(delta.damaged)) {
        this.damagedMap.set(id, Number(ratio));
        this._refreshBuildingVisibility(id);
      }
    }
    for (const key of delta.remove || []) {
      const entry = this.chunkGroups.get(key);
      if (!entry) continue;
      this.root.remove(entry.group);
      entry.group.traverse(obj => {
        if (obj.isMesh) obj.geometry?.dispose();
      });
      for (const id of entry.idToIndex.keys()) {
        const list = this.bldgIndex.get(id);
        if (list) {
          const filtered = list.filter(e => e.chunkKey !== key);
          if (filtered.length) this.bldgIndex.set(id, filtered);
          else this.bldgIndex.delete(id);
        }
      }
      this.chunkGroups.delete(key);
    }
    for (const [key, cdata] of Object.entries(delta.add || {})) {
      if (this.chunkGroups.has(key)) {
        this.applyDelta({ remove: [key] });
      }
      const cg = new THREE.Group();
      cg.name = `ward-chunk-${key}`;
      const g = cdata.g || {};
      const mRoads = buildPolygonLayerMesh(g.roads, -0.05, this.groundMats.roads, `ward-roads-${key}`);
      if (mRoads) cg.add(mRoads);
      const mParks = buildPolygonLayerMesh(g.parks, -0.06, this.groundMats.parks, `ward-parks-${key}`);
      if (mParks) cg.add(mParks);
      const mWater = buildPolygonLayerMesh(g.water, -0.04, this.groundMats.water, `ward-water-${key}`);
      if (mWater) cg.add(mWater);
      const mRail = buildPolygonLayerMesh(g.rail, -0.03, this.groundMats.rail, `ward-rail-${key}`);
      if (mRail) cg.add(mRail);

      const { mesh, idToIndex } = this._buildChunkBuildings(key, cdata.b || []);
      if (mesh) {
        cg.add(mesh);
        for (const [id, idx] of idToIndex.entries()) {
          this._registerIndex(id, { chunkKey: key, mesh, idx });
        }
      }
      this.chunkGroups.set(key, { group: cg, instancedMesh: mesh, idToIndex });
      this.root.add(cg);
    }
  }

  setBuildingExposed(bldgId, exposed) {
    const was = this.activeExposed.has(bldgId);
    if (exposed) this.activeExposed.add(bldgId);
    else this.activeExposed.delete(bldgId);
    if (was !== exposed) {
      this._refreshBuildingVisibility(bldgId);
    }
  }

  _refreshBuildingVisibility(bldgId) {
    const scale = this._computeShellScale(bldgId);
    const scMesh = this.scrambleMeshesById.get(bldgId);
    if (scMesh) scMesh.visible = scale > 0.01;
    const lmMesh = this.landmarkMeshesById.get(bldgId);
    if (lmMesh) lmMesh.visible = scale > 0.01;
    const entries = this.bldgIndex.get(bldgId);
    if (entries) {
      for (const { mesh, idx } of entries) {
        const attr = mesh.geometry.attributes.aMeta;
        if (attr) {
          attr.array[idx * 4 + 3] = scale;
          attr.needsUpdate = true;
        }
      }
    }
  }

  update(timeSeconds) {
    this.material.uniforms.uTime.value = timeSeconds;
  }

  clear() {
    for (const key of Array.from(this.chunkGroups.keys())) {
      this.applyDelta({ remove: [key] });
    }
    if (this.skylineGroup) {
      this.root.remove(this.skylineGroup);
      this.skylineGroup.traverse(o => {
        if (o.isMesh) {
          o.geometry?.dispose();
          if (o.material !== this.material) {
            for (const m of [o.material].flat()) m?.dispose?.();
          }
        }
      });
      this.skylineGroup = null;
    }
    if (this.scrambleGroup) {
      this.root.remove(this.scrambleGroup);
      this.scrambleGroup.traverse(o => {
        if (o.isMesh) {
          o.geometry?.dispose();
          for (const m of [o.material].flat()) m?.dispose?.();
        }
      });
      this.scrambleGroup = null;
    }
    if (this.baseGroup) {
      this.root.remove(this.baseGroup);
      this.baseGroup.traverse(o => {
        o.geometry?.dispose?.();
      });
      this.baseGroup = null;
    }
    this.scrambleMeshesById.clear();
    this.landmarkMeshesById.clear();
    this.bldgIndex.clear();
    this.damagedMap.clear();
    this.activeExposed.clear();
    this.manifest = null;
    this.scrambleLoaded = false;
  }
}
