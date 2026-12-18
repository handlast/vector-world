import { ExteriorStride } from "./arena/adult_exterior_motion.js";
import * as THREE from "three";
import { makePurpleEnergy, setPurpleEnergy, purpleChargeCompression } from "./purple_energy_fx.js";
import { gojoCastBeat, gojoCastKind } from "./gojo_cast_motion.js";
import { bindArenaRig } from "./rig_rules.js";
import { bindBasicAttack, sampleBasicAttack } from "./basic_attack_motion.js";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { AdaptationWheelMotion } from "./mahoraga_adaptation.js";
import { DuelMotionMemory, duelRigGround } from "./arena/duel_motion_and_camera_framing.js";
import { bindRigCleaveParts } from "./rig_cleave_surface.js";
import { makeFurnaceEmber, updateFurnaceEmber } from "./furnace_flame_fx.js";

const BODY_SHAPES = {
  gojo_satoru: { torso: [0.94, 1.04, 0.92], shoulder: 0.43, thigh: 1.06, arm: 1.04, stance: 0.19, scale: [0.99, 1.05, 0.99] },
  ryomen_sukuna: { torso: [1.16, 1.02, 1.10], shoulder: 0.51, thigh: 1.05, arm: 1.10, stance: 0.22, scale: [1, 1, 1] },
  mahoraga: { torso: [1.27, 0.99, 1.20], shoulder: 0.60, thigh: 1.08, arm: 1.37, stance: 0.34, scale: [1.72, 1.56, 1.72] },
  merged_beast_agito: { torso: [1.18, 0.99, 1.21], shoulder: 0.58, thigh: 1.55, arm: 1.23, stance: 0.28, scale: [1.32, 1.20, 1.30] },
};
const DEFAULT_SHAPE = { torso: [1, 1, 1], shoulder: 0.45, thigh: 1, arm: 1, stance: 0.18, scale: [1, 1, 1] };


// Procedural combat silhouettes for the web arena. Local-only geometry keeps the
// same joints, gameplay collision and VFX anchors as the existing combat rig.
function makeRampTexture() {
  const data = new Uint8Array([
    46, 52, 74, 255,
    120, 136, 166, 255,
    255, 255, 255, 255,
  ]);
  const tex = new THREE.DataTexture(data, 3, 1, THREE.RGBAFormat);
  tex.minFilter = THREE.NearestFilter;
  tex.magFilter = THREE.NearestFilter;
  tex.generateMipmaps = false;
  tex.needsUpdate = true;
  return tex;
}

const TOON_RAMP = makeRampTexture();
const INK_MAT = new THREE.MeshBasicMaterial({ color: 0x060812, side: THREE.BackSide });

function celMat(color, emissive = 0x000000, emissiveIntensity = 0.0) {
  return new THREE.MeshToonMaterial({
    color,
    gradientMap: TOON_RAMP,
    emissive,
    emissiveIntensity,
  });
}

// Add silhouette light to the existing cel pass. Keep material-specific
// shader hooks (including Sukuna's contact cuts) and their cache keys.
function bindFighterRim(root, tint) {
  const zone = { value: 0 };
  const color = { value: new THREE.Color(tint) };
  const materials = new Set();
  root.traverse(({ material }) => { if (material?.isMeshToonMaterial) materials.add(material); });
  for (const material of materials) {
    const previous = material.onBeforeCompile;
    const previousKey = material.customProgramCacheKey();
    material.customProgramCacheKey = () => previousKey + "/fighter-rim";
    material.onBeforeCompile = function(shader, renderer) {
      previous.call(this, shader, renderer);
      shader.uniforms.uFighterRim = color;
      shader.uniforms.uFlashZone = zone;
      shader.fragmentShader = "uniform vec3 uFighterRim; uniform float uFlashZone;\n" +
        shader.fragmentShader.replace("#include <opaque_fragment>", `float edge = 1.0 - abs(dot(normal, normalize(vViewPosition)));
          float contour = smoothstep(.52,.86,edge);
          vec3 edgeLight = mix(uFighterRim, vec3(.95,.013,.038), uFlashZone);
          outgoingLight += edgeLight * contour * (.23 + uFlashZone*.62);
          #include <opaque_fragment>`);
    };
  }
  return zone;
}

function comboStroke(inner, outer, sweep, roll) {
  const geo = new THREE.RingGeometry(inner, outer, 40, 1, -.5*sweep, sweep);
  const pos = geo.attributes.position;
  for (let i=0; i<=40; i++) {
    const width = Math.pow(Math.sin(Math.PI*i/40), .7);
    const r = inner + (outer-inner)*width;
    const angle = (i/40-.5)*sweep;
    pos.setXYZ(i+41,r*Math.cos(angle),r*Math.sin(angle),0);
  }
  return geo.rotateZ(roll);
}

function outlined(geometry, material, scale = 1.026) {
  const mesh = new THREE.Mesh(geometry, material);
  const shell = new THREE.Mesh(geometry, INK_MAT);
  shell.scale.setScalar(scale);
  mesh.add(shell);
  return mesh;
}

const TORSO_PROFILE = [[0.01, 0], [0.27, 0.02], [0.26, 0.24], [0.35, 0.54], [0.41, 0.78], [0.32, 0.90], [0.14, 0.94]];

function makeContouredTorsoGeo() {
  return new THREE.LatheGeometry(TORSO_PROFILE.map(([r, y]) => new THREE.Vector2(r, y)), 16)
    .scale(1.06, 1, 0.68);
}

// Follow the brushed cloth's actual curved chest surface so neither lapel pops
// off during a close camera move nor disappears into the torso on a cast.
function torsoRibbon(shape, start, end, width, lift) {
  const [x0, y0] = start, [x1, y1] = end;
  const dx = x1 - x0, dy = y1 - y0;
  const len = Math.hypot(dx, dy), rx = -dy / len * width * 0.5, ry = dx / len * width * 0.5;
  const positions = [], uvs = [], indices = [];
  const sections = 12;
  for (let i = 0; i <= sections; i += 1) {
    const t = i / sections;
    for (const side of [-1, 1]) {
      const x = x0 + dx * t + rx * side, y = y0 + dy * t + ry * side;
      const py = THREE.MathUtils.clamp((y + 0.1) / shape.torso[1], 0, 0.939);
      let radius = 0.14;
      for (let j = 1; j < TORSO_PROFILE.length; j += 1) {
        const [r1, h1] = TORSO_PROFILE[j], [r0, h0] = TORSO_PROFILE[j - 1];
        if (py <= h1) {
          radius = THREE.MathUtils.lerp(r0, r1, (py - h0) / (h1 - h0));
          break;
        }
      }
      const nx = x / (radius * 1.06 * shape.torso[0]);
      const z = Math.sqrt(Math.max(0, 1 - nx * nx)) * radius * 0.68 * shape.torso[2] + lift;
      positions.push(x, y, z);
      uvs.push(t, (side + 1) * 0.5);
    }
    if (i < sections) {
      const a = i * 2;
      indices.push(a, a + 2, a + 1, a + 1, a + 2, a + 3);
    }
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  geo.setAttribute("uv", new THREE.Float32BufferAttribute(uvs, 2));
  geo.setIndex(indices);
  geo.computeVertexNormals();
  return geo;
}

function makeTaperedLimb(length, topR, botR, mat, girth = 1) {
  const geo = new THREE.LatheGeometry([
    new THREE.Vector2(0, -length - 0.015),
    new THREE.Vector2(botR * 0.73, -length),
    new THREE.Vector2(botR, -length * 0.80),
    new THREE.Vector2(topR, -length * 0.23),
    new THREE.Vector2(topR * 0.78, 0),
    new THREE.Vector2(0, 0.025),
  ], 10);
  geo.scale(girth, 1, girth);
  return outlined(geo, mat, 1.028);
}

function joinedDetail(parts, mat, name, ink = false) {
  const geometry = mergeGeometries(parts);
  for (const part of parts) part.dispose();
  const mesh = ink ? outlined(geometry, mat) : new THREE.Mesh(geometry, mat);
  mesh.name = name;
  return mesh;
}

function point(x, y, z) {
  return new THREE.Vector3(x, y, z);
}

function tuft(x, y, z, width, length, depth, angle) {
  return new THREE.SphereGeometry(1, 7, 5).scale(width, length, depth)
    .rotateZ(angle).translate(x, y, z);
}

function connectRun(points, radii, sides = 7) {
  const pieces = [];
  for (let i = 0; i < points.length - 1; i += 1) {
    const delta = points[i + 1].clone().sub(points[i]);
    const orient = new THREE.Quaternion().setFromUnitVectors(point(0, 1, 0), delta.clone().normalize());
    const mid = points[i].clone().lerp(points[i + 1], 0.5);
    pieces.push(new THREE.CylinderGeometry(radii[i + 1], radii[i], delta.length() + 0.015, sides)
      .applyQuaternion(orient).translate(...mid));
  }
  return pieces;
}

function releaseGeometries(group) {
  const geometries = new Set();
  group.traverse((child) => { if (child.geometry) geometries.add(child.geometry); });
  for (const geometry of geometries) geometry.dispose();
}

function hairStrand(length, radius, depth) {
  return new THREE.ConeGeometry(radius, length, 5)
    .translate(0, length * 0.46, 0).scale(1, 1, depth);
}

function stripBetween(from, to, width, thickness) {
  const a = point(...from), b = point(...to);
  const along = b.clone().sub(a);
  const q = new THREE.Quaternion().setFromUnitVectors(point(0, 1, 0), along.clone().normalize());
  return new THREE.BoxGeometry(width, along.length(), thickness).applyQuaternion(q).translate(...a.lerp(b, 0.5));
}

function clothLimb(shape, length, radius, mat, name, lower = false) {
  // A pleated volume at each limb joint instead of a rigid apron across both legs.
  const profile = lower
    ? [[0, -1.01], [0.55, -1.00], [0.80, -0.88], [1.04, -0.61], [1.02, -0.25], [0.78, 0.06], [0, 0.08]]
    : [[0, -1.04], [0.79, -1.02], [1.01, -0.72], [1.09, -0.45], [1.05, -0.16], [0.83, 0.07], [0, 0.09]];
  const geometry = new THREE.LatheGeometry(profile.map(([x, y]) => new THREE.Vector2(x * radius, y * length)), 20);
  const pos = geometry.attributes.position;
  for (let i = 0; i < pos.count; i += 1) {
    const x = pos.getX(i), y = pos.getY(i), z = pos.getZ(i);
    const a = Math.atan2(z, x);
    const e = (1 + Math.cos(y / length * 1.7 + a) * 0.025 + Math.sin(a * 5 + y / length * 1.25) * 0.052);
    pos.setXYZ(i, x * e * shape.thigh, y, z * e * 0.87);
  }
  geometry.computeVertexNormals();
  const model = outlined(geometry, mat, 1.025);
  model.name = name;
  return model;
}

export class AnimeCombatRig {
  constructor(preset, scene) {
    this.preset = preset;
    this.scene = scene;
    this.root = new THREE.Group();
    this.root.name = `combat-rig-${preset}`;

    const palette = this._paletteFor(preset);
    this.palette = palette;
    this.accentHex = palette.accent;
    const shape = BODY_SHAPES[preset] ?? DEFAULT_SHAPE;
    this.shape = shape;
    this.scaleTarget = new THREE.Vector3();
    this.duelMotion = new DuelMotionMemory();
    if (preset === "gojo_satoru" || preset === "ryomen_sukuna" || preset === "yuta_okkotsu" || preset === "rift_runner") this.stride = new ExteriorStride();
    this.duelDisplay = null;
    const isAgito = preset === "merged_beast_agito";
    const isMahoraga = preset === "mahoraga";
    const isGojo = preset === "gojo_satoru";
    const isSukuna = preset === "ryomen_sukuna";
    const hasBattleClothes = isGojo || isSukuna || isMahoraga;

    // 18-joint hierarchy — seamless waist connection
    this.hips = new THREE.Group();
    this.hips.position.y = 1.90;
    this.root.add(this.hips);

    const pelvisGeo = new THREE.SphereGeometry(0.31, 14, 12);
    pelvisGeo.scale(1.12, 0.78, 0.78);
    this.hips.add(outlined(pelvisGeo, celMat(palette.pants)));

    this.spine = new THREE.Group();
    this.spine.position.y = 0.08;
    this.hips.add(this.spine);

    // Seamless lower-waist bridge so torso NEVER disconnects from hips
    const waistBridge = outlined(
      new THREE.CylinderGeometry(0.28, 0.29, 0.34, 14),
      celMat(palette.jacket),
    );
    waistBridge.scale.set(1.05, 1.0, 0.72);
    waistBridge.position.y = 0.14;
    this.spine.add(waistBridge);

    this.chest = new THREE.Group();
    this.chest.position.y = 0.22;
    this.spine.add(this.chest);

    const torsoMesh = outlined(makeContouredTorsoGeo(), celMat(palette.jacket));
    torsoMesh.position.y = -0.10;
    torsoMesh.scale.set(...shape.torso);
    this.chest.add(torsoMesh);
    this.cutSurface = null;
    this.cutOrient = new THREE.Quaternion();
    this.cutDir = new THREE.Vector3();

    if (isGojo) {
      // Shinjuku combat outfit: fitted short black shirt, woven sash, loose white pants.
      const shirtNeck = outlined(new THREE.CylinderGeometry(0.145, 0.165, 0.09, 14), celMat(palette.jacket));
      shirtNeck.name = "gojo-short-fight-shirt";
      shirtNeck.position.y = 0.833;
      this.chest.add(shirtNeck);
      const beltGeo = new THREE.CylinderGeometry(0.282, 0.287, 0.13, 16).scale(1.09, 1, 0.73);
      beltGeo.translate(0, 0.075, 0);
      this.spine.add(joinedDetail([
        beltGeo, tuft(-0.14, 0.04, 0.20, 0.14, 0.059, 0.054, -0.07),
        stripBetween([-0.18, 0.05, 0.211], [-0.28, -0.30, 0.19], 0.095, 0.038),
      ], celMat(0x161822), "gojo-cloth-waist-sash", true));
    } else if (isSukuna) {
      const inner = celMat(0x24252a);
      const ivory = celMat(0xeee1ce);
      const obi = new THREE.CylinderGeometry(0.30, 0.295, 0.19, 16).scale(1.07, 1, 0.76)
        .translate(0, 0.095, 0);
      this.spine.add(joinedDetail([obi,
        stripBetween([-0.08, 0.13, 0.235], [0.22, 0.12, 0.18], 0.09, 0.045),
      ], inner, "sukuna-charcoal-obi", true));
      // Strong ivory crossing edges sit over a dark shirt inset, rather than a red belt or cape.
      this.chest.add(joinedDetail([
        new THREE.CylinderGeometry(0.154, 0.188, 0.144, 14).translate(0, 0.823, 0.02),
        torsoRibbon(shape, [-0.248, 0.786], [-0.026, 0.48], 0.123, 0.011),
        torsoRibbon(shape, [0.244, 0.786], [-0.221, 0.214], 0.110, 0.014),
      ], inner, "sukuna-dark-inner-collar"));
      this.chest.add(joinedDetail([
        torsoRibbon(shape, [-0.270, 0.776], [-0.052, 0.46], 0.066, 0.020),
        torsoRibbon(shape, [0.262, 0.781], [-0.192, 0.226], 0.081, 0.023),
        torsoRibbon(shape, [-0.191, 0.232], [-0.246, 0.100], 0.077, 0.021),
      ], ivory, "sukuna-crossed-kimono-lapels"));
    } else if (isMahoraga) {
      const knotMat = celMat(0xd4c9b8);
      this.spine.add(joinedDetail([
        new THREE.CylinderGeometry(0.362, 0.325, 0.153, 14).scale(1.09, 1, 0.80).translate(0, 0.088, 0),
        tuft(-0.015, 0.062, 0.303, 0.14, 0.115, 0.078, 0.4),
        stripBetween([-0.01, 0.05, 0.30], [-0.11, -0.56, 0.289], 0.143, 0.045),
        stripBetween([0.06, 0.05, 0.326], [0.155, -0.42, 0.261], 0.109, 0.049),
      ], knotMat, "mahoraga-waist-knot", true));
    }

    // Flowing coat / haori tails
    this.coatTails = [];
    const coatPanels = isAgito || hasBattleClothes ? 0 : 4;
    for (let i = 0; i < coatPanels; i += 1) {
      const pivot = new THREE.Group();
      const angle = ((i - 1.5) / 1.5) * 0.92;
      pivot.position.set(Math.sin(angle) * 0.28, -0.02, -Math.cos(angle) * 0.20);
      const panelGeo = new THREE.BoxGeometry(0.26, 0.96, 0.04);
      panelGeo.translate(0, -0.48, 0);
      const panel = outlined(panelGeo, celMat(palette.coat), 1.022);
      pivot.add(panel);
      this.hips.add(pivot);
      this.coatTails.push(pivot);
    }

    // Neck & Sculpted Anime Head
    this.neck = new THREE.Group();
    this.neck.position.y = 0.84;
    this.chest.add(this.neck);

    const neckMesh = outlined(new THREE.CylinderGeometry(0.095, 0.115, 0.22, 12), celMat(palette.skin));
    neckMesh.position.y = 0.08;
    this.neck.add(neckMesh);

    if (!isAgito && !isMahoraga) {
      const headGeo = new THREE.SphereGeometry(0.25, 18, 16);
      headGeo.scale(0.88, 1.08, 0.92);
      const headMesh = outlined(headGeo, celMat(palette.skin));
      headMesh.position.y = 0.34;
      this.neck.add(headMesh);
      this.neck.add(joinedDetail([
        tuft(0,.303,.226,.030,.059,.039,-.08),
        tuft(-.21,.327,.009,.034,.061,.031,-.18),
        tuft(.21,.327,.009,.034,.061,.031,.18),
      ], headMesh.material, "fighter-facial-planes"));

      // Tapered anime chin
      const chin = outlined(new THREE.ConeGeometry(0.135, 0.15, 12), celMat(palette.skin), 1.02);
      chin.rotation.x = Math.PI;
      chin.position.set(0, 0.15, 0.06);
      this.neck.add(chin);
    }

    if (!isAgito && !isMahoraga) {
      const eyeInk = new THREE.MeshBasicMaterial({ color: 0x1b1b25 });
      const eyeWhite = celMat(0xf0ebdc);
      const eyeIris = new THREE.MeshBasicMaterial({ color: isGojo ? 0x30bcea : 0xbf3854 });
      const outline = [tuft(0,.222,.210,.050,.005,.006,isSukuna ? -.10 : .03)];
      const sclera = [], iris = [];
      for (const sign of [-1, 1]) {
        const x = sign * 0.099;
        const slant = sign * (isSukuna ? 0.18 : 0.12);
        outline.push(tuft(x, 0.375, 0.213, 0.075, 0.030, 0.036, slant));
        outline.push(tuft(sign*.10,.414,.208,.071,.009,.014,sign*(isSukuna ? .27 : .10)));
        outline.push(tuft(x-.004,.372,.271,.009,.011,.004,0));
        sclera.push(tuft(x, 0.371, 0.238, 0.056, 0.016, 0.018, slant));
        iris.push(tuft(x - 0.005, 0.371, 0.255, 0.024, 0.018, 0.010, 0));
      }
      this.neck.add(joinedDetail(outline, eyeInk, "fighter-eyes"));
      this.neck.add(joinedDetail(sclera, eyeWhite, "fighter-eye-whites"));
      this.neck.add(joinedDetail(iris, eyeIris, isGojo ? "gojo-six-eyes" : "fighter-irises"));
      if (isSukuna) {
        const marks = [
          stripBetween([-0.088, 0.469, 0.215], [0, 0.448, 0.247], 0.023, 0.016),
          stripBetween([0, 0.448, 0.247], [0.088, 0.469, 0.215], 0.023, 0.016),
          stripBetween([0, 0.474, 0.242], [0, 0.431, 0.247], 0.018, 0.014),
          stripBetween([-0.096, 0.322, 0.223], [0.096, 0.322, 0.223], 0.014, 0.019),
        ];
        for (const sign of [-1, 1]) {
          marks.push(stripBetween([sign * 0.189, 0.364, 0.186], [sign * 0.122, 0.323, 0.245], 0.022, 0.022));
          marks.push(stripBetween([sign * 0.157, 0.310, 0.216], [sign * 0.119, 0.267, 0.221], 0.020, 0.022));
          marks.push(stripBetween([sign * 0.176, 0.265, 0.183], [sign * 0.150, 0.236, 0.186], 0.018, 0.019));
        }
        this.neck.add(joinedDetail(marks, new THREE.MeshBasicMaterial({ color: 0x3b1222 }), "sukuna-face-markings"));
      }
    }

    if (isMahoraga) {
      const boneWhite = celMat(0xe3ded2);
      const faceBone = celMat(0xccc8bb);
      const wingShade = celMat(0xb4b1a7);
      this._mahoragaSwordMat = celMat(0xd6d7d1, 0x8c8770, 0.08);
      const plumes = [], spines = [], muscle = [], ribs = [];
      const innerMouth = new THREE.MeshBasicMaterial({ color: 0x28252c });
      for (const sign of [-1, 1]) {
        for (const [start, mid, tip, radius] of [
          [[0.09, 0.420, 0.205], [0.36, 0.70, 0.073], [0.64, 1.07, -0.12], 0.076],
          [[0.11, 0.390, 0.163], [0.46, 0.49, 0.133], [0.80, 0.74, 0.01], 0.062],
        ]) {
          const mirrored = ([x, y, z]) => point(sign * x, y, z);
          plumes.push(...connectRun([mirrored(start), mirrored(mid), mirrored(tip)], [radius, radius * 0.76, 0.004], 5));
          const inset = ([x, y, z]) => point(sign * x, y - 0.029, z + 0.046);
          spines.push(...connectRun([inset(start), inset(mid), inset(tip)], [0.028, 0.016, 0.003], 5));
        }
        muscle.push(tuft(sign * 0.218, 0.645, 0.148, 0.254, 0.157, 0.175, -sign * 0.14));
        muscle.push(tuft(sign * 0.404, 0.694, 0.016, 0.217, 0.179, 0.172, -sign * 0.33));
        for (let i = 0; i < 3; i += 1) {
          ribs.push(tuft(sign * (0.105 + i * 0.013), 0.485 - i * 0.115, 0.233 - i * 0.014,
            0.127 - i * 0.014, 0.061, 0.065, sign * 0.18));
        }
      }
      this.neck.add(joinedDetail([
        tuft(0, 0.393, 0.017, 0.154, 0.216, 0.20, 0),
        tuft(0, 0.241, 0.109, 0.138, 0.105, 0.141, 0),
        new THREE.ConeGeometry(0.118, 0.238, 5).rotateX(2.83).translate(0, 0.188, 0.118),
      ], faceBone, "mahoraga-eyeless-skull", true));
      this.neck.add(joinedDetail(plumes, boneWhite, "mahoraga-four-head-wings", true));
      this.neck.add(joinedDetail(spines, wingShade, "mahoraga-plume-spines"));
      this.neck.add(joinedDetail([tuft(0, 0.231, 0.239, 0.119, 0.048, 0.057, 0)], innerMouth, "mahoraga-jaw"));
      const teeth = [];
      for (let i = -3; i <= 3; i += 1) {
        teeth.push(new THREE.BoxGeometry(0.023, 0.035 - Math.abs(i) * 0.003, 0.024)
          .translate(i * 0.025, 0.236, 0.287 - Math.abs(i) * 0.010));
      }
      this.neck.add(joinedDetail(teeth, boneWhite, "mahoraga-teeth"));
      const crest = new THREE.CatmullRomCurve3([
        point(0, 0.47, -0.11), point(0, 0.56, -0.44), point(0.07, 0.49, -0.78), point(0.19, 0.23, -1.10),
      ]);
      const crestNodes = Array.from({ length: 10 }, (_, i) => crest.getPoint(i / 9));
      this.neck.add(joinedDetail(connectRun(crestNodes, crestNodes.map((_, i) => 0.117 * (1 - i / 10)), 6),
        boneWhite, "mahoraga-swept-crest", true));
      this.chest.add(joinedDetail(muscle, boneWhite, "mahoraga-shoulder-and-pectoral-mass"));
      this.chest.add(joinedDetail(ribs, faceBone, "mahoraga-rib-tendon-detail"));
    } else if (isAgito) {
      // Chapter 233's creature has a broad feathered mantle, goggle-like ringed
      // eyes, a hooked beak and a separate snake head, not a feline humanoid.
      const hideMat = celMat(0xd7d4c9);
      const featherMat = celMat(0xe7e1d3);
      const hornMat = celMat(0x272a32);
      const inkMat = new THREE.MeshBasicMaterial({ color: 0x23232b });
      const muzzleMat = celMat(0xf2ebd7);
      const horns = [], crown = [], mantle = [], shoulderRoots = [], bellyBands = [];
      const eyeSockets = [], eyeSurfaces = [], eyeGrooves = [];
      for (const sign of [-1, 1]) {
        horns.push(...connectRun([
          point(sign * 0.145, 0.53, -0.045), point(sign * 0.20, 0.77, -0.07),
          point(sign * 0.33, 1.00, -0.11), point(sign * 0.32, 1.10, -0.17),
        ], [0.071, 0.061, 0.035, 0.004]));
        const eyeX = sign * 0.172;
        eyeSockets.push(tuft(eyeX, 0.369, 0.196, 0.127, 0.136, 0.095, sign * 0.24));
        eyeSurfaces.push(tuft(eyeX, 0.373, 0.232, 0.095, 0.105, 0.091, sign * 0.24));
        for (const [radius, depth] of [[0.072, 0.298], [0.045, 0.314], [0.022, 0.320]]) {
          eyeGrooves.push(new THREE.TorusGeometry(radius, 0.008, 4, 12).scale(1, 1.10, 1)
            .rotateZ(sign * 0.10).rotateY(sign * 0.27).translate(eyeX, 0.378, depth));
        }
        for (let i = 0; i < 4; i += 1) {
          crown.push(tuft(sign * (0.22 + i * 0.042), 0.57 - i * 0.081, 0.003,
            0.068, 0.140 - i * 0.009, 0.08, -sign * (0.24 + i * 0.32)));
        }
        for (let i = 0; i < 6; i += 1) {
          const x = sign * (0.12 + i * 0.09);
          mantle.push(tuft(x, 0.87 - i * 0.018, 0.093 - i * 0.020,
            0.092, 0.17 + i * 0.008, 0.140, -sign * (0.22 + i * 0.12)));
          mantle.push(tuft(x * 1.06, 0.90 - i * 0.016, -0.088 - i * 0.016,
            0.097, 0.164 + i * 0.008, 0.119, -sign * (0.3 + i * 0.13)));
        }
        shoulderRoots.push(tuft(sign * 0.44, 0.76, -0.035, 0.25, 0.228, 0.22, -sign * 0.34));
        shoulderRoots.push(tuft(sign * 0.25, 0.77, 0.114, 0.195, 0.20, 0.18, -sign * 0.24));
        for (let i = 0; i < 3; i += 1) {
          bellyBands.push(tuft(sign * (0.23 - i * 0.043), 0.535 - i * 0.10, 0.200 - i * 0.013,
            0.121, 0.022 - i * 0.003, 0.032, sign * (0.38 + i * 0.18)));
        }
      }
      mantle.push(tuft(0, 0.74, 0.201, 0.097, 0.196, 0.10, 0));
      this.chest.add(joinedDetail(shoulderRoots, hideMat, "agito-shoulder-mass"));
      this.chest.add(joinedDetail(mantle, featherMat, "agito-ruff", true));
      this.chest.add(joinedDetail(bellyBands, inkMat, "agito-rib-markings"));
      this.neck.add(joinedDetail([
        tuft(0, 0.37, 0.035, 0.236, 0.248, 0.218, 0),
        tuft(0, 0.486, 0.037, 0.174, 0.172, 0.158, 0),
      ], hideMat, "agito-owl-skull", true));
      this.neck.add(joinedDetail(horns, hornMat, "agito-horns", true));
      this.neck.add(joinedDetail(crown, featherMat, "agito-crown"));
      this.neck.add(joinedDetail(eyeSockets, inkMat, "agito-eye-sockets"));
      this.neck.add(joinedDetail(eyeSurfaces, muzzleMat, "agito-ocular-discs"));
      this.neck.add(joinedDetail(eyeGrooves, inkMat, "agito-eye-grooves"));
      this.neck.add(joinedDetail([
        tuft(0, 0.229, 0.239, 0.112, 0.075, 0.137, 0),
        tuft(0, 0.306, 0.245, 0.119, 0.067, 0.135, 0),
        new THREE.ConeGeometry(0.095, 0.145, 5).scale(1, 1, 0.86).rotateX(2.22).translate(0, 0.272, 0.345),
      ], muzzleMat, "agito-hooked-beak", true));
      this.neck.add(joinedDetail([tuft(0, 0.254, 0.353, 0.088, 0.018, 0.035, 0)], inkMat, "agito-mouth-seam"));

      this.beastTail = new THREE.Group();
      this.beastTail.position.set(0, 0.04, -0.24);
      this.hips.add(this.beastTail);
      const curve = new THREE.CatmullRomCurve3([
        point(0, 0, 0), point(0.47, 0.06, -0.46), point(0.96, 0.32, -0.50),
        point(1.24, 0.62, -0.43), point(1.25, 0.93, -0.31), point(1.10, 1.09, -0.20),
      ]);
      const tailNodes = Array.from({ length: 15 }, (_, i) => curve.getPoint(i / 14));
      const tailRadii = tailNodes.map((_, i) => 0.127 - i * 0.0036);
      this.beastTail.add(joinedDetail(connectRun(tailNodes, tailRadii, 8), hideMat, "agito-tail", true));
      const scales = tailNodes.slice(2, -1).map((pos, i) => {
        const t = (i + 2) / 14;
        const q = new THREE.Quaternion().setFromUnitVectors(point(0, 0, 1), curve.getTangent(t).normalize());
        return new THREE.TorusGeometry(tailRadii[i + 2] * 0.985, 0.0105, 4, 10)
          .applyQuaternion(q).translate(...pos);
      });
      this.beastTail.add(joinedDetail(scales, celMat(0x878882), "agito-tail-scales"));
      const snake = new THREE.Group();
      snake.position.copy(tailNodes[14]);
      snake.rotation.y = -0.25;
      snake.name = "agito-serpent-head";
      snake.add(joinedDetail([
        tuft(0, 0.028, 0.073, 0.117, 0.096, 0.163, 0),
        tuft(0, -0.026, 0.152, 0.079, 0.045, 0.104, 0),
      ], muzzleMat, "agito-serpent-jaws", true));
      snake.add(joinedDetail([
        tuft(-0.10, 0.048, 0.086, 0.027, 0.022, 0.031, 0),
        tuft(0.10, 0.048, 0.086, 0.027, 0.022, 0.031, 0),
        tuft(0, -0.02, 0.202, 0.075, 0.013, 0.035, 0),
      ], inkMat, "agito-serpent-eyes"));
      this.beastTail.add(snake);
      const bolts = [];
      // Violet remains a tiny game accent; the panel supplies no color reference.
      for (const sign of [-1, 1]) {
        const points = [[0.21, 0.60, 0.236], [0.25, 0.53, 0.229], [0.16, 0.48, 0.221], [0.17, 0.41, 0.207]];
        for (let i = 1; i < points.length; i += 1) {
          const [x0, y0, z0] = points[i - 1];
          const [x1, y1, z1] = points[i];
          const dx = (x1 - x0) * sign, dy = y1 - y0;
          bolts.push(new THREE.BoxGeometry(Math.hypot(dx, dy), 0.010, 0.010)
            .rotateZ(Math.atan2(dy, dx)).translate((x0 + x1) * sign / 2, (y0 + y1) / 2, (z0 + z1) / 2));
        }
      }
      this.chest.add(joinedDetail(bolts, celMat(0x9887bc, 0x45326a, 0.22), "agito-lightning-markings"));
    } else {
      const hairMat = celMat(palette.hair);
      const undercut = celMat(isSukuna ? 0x332121 : 0xc9d3df);
      const skull = !isSukuna
        ? new THREE.SphereGeometry(0.265, 14, 12, 0, Math.PI * 2, 0, Math.PI * 0.60)
          .scale(0.94, 1, 0.99).rotateX(-0.54).translate(0, 0.397, -0.053)
        : tuft(0, 0.451, -0.071, 0.229, 0.19, 0.222, -0.05);
      this.neck.add(joinedDetail([
        skull, tuft(0, 0.325, -0.137, 0.213, 0.196, 0.126, 0),
      ], undercut, isSukuna ? "sukuna-dark-undercut" : "gojo-hair-shadow"));
      const strands = isSukuna
        ? [
          [-0.21, 0.47, -0.074, -1.16, 0.17, 0.69, 0.27, 0.10, 0.64],
          [-0.15, 0.542, 0.026, -0.93, -0.21, 0.36, 0.32, 0.108, 0.55],
          [-0.046, 0.568, 0.064, -0.81, -0.06, 0.16, 0.31, 0.109, 0.51],
          [0.054, 0.549, 0.057, -0.83, -0.13, -0.15, 0.34, 0.111, 0.60],
          [0.151, 0.509, 0.034, -0.94, 0.18, -0.37, 0.30, 0.10, 0.64],
          [0.195, 0.449, -0.051, -1.14, -0.18, -0.68, 0.30, 0.105, 0.64],
          [-0.147, 0.489, -0.14, -1.39, 0.15, 0.36, 0.26, 0.096, 0.60],
          [-0.038, 0.505, -0.19, -1.47, 0.12, 0.12, 0.32, 0.101, 0.63],
          [0.082, 0.482, -0.173, -1.31, 0.21, -0.33, 0.28, 0.104, 0.62],
          [0.21, 0.38, -0.12, -1.77, 0.08, -0.64, 0.24, 0.065, 0.59],
          [-0.205, 0.374, -0.116, -1.64, -0.21, 0.54, 0.22, 0.064, 0.56],
        ]
        : [
          [-0.10, 0.56, 0.12, 0.45, -0.40, 1.67, 0.20, 0.073, 0.57],
          [-0.056, 0.569, 0.18, 0.68, 0.71, 1.88, 0.221, 0.070, 0.61],
          [0.021, 0.559, 0.191, 0.22, -0.22, 2.67, 0.186, 0.072, 0.55],
          [0.071, 0.561, 0.174, -0.20, -0.10, -2.56, 0.186, 0.076, 0.64],
          [0.148, 0.546, 0.125, 0.19, -0.14, -2.13, 0.204, 0.078, 0.63],
          [-0.13, 0.572, 0.05, 0.09, 0.08, 0.93, 0.21, 0.10, 0.61],
          [-0.06, 0.62, 0.036, 0.39, 0.31, 0.44, 0.246, 0.085, 0.57],
          [0.04, 0.62, 0.00, -0.18, 0.21, -0.18, 0.22, 0.090, 0.66],
          [0.148, 0.554, 0.021, 0.13, -0.23, -0.71, 0.233, 0.090, 0.57],
          [-0.14, 0.530, -0.083, -0.70, -0.15, 0.62, 0.244, 0.084, 0.54],
          [-0.05, 0.57, -0.13, -0.96, 0.21, 0.25, 0.262, 0.099, 0.61],
          [0.059, 0.55, -0.14, -0.98, -0.21, -0.13, 0.264, 0.1, 0.63],
          [0.17, 0.49, -0.1, -0.96, -0.24, -0.62, 0.219, 0.090, 0.62],
          [-0.205, 0.37, 0.010, 2.38, 0.12, 0.20, 0.18, 0.061, 0.57],
          [0.205, 0.36, 0.010, 2.24, -0.12, -0.20, 0.17, 0.058, 0.59],
        ];
      const locks = strands.map(([x, y, z, rx, ry, rz, len, r, depth]) =>
        hairStrand(len, r, depth).rotateX(rx).rotateY(ry).rotateZ(rz).translate(x, y, z));
      this.neck.add(joinedDetail(locks, hairMat, isSukuna ? "sukuna-swept-spines" : "gojo-layered-white-bangs", true));
    }

    // Mahoraga golden Dharma Wheel
    this.wheel = null;
    if (isMahoraga) {
      const wheel = new THREE.Group();
      const goldMat = celMat(0xe2ba65, 0xa37830, 0.18);
      const wheelParts = [
        new THREE.TorusGeometry(0.520, 0.034, 6, 32),
        new THREE.TorusGeometry(0.450, 0.023, 6, 32),
        new THREE.SphereGeometry(0.102, 8, 6).scale(1, 1, 0.55),
      ];
      for (let i = 0; i < 8; i += 1) {
        const a = i * Math.PI / 4;
        wheelParts.push(new THREE.CylinderGeometry(0.024, 0.032, 0.62, 6)
          .translate(0, 0.305, 0).rotateZ(a));
        wheelParts.push(new THREE.SphereGeometry(0.109, 8, 6)
          .translate(0, 0.65, 0).rotateZ(a));
      }
      wheel.add(joinedDetail(wheelParts, goldMat, "mahoraga-eight-handles-wheel", true));
      const marker = new THREE.Mesh(new THREE.SphereGeometry(0.070, 8, 6),
        new THREE.MeshBasicMaterial({ color: 0xffe0a3, toneMapped: false }));
      marker.name = "mahoraga-wheel-turn-mark";
      marker.position.set(0, 0.67, 0.074);
      wheel.add(marker);
      wheel.position.set(0, 1.79, -0.41);
      wheel.rotation.x = 0.80;
      this.chest.add(wheel);
      this.wheel = wheel;
      this.wheelMarker = marker;
      this.wheelMaterial = goldMat;
      this.wheelCue = new AdaptationWheelMotion(globalThis.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches);
    }

    // Shoulders + Arms with rounded deltoids
    const armMat = celMat(palette.sleeve);
    const handMat = celMat(palette.skin);
    const deltoidGeo = new THREE.SphereGeometry((isGojo ? 0.109 : 0.135) * shape.arm, 12, 10);

    this.leftShoulder = new THREE.Group();
    this.leftShoulder.position.set(-shape.shoulder, 0.70, 0);
    this.chest.add(this.leftShoulder);
    this.leftShoulder.add(outlined(deltoidGeo, armMat));
    this.leftShoulder.add(makeTaperedLimb(0.58, 0.105, 0.09, armMat, shape.arm));

    this.leftElbow = new THREE.Group();
    this.leftElbow.position.y = -0.58;
    this.leftShoulder.add(this.leftElbow);
    this.leftElbow.add(makeTaperedLimb(0.56, 0.09, 0.075, armMat, shape.arm));

    this.leftHand = new THREE.Group();
    this.leftHand.position.y = -0.58;
    this.leftElbow.add(this.leftHand);
    this.leftHandDefault = outlined(new THREE.SphereGeometry(0.088, 10, 10), handMat);
    this.leftHand.add(this.leftHandDefault);

    this.rightShoulder = new THREE.Group();
    this.rightShoulder.position.set(shape.shoulder, 0.70, 0);
    this.chest.add(this.rightShoulder);
    this.rightShoulder.add(outlined(deltoidGeo, armMat));
    this.rightShoulder.add(makeTaperedLimb(0.58, 0.105, 0.09, armMat, shape.arm));

    this.rightElbow = new THREE.Group();
    this.rightElbow.position.y = -0.58;
    this.rightShoulder.add(this.rightElbow);
    this.rightElbow.add(makeTaperedLimb(0.56, 0.09, 0.075, armMat, shape.arm));

    this.rightHand = new THREE.Group();
    this.rightHand.position.y = -0.58;
    this.rightElbow.add(this.rightHand);
    this.rightHandDefault = outlined(new THREE.SphereGeometry(0.088, 10, 10), handMat);
    this.rightHand.add(this.rightHandDefault);
    if (isSukuna) {
      // An edge-on open hand (four fingers together, thumb tucked),
      // not the rounded guard fist with a different wrist angle.
      this.cleaveKnifeHand = joinedDetail([
        new THREE.BoxGeometry(.115, .145, .065).translate(0, -.031, 0),
        ...[.094, .111, .108, .083].map((length, i) =>
          new THREE.BoxGeometry(.023, length, .044).translate((i - 1.5) * .027, -.10 - length / 2, 0)),
        new THREE.BoxGeometry(.043, .065, .036).rotateZ(-.38).translate(-.053, -.047, .018),
      ], handMat, "cleave-open-knife-hand", true);
      this.cleaveKnifeHand.visible = false;
      this.rightHand.add(this.cleaveKnifeHand);
      this.furnaceLeftPalm = joinedDetail([
        new THREE.BoxGeometry(.138,.149,.071).translate(0,-.037,0),
        ...[.091,.108,.104,.08].map((len,i) =>
          new THREE.BoxGeometry(.025,len,.046).rotateZ((i-1.5)*.10).translate((i-1.5)*.035,-.103-len/2,.016)),
        new THREE.BoxGeometry(.045,.071,.043).rotateZ(.70).translate(.077,-.051,.019),
      ], handMat, "furnace-channeling-palm", true);
      this.furnaceLeftPalm.visible = false;
      this.leftHand.add(this.furnaceLeftPalm);
    }

    if (hasBattleClothes) {
      const cuff = celMat(isGojo ? palette.jacket : isSukuna ? 0xe9ddcc : 0xbdb5a7);
      const ink = celMat(0x271f25);
      for (const [side, shoulder, elbow] of [
        [-1, this.leftShoulder, this.leftElbow], [1, this.rightShoulder, this.rightElbow],
      ]) {
        if (isGojo) {
          shoulder.add(joinedDetail([
            tuft(0, -0.009, 0, 0.155, 0.151, 0.153, side * 0.05),
            new THREE.CylinderGeometry(0.147, 0.116, 0.149, 12).translate(0, -0.155, 0),
          ], cuff, "gojo-short-sleeve", true));
        } else if (isSukuna) {
          shoulder.add(joinedDetail([tuft(-side * 0.060, 0.005, -0.016, 0.133, 0.195, 0.14, side * 0.08)],
            cuff, "sukuna-kimono-shoulder-fold"));
          shoulder.add(joinedDetail([
            new THREE.TorusGeometry(0.066, 0.013, 5, 16)
              .rotateY(side * Math.PI / 2).translate(side * 0.154, -0.056, 0),
            new THREE.SphereGeometry(0.028, 9, 6).scale(0.46, 1, 1).translate(side * 0.158, -0.056, 0),
            new THREE.CylinderGeometry(0.122, 0.117, 0.040, 12, 1, true).translate(0, -0.198, 0),
            new THREE.CylinderGeometry(0.116, 0.112, 0.032, 12, 1, true).translate(0, -0.277, 0),
          ], ink, "sukuna-upper-arm-curse-marks"));
          elbow.add(joinedDetail([
            new THREE.CylinderGeometry(0.084, 0.081, 0.041, 12, 1, true).translate(0, -0.479, 0),
            new THREE.CylinderGeometry(0.083, 0.079, 0.031, 12, 1, true).translate(0, -0.550, 0),
          ], ink, "sukuna-wrist-curse-marks"));
        } else {
          shoulder.add(joinedDetail([
            tuft(-side * 0.044, -0.163, 0.054, 0.151, 0.244, 0.134, -side * 0.10),
            tuft(side * 0.053, -0.183, -0.023, 0.135, 0.234, 0.131, side * 0.12),
          ], armMat, "mahoraga-arm-muscle"));
          elbow.add(joinedDetail([
            new THREE.CylinderGeometry(0.130, 0.116, 0.086, 10).translate(0, -0.211, 0),
            new THREE.CylinderGeometry(0.111, 0.10, 0.094, 10).translate(0, -0.368, 0),
            new THREE.CylinderGeometry(0.101, 0.098, 0.067, 10).translate(0, -0.490, 0),
          ], cuff, "mahoraga-forearm-wraps"));
        }
      }
    }

    if (isAgito) {
      for (const [sign, shoulder, elbow, hand] of [
        [-1, this.leftShoulder, this.leftElbow, this.leftHand],
        [1, this.rightShoulder, this.rightElbow, this.rightHand],
      ]) {
        shoulder.add(joinedDetail([
          tuft(sign * 0.07, -0.07, 0, 0.18, 0.235, 0.16, sign * 0.19),
          tuft(sign * 0.12, -0.21, 0.045, 0.125, 0.208, 0.116, sign * 0.16),
          tuft(sign * 0.105, -0.10, -0.10, 0.128, 0.202, 0.117, sign * 0.52),
        ], armMat, "agito-wing-mantle", true));
        elbow.add(joinedDetail([
          tuft(sign * 0.037, -0.19, 0, 0.108, 0.21, 0.119, sign * 0.17),
          tuft(sign * 0.06, -0.28, -0.037, 0.091, 0.166, 0.087, sign * 0.18),
        ], armMat, "agito-forearm-tendon"));
        hand.scale.set(1.11, 1.15, 1.07);
      }
    }

    const legMat = celMat(palette.pants);
    const bootMat = celMat(isAgito || isMahoraga ? palette.skin : 0x171a22);
    const shinMat = isAgito || isMahoraga ? bootMat : legMat;
    const thighGeometry = () => hasBattleClothes
      ? clothLimb(shape, 0.86, isMahoraga ? 0.295 : isSukuna ? 0.238 : 0.241, legMat,
        isMahoraga ? "mahoraga-black-hakama" : isSukuna ? "sukuna-ivory-trousers" : "gojo-wide-white-trousers")
      : makeTaperedLimb(0.86, 0.14, 0.105, legMat, shape.thigh);
    const shinGeometry = () => isGojo || isSukuna
      ? clothLimb(shape, 0.84, 0.208, shinMat, "gathered-trouser-leg", true)
      : makeTaperedLimb(0.84, isAgito ? 0.14 : isMahoraga ? 0.16 : 0.105, isMahoraga ? 0.112 : 0.082,
        shinMat, isAgito ? 0.98 : shape.thigh);
    const footGeometry = () => isAgito || isMahoraga
      ? tuft(0, 0, 0, isMahoraga ? 0.148 : 0.116, 0.075, 0.201, 0)
      : hasBattleClothes
        ? tuft(0, 0, 0, 0.123, 0.066, 0.199, 0)
        : new THREE.BoxGeometry(0.18, 0.14, 0.36);

    this.leftHip = new THREE.Group();
    this.leftHip.position.set(-shape.stance, -0.06, 0);
    this.hips.add(this.leftHip);
    this.leftHip.add(thighGeometry());

    this.leftKnee = new THREE.Group();
    this.leftKnee.position.y = -0.86;
    this.leftHip.add(this.leftKnee);
    this.leftKnee.add(shinGeometry());
    const leftBoot = outlined(footGeometry(), bootMat);
    leftBoot.position.set(0, -0.86, 0.09);
    this.leftKnee.add(leftBoot);

    this.rightHip = new THREE.Group();
    this.rightHip.position.set(shape.stance, -0.06, 0);
    this.hips.add(this.rightHip);
    this.rightHip.add(thighGeometry());

    this.rightKnee = new THREE.Group();
    this.rightKnee.position.y = -0.86;
    this.rightHip.add(this.rightKnee);
    this.rightKnee.add(shinGeometry());
    const rightBoot = outlined(footGeometry(), bootMat);
    rightBoot.position.set(0, -0.86, 0.09);
    this.rightKnee.add(rightBoot);
    // Only the two small sole meshes (including their visible outline), not
    // the whole actor, are needed for a post-pose foot contact constraint.
    this.soles = [leftBoot.children[0], rightBoot.children[0]];

    if (isAgito) {
      const clawMat = celMat(0xa7a398);
      for (const [side, foot] of [["left", this.leftKnee], ["right", this.rightKnee]]) {
        const claws = [-0.065, 0, 0.065].map((x) =>
          new THREE.ConeGeometry(0.034, 0.16, 4).rotateX(Math.PI / 2).translate(x, -0.88, 0.25)
        );
        foot.add(joinedDetail(claws, clawMat, `agito-${side}-claws`));
      }
    }

    // Crisp hand-attached orbs (compact 0.18m radius so they NEVER obscure the face!)
    const orbGeo = new THREE.SphereGeometry(0.18, 16, 16);
    this.leftHandOrb = new THREE.Mesh(
      orbGeo,
      new THREE.MeshBasicMaterial({
        color: new THREE.Color(0x4de8ff).multiplyScalar(1.3),
        transparent: true,
        opacity: 0.88,
        depthWrite: false,
      }),
    );
    this.leftHandOrb.visible = false;
    this.leftHand.add(this.leftHandOrb);
    this.fusedHandOrb = makePurpleEnergy();
    this.fusedHandOrb.visible=false;
    this.chest.add(this.fusedHandOrb);
    this.handMidpoint = new THREE.Vector3();

    this.rightHandOrb = new THREE.Mesh(
      orbGeo,
      new THREE.MeshBasicMaterial({
        color: new THREE.Color(0xff2e5b).multiplyScalar(1.3),
        transparent: true,
        opacity: 0.88,
        depthWrite: false,
      }),
    );
    this.rightHandOrb.visible = false;
    this.rightHand.add(this.rightHandOrb);

    if (isMahoraga) {
      // The sword is strapped to the right forearm, not floating from the fist.
      const edge = [
        point(0.112, -0.19, 0.06), point(0.132, -0.57, 0.085),
        point(0.145, -1.20, 0.13), point(0.156, -1.48, 0.16),
      ];
      const bladeParts = connectRun(edge, [0.121, 0.136, 0.084, 0.003], 4);
      const holder = joinedDetail(bladeParts, this._mahoragaSwordMat, "mahoraga-extermination-sword", true);
      // Compress the diamond section to a narrow blade plus strong reflective edge.
      holder.scale.set(0.74, 1, 1);
      this.rightElbow.add(holder);
    }

    // Short flame envelope gathered at the palms. The released projectile
    // belongs exclusively to authoritative projectile telemetry.
    this.furnaceFlame = makeFurnaceEmber(.62);
    this.furnaceFlame.rotation.x = -.24;
    this.furnaceFlame.position.set(0, -.10, .15);
    this.furnaceFlame.visible = false;

    // Gojo = Limitless Blue Spatial Shockwave Ring (NEVER a sword slash!); Sukuna = crimson razor slash smear
    const strokes = isGojo
      ? [comboStroke(.94,1.04,5.35,.35), comboStroke(.86,.90,3.25,-.86)]
      : [comboStroke(1.16,1.40,2.32,-.12), comboStroke(1.48,1.58,1.86,.12),
         comboStroke(1.64,1.69,1.42,.28)];
    const smearGeo = mergeGeometries(strokes);
    strokes.forEach(geometry => geometry.dispose());
    this.smearMat = new THREE.MeshBasicMaterial({
      color: new THREE.Color(preset === "gojo_satoru" ? 0x48e8ff : 0xff2848),
      transparent: true,
      opacity: 0.0,
      side: THREE.DoubleSide,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    this.smearArc = new THREE.Mesh(smearGeo, this.smearMat);
    this.smearArc.position.set(0, 2.2, 0.85);
    this.root.add(this.smearArc);

    // Unlimited Void Infinite-Information Overload Halos (shown when paralyzed by Unlimited Void!)
    this.voidStunGroup = new THREE.Group();
    this.voidStunGroup.visible = false;
    this.voidStunRings = [];
    {
      const r = new THREE.Mesh(
        new THREE.TorusGeometry(0.68, 0.018, 6, 32),
        new THREE.MeshBasicMaterial({
          color: 0x7ef2ff,
          transparent: true,
          opacity: 0.62,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        }),
      );
      r.position.y = 2.15;
      r.rotation.x = Math.PI * 0.5;
      this.voidStunGroup.add(r);
      this.voidStunRings.push(r);
    }
    this.root.add(this.voidStunGroup);

    // Post-Domain Cursed Technique Burnout (术式熔断) flickering crimson-ash circuit rings
    this.burnoutGroup = new THREE.Group();
    this.burnoutGroup.visible = false;
    this.burnoutRings = [];
    {
      const br = new THREE.Mesh(
        new THREE.TorusGeometry(0.58, 0.015, 5, 24),
        new THREE.MeshBasicMaterial({
          color: 0xff3b5c,
          transparent: true,
          opacity: 0.36,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        }),
      );
      br.position.y = 1.28;
      br.rotation.x = Math.PI * 0.5;
      this.burnoutGroup.add(br);
      this.burnoutRings.push(br);
    }
    this.root.add(this.burnoutGroup);

    this.rigBinding = bindArenaRig(this);
    this.rigBinding.socket("cast_left").add(this.leftHandOrb);
    this.rigBinding.socket("cast_right").add(this.rightHandOrb);
    this.rigBinding.socket("cast_left").add(this.furnaceFlame);
    const mountedSword = this.rightElbow.getObjectByName("mahoraga-extermination-sword");
    if (mountedSword?.parent === this.rightElbow) {
      this.rigBinding.socket("grip_forearm_right").add(mountedSword);
    }
    this.root.scale.set(...shape.scale).multiplyScalar(1.45);
    this.scene.add(this.root);
    // Measure the sculpt in its rest stance once. Using the animated eyes each
    // frame would make a player's view tilt and bounce with every flinch.
    this.root.updateWorldMatrix(true,true);
    const heel=Math.min(...this.soles.map(sole=>new THREE.Box3().setFromObject(sole,true).min.y));
    // Mahoraga’s floating wheel and head wings do not define its body collider.
    const bodyHead = isMahoraga ? this.neck.getObjectByName("mahoraga-eyeless-skull") : this.neck;
    const headTop=new THREE.Box3().setFromObject(bodyHead ?? this.neck,true).max.y;
    this.standingBodyHeight=Math.max(.01,headTop-heel);
    const eyes = (isGojo || isSukuna) && this.neck.getObjectByName("fighter-eyes");
    if (eyes) {
      const box=new THREE.Box3().setFromObject(eyes,true);
      this.standingEyeHeight=(box.min.y+box.max.y)*.5-heel;
    }

    this.zoneRim = (isGojo || isSukuna) ? bindFighterRim(this.root, isGojo ? 0x72c9ff : 0xef697c) : null;
    this.cleaveParts = bindRigCleaveParts(this);
    this.afterimages = [];
    this.lastAfterimageAt = 0;
  }

  clearCleaveMarks() {
    this.cleaveParts?.clear();
  }

  paintCleave(event, roll, age, ink, flash, camera) {
    if (!this.cleaveParts || !this.root.visible) return false;
    return this.cleaveParts.paint(event, roll, age, ink, flash, camera);
  }

  _paletteFor(preset) {
    if (preset === "gojo_satoru") {
      return {
        jacket: 0x232731,
        sleeve: 0xe4c8b8,
        coat: 0x12192c,
        pants: 0xe7e9e7,
        sash: 0x5cf4ff,
        skin: 0xf6e2d8,
        hair: 0xf2f7ff,
        accent: 0x5cf4ff,
      };
    }
    if (preset === "ryomen_sukuna") {
      return {
        jacket: 0xd1c8bb,
        sleeve: 0xe5c4b1,
        coat: 0x312a2b,
        pants: 0xc9beb0,
        sash: 0x26242a,
        skin: 0xe9ccbb,
        hair: 0x985e67,
        accent: 0xff2b55,
      };
    }
    if (preset === "mahoraga") {
      return {
        jacket: 0xd5d0c3,
        sleeve: 0xdcd8ca,
        coat: 0x261f2c,
        pants: 0x23232b,
        sash: 0xffd45c,
        skin: 0xdedacf,
        hair: 0xffffff,
        accent: 0xffd45c,
      };
    }
    if (preset === "merged_beast_agito") {
      return {
        jacket: 0xc9c6bb,
        sleeve: 0xd9d3c4,
        coat: 0x24262d,
        pants: 0x20212a,
        sash: 0x8575aa,
        skin: 0xd1c9b6,
        hair: 0xede5d6,
        accent: 0xab9ad2,
      };
    }
    return {
      jacket: 0x2c2042,
      sleeve: 0x352552,
      coat: 0x1d1430,
      pants: 0x140e21,
      sash: 0xb78cff,
      skin: 0xe6d6f5,
      hair: 0xd0b3ff,
      accent: 0xb78cff,
    };
  }

  _spawnAfterimage() {
    if (this.afterimages.length >= 3) return;
    const ghost = new THREE.Group();
    ghost.position.copy(this.root.position);
    ghost.rotation.copy(this.root.rotation);
    ghost.scale.copy(this.root.scale);

    const mat = new THREE.MeshBasicMaterial({
      color: this.accentHex,
      transparent: true,
      opacity: 0.22,
      depthWrite: false,
    });
    const torso = new THREE.Mesh(new THREE.CapsuleGeometry(0.28, 0.85, 6, 8), mat);
    torso.position.y = 2.15;
    torso.rotation.x = 0.55;
    ghost.add(torso);
    const head = new THREE.Mesh(new THREE.SphereGeometry(0.23, 8, 8), mat);
    head.position.set(0, 2.95, 0.34);
    ghost.add(head);

    this.scene.add(ghost);
    this.afterimages.push({ mesh: ghost, mat, life: 0.20, maxLife: 0.20 });
  }

  update(actorState, actionInfo, dt, adaptation = null, duel = false, slash = null) {
    if (duel) {
      if (this.duelActorId !== actorState.id) this.duelMotion.reset();
      this.duelActorId = actorState.id;
      if (!actionInfo?.motion) actionInfo = this.duelMotion.motion(actorState, actionInfo, dt);
      this.duelDisplay = {
        action: actionInfo.action,
        progress: actionInfo.progress ?? null,
        skill: actionInfo.skill ?? actorState.skill_windup?.skill ?? actorState.duel_intent?.skill ?? null,
        intent: actionInfo.intent || null,
      };
    } else if (this.duelActorId !== undefined) {
      this.duelMotion.reset();
      this.duelActorId = undefined;
      this.duelDisplay = null;
    }
    const native = actorState.skill_windup;
    const nativeRelease = actorState.skill_release;
    const canChop = !/^(?:hit|stun)/.test(actorState.pose);
    const cue = actorState.combat_motion;
    const gojoCue = this.preset === "gojo_satoru" && gojoCastKind(cue?.skill);
    if (canChop && gojoCue && !slash?.skillAB && !actionInfo?.motion &&
        [undefined,"idle","run","duel_stride","duel_read"].includes(actionInfo?.action) &&
        ["windup","release"].includes(cue.stage)) {
      const key = gojoCue === "void" ? "void_seal" : gojoCue;
      actionInfo = { action:"cast_"+key+(cue.stage === "release" ? "_release" : ""),
        progress:cue.p,skill:cue.skill };
    }
    if (canChop && native?.skill === "cleave" && native.remaining > 0) {
      // Distinct shoulder/hand leading silhouette, from this caster's own
      // reported wind-up; no outstretched attack on announced cancel.
      const key = `${actorState.id}:${native.id}`;
      if (key !== this.cleaveWindupKey) {
        this.cleaveWindupKey = key;
        this.cleaveWindupTotal = native.duration > 0 ? native.duration : native.remaining;
      }
      actionInfo = {
        action: "native_cleave_windup",
        progress: THREE.MathUtils.clamp(1 - native.remaining / this.cleaveWindupTotal, 0, 1),
      };
    } else {
      this.cleaveWindupKey = "";
      if (canChop && nativeRelease?.skill === "cleave" && nativeRelease.remaining > 0 && nativeRelease.duration > 0) {
        actionInfo = { action: "native_cleave_chop",
          progress: THREE.MathUtils.clamp(1 - nativeRelease.remaining / nativeRelease.duration, 0, 1) };
      } else if (canChop && slash?.followThrough?.skill === "cleave") {
        // Legacy/direct diagnostic casts only tell us the confirmed contact.
        actionInfo = { action: "native_cleave_chop", progress: .27 + slash.followThrough.progress * .73 };
      }
    }
    if (canChop && slash?.followThrough?.skill==="dismantle")
      actionInfo={action:"native_wrist_release",progress:slash.followThrough.progress};
    if (native?.skill === "fuga_flame" && native.remaining > 0 && canChop
        && !actionInfo?.action?.startsWith("cast_fuga_bow")) {
      if (this.furnaceWindup?.id !== native.id) {
        this.furnaceWindup = { id: native.id, duration: native.duration > 0 ? native.duration : native.remaining };
      }
      actionInfo = { action:"cast_fuga_bow", progress:THREE.MathUtils.clamp(1-native.remaining/this.furnaceWindup.duration,0,1) };
    } else if (native?.skill !== "fuga_flame") {
      this.furnaceWindup = null;
    }
    const targetPos = new THREE.Vector3(
      actorState.pos[0],
      duelRigGround(actorState),
      actorState.pos[2],
    );
    const followSpeed = actionInfo?.dashing ? 28.0 : 18.0;
    if (this.stride) this.stride.path.present(this.root.position, actorState, slash?.frameStart);
    else this.root.position.lerp(targetPos, 1 - Math.exp(-followSpeed * dt));
    // The engine already integrates jumps and falls. Don't blend the soles
    // through a solid roof when the authoritative support rises this tick.
    this.root.position.y = targetPos.y;

    const bodyScale=Number.isFinite(actorState.body_height)&&actorState.body_height>0 ?
      actorState.body_height/this.standingBodyHeight : (actorState.scale ?? 1.0);
    const targetScale = 1.45 * bodyScale;
    this.scaleTarget.set(...this.shape.scale).multiplyScalar(targetScale);
    this.root.scale.lerp(this.scaleTarget, 1 - Math.exp(-10 * dt));

    let dyaw = ((actorState.yaw - this.root.rotation.y + Math.PI * 3) % (Math.PI * 2)) - Math.PI;
    this.root.rotation.y += dyaw * (1 - Math.exp(-16 * dt));

    // An automatic wheel turn is not a voluntary action. Stun freezes the body only.
    if (this.wheel) {
      this.wheelCue.sync(adaptation);
      this.wheelCue.step(dt);
      this.wheel.rotation.z = this.wheelCue.rotation;
      this.wheelMaterial.emissiveIntensity = 0.18 + 0.55 * this.wheelCue.pulse;
      this.wheelMarker.scale.setScalar(1 + 0.17 * this.wheelCue.pulse);
    }

    const voidLocked = actorState.void_control?.active ?? actorState.void_controlled ?? false;
    // Preserve the last visible articulated pose only on confirmed sure-hit
    // exposure; support/root transform continues to follow the server.
    if (voidLocked && this.voidPoseReady) {
      this.smearMat.opacity = 0;
      return;
    }
    this.voidPoseReady = true;
    const action = actorState.pose === "climb" ? "climb" : actionInfo?.action || actorState.pose || "idle";
    const p = actionInfo?.progress ?? 0.0;
    const gojoAction = this.preset==="gojo_satoru" && actorState.pose!=="hit" && actorState.pose!=="stun"
      ? /^cast_(blue|red|purple|void_seal)(?:_release)?$/.exec(action) : null;
    const basic = actorState.pose === "stun" ? null : sampleBasicAttack(actionInfo?.motion, p);
    this.basicMotion = basic ? actionInfo.motion : null;
    const now = performance.now() * 0.001;

    this.rigBinding.resetCorePose();
    if (this.cleaveKnifeHand && !this.nativeVoxelHands) {
      const furnace = action === "cast_fuga_bow" || action === "cast_fuga_bow_release";
      this.cleaveKnifeHand.visible = furnace || action === "native_wrist_release" || action === "native_cleave_windup" || action === "native_cleave_chop";
      this.rightHandDefault.visible = !this.cleaveKnifeHand.visible;
      this.furnaceLeftPalm.visible = furnace;
      this.leftHandDefault.visible = !furnace;
    }

    this.leftHandOrb.visible = false;
    this.fusedHandOrb.visible = false;
    this.rightHandOrb.visible = false;
    this.rightHandOrb.scale.setScalar(1);
    this.furnaceFlame.visible = false;
    this.smearMat.opacity = 0.0;
    this.smearArc.scale.setScalar(1.0);

    if (action === "climb") {
      const step = Math.sin(now * 14);
      this.spine.rotation.set(.32, .16 * step, .08 * step);
      this.neck.rotation.x = -.28;
      this.leftShoulder.rotation.set(-1.56 - .44 * step, .11, .28);
      this.rightShoulder.rotation.set(-1.56 + .44 * step, -.11, -.28);
      this.leftElbow.rotation.x = -.78 + .22 * step;
      this.rightElbow.rotation.x = -.78 - .22 * step;
      this.leftHip.rotation.x = -.44 + .51 * step;
      this.rightHip.rotation.x = -.44 - .51 * step;
      this.leftKnee.rotation.x = .56 + .38 * step;
      this.rightKnee.rotation.x = .56 - .38 * step;
    } else if (action === "duel_stride") {
      // Feet advance with real root travel rather than looping at a fixed
      // world-clock speed while the fighter is planting or watching.
      const lead = this.preset === "gojo_satoru" ? -1 : 1;
      const stride = Math.sin(p);
      this.hips.position.y = 1.73 + 0.045 * Math.abs(stride);
      this.spine.rotation.set(0.21, 0.22 * lead, 0.03 * stride);
      this.leftShoulder.rotation.set(-0.75 + 0.14 * stride, 0.24, 0.20);
      this.rightShoulder.rotation.set(-0.73 - 0.14 * stride, -0.22, -0.19);
      this.leftElbow.rotation.x = -1.13;
      this.rightElbow.rotation.x = -1.21;
      this.leftHip.rotation.x = 0.46 * stride;
      this.rightHip.rotation.x = -0.46 * stride;
      this.leftKnee.rotation.x = 0.19 + Math.max(0, -stride * 0.30);
      this.rightKnee.rotation.x = 0.19 + Math.max(0, stride * 0.30);
    } else if (action === "duel_evade") {
      const side = actionInfo.side ?? 1;
      const drift = 1 - THREE.MathUtils.smoothstep(p, .34, 1);
      this.hips.position.y = 1.73 - 0.32 * drift;
      this.hips.rotation.z = -side * 0.16 * drift;
      this.spine.rotation.set(0.16, -side * .30 * drift, -side * .38 * drift);
      this.neck.rotation.z = side * .16 * drift;
      this.leftShoulder.rotation.set(-.72, 0.38, 0.27 + .30 * drift);
      this.rightShoulder.rotation.set(-.74, -.36, -.24 - .25 * drift);
      this.leftElbow.rotation.x = -1.42;
      this.rightElbow.rotation.x = -1.35;
      this.leftHip.rotation.set(-.2, 0, .25 + drift * (side < 0 ? .34 : .08));
      this.rightHip.rotation.set(.2, 0, -.25 - drift * (side > 0 ? .34 : .08));
      this.leftKnee.rotation.x = .35 + .34 * drift;
      this.rightKnee.rotation.x = .36 + .38 * drift;
    } else if (action === "duel_read") {
      // Weight stays back and lead hand sits loose until authority says he
      // actually committed a guard or moved. A read isn't already an evade.
      const watch = THREE.MathUtils.smoothstep(p, 0, 1);
      this.hips.position.y = 1.85 - .08 * watch;
      this.spine.rotation.set(-.04, -.37 + .1 * watch, -.095);
      this.neck.rotation.set(.045, .32, .03);
      this.leftShoulder.rotation.set(-.48 - .31 * watch, .31, .23);
      this.leftElbow.rotation.x = -1.02;
      this.rightShoulder.rotation.set(-.27, -.12, -.18);
      this.rightElbow.rotation.x = -.54;
      this.leftHip.rotation.set(-.16, 0, .14);
      this.rightHip.rotation.set(.30, 0, -.13);
      this.leftKnee.rotation.x = .20;
      this.rightKnee.rotation.x = .41;
    } else if (action === "duel_guard") {
      const settle = 1 - THREE.MathUtils.smoothstep(p, .51, 1) * .35;
      this.hips.position.y = 1.84 - .36 * settle;
      this.spine.rotation.set(.24 * settle, -.22, -.15);
      this.neck.rotation.x = -.12;
      this.leftShoulder.rotation.set(-1.32, .60, .19);
      this.rightShoulder.rotation.set(-.92, -.53, -.14);
      this.leftElbow.rotation.x = -1.57;
      this.rightElbow.rotation.x = -1.45;
      this.leftHip.rotation.set(-.33, 0, .14);
      this.rightHip.rotation.set(.28, 0, -.17);
      this.leftKnee.rotation.x = .54;
      this.rightKnee.rotation.x = .48;
    } else if (action==="native_wrist_release") {
      const flick=1-THREE.MathUtils.smoothstep(p,.22,1);
      this.spine.rotation.y=.14*flick;
      this.rightShoulder.rotation.set(-.61-.34*flick,.28*flick,-.22);
      this.rightElbow.rotation.set(-.94+.60*flick,.14+.32*flick,-.32*flick);
      this.rightHand.rotation.set(.05-.34*flick,.22*flick,-.46*flick);
    } else if (action === "native_cleave_windup" || action === "native_cleave_chop") {
      // Load the open, edge-on palm beside the right shoulder. On
      // authoritative release slice down and across; never hold onto a target.
      const release = action === "native_cleave_chop";
      const lift = release ? 1 : THREE.MathUtils.smoothstep(p, 0, .89);
      const sweep = release ? THREE.MathUtils.smoothstep(p, 0, .62) : 0;
      const recover = release ? THREE.MathUtils.smoothstep(p, .62, 1) : 0;
      this.hips.position.y = 1.71 - .14 * lift - .12 * sweep + .15 * recover;
      this.spine.rotation.set(.03 + .31 * sweep - .19 * recover, .47 * lift - 1.13 * sweep + .49 * recover, -.11 * lift + .31 * sweep - .16 * recover);
      this.neck.rotation.y = -.38 * lift + .78 * sweep - .32 * recover;
      this.rightShoulder.rotation.set(-.44 - 1.17 * lift + .31 * sweep + .53 * recover,
        -.13 + .66 * lift - 1.18 * sweep + .36 * recover,
        -.13 - .48 * lift + .76 * sweep - .27 * recover);
      this.rightElbow.rotation.x = -.76 - .97 * lift + 1.43 * sweep - .59 * recover;
      this.rightHand.rotation.set(.09 + .31 * lift - .60 * sweep, .19 + .69 * sweep, .23 + .71 * lift - 1.28 * sweep);
      this.leftShoulder.rotation.set(-.55, .27, .26);
      this.leftElbow.rotation.x = -1.25;
      this.leftHip.rotation.set(-.14 - .39 * sweep, 0, .15);
      this.rightHip.rotation.set(.14 + .30 * sweep, 0, -.15);
      this.leftKnee.rotation.x = .25 + .29 * sweep;
      this.rightKnee.rotation.x = .25 + .21 * lift - .08 * recover;
    } else if (action === "duel_prepare" || action === "duel_recover_strike") {
      const release = action === "duel_recover_strike";
      const form = actionInfo.form;
      const load = THREE.MathUtils.smoothstep(p, 0, .55);
      const swing = release ? 1 - THREE.MathUtils.smoothstep(p, .14, 1) : 0;
      const muscle = release ? swing : .25 + .75 * load;
      const projection = form === "project" || form === "technique";
      this.hips.position.y = 1.81 - muscle * (projection ? .18 : .37);
      this.spine.rotation.set(.10 + swing * .26, (release ? .52 : -.76) * muscle, -.13 * muscle);
      this.neck.rotation.y = (release ? -.36 : .42) * muscle;
      this.leftShoulder.rotation.set(-.64 - .36 * muscle, .40 * muscle, .35);
      this.leftElbow.rotation.x = -1.21 * muscle;
      this.rightShoulder.rotation.set(
        release ? -.50 - 1.26 * swing : -.56 - (projection ? .92 : .62) * muscle,
        (release ? .40 : -.58) * muscle,
        (form === "cleave" ? -.77 : -.28) * muscle,
      );
      this.rightElbow.rotation.x = release ? -.21 : -.55 - .98 * muscle;
      if (!release && actionInfo.skill === "reversal_red" && actionInfo.intent === "punish") {
        this.rightHandOrb.visible = true;
        this.rightHandOrb.material.color.setHex(0xff526b).multiplyScalar(1.35);
        this.rightHandOrb.scale.setScalar(.48 + .38 * load);
      }
      this.leftHip.rotation.set(-.34 * muscle, 0, .14);
      this.rightHip.rotation.set(.25 * muscle, 0, -.11);
      this.leftKnee.rotation.x = .18 + .38 * muscle;
      this.rightKnee.rotation.x = .22 + .37 * muscle;
    } else if (action === "duel_recovery") {
      // Open stance means real recovery vulnerability, not a decorative stagger.
      this.hips.position.y = 1.57 + .18 * p;
      this.spine.rotation.set(.38 - .19 * p, .35, -.18 + .15 * p);
      this.neck.rotation.set(-.2, -.26, .05);
      this.leftShoulder.rotation.set(-.34, .17, .28);
      this.rightShoulder.rotation.set(.30 - .25 * p, -.17, -.26);
      this.leftElbow.rotation.x = -.63;
      this.rightElbow.rotation.x = -.60;
      this.leftKnee.rotation.x = .53 - .24 * p;
      this.rightKnee.rotation.x = .57 - .29 * p;
    } else if (action === "dash_in" || action === "dash") {
      this.hips.position.y = 1.66;
      this.spine.rotation.x = 0.68;
      this.neck.rotation.x = -0.42;
      this.leftShoulder.rotation.set(0.92, 0, 0.30);
      this.rightShoulder.rotation.set(0.92, 0, -0.30);
      const stride = Math.sin(now * 26.0);
      this.leftHip.rotation.x = stride * 0.85;
      this.leftKnee.rotation.x = Math.max(0.1, -stride * 1.05);
      this.rightHip.rotation.x = -stride * 0.85;
      this.rightKnee.rotation.x = Math.max(0.1, stride * 1.05);
      if (performance.now() - this.lastAfterimageAt > 65) {
        this.lastAfterimageAt = performance.now();
        this._spawnAfterimage();
      }
    } else if (basic) {
      bindBasicAttack(this, basic);
      // Only the authoritative contact path spawns a strike effect.
    } else if (action === "combo_jab" || action === "combo_0") {
      const punch = Math.sin(p * Math.PI);
      this.hips.position.y = 1.78;
      this.spine.rotation.set(0.20, -0.62 * punch, 0);
      this.rightShoulder.rotation.set(-1.55 * punch - 0.18, 0.22 * punch, -0.14);
      this.rightElbow.rotation.set(-0.15 * (1 - punch), 0, 0);
      this.leftShoulder.rotation.set(-0.55, 0, 0.32);
      this.leftElbow.rotation.set(-1.40, 0, 0);
      this.leftHip.rotation.x = -0.42 * punch;
      this.rightHip.rotation.x = 0.42 * punch;
      this.smearArc.rotation.set(Math.PI * 0.48, 0, -0.25);
      this.smearMat.opacity = punch * 0.24;
    } else if (action === "combo_hook" || action === "combo_1") {
      const swing = Math.sin(p * Math.PI);
      this.hips.position.y = 1.76;
      this.spine.rotation.set(0.24, 0.92 * swing - 0.28, 0);
      this.leftShoulder.rotation.set(-1.32 * swing, -0.72 * swing, 0.60);
      this.leftElbow.rotation.set(-0.52, 0, 0);
      this.rightShoulder.rotation.set(0.42, 0, -0.32);
      this.smearArc.rotation.set(Math.PI * 0.44, 0, 0.45 + p * 1.1);
      this.smearMat.opacity = swing * 0.24;
    } else if (action === "combo_kick" || action === "combo_2") {
      const kick = Math.sin(p * Math.PI);
      this.hips.rotation.y = p * Math.PI * 2.0;
      this.hips.position.y = 2.02 + kick * 0.52;
      this.spine.rotation.set(-0.20 * kick, 0, 0.35 * kick);
      this.rightHip.rotation.set(-1.72 * kick, 0, -0.60 * kick);
      this.rightKnee.rotation.set(0.14, 0, 0);
      this.leftHip.rotation.set(0.24, 0, 0.14);
      this.leftShoulder.rotation.set(-0.58, 0, 0.80 * kick);
      this.rightShoulder.rotation.set(0.58, 0, -0.80 * kick);
      this.smearArc.rotation.set(Math.PI * 0.5, 0, p * Math.PI * 2.0);
      this.smearArc.scale.setScalar(1.20);
      this.smearMat.opacity = kick * 0.26;
    } else if (action === "combo_launch") {
      const rise = Math.sin(p * Math.PI);
      this.hips.position.y = 1.52 + rise * 0.90;
      this.spine.rotation.set(-0.30 * rise, -0.52 * rise, 0);
      this.rightShoulder.rotation.set(-2.60 * rise, 0, -0.18);
      this.rightElbow.rotation.set(-0.22, 0, 0);
      this.smearArc.rotation.set(0, Math.PI * 0.5, 0);
      this.smearMat.opacity = rise * 0.24;
    } else if (action === "air_slam") {
      const slam = p < 0.45 ? p / 0.45 : 1.0;
      this.hips.position.y = 2.05;
      this.spine.rotation.set(p < 0.45 ? -0.38 : 0.82, 0, 0);
      this.rightHip.rotation.set(p < 0.45 ? -2.15 * slam : -0.82, 0, 0);
      this.leftShoulder.rotation.set(-1.55, 0, 0.65);
      this.rightShoulder.rotation.set(-1.55, 0, -0.65);
      this.smearArc.rotation.set(0, Math.PI * 0.5, -0.35);
      this.smearMat.opacity = 0.24;
    } else if (gojoAction) {
      const kind = gojoAction[1]==="void_seal" ? "void" : gojoAction[1];
      const {shape:q, pull, kick, drive, merge}=gojoCastBeat(kind,action.endsWith("_release") ? "release" : "windup",p);
      if(kind==="void"){
        this.spine.rotation.set(-.07*q,-.18*q,0);
        this.neck.rotation.y=.13*q;
        this.rightShoulder.rotation.set(-.25-.76*q,-.22*q,-.16-.12*q);
        this.rightElbow.rotation.x=-.4-1.37*q;
        this.leftShoulder.rotation.set(.16,0,.22);
      } else if(kind==="blue"){
        this.spine.rotation.set(.07,-.04-.47*pull,.06*pull);
        this.rightShoulder.rotation.set(-1.45+.55*pull,.27*pull,-.42+.22*pull);
        this.rightElbow.rotation.x=-.19-1.05*pull;
        this.leftShoulder.rotation.set(.14+.25*pull,0,.23);
      } else if(kind==="red"){
        this.spine.rotation.set(.06-.29*kick,-.34*q-.19*kick,-.08*kick);
        this.rightShoulder.rotation.set(-.22-1.33*q+.22*kick,-.07*q,-.22);
        this.rightElbow.rotation.x=-.57+.46*q-.34*kick;
        this.leftShoulder.rotation.set(.2+.34*kick,0,.30);
      } else {
        this.spine.rotation.set(.06+.20*drive,.04*drive,0);
        this.leftShoulder.rotation.set(-.22-1.14*q-.32*drive,-.49+.78*merge*q,.23+.26*q*(1-merge));
        this.rightShoulder.rotation.set(-.22-1.14*q-.43*drive,.49-.78*merge*q,-.23-.26*q*(1-merge));
        this.leftElbow.rotation.x=this.rightElbow.rotation.x=-.38-.53*q+.78*drive;
      }
    } else if (action === "cast_purple" || action === "cast_purple_release") {
      const released = action.endsWith("_release");
      const closeIn = released ? 1.0 : Math.min(1.0, p * 1.15);
      this.spine.rotation.x = released ? -0.16 : 0.10;
      this.leftShoulder.rotation.set(-1.52, 0.82 * closeIn - 0.62, 0.42 * (1 - closeIn));
      this.rightShoulder.rotation.set(-1.52, -0.82 * closeIn + 0.62, -0.42 * (1 - closeIn));
      this.leftElbow.rotation.set(-0.22, 0, 0);
      this.rightElbow.rotation.set(-0.22, 0, 0);
      this.leftHandOrb.visible = !released;
      this.rightHandOrb.visible = !released;
      const orbS = 0.85 + closeIn * 0.55;
      this.leftHandOrb.scale.setScalar(orbS);
      this.rightHandOrb.scale.setScalar(orbS);
    } else if (action === "cast_fuga_bow" || action === "cast_fuga_bow_release") {
      const released = action.endsWith("_release");
      const gather = THREE.MathUtils.smoothstep(p, 0, .68);
      const cast = released ? 1 - THREE.MathUtils.smoothstep(p, .25, .92) : 0;
      this.spine.rotation.set(.04 + .17 * cast, .40 * gather - .48 * cast, -.08 * gather);
      this.neck.rotation.y = -.31 * gather + .36 * cast;
      this.leftShoulder.rotation.set(-.96 - .56 * cast, -.19 + .21 * cast, .26 * gather);
      this.leftElbow.rotation.set(-1.20 + 1.12 * cast, -.21 * gather, 0);
      this.rightShoulder.rotation.set(-1.03 - .20 * cast, .33 * gather, -.52 + .13 * cast);
      this.rightElbow.rotation.set(-1.56 + .98 * cast, 0, 0);
      this.furnaceFlame.visible = !released;
      updateFurnaceEmber(this.furnaceFlame, now, {charge:gather,opacity:.54+.46*gather});
    } else if (action === "cast_spatial_slash" || action === "cast_spatial_slash_release") {
      // The same anticipation and recovery for every module on this base move.
      const released = action.endsWith("_release");
      const load = Math.min(1, p * 3.4);
      const swing = released ? Math.min(1, p * 3.0) : 0;
      const weight = released ? 1 - Math.max(0, (p - 0.48) / 0.52) : load;
      this.hips.position.y = 1.84 - 0.22 * weight;
      this.spine.rotation.set(0.10 + 0.22 * swing * weight, (-0.67 + 1.28 * swing) * weight, -0.19 * weight);
      this.rightShoulder.rotation.set(-0.62 + (-1.27 + 1.03 * swing) * weight, -0.56 * weight, (-0.71 + 0.52 * swing) * weight);
      this.rightElbow.rotation.set((-1.34 + 1.16 * swing) * weight, 0, 0);
      this.leftShoulder.rotation.set(-0.36 - 0.62 * weight, 0.38 * weight, 0.34 * weight);
      this.leftElbow.rotation.x = -0.78 * weight;
      this.leftHip.rotation.x = -0.32 * weight;
      this.rightHip.rotation.x = 0.28 * weight;
    } else if (action === "cast_world_slash" || action === "cast_world_slash_release") {
      const released = action.endsWith("_release");
      const sweep = released ? Math.min(1.0, p * 1.6) : 0.0;
      this.spine.rotation.set(0.16, -0.82 + sweep * 1.80, 0);
      this.rightShoulder.rotation.set(-2.30 + sweep * 2.05, -0.38 + sweep * 1.15, -0.72 + sweep * 1.15);
      this.rightElbow.rotation.set(-0.22, 0, 0);
      this.leftShoulder.rotation.set(-1.05, 0.48, 0.32);
      if (released) {
        this.smearArc.rotation.set(0.35, 0, -0.6 + sweep * 1.5);
        this.smearArc.scale.setScalar(1.50);
        this.smearMat.opacity = (1 - p) * 0.28;
      }
    } else if (action === "cast_void_seal" || action === "cast_shrine_seal" || action.endsWith("_seal_release")) {
      this.spine.rotation.x = -0.10;
      this.leftShoulder.rotation.set(-1.12, 0.56, 0.16);
      this.leftElbow.rotation.set(-1.22, 0, 0);
      this.rightShoulder.rotation.set(-1.12, -0.56, -0.16);
      this.rightElbow.rotation.set(-1.22, 0, 0);
      this.leftHip.rotation.x = 0.16;
      this.rightHip.rotation.x = -0.16;
    } else if (action === "cast_red" || action === "cast_blue" || action.startsWith("cast_")) {
      this.spine.rotation.set(0.08, -0.52, 0);
      this.rightShoulder.rotation.set(-1.55, 0, -0.06);
      this.rightElbow.rotation.set(-0.08, 0, 0);
      this.leftShoulder.rotation.set(0.32, 0, 0.42);
      this.rightHandOrb.visible = true;
      this.rightHandOrb.material.color
        .setHex(action.includes("blue") ? 0x4de8ff : 0xff2e5b)
        .multiplyScalar(1.3);
    } else if (action === "guard" || ["parry_guard", "clash_counter", "brace_break"].includes(actorState?.tactical_state)) {
      this.hips.position.y = 1.72;
      this.spine.rotation.x = 0.16;
      this.leftShoulder.rotation.set(-1.12, 0.62, 0.22);
      this.leftElbow.rotation.set(-1.40, 0, 0);
      this.rightShoulder.rotation.set(-1.12, -0.62, -0.22);
      this.rightElbow.rotation.set(-1.40, 0, 0);
      this.leftHip.rotation.x = -0.32;
      this.rightHip.rotation.x = 0.32;
    } else if (action === "stun") {
      // Unlimited Void Infinite-Information Cognitive Paralysis (frozen stiff!)
      this.spine.rotation.set(-0.08, 0, Math.sin(now * 42.0) * 0.025);
      this.neck.rotation.set(-0.24, 0, Math.sin(now * 28.0) * 0.04);
      this.leftShoulder.rotation.set(-0.35, 0, 0.42);
      this.leftElbow.rotation.set(-0.4, 0, 0);
      this.rightShoulder.rotation.set(-0.35, 0, -0.42);
      this.rightElbow.rotation.set(-0.4, 0, 0);
    } else if (action === "hit_flinch" || action === "hit_heavy" || action === "hit") {
      const recoil = Math.sin(p * Math.PI);
      this.spine.rotation.set(-0.50 * recoil, 0.32 * recoil, 0);
      this.neck.rotation.x = -0.40 * recoil;
      this.leftShoulder.rotation.set(-0.38, 0, 0.70 * recoil);
      this.rightShoulder.rotation.set(-0.38, 0, -0.70 * recoil);
    } else if (action === "launched" || action === "slammed") {
      this.hips.rotation.x = -0.90 - p * 2.1;
      this.leftShoulder.rotation.set(-1.75, 0, 0.80);
      this.rightShoulder.rotation.set(-1.75, 0, -0.80);
      this.leftHip.rotation.x = 0.60;
      this.rightHip.rotation.x = -0.42;
    } else if (action === "run" && !this.stride) {
      const beast = Boolean(this.beastTail);
      const heavy = Boolean(this.wheel);
      const stride = Math.sin(now * (beast ? 19 : heavy ? 11 : 16));
      this.hips.position.y = (beast ? 1.64 : 1.78) + Math.abs(stride) * (beast ? 0.17 : 0.10);
      this.spine.rotation.x = beast ? 0.59 : heavy ? 0.28 : 0.38;
      this.neck.rotation.x = beast ? -0.27 : 0;
      this.leftHip.rotation.x = stride * (beast ? 0.86 : 0.72);
      this.rightHip.rotation.x = -this.leftHip.rotation.x;
      this.leftShoulder.rotation.x = -stride * (heavy ? 0.44 : 0.65);
      this.rightShoulder.rotation.x = -this.leftShoulder.rotation.x;
    } else {
      const breath = Math.sin(now * 3.2);
      this.hips.position.y = 1.84 + breath * 0.04;
      this.spine.rotation.set(0.08, -0.22, 0);
      this.leftShoulder.rotation.set(-0.74 + breath * 0.04, 0.32, 0.22);
      this.leftElbow.rotation.set(-1.22, 0, 0);
      this.rightShoulder.rotation.set(-0.52 - breath * 0.04, -0.22, -0.24);
      this.rightElbow.rotation.set(-1.32, 0, 0);
      this.leftHip.rotation.set(-0.26, 0, 0.10);
      this.leftKnee.rotation.set(0.28, 0, 0);
      this.rightHip.rotation.set(0.26, 0, -0.10);
      this.rightKnee.rotation.set(0.22, 0, 0);
      if (this.preset === "gojo_satoru") {
        this.hips.position.y += 0.055;
        this.spine.rotation.set(0.01, -0.15, 0);
        this.leftShoulder.rotation.set(-0.12, 0.12, 0.18);
        this.leftElbow.rotation.x = -0.46;
        this.rightShoulder.rotation.set(-0.34, -0.17, -0.17);
        this.rightElbow.rotation.x = -0.92;
      } else if (this.preset === "ryomen_sukuna") {
        this.hips.position.y -= 0.04;
        this.spine.rotation.set(0.13, 0.31, -0.045);
        this.neck.rotation.set(-0.11, -0.22, 0.07);
        this.leftShoulder.rotation.z = 0.36;
        this.rightShoulder.rotation.z = -0.29;
      } else if (this.beastTail) {
        this.hips.position.y -= 0.15;
        this.spine.rotation.x = 0.36;
        this.neck.rotation.x = -0.21;
        this.leftKnee.rotation.x = 0.52;
        this.rightKnee.rotation.x = 0.52;
      } else if (this.wheel) {
        this.hips.position.y += 0.03;
        this.spine.rotation.set(0.06, 0, 0);
        this.leftShoulder.rotation.set(-0.16, 0, 0.26);
        this.rightShoulder.rotation.set(-0.23, 0, -0.21);
        this.leftElbow.rotation.x = -0.32;
        this.rightElbow.rotation.x = -0.31;
      }
    }
    if (this.beastTail) {
      this.beastTail.rotation.y = Math.sin(now * (action === "run" ? 9.5 : 3.7)) * 0.24;
      this.beastTail.rotation.x = Math.sin(now * 4.9) * 0.08;
    }

    for (let i = 0; i < this.coatTails.length; i += 1) {
      this.coatTails[i].rotation.x = 0.22 + (actionInfo?.dashing ? 0.58 : 0.0) + Math.sin(now * 7.5 + i) * 0.12;
    }
    this.smearArc.visible = this.smearMat.opacity > .006;
    if (this.zoneRim) this.zoneRim.value = actorState.tags?.includes("黑闪ZONE") ? .82 + .18*Math.sin(now*6) : 0;
    if (this.voidStunGroup) {
      const isVoidFrozen = action === "stun" || actorState?.pose === "stun";
      this.voidStunGroup.visible = isVoidFrozen;
      if (isVoidFrozen) {
        this.voidStunRings.forEach((ring, idx) => {
          ring.rotation.z += dt * (idx % 2 ? -3.4 : 4.2);
          ring.rotation.y += dt * 1.8;
        });
      }
    }
    if (this.burnoutGroup) {
      const burnoutSec = Number(actorState?.domain_burnout || 0);
      this.burnoutGroup.visible = burnoutSec > 0.01;
      if (burnoutSec > 0.01) {
        const flicker = 0.65 + 0.35 * Math.sin(performance.now() * 0.008);
        this.burnoutRings.forEach((ring, idx) => {
          ring.rotation.z -= dt * (idx === 0 ? 5.2 : -3.8);
          ring.material.opacity = 0.36 * flicker;
        });
      }
    }

    this.stride?.apply(this, actorState, action, dt, {
      progress:p,dashing:actionInfo?.dashing,airborne:actionInfo?.airborne,basic:this.basicMotion,
      targetRange:slash?.targetRange,skillAB:slash?.skillAB,
      directorTail:slash?.handChant?.released && slash.handChant.caster_id === actorState.id,
    });
    if (slash?.hit?.hold > 0 && action !== "stun") {
      const weight = slash.hit.hold;
      const [fromX, , fromZ] = slash.hit.direction;
      const side = Math.sign(fromX * Math.cos(actorState.yaw) - fromZ * Math.sin(actorState.yaw)) || 1;
      // Tiny pose-only hold: no freeze of simulation/interpolation or camera.
      this.spine.rotation.x -= .26 * weight;
      this.spine.rotation.z -= side * .22 * weight;
      this.neck.rotation.x -= .13 * weight;
      this.rightShoulder.rotation.x += .19 * weight;
    }
    this.rigBinding.constrainPose();
    // Prefer the caster's actual cast to a generic director action. This also
    // suppresses an auxiliary charge reappearing while a release pose recovers.
    const charge = slash?.handChant;
    const ownGojo = !!charge && charge.caster_id===actorState.id && this.preset==="gojo_satoru";
    const skill = ownGojo ? charge.skill : native?.remaining>0 ? native.skill : actionInfo?.skill;
    const kind=(skill!=="unlimited_void" ? gojoCastKind(skill) : null)
      ?? (/^cast_(blue|red|purple)(?:_release)?$/.exec(action)?.[1]);
    if (this.preset==="gojo_satoru" && kind) {
      const load=ownGojo ? THREE.MathUtils.clamp(charge.progress||0,0,1) : THREE.MathUtils.clamp(p,0,1);
      const release=(ownGojo && charge.released) || action.endsWith("_release") || ["duel_recovery","duel_recover_strike"].includes(action);
      const gathering=!release && (ownGojo || native?.remaining>0 || action.startsWith("cast_") || action==="duel_prepare");
      const fuse=kind==="purple" && load>.67;
      this.leftHandOrb.visible=gathering && kind==="purple" && !fuse;
      this.rightHandOrb.visible=gathering && !fuse;
      this.rightHandOrb.material.color.setHex(kind==="blue"?0x52dfff:0xff344c);
      this.rightHandOrb.scale.setScalar(.68+load*.28);
      this.fusedHandOrb.visible=gathering && fuse;
      if(this.fusedHandOrb.visible) {
        const compression=purpleChargeCompression(load);
        this.fusedHandOrb.scale.setScalar(.49*compression.scale);
        setPurpleEnergy(this.fusedHandOrb,now,compression.force);
        this.leftHandOrb.getWorldPosition(this.handMidpoint);
        this.rightHandOrb.getWorldPosition(this.fusedHandOrb.position);
        this.chest.worldToLocal(this.fusedHandOrb.position.lerp(this.handMidpoint,.5));
      }
    }
    // A crouch, hit recoil, or asymmetric stride changes which boot supports
    // the pose. Take the lowest actual transformed sole vertex; the swinging
    // leg remains free. No per-preset lift, no change to network/cast origins.
    let low = Infinity;
    for (const sole of this.soles) {
      sole.updateWorldMatrix(true, false);
      const e = sole.matrixWorld.elements;
      const coords = sole.geometry.attributes.position.array;
      for (let i = 0; i < coords.length; i += 3) {
        low = Math.min(low, e[1] * coords[i] + e[5] * coords[i+1] + e[9] * coords[i+2] + e[13]);
      }
    }
    const plant = this.root.position.y - low;
    if (plant > 0 || (action !== "launched" && action !== "jump" && action !== "airborne")) {
      this.hips.position.y += plant / this.root.scale.y;
    }

    for (let i = this.afterimages.length - 1; i >= 0; i -= 1) {
      const ghost = this.afterimages[i];
      ghost.life -= dt;
      ghost.mat.opacity = Math.max(0, (ghost.life / ghost.maxLife) * 0.24);
      if (ghost.life <= 0) {
        this.scene.remove(ghost.mesh);
        releaseGeometries(ghost.mesh);
        ghost.mat.dispose();
        this.afterimages.splice(i, 1);
      }
    }
  }

  dispose() {
    this.scene.remove(this.root);
    releaseGeometries(this.root);
    const materials = new Set();
    this.root.traverse((child) => {
      if (child.material && child.material !== INK_MAT) materials.add(child.material);
    });
    for (const material of materials) material.dispose();
    for (const ghost of this.afterimages) {
      this.scene.remove(ghost.mesh);
      releaseGeometries(ghost.mesh);
      ghost.mat.dispose();
    }
    this.afterimages = [];
  }
}
