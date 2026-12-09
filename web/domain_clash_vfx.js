import * as THREE from "three";

// ============================================================================
//  JJK ANIME DOMAIN EXPANSION VFX (V22 — ZERO-SMOKE ARCHITECTURAL EDITION)
//  - Unlimited Void: Crisp Black Event Horizon + Lensing Accretion Disk +
//    Swirling Infinite-Data Light Ribbons + Geodesic Obsidian-Glass Barrier Dome
//    with razor-sharp Voronoi fracture cracks (zero hazy additive smoke!)
//  - Malevolent Shrine: High-Contrast Lacquer & Ivory-Bone Twin-Tier Pagoda +
//    Demon Skull Crown + Ribcage Arches + Ukiyo-e Crimson Eclipse Moon +
//    Open-Barrier Ground Mandala + Razor-Edge Cleave/Dismantle Slash Marks
//  - Domain Clash Seam: Pure Geometric Jagged Spatial Fracture Ribbon +
//    Branching 3D Arcs + Ground Tug-of-War Semicircles (zero noise fog wall!)
//  - Domain Collapse (R78): 96 Angular Glass-Dome Shards with 0.14s crack-freeze,
//    centrifugal burst, gravity, and Shibuya asphalt bounce.
// ============================================================================

const DOME_VERTEX = /* glsl */ `
  varying vec3 vNormalWorld;
  varying vec3 vViewDir;
  varying vec3 vLocalPos;
  void main() {
    vLocalPos = position;
    vec4 worldPos = modelMatrix * vec4(position, 1.0);
    vNormalWorld = normalize(mat3(modelMatrix) * normal);
    vViewDir = normalize(cameraPosition - worldPos.xyz);
    gl_Position = projectionMatrix * viewMatrix * worldPos;
  }
`;

// Crisp obsidian-crystal glass barrier — NO hazy additive glow, sharp Fresnel rim & Voronoi cracks only
const DOME_FRAGMENT = /* glsl */ `
  uniform vec3 uEdgeColor;
  uniform vec3 uCrackColor;
  uniform float uTime;
  uniform float uCrackIntensity;
  varying vec3 vNormalWorld;
  varying vec3 vViewDir;
  varying vec3 vLocalPos;

  float hash2(vec2 p) {
    return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
  }

  float voronoiEdge(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    float md = 8.0;
    float md2 = 8.0;
    for (int y = -1; y <= 1; y++) {
      for (int x = -1; x <= 1; x++) {
        vec2 g = vec2(float(x), float(y));
        vec2 o = vec2(hash2(i + g), hash2(i + g + 17.3));
        vec2 r = g + o - f;
        float d = dot(r, r);
        if (d < md) { md2 = md; md = d; }
        else if (d < md2) { md2 = d; }
      }
    }
    return sqrt(md2) - sqrt(md);
  }

  void main() {
    float ndotv = abs(dot(normalize(vNormalWorld), normalize(vViewDir)));
    // Razor-thin glass rim only at silhouette grazing angle (never a foggy ball!)
    float sharpRim = smoothstep(0.55, 0.94, pow(1.0 - ndotv, 3.2));

    // Clean hexagonal/geodesic barrier latitude & longitude seams
    float angle = atan(vLocalPos.z, vLocalPos.x);
    float latLine = smoothstep(0.985, 0.999, abs(sin(vLocalPos.y * 0.48)));
    float lonLine = smoothstep(0.988, 0.999, abs(sin(angle * 12.0)));
    float seam = max(latLine, lonLine) * 0.42;

    // Razor-sharp Voronoi glass fracture cracks when clashing or collapsing
    vec2 uv = vec2(angle * 4.2, vLocalPos.y * 0.34);
    float edgeDist = voronoiEdge(uv);
    float sharpCrack = 1.0 - smoothstep(0.0, 0.038, edgeDist);
    float clashSide = smoothstep(-0.2, 0.45, normalize(vLocalPos).x);
    float cracks = sharpCrack * mix(0.35, 1.0, clashSide) * uCrackIntensity;

    // Base dark smoked obsidian glass (subtle tint so buildings behind stay crisp)
    vec3 glassTint = vec3(0.02, 0.05, 0.14);
    vec3 col = mix(glassTint, uEdgeColor, clamp(sharpRim * 0.9 + seam, 0.0, 1.0));
    col = mix(col, mix(uCrackColor, vec3(1.0, 0.95, 0.98), 0.45), clamp(cracks * 1.4, 0.0, 1.0));

    float groundFade = smoothstep(-0.8, 1.8, vLocalPos.y);
    float alpha = clamp((0.11 + sharpRim * 0.62 + seam * 0.35 + cracks * 0.92) * groundFade, 0.0, 0.92);
    if (alpha < 0.02) discard;
    gl_FragColor = vec4(col, alpha);
  }
`;

// Crisp high-contrast accretion horizon disk for Unlimited Void (radial light streaks, zero bloom fog)
const HORIZON_DISK_VERTEX = /* glsl */ `
  varying vec2 vUv;
  void main() {
    vUv = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const HORIZON_DISK_FRAGMENT = /* glsl */ `
  uniform float uTime;
  varying vec2 vUv;

  void main() {
    vec2 p = (vUv - 0.5) * 2.0;
    float r = length(p);
    if (r < 0.44 || r > 1.0) discard;

    float ang = atan(p.y, p.x);
    // Crisp rotating spiral streaks (anime white/cyan/indigo cosmic lensing)
    float streak1 = smoothstep(0.35, 0.95, sin(ang * 14.0 - uTime * 3.2 + r * 9.0) * 0.5 + 0.5);
    float streak2 = smoothstep(0.55, 0.98, sin(ang * 26.0 + uTime * 4.8 - r * 14.0) * 0.5 + 0.5);

    // Razor-sharp inner photon ring at r = 0.46..0.53
    float innerRing = exp(-pow((r - 0.475) * 26.0, 2.0));
    // Crisp outer ring edge at r = 0.88..0.96
    float outerBand = smoothstep(0.44, 0.54, r) * (1.0 - smoothstep(0.84, 1.0, r));

    vec3 deepIndigo = vec3(0.08, 0.24, 0.72);
    vec3 electricCyan = vec3(0.32, 0.92, 1.0);
    vec3 pureWhite = vec3(0.96, 0.99, 1.0);

    vec3 col = mix(deepIndigo, electricCyan, streak1 * 0.75 + streak2 * 0.4);
    col = mix(col, pureWhite, clamp(innerRing * 1.1 + streak2 * 0.35, 0.0, 1.0));

    float alpha = clamp(innerRing * 0.98 + outerBand * (0.32 + streak1 * 0.45 + streak2 * 0.25), 0.0, 0.96);
    if (alpha < 0.04) discard;
    gl_FragColor = vec4(col, alpha);
  }
`;

function addCrispOutline(mesh, color = 0xff4568, opacity = 0.85) {
  const edges = new THREE.EdgesGeometry(mesh.geometry, 24);
  const line = new THREE.LineSegments(
    edges,
    new THREE.LineBasicMaterial({ color, transparent: opacity < 1, opacity }),
  );
  mesh.add(line);
  return line;
}

function createVoidSetpiece() {
  const group = new THREE.Group();
  group.name = "domain-unlimited-void";

  // 1. Monumental Cosmic Black-Hole Event Horizon ("无量空处·宇宙之眼")
  const eyeGroup = new THREE.Group();
  eyeGroup.position.set(0, 13.8, 0);

  // Pure pitch-black singularity sphere
  const blackCore = new THREE.Mesh(
    new THREE.SphereGeometry(4.6, 36, 26),
    new THREE.MeshBasicMaterial({ color: 0x000000 }),
  );
  eyeGroup.add(blackCore);

  // Crisp flat lensing accretion disk (NormalBlending, razor-sharp streaks, zero fog!)
  const diskMat = new THREE.ShaderMaterial({
    vertexShader: HORIZON_DISK_VERTEX,
    fragmentShader: HORIZON_DISK_FRAGMENT,
    uniforms: { uTime: { value: 0 } },
    transparent: true,
    side: THREE.DoubleSide,
    depthWrite: false,
  });
  const accretionDisk = new THREE.Mesh(new THREE.PlaneGeometry(21.0, 21.0), diskMat);
  accretionDisk.rotation.x = Math.PI * 0.42;
  accretionDisk.rotation.y = 0.22;
  eyeGroup.add(accretionDisk);

  // Crisp perpendicular photon halo (vertical gravitational lensing arch)
  const verticalHalo = new THREE.Mesh(new THREE.PlaneGeometry(15.5, 15.5), diskMat);
  verticalHalo.rotation.y = 0.15;
  eyeGroup.add(verticalHalo);

  // 3 razor-thin solid orbital rings (non-additive, crisp anime graphic lines)
  const haloRings = [];
  const ringSpecs = [
    [5.0, 0.09, 0xffffff, 0.96, 0.0, 0.0],
    [6.4, 0.065, 0x58f0ff, 0.88, 0.42, 0.35],
    [8.2, 0.055, 0x4f7cff, 0.78, -0.52, 0.85],
  ];
  for (const [radius, tube, hex, opacity, rx, ry] of ringSpecs) {
    const ring = new THREE.Mesh(
      new THREE.TorusGeometry(radius, tube, 8, 72),
      new THREE.MeshBasicMaterial({ color: hex, transparent: true, opacity }),
    );
    ring.rotation.set(rx, ry, 0);
    eyeGroup.add(ring);
    haloRings.push(ring);
  }
  group.add(eyeGroup);

  // 2. Sculpted "Infinite Information" Light-Ribbons sweeping in orbits (replaces foggy point cloud!)
  const ribbonGroup = new THREE.Group();
  const ribbons = [];
  for (let i = 0; i < 14; i += 1) {
    const r = 9.5 + (i % 5) * 2.8;
    const arcLen = 0.75 + (i % 4) * 0.38;
    const ribbonGeo = new THREE.TorusGeometry(r, 0.055 + (i % 3) * 0.022, 5, 28, arcLen);
    const col = i % 3 === 0 ? 0xffffff : i % 3 === 1 ? 0x5aefff : 0x6f7dff;
    const ribbon = new THREE.Mesh(
      ribbonGeo,
      new THREE.MeshBasicMaterial({ color: col, transparent: true, opacity: 0.86 }),
    );
    ribbon.position.y = 4.5 + (i % 6) * 2.2;
    ribbon.rotation.set(
      (Math.random() - 0.5) * 0.65 + Math.PI * 0.5,
      Math.random() * Math.PI * 2,
      (Math.random() - 0.5) * 0.45,
    );
    ribbon.userData = { speed: (i % 2 === 0 ? 1 : -1) * (0.45 + (i % 4) * 0.18) };
    ribbonGroup.add(ribbon);
    ribbons.push(ribbon);
  }
  group.add(ribbonGroup);

  // 3. Architectural Obsidian-Glass Barrier Dome (NormalBlending — crisp glass shell, zero smoke!)
  const domeMat = new THREE.ShaderMaterial({
    vertexShader: DOME_VERTEX,
    fragmentShader: DOME_FRAGMENT,
    uniforms: {
      uEdgeColor: { value: new THREE.Color(0x52e8ff) },
      uCrackColor: { value: new THREE.Color(0xff2a55) },
      uTime: { value: 0 },
      uCrackIntensity: { value: 0.0 },
    },
    transparent: true,
    side: THREE.DoubleSide,
    depthWrite: false,
  });
  const domeGeo = new THREE.SphereGeometry(22.5, 24, 16, 0, Math.PI * 2, 0, Math.PI * 0.52);
  const dome = new THREE.Mesh(domeGeo, domeMat);
  dome.position.y = -0.5;
  group.add(dome);

  // Crisp geodesic structural ribs on the dome exterior so it unmistakably reads as a crystal barrier!
  const domeWire = new THREE.LineSegments(
    new THREE.EdgesGeometry(new THREE.IcosahedronGeometry(22.55, 2), 1),
    new THREE.LineBasicMaterial({ color: 0x38c8ff, transparent: true, opacity: 0.24 }),
  );
  // Clip lower half visually by lifting slightly and keeping subtle
  domeWire.scale.set(1, 0.92, 1);
  domeWire.position.y = 0.0;
  // Filter wire vertices below y = 0 so it forms a clean hemisphere
  const posAttr = domeWire.geometry.attributes.position;
  for (let i = 0; i < posAttr.count; i += 2) {
    if (posAttr.getY(i) < -0.5 || posAttr.getY(i + 1) < -0.5) {
      posAttr.setXYZ(i, 0, -100, 0);
      posAttr.setXYZ(i + 1, 0, -100, 0);
    }
  }
  posAttr.needsUpdate = true;
  group.add(domeWire);

  // 4. Crisp Ground Territory Mandala (Dark Void Disc + Sharp White/Cyan Concentric Rings & Spokes)
  const floorGroup = new THREE.Group();
  floorGroup.position.y = 0.14;
  const floorDisc = new THREE.Mesh(
    new THREE.CircleGeometry(22.2, 64),
    new THREE.MeshBasicMaterial({
      color: 0x03081a,
      transparent: true,
      opacity: 0.55,
      side: THREE.DoubleSide,
      depthWrite: false,
    }),
  );
  floorDisc.rotation.x = -Math.PI * 0.5;
  floorGroup.add(floorDisc);

  const floorRings = [];
  for (const [rIn, rOut, hex, op] of [
    [3.8, 4.02, 0xffffff, 0.85],
    [9.8, 10.06, 0x52e8ff, 0.72],
    [16.2, 16.45, 0x4585ff, 0.65],
    [21.9, 22.35, 0x70f5ff, 0.92],
  ]) {
    const fr = new THREE.Mesh(
      new THREE.RingGeometry(rIn, rOut, 64),
      new THREE.MeshBasicMaterial({ color: hex, transparent: true, opacity: op, side: THREE.DoubleSide, depthWrite: false }),
    );
    fr.rotation.x = -Math.PI * 0.5;
    fr.position.y = 0.02;
    floorGroup.add(fr);
    floorRings.push(fr);
  }
  // 8 crisp radial compass rays on the floor
  for (let i = 0; i < 8; i += 1) {
    const ray = new THREE.Mesh(
      new THREE.PlaneGeometry(0.12, 18.0),
      new THREE.MeshBasicMaterial({ color: 0x52e8ff, transparent: true, opacity: 0.45, side: THREE.DoubleSide, depthWrite: false }),
    );
    ray.rotation.x = -Math.PI * 0.5;
    ray.rotation.z = (i * Math.PI) / 4;
    ray.position.y = 0.03;
    floorGroup.add(ray);
  }
  group.add(floorGroup);

  group.userData = {
    kind: "unlimited_void",
    eyeGroup,
    diskMat,
    haloRings,
    ribbons,
    domeMat,
    floorRings,
    spawnAge: 0,
  };
  return group;
}

function createShrineSetpiece() {
  const group = new THREE.Group();
  group.name = "domain-malevolent-shrine";

  // High-contrast anime cel materials so the Shrine POPS against Shibuya's dark skyline!
  const lacquerDark = new THREE.MeshBasicMaterial({ color: 0x260812 });
  const lacquerRed = new THREE.MeshBasicMaterial({ color: 0x8f1128 });
  const roofSlate = new THREE.MeshBasicMaterial({ color: 0x3b0c1c });
  const boneIvory = new THREE.MeshBasicMaterial({ color: 0xebe0d2 });
  const boneShadow = new THREE.MeshBasicMaterial({ color: 0x9e8c7e });
  const goldTrim = new THREE.MeshBasicMaterial({ color: 0xffc864 });
  const scarletGlow = new THREE.MeshBasicMaterial({ color: 0xff2448 });

  const shrineBody = new THREE.Group();

  // 1. Stepped Obsidian-Red Stone Platform with Crisp Crimson Edge Lines
  const base1 = new THREE.Mesh(new THREE.BoxGeometry(14.6, 1.4, 12.2), lacquerDark);
  base1.position.y = 0.7;
  addCrispOutline(base1, 0xff2a4d, 0.72);
  shrineBody.add(base1);

  const base2 = new THREE.Mesh(new THREE.BoxGeometry(11.4, 1.3, 9.4), lacquerRed);
  base2.position.y = 2.0;
  addCrispOutline(base2, 0xff8098, 0.65);
  shrineBody.add(base2);

  // 2. Four Vermilion-Lacquer Torii Pillars with Gold Collars & Crisp Outlines
  for (const px of [-4.4, 4.4]) {
    for (const pz of [-3.4, 3.4]) {
      const pillar = new THREE.Mesh(new THREE.CylinderGeometry(0.48, 0.62, 9.4, 8), lacquerRed);
      pillar.position.set(px, 7.2, pz);
      addCrispOutline(pillar, 0x180308, 0.9);
      shrineBody.add(pillar);

      for (const cy of [3.4, 11.4]) {
        const collar = new THREE.Mesh(new THREE.CylinderGeometry(0.68, 0.68, 0.42, 8), goldTrim);
        collar.position.set(px, cy, pz);
        shrineBody.add(collar);
      }
    }
  }

  // 3. Dark Inner Sanctum + Compact Faceted Cursed Core Crystal (replaces smoky glowing cylinder!)
  const sanctumBack = new THREE.Mesh(new THREE.BoxGeometry(6.8, 7.8, 4.4), lacquerDark);
  sanctumBack.position.set(0, 6.6, -1.2);
  addCrispOutline(sanctumBack, 0xd41838, 0.6);
  shrineBody.add(sanctumBack);

  const mawCore = new THREE.Mesh(new THREE.OctahedronGeometry(1.65, 0), scarletGlow);
  mawCore.scale.set(0.85, 1.9, 0.85);
  mawCore.position.set(0, 6.5, 1.4);
  addCrispOutline(mawCore, 0xffffff, 0.9);
  shrineBody.add(mawCore);

  // 4. Sculpted Ivory-Bone Demon Skull Crown + Jaw Fangs (unmistakable Malevolent Shrine!)
  const skullGroup = new THREE.Group();
  skullGroup.position.set(0, 10.6, 3.5);
  const cranium = new THREE.Mesh(new THREE.DodecahedronGeometry(1.85, 0), boneIvory);
  cranium.scale.set(1.15, 0.92, 0.95);
  addCrispOutline(cranium, 0x260812, 0.85);
  skullGroup.add(cranium);
  // Glowing crimson demon eyes inside the skull
  for (const ex of [-0.62, 0.62]) {
    const socket = new THREE.Mesh(new THREE.BoxGeometry(0.55, 0.36, 0.4), lacquerDark);
    socket.position.set(ex, 0.15, 1.42);
    skullGroup.add(socket);
    const pupil = new THREE.Mesh(new THREE.BoxGeometry(0.28, 0.16, 0.46), scarletGlow);
    pupil.position.set(ex, 0.15, 1.45);
    skullGroup.add(pupil);
  }
  shrineBody.add(skullGroup);

  // Upper & lower ivory fang rows framing the shrine maw
  for (let i = -3; i <= 3; i += 1) {
    const toothTop = new THREE.Mesh(new THREE.ConeGeometry(0.26, 1.45, 5), boneIvory);
    toothTop.rotation.x = Math.PI;
    toothTop.position.set(i * 0.92, 9.2, 3.6);
    shrineBody.add(toothTop);

    const toothBot = new THREE.Mesh(new THREE.ConeGeometry(0.24, 1.25, 5), boneShadow);
    toothBot.position.set(i * 0.92, 3.35, 3.6);
    shrineBody.add(toothBot);
  }

  // Twin curved ivory ribcage arches flanking the shrine left & right
  for (const side of [-1, 1]) {
    for (let r = 0; r < 3; r += 1) {
      const rib = new THREE.Mesh(
        new THREE.TorusGeometry(4.2 + r * 0.7, 0.24, 6, 16, Math.PI * 0.65),
        boneIvory,
      );
      rib.position.set(side * (4.6 + r * 0.55), 5.2 + r * 0.6, -0.5 + r * 0.4);
      rib.rotation.z = side > 0 ? -0.45 : Math.PI + 0.45;
      rib.rotation.y = side * 0.32;
      addCrispOutline(rib, 0x2a0812, 0.65);
      shrineBody.add(rib);
    }
  }

  // 5. Twin-Tiered Upturned Japanese Pagoda Roofs with Razor-Sharp Crimson & Gold Eave Outlines
  const buildRoofTier = (y, w, h, d) => {
    const tier = new THREE.Group();
    tier.position.y = y;

    const roofBody = new THREE.Mesh(new THREE.ConeGeometry(w * 0.72, h, 4), roofSlate);
    roofBody.rotation.y = Math.PI * 0.25;
    roofBody.scale.set(1.0, 1.0, d / w);
    addCrispOutline(roofBody, 0xff3b5c, 0.92);
    tier.add(roofBody);

    const eaveEdge = new THREE.Mesh(new THREE.BoxGeometry(w * 1.04, 0.42, d * 1.04), lacquerRed);
    eaveEdge.position.y = -h * 0.46;
    addCrispOutline(eaveEdge, 0xffc864, 0.85);
    tier.add(eaveEdge);

    // Upturned corner horns on all 4 eaves
    for (const sx of [-1, 1]) {
      for (const sz of [-1, 1]) {
        const tip = new THREE.Mesh(new THREE.ConeGeometry(0.42, 2.8, 5), lacquerRed);
        tip.position.set(sx * w * 0.55, -h * 0.22, sz * d * 0.55);
        tip.rotation.z = -sx * 0.72;
        tip.rotation.x = sz * 0.58;
        addCrispOutline(tip, 0xffc864, 0.85);
        tier.add(tip);
      }
    }
    return tier;
  };
  shrineBody.add(buildRoofTier(13.2, 16.0, 4.4, 13.0));
  shrineBody.add(buildRoofTier(18.0, 11.2, 4.0, 9.2));

  // Sweeping Giant Bone Demon Horns crowning the upper roof
  for (const sx of [-1, 1]) {
    const horn = new THREE.Mesh(new THREE.ConeGeometry(0.58, 7.2, 7), boneIvory);
    horn.position.set(sx * 5.6, 17.6, 0.6);
    horn.rotation.z = -sx * 0.62;
    addCrispOutline(horn, 0x260812, 0.85);
    shrineBody.add(horn);
  }

  group.add(shrineBody);

  // 6. Monumental Ukiyo-e Crimson Eclipse Moon (Sharp Solid Disk + Crisp White-Scarlet Rim + Dark Cloud Bars)
  const moonGroup = new THREE.Group();
  moonGroup.position.set(0, 18.0, -7.2);
  const bloodMoon = new THREE.Mesh(
    new THREE.CircleGeometry(8.2, 56),
    new THREE.MeshBasicMaterial({ color: 0xb80b2c, side: THREE.DoubleSide }),
  );
  moonGroup.add(bloodMoon);

  const moonRim = new THREE.Mesh(
    new THREE.RingGeometry(8.05, 8.55, 56),
    new THREE.MeshBasicMaterial({ color: 0xff5a72, side: THREE.DoubleSide }),
  );
  moonRim.position.z = 0.05;
  moonGroup.add(moonRim);

  // Crisp black silhouette cloud bars cutting across the blood moon (classic anime framing!)
  for (const [cx, cy, cw, ch] of [[-4.2, -2.4, 9.2, 0.85], [4.5, 2.8, 8.4, 0.72]]) {
    const bar = new THREE.Mesh(
      new THREE.PlaneGeometry(cw, ch),
      new THREE.MeshBasicMaterial({ color: 0x090206, side: THREE.DoubleSide }),
    );
    bar.position.set(cx, cy, 0.12);
    moonGroup.add(bar);
  }
  group.add(moonGroup);

  // 7. Crisp 3D Cleave & Dismantle Slash Storm (Sharp Black-Core + White/Crimson Edge Blades — zero fog!)
  const slashGroup = new THREE.Group();
  const slashes = [];
  const slashCoreGeo = new THREE.BoxGeometry(5.6, 0.07, 0.07);
  const slashEdgeGeo = new THREE.BoxGeometry(6.4, 0.14, 0.04);
  for (let i = 0; i < 42; i += 1) {
    const blade = new THREE.Group();
    const core = new THREE.Mesh(
      slashCoreGeo,
      new THREE.MeshBasicMaterial({ color: i % 2 === 0 ? 0xffffff : 0x0a0104 }),
    );
    const edge = new THREE.Mesh(
      slashEdgeGeo,
      new THREE.MeshBasicMaterial({ color: 0xff1e45, transparent: true, opacity: 0.88 }),
    );
    blade.add(edge);
    blade.add(core);
    const angle = Math.random() * Math.PI * 2;
    const radius = 6.5 + Math.random() * 17.5;
    blade.position.set(Math.cos(angle) * radius, 1.4 + Math.random() * 13.0, Math.sin(angle) * radius);
    blade.rotation.set(Math.random() * Math.PI, Math.random() * Math.PI, (Math.random() - 0.5) * 1.4);
    blade.userData = { phase: Math.random() * Math.PI * 2, speed: 7 + Math.random() * 10, edge };
    slashGroup.add(blade);
    slashes.push(blade);
  }
  group.add(slashGroup);

  // 8. Open-Barrier Crimson Ground Mandala (Crisp Dark-Blood Disc + Sharp Concentric Rings & Slash Ticks)
  const floorGroup = new THREE.Group();
  floorGroup.position.y = 0.14;
  const floorDisc = new THREE.Mesh(
    new THREE.CircleGeometry(22.5, 64),
    new THREE.MeshBasicMaterial({
      color: 0x1a0308,
      transparent: true,
      opacity: 0.52,
      side: THREE.DoubleSide,
      depthWrite: false,
    }),
  );
  floorDisc.rotation.x = -Math.PI * 0.5;
  floorGroup.add(floorDisc);

  for (const [rIn, rOut, hex, op] of [
    [7.2, 7.55, 0xff284d, 0.88],
    [14.2, 14.55, 0xd41436, 0.78],
    [22.0, 22.65, 0xff3b5c, 0.94],
  ]) {
    const fr = new THREE.Mesh(
      new THREE.RingGeometry(rIn, rOut, 64),
      new THREE.MeshBasicMaterial({ color: hex, transparent: true, opacity: op, side: THREE.DoubleSide, depthWrite: false }),
    );
    fr.rotation.x = -Math.PI * 0.5;
    fr.position.y = 0.02;
    floorGroup.add(fr);
  }
  // 12 radial slash-tracks radiating from the shrine
  for (let i = 0; i < 12; i += 1) {
    const tick = new THREE.Mesh(
      new THREE.PlaneGeometry(0.14, 15.0),
      new THREE.MeshBasicMaterial({ color: 0xff284d, transparent: true, opacity: 0.42, side: THREE.DoubleSide, depthWrite: false }),
    );
    tick.rotation.x = -Math.PI * 0.5;
    tick.rotation.z = (i * Math.PI) / 6;
    tick.position.y = 0.03;
    floorGroup.add(tick);
  }
  group.add(floorGroup);

  group.userData = {
    kind: "malevolent_shrine",
    shrineBody,
    mawCore,
    moonGroup,
    slashes,
    spawnAge: 0,
  };
  return group;
}

// Build a crisp polygonal jagged spatial fracture seam (NO noise smoke wall!)
function createClashSeamGroup() {
  const group = new THREE.Group();
  group.visible = false;

  // 3 stacked crisp geometric zig-zag ribbons (white core + cyan Void edge + crimson Shrine edge)
  const buildSeamRibbon = (width, color, zOffset) => {
    const segs = 18;
    const positions = new Float32Array((segs + 1) * 2 * 3);
    const indices = [];
    for (let i = 0; i < segs; i += 1) {
      const a = i * 2;
      const b = a + 1;
      const c = a + 2;
      const d = a + 3;
      indices.push(a, b, c, b, d, c);
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    geo.setIndex(indices);
    const mesh = new THREE.Mesh(
      geo,
      new THREE.MeshBasicMaterial({ color, side: THREE.DoubleSide }),
    );
    mesh.position.z = zOffset;
    mesh.userData = { segs, width };
    return mesh;
  };

  const seamCyan = buildSeamRibbon(1.35, 0x4ef0ff, -0.14);
  const seamCrimson = buildSeamRibbon(1.35, 0xff2448, 0.14);
  const seamCore = buildSeamRibbon(0.42, 0xffffff, 0.0);
  group.add(seamCyan, seamCrimson, seamCore);

  // 10 sharp 3D branching lightning arcs snapping horizontally across the clash line
  const bolts = [];
  for (let i = 0; i < 10; i += 1) {
    const pts = new Float32Array(10 * 3);
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(pts, 3));
    const mat = new THREE.LineBasicMaterial({
      color: i % 3 === 0 ? 0xffffff : i % 2 === 0 ? 0x58f2ff : 0xff3055,
    });
    const line = new THREE.Line(geo, mat);
    group.add(line);
    bolts.push({ line, geo, yBase: 1.5 + i * 2.2 });
  }

  // Ground clash line spark strip
  const groundSeam = new THREE.Mesh(
    new THREE.PlaneGeometry(0.65, 28.0),
    new THREE.MeshBasicMaterial({ color: 0xffffff, side: THREE.DoubleSide }),
  );
  groundSeam.rotation.x = -Math.PI * 0.5;
  groundSeam.rotation.z = Math.PI * 0.5;
  groundSeam.position.y = 0.22;
  group.add(groundSeam);

  group.userData = { seamCyan, seamCrimson, seamCore, bolts, groundSeam };
  return group;
}

export class DomainClashVfx {
  constructor(scene) {
    this.scene = scene;
    this.root = new THREE.Group();
    this.root.name = "domain-clash-vfx-root";
    this.scene.add(this.root);

    this.domains = new Map();
    this.shards = [];
    this.elapsed = 0;
    this.wasClashing = false;
    this.clashBannerTimer = 0;
    this._lastBoltJitter = 0;

    // Razor-sharp Geometric Spatial Fracture Clash Seam (replaces smoky plasma plane!)
    this.clashWallGroup = createClashSeamGroup();
    this.root.add(this.clashWallGroup);

    this._buildSplitBannerDom();
  }

  _buildSplitBannerDom() {
    if (typeof document === "undefined") return;
    let el = document.getElementById("domain-clash-banner");
    if (!el) {
      el = document.createElement("div");
      el.id = "domain-clash-banner";
      el.className = "domain-clash-banner";
      el.innerHTML = `
        <div class="dc-half dc-void">
          <div class="dc-tag">DOMAIN EXPANSION</div>
          <div class="dc-title">无量空处</div>
          <div class="dc-sub">UNLIMITED VOID</div>
        </div>
        <div class="dc-crack"></div>
        <div class="dc-half dc-shrine">
          <div class="dc-tag">DOMAIN EXPANSION</div>
          <div class="dc-title">伏魔御厨子</div>
          <div class="dc-sub">MALEVOLENT SHRINE</div>
        </div>
      `;
      document.body.appendChild(el);
    }
    this.bannerEl = el;
  }

  _spawnShatterBurst(center, isVoid) {
    // Canon JJK Glass-Dome Barrier Shatter (R78): 96 angular crystalline panes + 0.14s crack freeze + pavement bounce!
    const edgeColor = isVoid ? 0x62f2ff : 0xff284d;
    const darkGlass = isVoid ? 0x07142b : 0x24060e;
    const paneGeo = new THREE.CircleGeometry(1.0, 3);
    const domeR = isVoid ? 21.0 : 14.5;
    for (let i = 0; i < 96; i += 1) {
      const phi = Math.random() * Math.PI * 0.48;
      const theta = Math.random() * Math.PI * 2.0;
      const nx = Math.cos(theta) * Math.cos(phi);
      const ny = Math.sin(phi);
      const nz = Math.sin(theta) * Math.cos(phi);
      const isEdge = i % 3 !== 0;
      const mat = new THREE.MeshBasicMaterial({
        color: isEdge ? edgeColor : darkGlass,
        transparent: true,
        opacity: isEdge ? 0.94 : 0.9,
        side: THREE.DoubleSide,
      });
      const mesh = new THREE.Mesh(paneGeo, mat);
      mesh.position.set(
        center.x + nx * domeR,
        Math.max(1.2, ny * domeR + 1.2),
        center.z + nz * domeR,
      );
      mesh.lookAt(center.x, 4.0, center.z);
      const sx = 1.4 + Math.random() * 2.8;
      const sy = 1.1 + Math.random() * 2.4;
      mesh.scale.set(sx, sy, 1.0);
      this.root.add(mesh);
      const burstSpeed = 14.0 + Math.random() * 22.0;
      this.shards.push({
        mesh,
        vel: new THREE.Vector3(nx * burstSpeed, ny * burstSpeed * 0.65 + 4.0 + Math.random() * 6.0, nz * burstSpeed),
        spin: new THREE.Vector3((Math.random() - 0.5) * 10, (Math.random() - 0.5) * 10, (Math.random() - 0.5) * 10),
        delay: 0.14,
        life: 2.35,
        bounced: false,
      });
    }
    const ringMat = new THREE.MeshBasicMaterial({
      color: edgeColor,
      transparent: true,
      opacity: 0.85,
      side: THREE.DoubleSide,
      depthWrite: false,
    });
    const ringMesh = new THREE.Mesh(new THREE.RingGeometry(domeR * 0.9, domeR * 1.02, 56), ringMat);
    ringMesh.rotation.x = -Math.PI * 0.5;
    ringMesh.position.set(center.x, 0.35, center.z);
    this.root.add(ringMesh);
    this.shards.push({
      mesh: ringMesh,
      vel: new THREE.Vector3(0, 0, 0),
      spin: new THREE.Vector3(0, 0, 0),
      delay: 0.0,
      life: 0.65,
      isRing: true,
    });
  }

  _updateClashRibbons() {
    const { seamCyan, seamCrimson, seamCore, bolts } = this.clashWallGroup.userData;
    const segs = seamCore.userData.segs;
    const offsetsX = new Float32Array(segs + 1);
    const offsetsZ = new Float32Array(segs + 1);
    for (let i = 0; i <= segs; i += 1) {
      const t = i / segs;
      const env = Math.sin(t * Math.PI);
      offsetsX[i] = (Math.random() - 0.5) * 2.4 * env;
      offsetsZ[i] = (Math.random() - 0.5) * 1.1 * env;
    }
    const fillRibbon = (mesh, shiftX) => {
      const pos = mesh.geometry.attributes.position.array;
      const halfW = mesh.userData.width * 0.5;
      for (let i = 0; i <= segs; i += 1) {
        const y = 0.2 + (i / segs) * 24.5;
        const cx = offsetsX[i] + shiftX;
        const cz = offsetsZ[i];
        const idx = i * 6;
        pos[idx] = cx - halfW;
        pos[idx + 1] = y;
        pos[idx + 2] = cz;
        pos[idx + 3] = cx + halfW;
        pos[idx + 4] = y;
        pos[idx + 5] = cz;
      }
      mesh.geometry.attributes.position.needsUpdate = true;
    };
    fillRibbon(seamCyan, -0.55);
    fillRibbon(seamCrimson, 0.55);
    fillRibbon(seamCore, 0.0);

    for (let b = 0; b < bolts.length; b += 1) {
      const bolt = bolts[b];
      const pos = bolt.geo.attributes.position.array;
      const span = 5.5 + (b % 3) * 2.6;
      for (let i = 0; i < 10; i += 1) {
        const t = i / 9 - 0.5;
        pos[i * 3] = t * span * 2.0;
        pos[i * 3 + 1] = bolt.yBase + (Math.random() - 0.5) * 2.2;
        pos[i * 3 + 2] = (Math.random() - 0.5) * 1.6;
      }
      bolt.geo.attributes.position.needsUpdate = true;
    }
  }

  sync(items, { authoritative = false, clashPoint = null } = {}) {
    const list = Array.isArray(items) ? items : [];
    const wanted = new Set(list.map((item) => `${item.owner}:${item.id}`));

    for (const [key, obj] of this.domains) {
      if (!wanted.has(key)) {
        if (!authoritative) this._spawnShatterBurst(obj.position, obj.userData.kind === "unlimited_void");
        this.root.remove(obj);
        this.domains.delete(key);
      }
    }

    let fresh = false;
    for (const item of list) {
      const key = `${item.owner}:${item.id}`;
      if (!this.domains.has(key)) {
        const obj = item.id === "unlimited_void" ? createVoidSetpiece() : createShrineSetpiece();
        obj.position.set(item.center[0], 0, item.center[2]);
        this.root.add(obj);
        this.domains.set(key, obj);
        fresh = true;
      }
      const dom = this.domains.get(key);
      dom.userData.rawCenter = item.center;
      dom.userData.clashPercent = Number(item.clash_percent ?? 50);
      if (authoritative) dom.position.set(...item.center);
      if (dom.userData.domeMat && Number.isFinite(item.radius) && item.radius > 0) {
        dom.userData.radiusScale = item.radius / 22.5;
        if (dom.userData.form !== item.form) {
          const inverted = item.form === "inverted";
          dom.userData.domeMat.uniforms.uEdgeColor.value.setHex(inverted ? 0xa39aff : 0x52e8ff);
          dom.userData.domeMat.uniforms.uCrackColor.value.setHex(inverted ? 0xff80d2 : 0xff2a55);
          dom.userData.form = item.form;
        }
      }
    }

    const voidDom = [...this.domains.values()].find((d) => d.userData.kind === "unlimited_void");
    const shrineDom = [...this.domains.values()].find((d) => d.userData.kind === "malevolent_shrine");
    const explicitClash = list.some(({ clashing }) => typeof clashing === "boolean");
    const isClashing = Boolean(voidDom && shrineDom)
      && (!explicitClash || list.some(({ clashing }) => clashing === true));

    if (isClashing) {
      const vc = voidDom.userData.rawCenter || [-8, 0, 0];
      const sc = shrineDom.userData.rawCenter || [8, 0, 0];
      const midX = (vc[0] + sc[0]) * 0.5;
      const midZ = (vc[2] + sc[2]) * 0.5;
      let dx = sc[0] - vc[0];
      let dz = sc[2] - vc[2];
      const dist = Math.hypot(dx, dz);
      if (dist < 1.0) {
        dx = 1;
        dz = 0;
      } else {
        dx /= dist;
        dz /= dist;
      }

      if (!authoritative) {
        const sep = Math.max(16.0, dist * 0.5 + 9.0);
        voidDom.position.set(midX - dx * sep, 0, midZ - dz * sep);
        shrineDom.position.set(midX + dx * sep, 0, midZ + dz * sep);
      }
      shrineDom.rotation.y = Math.atan2(-dx, -dz);

      const voidPct = Math.max(5, Math.min(95, voidDom.userData.clashPercent ?? 50));
      const balance = voidPct / 100.0;
      const slide = (balance - 0.5) * 18.0;
      if (Array.isArray(clashPoint) && clashPoint.length === 3 && clashPoint.every(Number.isFinite)) {
        this.clashWallGroup.position.set(...clashPoint);
      } else {
        this.clashWallGroup.position.set(midX + dx * slide, 0, midZ + dz * slide);
      }
      this.clashWallGroup.rotation.y = Math.atan2(dx, dz) + Math.PI * 0.5;
      this.clashWallGroup.visible = true;

      if (voidDom.userData.domeMat) {
        const pressure = Math.max(0.38, 1.0 - balance * 0.85);
        voidDom.userData.domeMat.uniforms.uCrackIntensity.value = pressure;
      }

      if (!this.wasClashing) {
        this.clashBannerTimer = 0.85;
        if (this.bannerEl) this.bannerEl.classList.add("active");
      }
    } else {
      this.clashWallGroup.visible = false;
      if (voidDom && voidDom.userData.domeMat) {
        voidDom.userData.domeMat.uniforms.uCrackIntensity.value = 0.0;
      }
      if (this.bannerEl) this.bannerEl.classList.remove("active");
    }

    this.wasClashing = isClashing;
    return fresh;
  }

  update(dt) {
    this.elapsed += dt;
    if (this.clashBannerTimer > 0) {
      this.clashBannerTimer = Math.max(0, this.clashBannerTimer - dt);
      if (this.clashBannerTimer === 0 && this.bannerEl) {
        this.bannerEl.classList.remove("active");
      }
    }

    for (const dom of this.domains.values()) {
      dom.userData.spawnAge = (dom.userData.spawnAge || 0) + dt;
      if (dom.userData.kind === "unlimited_void") {
        // Crisp anime pop-in expansion over 0.55s
        const popT = Math.min(1.0, dom.userData.spawnAge / 0.55);
        const eased = 1.0 - Math.pow(1.0 - popT, 3);
        dom.scale.setScalar((0.12 + 0.88 * eased) * (dom.userData.radiusScale ?? 1));

        dom.userData.domeMat.uniforms.uTime.value = this.elapsed;
        dom.userData.diskMat.uniforms.uTime.value = this.elapsed;
        dom.userData.haloRings.forEach((ring, idx) => {
          ring.rotation.z += dt * (idx % 2 ? -0.65 : 0.82);
          ring.rotation.x += dt * 0.16 * (idx - 1.0);
        });
        for (const rib of dom.userData.ribbons) {
          rib.rotation.z += dt * rib.userData.speed;
        }
      } else if (dom.userData.kind === "malevolent_shrine") {
        // Dramatic Shrine rising out of the Shibuya asphalt over 0.65s!
        const riseT = Math.min(1.0, dom.userData.spawnAge / 0.65);
        const eased = 1.0 - Math.pow(1.0 - riseT, 3);
        dom.userData.shrineBody.position.y = (1.0 - eased) * -18.5;

        const pulse = 0.9 + Math.sin(this.elapsed * 8.0) * 0.14;
        dom.userData.mawCore.scale.set(0.85 * pulse, 1.9, 0.85 * pulse);
        dom.userData.mawCore.rotation.y += dt * 1.4;

        for (const blade of dom.userData.slashes) {
          const wave = Math.sin(this.elapsed * blade.userData.speed + blade.userData.phase);
          blade.visible = wave > 0.35;
          if (blade.visible) {
            blade.scale.x = 0.7 + wave * 0.75;
            blade.userData.edge.material.opacity = 0.45 + wave * 0.5;
          }
        }
      }
    }

    if (this.clashWallGroup.visible && this.elapsed - this._lastBoltJitter > 0.048) {
      this._lastBoltJitter = this.elapsed;
      this._updateClashRibbons();
    }

    for (let i = this.shards.length - 1; i >= 0; i -= 1) {
      const sh = this.shards[i];
      if (sh.delay && sh.delay > 0) {
        sh.delay -= dt;
        sh.mesh.position.x += (Math.random() - 0.5) * 0.08;
        sh.mesh.position.z += (Math.random() - 0.5) * 0.08;
        continue;
      }
      sh.life -= dt;
      if (sh.life <= 0) {
        this.root.remove(sh.mesh);
        sh.mesh.material.dispose();
        this.shards.splice(i, 1);
        continue;
      }
      if (sh.isRing) {
        sh.mesh.scale.addScalar(dt * 1.8);
        sh.mesh.material.opacity = Math.max(0, sh.life / 0.65) * 0.78;
        continue;
      }
      sh.vel.y -= 24.0 * dt;
      sh.mesh.position.addScaledVector(sh.vel, dt);
      if (sh.mesh.position.y < 0.25) {
        sh.mesh.position.y = 0.25;
        if (!sh.bounced) {
          sh.bounced = true;
          sh.vel.y = -sh.vel.y * 0.32;
          sh.vel.x *= 0.62;
          sh.vel.z *= 0.62;
        } else {
          sh.vel.set(0, 0, 0);
        }
      }
      sh.mesh.rotation.x += sh.spin.x * dt;
      sh.mesh.rotation.y += sh.spin.y * dt;
      sh.mesh.rotation.z += sh.spin.z * dt;
      sh.mesh.material.opacity = Math.min(0.94, sh.life * 0.65);
    }
  }

  clear() {
    for (const obj of this.domains.values()) this.root.remove(obj);
    this.domains.clear();
    this.clashWallGroup.visible = false;
    this.wasClashing = false;
    if (this.bannerEl) this.bannerEl.classList.remove("active");
  }

  get size() {
    return this.domains.size;
  }
}
