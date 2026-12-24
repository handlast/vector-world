import { createVisibleInstances, OUTLINE_RANGE } from "./arena/vec1_visible_instances.js";
import { CONNECTED_SURFACES_GLSL } from "./tokyo_connected_surfaces.js";
import * as THREE from "three";
import { TOKYO_FINISH_GLSL, TREE_TRUNK_FACES, localFaceMaskGLSL } from "./tokyo_material_finishes.js";
import { buildMaterial1024LutTexture } from "./shibuya_materials_lut.js";
import { MATERIAL_ATLAS_GLSL } from "./material_atlas.js";
import { SHRINE_POOL_GLSL } from "./shrine_pool_surface.js";
import { furnaceSurfaceUniforms, FURNACE_SURFACE_GLSL } from "./shrine_furnace_blast_fx.js";
import { CITY_OUTER_CELL_WIDTH, classifyMacroCityFloor, classifyOuterCityFloor } from "./city_floor_layout.js";

import { vectorFrameHeader, VEC1_FLAG_MAT16, VEC1_FLAG_MAT1024 } from "./arena/vec1_scene_snapshot_gate.js";

const ENV_MAX_SCALE = 6.0;
const ACTOR_MAX_SCALE = 1.25;
const fullUploadsPending = new WeakSet();

// Same column-major basis as frameLocal() in the vertex shader; vectors
// are measured from the slot centre. Only upright frames are accepted by
// the authoritative frame table. Key zero keeps the legacy path.
function insideCellXZ(b, k, dx, dz, h) {
  if (!k) return Math.abs(dx) <= h && Math.abs(dz) <= h;
  const j = k*9;
  return Math.abs(dx*b[j]+dz*b[j+2]) <= h && Math.abs(dx*b[j+6]+dz*b[j+8]) <= h;
}

function overlapsFootingXZ(b,k,dx,dz,du,dv,cos,sin,h) {
  // du, dv are cell-centre minus candidate-centre along the staging axes.
  const j=k*9, ax=b[j], az=b[j+2], bx=b[j+6], bz=b[j+8];
  const au=Math.abs(ax*cos-az*sin), av=Math.abs(ax*sin+az*cos);
  const bu=Math.abs(bx*cos-bz*sin), bv=Math.abs(bx*sin+bz*cos);
  return Math.abs(du)<6.6+h*(au+bu) && Math.abs(dv)<5.1+h*(av+bv) &&
    Math.abs(dx*ax+dz*az)<h+6.6*au+5.1*av && Math.abs(dx*bx+dz*bz)<h+6.6*bu+5.1*bv;
}

function queueVectorUpload(attribute, start = 0, count = 0) {
  if (count === 0) {
    attribute.clearUpdateRanges();
    if (!fullUploadsPending.has(attribute)) {
      fullUploadsPending.add(attribute);
      const previous = attribute.onUploadCallback;
      attribute.onUpload(() => {
        fullUploadsPending.delete(attribute);
        attribute.onUpload(previous);
        previous?.call(attribute);
      });
    }
  } else if (!fullUploadsPending.has(attribute)) {
    // Multiple packets can land between two animation frames. Keep every
    // pending dirty index; otherwise a later packet drops the earlier upload.
    let end = start + count;
    for (const range of attribute.updateRanges) {
      start = Math.min(start, range.start);
      end = Math.max(end, range.start + range.count);
    }
    attribute.clearUpdateRanges();
    attribute.addUpdateRange(start, end - start);
  }
  // While a full upload is queued, deltas already update the same CPU array
  // and must not replace that upload with a partial GPU copy.
  attribute.needsUpdate = true;
}

// Widen only the stable terrain topology identified on the full VEC1 upload.
// A live voxel still uses its own Y offset; detached structure isn't tagged.
const CITY_GROUND_SHAPE = /* glsl */ `
  #ifdef BUILDING_FRAMES
    attribute float instanceFrame;
    uniform mat3 uBuildingFrame[16];
    vec3 frameWorld(vec3 v) { return uBuildingFrame[int(instanceFrame)] * v; }
    vec3 frameLocal(vec3 v) { return v * uBuildingFrame[int(instanceFrame)]; }
  #else
    vec3 frameWorld(vec3 v) { return v; }
    vec3 frameLocal(vec3 v) { return v; }
  #endif
  vec3 glyphExtents(vec3 p, float outerGround, float scale) {
    vec3 size = vec3(scale);
    if (uFlattenGround > 0.5) {
      if (outerGround > 0.5 || (p.y < 0.45 && p.y > -0.35)) size.y = scale * 0.28;
      if (outerGround > 0.5) size.xz = vec2(mix(${CITY_OUTER_CELL_WIDTH.toFixed(3)}, 11.90, step(1.5, outerGround)));
    }
    return size;
  }
`;

const FILL_VERTEX = /* glsl */ `
  attribute vec3 instancePos;
  attribute vec4 instanceColorScale;
  attribute float instanceOuterFloor;
  attribute float instanceMaterial;

  uniform float uMaxScale;
  uniform float uFlattenGround;

  varying vec3 vNormalWorld;
  varying vec3 vColor;
  varying vec3 vWorldPos;
  varying float vVisible;
  varying float vMat;
  varying vec3 vLocalPos;

  ${CITY_GROUND_SHAPE}

  void main() {
    float scale = instanceColorScale.a * uMaxScale;
    if (scale <= 0.001) {
      vVisible = 0.0;
      gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
      return;
    }
    vVisible = 1.0;
    vec3 localScale = glyphExtents(instancePos, instanceOuterFloor, scale);
    vec3 worldPos = instancePos + frameWorld(position * localScale);
    vWorldPos = worldPos;
    vNormalWorld = normalize(frameWorld(normal));
    vColor = instanceColorScale.rgb;
    vMat = instanceMaterial;
    vLocalPos = position;
    gl_Position = projectionMatrix * viewMatrix * vec4(worldPos, 1.0);
  }
`;

const FILL_FRAGMENT = /* glsl */ `
  ${FURNACE_SURFACE_GLSL}
  uniform vec3 uKeyDir;
  uniform vec3 uRimColor;
  uniform vec3 uShadowTint;
  uniform vec3 uFogColor;
  uniform float uFogNear;
  uniform float uFogFar;
  uniform float uEmissiveBoost;
  uniform float uTime;
  uniform float uMacroMaterials;
  uniform float uMat16Mode;
  uniform sampler2D uMaterialAtlas;
  uniform vec2 uMaterialAtlasSize;
  ${MATERIAL_ATLAS_GLSL}
  ${SHRINE_POOL_GLSL}
  uniform vec2 uDomainLight;
  uniform vec4 uPurpleLight;
  uniform float uPurpleGain;
  uniform vec3 uLimitlessTint;
  uniform float uVoxelBevelAo;

  varying vec3 vNormalWorld;
  varying vec3 vColor;
  varying vec3 vWorldPos;
  varying float vVisible;
  varying float vMat;
  varying vec3 vLocalPos;

#ifdef TOKYO_10KM_SURFACES
  ${CONNECTED_SURFACES_GLSL}
#endif

  vec3 evalTokyoIBL(vec3 R, float rough) {
    // Fast analytical nocturnal Tokyo sky + warm 3000K city-horizon glow + wet street bounce
    float up = clamp(R.y, -1.0, 1.0);
    vec3 zenith = vec3(0.035, 0.055, 0.115);
    vec3 horizon = mix(vec3(0.28, 0.18, 0.12), vec3(0.11, 0.19, 0.30), smoothstep(-0.6, 0.6, R.x));
    vec3 ground = vec3(0.03, 0.035, 0.055);
    float hBand = exp(-abs(up) * mix(7.5, 2.2, rough));
    vec3 sky = up >= 0.0 ? mix(horizon * 0.55, zenith, pow(up, 0.65)) : mix(horizon * 0.38, ground, pow(-up, 0.55));
    return sky + horizon * hBand * mix(0.85, 0.25, rough);
  }

  vec3 acesFilm(vec3 x) {
    return clamp((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0);
  }

  void main() {
    if (vVisible < 0.5) discard;

    vec3 N = normalize(vNormalWorld);
#ifdef TOKYO_10KM_SURFACES
    vec3 toCam = cameraPosition - vWorldPos;
    float dist = length(toCam);
    vec3 V = toCam / max(dist, 1e-4);
    vec3 H = normalize(uKeyDir + V);
    int matId = int(floor(vMat + 0.5));

    // 64-Material Data-Driven PBR LUT (6-bit ID 0..63 + 2-bit crack in bits 6..7):
    // vec4(roughness, metallic, emissive, detailScale) — keep wire slots stable.
    const vec4 MAT_PBR[64] = vec4[64](
      // 0..7 Concrete & Structural
      vec4(0.84,0.04,0.00,0.35), vec4(0.90,0.02,0.00,0.42), vec4(0.76,0.06,0.00,0.65), vec4(0.82,0.05,0.00,0.28),
      vec4(0.86,0.04,0.00,0.32), vec4(0.92,0.02,0.00,0.25), vec4(0.84,0.05,0.00,0.48), vec4(0.94,0.02,0.00,0.55),
      // 8..12 Curtain Glass, 13..14 Water, 15 Rain-soaked Asphalt
      vec4(0.10,0.16,0.00,1.00), vec4(0.07,0.28,0.00,1.15), vec4(0.14,0.12,0.00,0.92), vec4(0.28,0.08,0.00,0.80),
      vec4(0.16,0.16,0.00,0.85), vec4(0.06,0.18,0.00,1.00), vec4(0.09,0.15,0.00,1.30), vec4(0.20,0.05,0.00,0.23),
      // 16..23 Neon / LED / Emissive Storefront
      vec4(0.20,0.00,1.35,1.00), vec4(0.22,0.00,1.32,1.10), vec4(0.24,0.00,1.25,0.95), vec4(0.18,0.00,1.38,1.05),
      vec4(0.16,0.00,1.45,0.90), vec4(0.20,0.00,1.28,0.85), vec4(0.14,0.00,1.55,1.00), vec4(0.28,0.04,0.96,1.00),
      // 24..31 Metals, Aluminum & Transit
      vec4(0.28,0.86,0.00,0.60), vec4(0.38,0.78,0.00,0.85), vec4(0.32,0.84,0.00,0.70), vec4(0.18,0.94,0.00,0.85),
      vec4(0.14,0.96,0.00,1.10), vec4(0.24,0.88,0.00,0.75), vec4(0.12,0.72,0.00,0.50), vec4(0.10,0.68,0.00,0.45),
      // 32..39 Asphalt, Stone & Ground
      vec4(0.30,0.05,0.00,0.18), vec4(0.34,0.04,0.00,0.22), vec4(0.66,0.02,0.00,0.12), vec4(0.68,0.05,0.00,1.15),
      vec4(0.70,0.04,0.00,0.90), vec4(0.74,0.04,0.00,0.80), vec4(0.62,0.06,0.00,1.05), vec4(0.78,0.03,0.00,1.45),
      // 40..47 Ceramic & Porcelain Facade Tile
      vec4(0.38,0.08,0.00,1.40), vec4(0.34,0.10,0.00,1.60), vec4(0.30,0.12,0.00,1.30), vec4(0.46,0.06,0.00,1.50),
      vec4(0.52,0.04,0.00,1.25), vec4(0.36,0.10,0.00,1.45), vec4(0.28,0.14,0.00,2.10), vec4(0.42,0.08,0.00,1.80),
      // 48..55 Brick, Masonry & Timber
      vec4(0.80,0.03,0.00,1.80), vec4(0.76,0.04,0.00,1.95), vec4(0.82,0.02,0.00,1.65), vec4(0.86,0.02,0.00,1.75),
      vec4(0.62,0.04,0.00,3.20), vec4(0.74,0.03,0.00,2.80), vec4(0.66,0.03,0.00,2.40), vec4(0.58,0.05,0.00,3.00),
      // 56..63 Nature, Foliage & Park Turf
      vec4(0.90,0.00,0.00,2.60), vec4(0.86,0.00,0.00,2.80), vec4(0.84,0.00,0.00,3.00), vec4(0.94,0.00,0.00,2.20),
      vec4(0.92,0.00,0.00,3.40), vec4(0.90,0.00,0.00,3.20), vec4(0.88,0.00,0.00,2.90), vec4(0.95,0.00,0.00,4.00)
    );
    bool district = uMat16Mode > 1.5;
    int materialCode = district ? (matId & 1023) : (matId & 255);
    int slot = district ? (materialCode & 127) : (uMat16Mode > .5 ? materialCode : (matId & 63));
    int crackLvl = (matId >> (district ? 10 : (uMat16Mode > .5 ? 8 : 6))) & 3;
    int surfState = district ? (matId >> 12) : (uMat16Mode > .5 ? ((matId >> 10) & 63) : 0);
    ${TOKYO_FINISH_GLSL}
    // Extended slots reuse the 64 procedural finishes, never their PBR values.
    // Rows follow the registry families from screens through landmarks.
    const int finishForSlot[64] = int[64](
      16, 19, 17, 23, 19, 16, 18, 17,
      40, 46, 24, 12,  6, 25, 20, 41,
      23, 23, 34, 29, 27, 24, 26, 11,
      27, 28, 11,  0, 25, 27,  5,  3,
      23, 23, 23, 23,  2, 35, 25,  6,
      15, 34,  8, 35, 37, 32, 29, 40,
       7, 24,  8,  7, 18,  7, 27, 48,
      28, 52, 37, 30,  9,  1, 19,  0
    );
    int mIdx = slot < 64 ? slot : (slot < 128 ? finishForSlot[slot & 63] : 0);
    int fam = mIdx == 15 ? 4 : (mIdx >> 3);
    vec4 mp = MAT_PBR[mIdx];
    if (uMat16Mode > 0.5) {
      vec4 lut = texture2D(uMaterialAtlas, materialAtlasUv(float(materialCode), uMaterialAtlasSize));
      if (district || slot < 128) mp = vec4(lut.r, lut.g, lut.b * 2.0, lut.a * 4.5);
    }
    float rough = mp.x, metal = mp.y, emis = mp.z, dScale = mp.w;
    if ((surfState & 1) != 0) { rough = max(rough, 0.94); emis = max(emis, 0.12); }
    if ((surfState & 2) != 0) { rough = min(rough, 0.14); }
    if ((surfState & 4) != 0) { rough = min(rough, 0.10); metal = max(metal, 0.35); }

    // Only lighting sees the mapped normal. Preserve the geometric face for
    // pattern coordinates, glass/roof masks, AO, cracks, cuts and silhouettes.
    vec3 lightN = N;
#ifdef SURFACE_NORMALS
    // A slash flag is per voxel, not a face identity. No cut-face mapping.
    vec3 slope = surfaceSlope(vWorldPos,N,(surfState & 4) == 0 ? slot : -1,dist);
    lightN = normalize(N+slope);
#endif
    float ndotl = dot(lightN, uKeyDir);
    float ndotv = max(dot(lightN, V), 0.001);
    float ndoth = max(dot(lightN, H), 0.0);

    // Grounded linear albedo + subtle contact AO near street level (prevents floating boxes)
    vec3 albedo = mix(vColor * vColor, vColor, 0.38);
    float groundAO = (abs(N.y) < 0.5) ? mix(0.66, 1.0, smoothstep(0.0, 3.2, vWorldPos.y)) : 1.0;
    vec3 skyAmb = mix(vec3(0.055, 0.072, 0.115), vec3(0.14, 0.17, 0.23), max(0.0, N.y) * 0.5 + 0.5);
    float diff = smoothstep(-0.14, 0.88, ndotl);
    vec3 lit = albedo * (1.0 - metal * 0.72) * (skyAmb + vec3(0.82, 0.85, 0.92) * diff * 0.85) * groundAO;

    // 3000K warm streetlamp + Shibuya neon street-level bounce
    float streetGlow = exp(-max(0.0, vWorldPos.y) * 0.052);
    vec3 bounceCol = mix(vec3(0.28, 0.19, 0.11), vec3(0.14, 0.21, 0.28), smoothstep(-32.0, 32.0, vWorldPos.x));
    lit += albedo * bounceCol * streetGlow * (fam == 7 ? 0.20 : 0.46) * groundAO;

    // Cook-Torrance GGX Microfacet Specular + Schlick Fresnel + Analytical Tokyo IBL
    float a2 = max(0.004, rough * rough * rough * rough);
    float denom = ndoth * ndoth * (a2 - 1.0) + 1.0;
    float ggxD = a2 / (3.14159 * denom * denom + 1e-4);
    float fres = pow(1.0 - ndotv, 4.0);
    vec3 F0 = mix(vec3(0.04), albedo, metal);
    vec3 F = F0 + (1.0 - F0) * fres;
    vec3 R = reflect(-V, lightN);
    vec3 ibl = evalTokyoIBL(R, rough);
    lit += F * ibl * mix(1.05, 0.14, rough) * groundAO;
    lit += F * min(ggxD * 0.18, 2.4) * max(0.0, ndotl + 0.15) * vec3(0.92, 0.95, 1.0);

    // Use both in-plane axes on roofs/roads too: otherwise cracks become stripes.
    vec2 facade = abs(N.y) > .5 ? vWorldPos.xz :
      vec2(abs(N.x) > .5 ? vWorldPos.z : vWorldPos.x, vWorldPos.y);
    float nearDetail = 1. - smoothstep(.03, .22, length(fwidth(vWorldPos)));
    // Take derivatives before divergent material/LOD branches. Large motifs
    // outlive the 12.5 cm chips; both vanish before the far shader takes over.
    vec2 footprint = fwidth(facade);
    float pixelSpan = max(footprint.x, footprint.y);
    float blockFade = (1.-smoothstep(.12,.34,pixelSpan)) * (1.-smoothstep(92.,158.,dist));
    float chipFade = blockFade * (1.-smoothstep(.045,.135,pixelSpan));
    float grain = fract(52.9829 * fract(dot(floor((facade + vWorldPos.xz*.17)*7.), vec2(.06711,.00584))));

    if (fam == 2) {
      // 16..23 Sleek Tokyo Dark-Base Architectural Glass with Crisp Fine Light Lines (no scanlines, no chunky pixel blocks)
      vec2 trimBay = facade / vec2(2.4 * dScale, 3.2);
      vec2 tuv = fract(trimBay);
      vec2 taa = clamp(fwidth(trimBay), 0.002, 0.14);
      float hLine = (1.0 - smoothstep(0.035, 0.035 + taa.y, abs(tuv.y - 0.14)))
                  + (1.0 - smoothstep(0.025, 0.025 + taa.y, abs(tuv.y - 0.88))) * 0.55;
      float vLine = (1.0 - smoothstep(0.022, 0.022 + taa.x, abs(tuv.x - 0.50))) * 0.45;
      float lineMask = clamp(hLine + vLine, 0.0, 1.0);
      vec3 darkBase = vec3(0.016, 0.022, 0.038) + ibl * (0.28 + 0.45 * fres);
      vec3 accent = vColor * emis * uEmissiveBoost;
      if (mIdx < 23) {
        // Slim architectural neon edge line on deep obsidian glass backing
        // Glowing rail with a single hairline edge, not a bright checkerboard.
        float strip = mIdx == 19 || mIdx == 16 ? vLine * 2.22 : hLine;
        float lamp = mIdx >= 20 ? .76 : .095;
        lit = mix(darkBase + vColor * .07, accent, mix(lamp,1.,clamp(strip,0.,1.)));
      } else {
        // Warm recessed storefront trim with subtle interior depth
        vec2 pane = smoothstep(vec2(0.08, 0.16) - taa, vec2(0.08, 0.16) + taa, tuv)
                  * (1.0 - smoothstep(vec2(0.92, 0.86) - taa, vec2(0.92, 0.86) + taa, tuv));
        float warmGrad = 0.58 + 0.32 * smoothstep(0.18, 0.84, tuv.y);
        lit = mix(darkBase, accent * warmGrad, 0.18 + 0.58 * pane.x * pane.y + 0.24 * lineMask);
      }
    } else if (dist >= 180.0) {
      // Far-distance LOD: keep Tokyo IBL sheen, skip fine micro-grid ALU
      lit += ibl * F * (fam == 1 ? 0.55 : 0.18);
    } else if (fam == 1) {
      if (mIdx >= 13) {
        // 13..14 Animated Nocturnal River/Canal Water: dual-octave wave normal perturbation -> Tokyo IBL
        float wx = cos(vWorldPos.x * 0.95 * dScale + uTime * 1.85) * 0.14 + cos((vWorldPos.x + vWorldPos.z) * 1.65 - uTime * 2.2) * 0.08;
        float wz = sin(vWorldPos.z * 0.80 * dScale - uTime * 1.45) * 0.14;
        vec3 Nw = normalize(vec3(wx, 1.0, wz));
        vec3 Rw = reflect(-V, Nw);
        float fW = pow(1.0 - max(dot(Nw, V), 0.0), 3.6);
        vec3 waterRef = evalTokyoIBL(Rw, 0.07);
        float sparkle = pow(max(dot(Nw, H), 0.0), 96.0) * 1.4;
        lit = mix(vec3(0.018, 0.042, 0.072), waterRef * 1.35, 0.32 + 0.65 * fW) + vec3(0.82, 0.90, 1.0) * sparkle;
      } else {
        // 8..12 Curtain Wall Glass Bays: recessed mullions + parallax interior ceiling/blinds + Tokyo IBL
        vec2 bay = facade / vec2(2.4 * dScale, 3.3), uv = fract(bay), aa = clamp(fwidth(bay), .002, .18);
        float seed = fract(52.9829 * fract(dot(floor(bay), vec2(.06711, .00584))));
        vec2 pane = smoothstep(vec2(.06,.14)-aa, vec2(.06,.14)+aa, uv) * (1.-smoothstep(vec2(.94,.89)-aa, vec2(.94,.89)+aa, uv));
        float mask = pane.x * pane.y * (1.-abs(N.y)) * smoothstep(.014, .014+aa.x, abs(uv.x-.50));
        vec3 gRef = evalTokyoIBL(R, 0.08) * (0.75 + 0.85 * fres);
        float blind = 0.68 + 0.32 * step(0.35 + seed * 0.4, uv.y);
        // Reflected sky ribbons shift with the eye. Frosted roof lights retain
        // broad highlights instead of projecting a row of offices on the roof.
        float ribbon = smoothstep(.56,.63,fract(R.x*.67+R.z*.42+R.y*.28+.18));
        gRef += vec3(.069,.098,.14)*ribbon*(1.-rough);
        if (mIdx >= 11) lit += gRef * (.38 + .5*pane.x*pane.y);
        vec3 officeLamp = mix(vec3(.78,.88,1.0), vec3(1.0,.78,.44), step(.38, seed)) * blind;
        float occ = smoothstep(.58, .88, seed) * (0.48 + 0.42 * step(0.55, uv.y));
        lit = mix(lit * 0.55, vec3(0.02, 0.032, 0.055) + gRef + officeLamp * occ * 0.72, mask * 0.92);
      }
    } else if (fam == 4) {
      // 32..39 Rain-Slick Asphalt w/ Mirror Puddles, Granite Pavers & Ashlar Cut Stone
      if (mIdx <= 34) {
        float p1 = sin(vWorldPos.x * dScale) * cos(vWorldPos.z * dScale);
        float p2 = sin((vWorldPos.x * 0.7 + vWorldPos.z * 1.1) * dScale * 2.1);
        float pud = smoothstep(0.18, 0.72, (p1 * 0.65 + p2 * 0.35) * 0.5 + 0.5);
        vec3 pudRef = evalTokyoIBL(R, mix(0.36, 0.05, pud));
        float wet = mIdx == 34 ? .06 : (mIdx == 15 ? .95 : .56);
        // Rain picks up warm window light in broken strokes. Painted lanes
        // retain their original albedo and the asphalt never flows like water.
        float streak = smoothstep(.68,.85,fract(R.x*3.5+R.z*2.2+.055*grain));
        vec3 reflected = pudRef + vec3(.37,.19,.09)*streak*(.16+.84*fres);
        lit = mix(lit * (1.0 - .16 * smoothstep(.78,.98,grain) * nearDetail),
                  reflected, wet*pud*(.46+.52*fres)*step(.80,N.y));
        if (mIdx != 34 && N.y > .8) {
          lit = connectedRoad(lit,facade,blockFade,chipFade,wet,pud,fres);
        }
      } else if (mIdx == 36 || mIdx == 37) {
        float srow = floor(facade.y * 1.6);
        vec2 su = fract(vec2(facade.x * dScale + mod(srow, 2.0) * 0.5, facade.y * 1.6));
        float bevel = smoothstep(0.04, 0.10, su.x) * smoothstep(0.06, 0.14, su.y);
        float tone = 0.88 + 0.16 * fract(sin(srow * 13.7 + floor(facade.x * dScale) * 29.3) * 43758.5);
        lit *= mix(0.60, tone, bevel);
      } else {
        lit = connectedStone(lit,facade,footprint,blockFade,chipFade);
      }
    } else if (fam == 5) {
      // 40..47 Glazed Japanese Ceramic & Porcelain Facade Tile
      vec2 tile = facade * dScale * ((mIdx & 1) == 1 ? vec2(2.,1.) : vec2(1.,2.));
      vec2 tu = fract(tile);
      float seam = smoothstep(0.05, 0.09, tu.x) * smoothstep(0.08, 0.14, tu.y);
      float tileVar = 0.93 + 0.12 * fract(sin(dot(floor(tile), vec2(12.9, 78.2))) * 43758.5);
      float glaze = smoothstep(.79,.89,tu.y) * (1.-smoothstep(.90,.98,tu.y));
      lit = lit * mix(.70,tileVar,seam) + ibl * (.14*fres+.45*glaze*nearDetail) * seam;
    } else if (fam == 6) {
      // 48..51 Recessed Mortar Brick vs 52..55 Warm Cedar Timber Louvers
      if (mIdx >= 52) {
#ifdef TIMBER_FINISH
        // The registry distinguishes slats (52) from plank, panel and solid timber (53–55).
        // Preserve true louver gaps; a broad, low-contrast continuous m-scale variation
        // must not paint deep recesses over intact board faces (including furniture).
        if (mIdx > 52) {
          vec3 G = vWorldPos * .80;
          float broad = sin(dot(G,vec3(.36,.57,.69)) + .8*sin(dot(G,vec3(.58,-.29,.25))));
          lit *= .84 + .026*broad;
        } else {
#endif
        float sl = fract(facade.x * dScale);
        float louver = smoothstep(0.18, 0.28, sl) * (1.0 - smoothstep(0.86, 0.96, sl));
        float woodGrain = 0.92 + 0.12 * sin(facade.y * 9.0 + floor(facade.x * dScale) * 5.7);
        lit *= mix(0.52, woodGrain * 1.08, louver);
#ifdef TIMBER_FINISH
        }
#endif
      } else {
        float row = floor(facade.y * dScale * 2.0);
        vec2 bu = fract(vec2(facade.x * dScale + mod(row, 2.0) * 0.5, facade.y * dScale * 2.0));
        float mortar = smoothstep(0.06, 0.11, bu.x) * smoothstep(0.10, 0.17, bu.y);
        float bTone = 0.88 + 0.20 * fract(sin(row * 17.3 + floor(facade.x * dScale) * 31.7) * 43758.5);
        lit *= mix(0.54, bTone, mortar);
      }
    } else if (fam == 3) {
      // 24..31 Anodized Aluminum / Titanium / Brushed Steel & Clearcoat Transit
      vec2 au = fract(facade * vec2(dScale, dScale * 0.55));
      float seam = smoothstep(0.025, 0.05, au.x) * smoothstep(0.025, 0.05, au.y);
      float brush = 0.93 + 0.10 * sin(facade.x * 26.0 * dScale);
      float band = smoothstep(.57,.63,abs(R.y)) * (1.-smoothstep(.68,.75,abs(R.y)));
      float polish = mIdx >= 30 ? 1. : (1.-rough) * .50;
      lit = lit * mix(.68,1.08,seam) * mix(1.,brush,nearDetail) +
            ibl * F * .42 * seam + vec3(.17,.19,.23)*polish*band;
    } else if (mIdx == 59) {
      // Trunk: matte fissures, no luminous canopy rim.
      if (district && slot == 59 && (${localFaceMaskGLSL(TREE_TRUNK_FACES, "endGrain")})) {
        // Cut wood: original off-centre, elliptical rings with a filtered far tone.
        vec2 cut = (vLocalPos.xz - vec2(.07, -.04)) * vec2(1., 1.18);
        float cycles = length(cut) * 5. + .12 * sin(9. * cut.x + 3. * cut.y);
        float ink = .5 + .5 * cos(6.2831853 * cycles);
        float fade = 1. - smoothstep(.14, .50, fwidth(cycles));
        lit *= vec3(1.36, 1.16, .92) * (1. - .24 * mix(.5, ink, fade));
      } else {
        float ridge = sin(facade.x*29.+sin(facade.y*2.4)*1.2);
        lit *= 1.-.39*smoothstep(.55,.88,ridge)*nearDetail;
      }
    } else if (fam == 7) {
      // 56..58 Backlit Foliage vs 60..63 Soft Park Turf
      float micro = fract(52.9829 * fract(dot(floor(vWorldPos * dScale), vec3(.06711,.00584,.0913))));
      float patchVar = 0.86 + 0.18 * sin(vWorldPos.x * 0.14) * cos(vWorldPos.z * 0.14);
      vec3 sss = (mIdx < 60) ? vec3(0.06, 0.12, 0.04) * fres * 0.55 : vec3(0.0);
      lit = lit * mix(.93,.76+.30*micro,nearDetail) * patchVar + sss;
    } else {
      // 0..7 Architectural Concrete: formwork joints + P-cone tie holes + rainwater weathering
      float streak = 1.0 - 0.12 * smoothstep(0.65, 1.0, sin(facade.x * 3.7) * 0.5 + 0.5) * exp(-max(0.0, vWorldPos.y) * 0.03);
      lit = connectedConcrete(lit,facade,footprint,blockFade,chipFade) * streak;
    }
    if (fam != 2) lit += vColor * emis * uEmissiveBoost;
    if ((surfState & 8) != 0) lit += vec3(.12, .05, .26) * uEmissiveBoost;
    lit *= finishTint[mIdx];
#ifdef TW_LIVE_FINISH
    lit = twApplyLiveFinish(lit, vWorldPos, N, V, mIdx, surfState, dist);
#endif
    if (district && N.y > .8 && (slot == 104 || slot == 82)) {
      // Broad diagonal pedestrian crossing between the four existing zebra walks.
      vec2 street = vWorldPos.xz + vec2(0., 2.);
      vec2 diagonal = vec2(street.x + street.y, street.x - street.y) * .70710678;
      float aa = clamp(fwidth(diagonal.x), .01, .45);
      float paint = 1. - smoothstep(.29-aa*.5, .29+aa*.5, abs(fract(diagonal.x*.59)-.5));
      float band = 1. - smoothstep(2.9, 3.1, abs(diagonal.y));
      band *= 1. - smoothstep(16., 16.3, abs(diagonal.x));
      lit = mix(lit, vec3(.59,.67,.73) * (.87+.13*grain), paint*band);
      vec3 spill = mix(vec3(.02,.19,.32),vec3(.36,.03,.11),smoothstep(-12.,12.,street.x));
      lit += spill * (.18+.42*fres) * smoothstep(.25,.83,sin(street.y*1.6 + grain*.3));
    }
    if (district && (materialCode == 832 || materialCode == 833) && abs(N.x) > .9) {
      // Facade-mounted LED panels remain part of the destructible wall.
      vec2 uv = vec2(-(vWorldPos.z + 16.) * sign(N.x), vWorldPos.y - 24.);
      float scan = .94 + .06 * cos(uv.y * 21.) * nearDetail;
      if (materialCode == 832) {
        vec2 q = uv - vec2(0.,1.);
        float halo = 1. - smoothstep(.55,.85,abs(length(q)-5.));
        float tail = (1.-smoothstep(.5,.8,abs(q.y+q.x))) * step(2.,q.x)*step(q.x,6.);
        vec3 sky = mix(vec3(.025,.095,.30),vec3(.02,.61,.74),.5+.5*sin(uv.y*.31+uv.x*.21+uTime*.65));
        lit = scan * mix(sky,vec3(1.45,1.55,1.62),max(halo,tail));
      } else {
        vec2 p = uv * .55;
        float one = max(abs(p.x+3.)-.22,abs(p.y)-1.85);
        float zero = abs(length(p*vec2(1.,.58))-1.)-.21;
        float nine = min(abs(length(p-vec2(2.9,.84))-.91)-.21,
                         max(abs(p.x-3.42-p.y*.34)-.22,abs(p.y+.65)-1.25));
        float ink = 1.-smoothstep(-.04,.07,min(one,min(zero,nine)));
        lit = scan * mix(vec3(.24,.012,.065),vec3(1.65,.29,.51),ink);
      }
    }
    if (crackLvl > 0) {
      // Procedural 2-bit Voronoi/spiderweb structural cracks (0 extra texture fetches)
      bool isGlassMat = (fam == 1 && mIdx < 13);
      vec2 cp = facade * (isGlassMat ? 1.85 : 1.15);
      vec2 ci = floor(cp), cf = fract(cp);
      float d1 = 8.0, d2 = 8.0;
      for (int ox = -1; ox <= 1; ox++) {
        for (int oy = -1; oy <= 1; oy++) {
          vec2 g = vec2(float(ox), float(oy));
          vec2 rnd = fract(sin(vec2(dot(ci + g, vec2(127.1, 311.7)), dot(ci + g, vec2(269.5, 183.3)))) * 43758.5453);
          float d = length(g + rnd - cf);
          if (d < d1) { d2 = d1; d1 = d; } else if (d < d2) { d2 = d; }
        }
      }
      float w = 0.045 + float(crackLvl) * 0.032;
      float line = 1.0 - smoothstep(0.0, w, d2 - d1);
      if (isGlassMat) {
        lit = mix(lit, vec3(0.86, 0.93, 1.0), line * (0.48 + 0.18 * float(crackLvl)));
      } else {
        lit = mix(lit, lit * 0.10, line * (0.58 + 0.14 * float(crackLvl)));
        if (crackLvl == 3) lit += vec3(0.65, 0.18, 0.04) * smoothstep(w * 0.4, w * 1.4, d2 - d1) * (1.0 - smoothstep(w * 1.4, w * 2.5, d2 - d1)) * 0.62;
      }
    }

#else
    vec3 V = normalize(cameraPosition - vWorldPos);
    vec3 H = normalize(uKeyDir + V);
    float ndotl = dot(N, uKeyDir);
    float ndoth = max(dot(N, H), 0.0);
    int matId = int(floor(vMat + 0.5));

    #ifdef TOKYO_SURFACES
    // 12-Material Data-Driven PBR LUT: vec4(roughness, metallic, emissive, patternFamily)
    const vec4 MAT_PBR[12] = vec4[12](
      vec4(0.86, 0.04, 0.00, 0.0), // 0: Architectural Concrete
      vec4(0.14, 0.18, 0.00, 1.0), // 1: Curtain Wall Glass
      vec4(0.25, 0.00, 1.25, 3.0), // 2: Neon / LED Signage
      vec4(0.32, 0.85, 0.00, 0.0), // 3: Brushed Steel / HVAC / Gantry
      vec4(0.34, 0.06, 0.00, 2.0), // 4: Dark Rain-Slick Asphalt
      vec4(0.30, 0.05, 0.92, 3.0), // 5: Warm 3000K Commercial Storefront
      vec4(0.16, 0.65, 0.00, 0.0), // 6: Automotive / Train Clearcoat
      vec4(0.92, 0.00, 0.00, 0.0), // 7: Urban Foliage / Bark
      vec4(0.46, 0.08, 0.00, 0.0), // 8: Japanese Ceramic Facade Tile
      vec4(0.82, 0.03, 0.00, 0.0), // 9: Terracotta / Dark Brick Masonry
      vec4(0.72, 0.05, 0.00, 2.0), // 10: Granite Sidewalk Pavers
      vec4(0.66, 0.04, 0.00, 0.0)  // 11: Warm Cedar Timber Louvers
    );
    int mIdx = clamp(matId & 15, 0, 11);
    int crackLvl = (matId >> 4) & 3;
    vec4 mp = MAT_PBR[mIdx];
    float rough = mp.x, metal = mp.y;

    // Grounded Tokyo nocturnal lighting (neutral charcoal shadows, warm 3000K street bounce)
    vec3 albedo = mix(vColor * vColor, vColor, 0.45);
    vec3 skyAmb = mix(vec3(0.06, 0.075, 0.115), vec3(0.13, 0.155, 0.21), max(0.0, N.y) * 0.5 + 0.5);
    float diff = smoothstep(-0.12, 0.85, ndotl);
    vec3 lit = albedo * (skyAmb + vec3(0.76, 0.80, 0.88) * diff * 0.82);

    // 3000K warm streetlamp + subtle Shibuya signage bounce near street level
    float streetGlow = exp(-max(0.0, vWorldPos.y) * 0.058);
    vec3 bounceCol = mix(vec3(0.24, 0.17, 0.10), vec3(0.14, 0.19, 0.24), smoothstep(-28.0, 28.0, vWorldPos.x));
    lit += albedo * bounceCol * streetGlow * (mIdx == 7 ? 0.18 : 0.42);

    // Unified GGX-like specular + Fresnel from PBR LUT (zero per-material branching)
    float rim = pow(1.0 - max(dot(N, V), 0.0), 3.2);
    float shininess = mix(96.0, 6.0, rough * rough);
    float spec = pow(ndoth, shininess) * mix(0.65, 0.08, rough);
    vec3 specTint = mix(vec3(0.85, 0.90, 1.0), albedo * 1.4, metal);
    lit += specTint * spec + mix(uRimColor, vec3(0.45, 0.56, 0.72), 0.55) * rim * mix(0.32, 0.04, rough);

    vec2 facade = vec2(abs(N.x) > .5 ? vWorldPos.z : vWorldPos.x, vWorldPos.y);
    float nearDetail = 1. - smoothstep(.03, .22, length(fwidth(vWorldPos)));
    float grain = fract(52.9829 * fract(dot(floor((facade + vWorldPos.xz*.17)*7.), vec2(.06711,.00584))));

    // Only 4 procedural pattern families for all 12 materials
    if (mp.w < 0.5) {
      // Family 0: Architectural Cladding (concrete seams, ceramic 2x4 tile, brick bond, cedar louvers, foliage)
      if (mIdx == 8) {
        vec2 tu = fract(facade * vec2(1.4, 2.8));
        float seam = step(0.06, tu.x) * step(0.10, tu.y);
        lit *= mix(0.78, 1.04, seam) * (1. - .08 * smoothstep(.8, .98, grain) * nearDetail);
      } else if (mIdx == 9) {
        float row = floor(facade.y * 3.6);
        vec2 bu = fract(vec2(facade.x * 1.8 + mod(row, 2.0) * 0.5, facade.y * 3.6));
        float mortar = step(0.07, bu.x) * step(0.12, bu.y);
        lit *= mix(0.64, 0.94 + 0.14 * fract(sin(row * 17.3 + floor(facade.x * 1.8) * 31.7) * 43758.5), mortar);
      } else if (mIdx == 11) {
        float slat = 0.82 + 0.24 * step(0.24, fract(facade.x * 3.2));
        lit *= slat;
      } else if (mIdx == 7) {
        float leaf = fract(52.9829 * fract(dot(floor(vWorldPos * 2.6), vec3(.06711,.00584,.0913))));
        lit *= 0.76 + 0.34 * leaf;
      } else {
        vec2 form = fract(facade * 0.35);
        float panel = mix(0.86, 1.0, step(0.03, form.x) * step(0.03, form.y));
        lit *= panel * (1. - (mIdx == 3 ? 0.10 : 0.20) * smoothstep(.80, .98, grain) * nearDetail);
      }
    } else if (mp.w < 1.5) {
      // Family 1: Curtain Wall Glass (realistic warm 3000K / cool 5000K office bays + sky Fresnel)
      vec2 bay = facade / vec2(2.4, 3.3), uv = fract(bay), aa = clamp(fwidth(bay), .002, .18);
      float seed = fract(52.9829 * fract(dot(floor(bay), vec2(.06711, .00584))));
      vec2 pane = smoothstep(vec2(.07,.16)-aa, vec2(.07,.16)+aa, uv) * (1.-smoothstep(vec2(.93,.88)-aa, vec2(.93,.88)+aa, uv));
      float mask = pane.x * pane.y * (1.-abs(N.y)) * smoothstep(.014, .014+aa.x, abs(uv.x-.50));
      vec3 gCol = mix(vec3(.025,.038,.062), vec3(.085,.125,.185), smoothstep(.20,.78,fract(dot(facade,vec2(.032,.055))+V.x*.24)))
                + vec3(.14,.20,.30) * rim * 1.4;
      vec3 officeLamp = mix(vec3(.78,.86,.96), vec3(.98,.76,.44), step(.38, seed));
      float occ = smoothstep(.62, .90, seed) * (.42 + .35 * step(.58, uv.y));
      lit = mix(lit * .75, gCol + officeLamp * occ * .62, mask * .90) + vec3(.55,.72,.92) * spec * .65;
    } else if (mp.w < 2.5) {
      // Family 2: Ground Surfaces (Wet Charcoal Asphalt w/ puddles vs Granite Sidewalk Pavers)
      if (mIdx == 10) {
        vec2 pu = fract(vWorldPos.xz * 1.15);
        float joint = step(0.04, pu.x) * step(0.04, pu.y);
        lit *= mix(0.76, 1.02, joint) * (1. - .12 * smoothstep(.80, .98, grain) * nearDetail);
      } else {
        float pud = smoothstep(.42, .80, sin(vWorldPos.x*.18)*cos(vWorldPos.z*.16)*.5 + .5);
        vec3 roadRef = mix(vec3(.30,.21,.12), vec3(.12,.22,.32), smoothstep(-26., 26., vWorldPos.x));
        lit += roadRef * rim * (.24 + .52 * pud) * step(.80, N.y) + vec3(.75,.82,.92) * spec * (.35 + .55 * pud);
        lit *= 1. - .18 * smoothstep(.80, .98, grain) * nearDetail;
      }
    } else {
      // Family 3: Emissive Surfaces (2: LED/Neon Signage vs 5: Warm 3000K Commercial Storefronts)
      if (mIdx == 2) {
        // Group adjacent panels by facade depth, not by their voxel colour.
        // Continuous, antialiased, metre-scaled strokes on dark backing.
        float depth = dot(vWorldPos, N);
        float side = step(0.5, fract(depth * .273));
        vec3 ink = mix(vec3(.12,.61,.86), vec3(1.,.41,.16), side);
        vec2 uv = facade + vec2(depth*.43, depth*.19);
        float phase = uv.y - 1.6 * sin(uv.x*.31) - .26 * sin(uv.x*.93);
        float aa = max(.01, .55 * fwidth(phase));
        float edge = abs(fract(phase / 3.35 + .5) - .5) * 3.35;
        float line = 1. - smoothstep(.074-aa, .074+aa, edge);
        float parallel = 1. - smoothstep(.032-aa, .032+aa, abs(edge-.32));
        float light = (line + .55*parallel + .13*exp(-edge*3.)) * (1.-abs(N.y));
        lit = vec3(.012,.018,.030) + ink * light * mp.z * uEmissiveBoost;
      } else {
        vec2 uv = fract(facade / vec2(2.8, 3.2));
        float fr = smoothstep(.05,.10,uv.x)*(1.-smoothstep(.90,.95,uv.x))*smoothstep(.08,.14,uv.y)*(1.-smoothstep(.88,.94,uv.y));
        lit = mix(lit * .55, vColor * max(0.95, uEmissiveBoost * 0.78), .25 + .75 * fr);
      }
    }
    if (crackLvl > 0) {
      // Procedural 2-bit Voronoi/spiderweb structural cracks (0 extra texture fetches)
      vec2 cp = (abs(N.y) > .5 ? vWorldPos.xz : facade) * (mIdx == 1 ? 1.85 : 1.15);
      vec2 ci = floor(cp), cf = fract(cp);
      float d1 = 8.0, d2 = 8.0;
      for (int ox = -1; ox <= 1; ox++) {
        for (int oy = -1; oy <= 1; oy++) {
          vec2 g = vec2(float(ox), float(oy));
          vec2 rnd = fract(sin(vec2(dot(ci + g, vec2(127.1, 311.7)), dot(ci + g, vec2(269.5, 183.3)))) * 43758.5453);
          float d = length(g + rnd - cf);
          if (d < d1) { d2 = d1; d1 = d; } else if (d < d2) { d2 = d; }
        }
      }
      float w = 0.045 + float(crackLvl) * 0.032;
      float line = 1.0 - smoothstep(0.0, w, d2 - d1);
      if (mIdx == 1) {
        lit = mix(lit, vec3(0.84, 0.91, 0.98), line * (0.45 + 0.18 * float(crackLvl)));
      } else {
        lit = mix(lit, lit * 0.12, line * (0.55 + 0.15 * float(crackLvl)));
        if (crackLvl == 3) lit += vec3(0.55, 0.16, 0.04) * smoothstep(w * 0.4, w * 1.4, d2 - d1) * (1.0 - smoothstep(w * 1.4, w * 2.5, d2 - d1)) * 0.55;
      }
    }
    #else
    // Chromatic Nocturnal Cel-Shading base
    vec3 surface = mix(vColor * vColor, vColor, 0.38);
    vec3 shadowCol = mix(surface * vec3(0.31, 0.39, 0.60), vec3(0.025, 0.028, 0.065), 0.35);
    vec3 midCol = surface * vec3(0.65, 0.74, 0.92);
    vec3 highCol = surface * vec3(0.82, 0.91, 1.04);
    vec3 lit = ndotl > 0.46 ? highCol : (ndotl > 0.02 ? midCol : shadowCol);

    // Height-based Shibuya Neon Street Bounce Light
    float streetGlow = exp(-max(0.0, vWorldPos.y) * 0.048);
    vec3 bounceCol = mix(vec3(0.18, 0.08, 0.27), vec3(0.055, 0.19, 0.28), smoothstep(-16.0, 16.0, vWorldPos.x));
    lit += bounceCol * streetGlow * (matId == 7 ? 0.10 : 0.24);

    float rim = pow(1.0 - max(dot(N, V), 0.0), 2.4);
    float rimStep = smoothstep(0.42, 0.62, rim);
    vec2 facade = vec2(abs(N.x) > .5 ? vWorldPos.z : vWorldPos.x, vWorldPos.y);
    float grain = fract(52.9829 * fract(dot(floor((facade + vWorldPos.xz*.17)*7.),vec2(.06711,.00584))));
    float nearDetail = 1. - smoothstep(.03, .22, length(fwidth(vWorldPos)));

    float spec = smoothstep(0.86, 0.95, ndoth), wear = smoothstep(.82, .98, grain) * nearDetail;
    if (matId == 1) {
      vec2 bay = facade / vec2(2.25, 3.15), uv = fract(bay), aa = clamp(fwidth(bay), .002, .18);
      float seed = fract(52.9829 * fract(dot(floor(bay), vec2(.06711, .00584))));
      vec2 pane = smoothstep(vec2(.08,.20)-aa, vec2(.08,.20)+aa, uv) * (1.-smoothstep(vec2(.94,.88)-aa, vec2(.94,.88)+aa, uv));
      float mask = pane.x * pane.y * (1.-abs(N.y)) * smoothstep(.012, .012+aa.x, abs(uv.x-.53));
      vec3 gCol = mix(vec3(.018,.034,.068), vec3(.075,.145,.235), smoothstep(.24,.72,fract(dot(facade,vec2(.038,.062))+V.x*.22)))
                + uRimColor * rimStep * .22 + mix(vec3(.32,.58,.74), vec3(.95,.62,.28), step(.55,seed)) * smoothstep(.68,.92,seed) * (.45+.22*step(.60,uv.y));
      lit = mix(lit * (.78 + .14*seed*(1.-abs(N.y))), gCol, mask * .86) + vec3(.45,.72,1.) * smoothstep(.94,.99,ndoth) * .28;
    } else if (matId == 2) {
      lit = vColor * max(1.18, uEmissiveBoost * 1.08) * (.86 + .14*sin(vWorldPos.y*10.5 - uTime*3.2)) * (.90 + .10*sin(facade.x*8.)*sin(facade.y*8.)) * (.94 + .06*sin(uTime*2.1 + vWorldPos.x*.15));
    } else if (matId == 3) {
      lit = (lit * vec3(.86,.92,1.04) + vec3(.32,.42,.58) * spec * .55 + uRimColor * rimStep * .16) * (1. - .12 * wear);
    } else if (matId == 4) {
      float pud = smoothstep(.35, .78, sin(vWorldPos.x*.22)*cos(vWorldPos.z*.19)*.5 + .5);
      vec3 nRef = mix(vec3(.30,.09,.24), vec3(.07,.26,.36), smoothstep(-24., 24., vWorldPos.x));
      lit = (lit + nRef * rim * (.18 + .34*pud) * step(.80, N.y) + uRimColor * spec * (.18 + .28*pud)) * (1. - .16 * wear);
    } else if (matId == 5) {
      vec2 uv = fract(facade / vec2(2.6, 3.2));
      float fr = smoothstep(.05,.10,uv.x)*(1.-smoothstep(.90,.95,uv.x))*smoothstep(.08,.14,uv.y)*(1.-smoothstep(.88,.94,uv.y));
      lit = mix(lit * .65, vColor * max(1.05, uEmissiveBoost * .88), .35 + .65 * fr);
    } else if (matId == 6) {
      lit += vec3(.65,.78,.95) * smoothstep(.88,.96,ndoth) * .52 + uRimColor * rimStep * .18;
    } else if (matId == 7) {
      lit *= .82 + .30 * fract(52.9829 * fract(dot(floor(vWorldPos*2.5), vec3(.06711,.00584,.0913))));
    } else {
      lit = (lit + uRimColor * rimStep * .075) * (1. - .26 * wear);
    }
    #endif

#endif
#if defined(WARD_NIGHT_BOUNCE) && defined(TOKYO_10KM_SURFACES)
    // Skip explicitly emissive families and slash-bright surfaces.
    if (emis < .5 && (surfState & 4) == 0) lit=nightBounce(lit,albedo,vWorldPos,N);
#endif
    lit = shrineFilm(lit, vWorldPos, N, V);
#ifdef TOKYO_10KM_SURFACES
    float steppedFog = smoothstep(uFogNear * .50, uFogFar * .92, dist);
    vec3 fogTint = mix(vec3(.048,.052,.092), uFogColor, .18);
    vec3 surfaced = furnaceOnSurface(lit, vWorldPos, N);
    vec3 finalColor = mix(acesFilm(surfaced * 1.12), fogTint, steppedFog * 0.84);

#else
    float dist = length(cameraPosition - vWorldPos);
    float steppedFog = smoothstep(uFogNear * .50, uFogFar * .92, dist);
    vec3 fogTint = mix(vec3(.053,.047,.091), uFogColor, .12);
    vec3 finalColor = mix(furnaceOnSurface(lit,vWorldPos,N), fogTint, steppedFog * 0.82);

#endif
    float value = dot(finalColor,vec3(.2126,.7152,.0722));
    vec3 voidGrade = mix(finalColor*.39, vec3(.23,.30,.48)*value,.66);
    vec3 shrineGrade = finalColor * vec3(.86,.44,.47) + value*vec3(.13,.009,.018);
    finalColor = mix(finalColor,shrineGrade,uDomainLight.x*.74);
    finalColor = mix(finalColor,voidGrade,uDomainLight.y*.90);
    if (uPurpleGain > .002) {
      vec3 d = uPurpleLight.xyz-vWorldPos;
      float d2=dot(d,d);
      float dx = d2/max(.01,uPurpleLight.w*uPurpleLight.w);
      float falloff = max(0.,1.-dx);
      float facing=.30+.70*max(0.,dot(N,d*inversesqrt(max(.001,d2))));
      float x=uPurpleGain*falloff*falloff*facing/(1.+3.*dx);
      // Warm white nearest the source, saturated purple across the spill.
      vec3 wash=mix(uLimitlessTint,mix(uLimitlessTint,vec3(1.),.57),falloff*falloff);
      float saturatedRed=step(.97,uLimitlessTint.r)*(1.-step(.10,uLimitlessTint.g));
      finalColor*=mix(vec3(1.),vec3(1.,.66,.69),saturatedRed*clamp(x,0.,.83));
      finalColor=1.-(1.-clamp(finalColor,0.,1.))*(1.-wash*clamp(x,0.,.93));
    }
    if (uVoxelBevelAo > 0.001) {
      float camDist = length(cameraPosition - vWorldPos);
      float aoFade = (1.0 - smoothstep(9.0, 54.0, camDist)) * uVoxelBevelAo;
#ifdef TOKYO_10KM_SURFACES
      // Keep silhouettes, but don't stamp a second tile pattern over the bond.
      if (fam == 0 || fam == 4) aoFade *= .27;
#endif
      if (aoFade > 0.002) {
        vec2 fuv = abs(N.x) > 0.5 ? vLocalPos.zy : (abs(N.y) > 0.5 ? vLocalPos.xz : vLocalPos.xy);
        vec2 af = abs(fuv);
        float edgeDist = 0.5 - max(af.x, af.y);
        float seam = smoothstep(0.0, 0.13, edgeDist);
        float corner = smoothstep(0.32, 0.5, min(af.x, af.y));
        float seamAo = mix(1.0, (0.76 + 0.24 * seam) * (1.0 - 0.14 * corner), clamp(aoFade, 0.0, 1.4));
        float bevelBand = smoothstep(0.015, 0.055, edgeDist) * (1.0 - smoothstep(0.055, 0.125, edgeDist));
        float litEdge = max(0.0, dot(N, normalize(uKeyDir))) * 0.11 + 0.025;
        finalColor = finalColor * seamAo + vec3(litEdge * bevelBand * clamp(aoFade, 0.0, 1.25));
      }
    }
    gl_FragColor = vec4(finalColor, 1.0);
  }
`;

const OUTLINE_VERTEX = /* glsl */ `
  attribute vec3 instancePos;
  attribute vec4 instanceColorScale;
  attribute float instanceOuterFloor;

  uniform float uMaxScale;
  uniform float uOutlineExpand;
  uniform float uFlattenGround;

  varying float vVisible;
  varying float vFogFactor;

  uniform float uFogNear;
  uniform float uFogFar;

  ${CITY_GROUND_SHAPE}

  void main() {
    float scale = instanceColorScale.a * uMaxScale;
    if (scale <= 0.001) {
      vVisible = 0.0;
      gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
      return;
    }
    float approxDist = length(cameraPosition - instancePos);
    if (approxDist > ${OUTLINE_RANGE.toFixed(1)}) {
      vVisible = 0.0;
      gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
      return;
    }
    vVisible = 1.0;
    vec3 localScale = glyphExtents(instancePos, instanceOuterFloor, scale);
    // An inverted ink shell seen from inside fills the screen black. A
    // moving fragment can contain the eye even with swept body movement.
    // Cull only that outline, not the fill or any authoritative world slot.
    if (all(lessThanEqual(abs(frameLocal(cameraPosition - instancePos)),
                          localScale * 0.5 + vec3(scale * uOutlineExpand)))) {
      vVisible = 0.0;
      gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
      return;
    }
    vec3 expanded = position * localScale + normal * (scale * uOutlineExpand);
    vec3 worldPos = instancePos + frameWorld(expanded);
    float dist = approxDist;
    vFogFactor = smoothstep(uFogNear, uFogFar, dist);
    gl_Position = projectionMatrix * viewMatrix * vec4(worldPos, 1.0);
  }
`;

const OUTLINE_FRAGMENT = /* glsl */ `
  uniform vec3 uInkColor;
  uniform vec3 uFogColor;

  varying float vVisible;
  varying float vFogFactor;

  void main() {
    if (vVisible < 0.5) discard;
    vec3 color = mix(uInkColor, uFogColor, vFogFactor * 0.90);
    gl_FragColor = vec4(color, 1.0);
  }
`;

function createInstancedLayer({
  capacity,
  maxScale,
  outlineExpand,
  flattenGround,
  rimColor,
  inkColor,
  emissiveBoost,
  fogNear,
  fogFar,
}) {
  const baseBox = new THREE.BoxGeometry(1, 1, 1);
  const geometry = new THREE.InstancedBufferGeometry();
  geometry.index = baseBox.index;
  geometry.attributes.position = baseBox.attributes.position;
  geometry.attributes.normal = baseBox.attributes.normal;

  const posArray = new Float32Array(capacity * 3);
  const colorArray = new Uint8Array(capacity * 4);
  const outerFloorArray = new Uint8Array(capacity);
  const materialArray = new Uint16Array(capacity);

  const posAttr = new THREE.InstancedBufferAttribute(posArray, 3);
  posAttr.setUsage(THREE.DynamicDrawUsage);
  const colorAttr = new THREE.InstancedBufferAttribute(colorArray, 4, true);
  colorAttr.setUsage(THREE.DynamicDrawUsage);
  const outerFloorAttr = new THREE.InstancedBufferAttribute(outerFloorArray, 1);
  const materialAttr = new THREE.InstancedBufferAttribute(materialArray, 1);
  materialAttr.setUsage(THREE.DynamicDrawUsage);

  geometry.setAttribute("instancePos", posAttr);
  geometry.setAttribute("instanceColorScale", colorAttr);
  geometry.setAttribute("instanceOuterFloor", outerFloorAttr);
  geometry.setAttribute("instanceMaterial", materialAttr);
  geometry.instanceCount = 0;

  const keyDir = new THREE.Vector3(-0.42, 0.84, -0.34).normalize();
  const fogColor = new THREE.Color(0x050711);

  const materialAtlas = buildMaterial1024LutTexture();
  const fillMaterial = new THREE.ShaderMaterial({
    vertexShader: FILL_VERTEX,
    fragmentShader: FILL_FRAGMENT,
    uniforms: {
      uMaxScale: { value: maxScale },
      uFlattenGround: { value: flattenGround ? 1.0 : 0.0 },
      uKeyDir: { value: keyDir },
      ...furnaceSurfaceUniforms(),
      uRimColor: { value: new THREE.Color(rimColor) },
      uShadowTint: { value: new THREE.Color(0x0c132a) },
      uFogColor: { value: fogColor },
      uFogNear: { value: fogNear },
      uFogFar: { value: fogFar },
      uEmissiveBoost: { value: emissiveBoost },
      uTime: { value: 0 },
      uMacroMaterials: { value: 0 },
      uMat16Mode: { value: 0 },
      uMaterialAtlas: { value: materialAtlas },
      uMaterialAtlasSize: { value: new THREE.Vector2(materialAtlas.image.width, materialAtlas.image.height) },
      uShrinePool: { value: new THREE.Vector4(0,0,0,0) },
      uShrineAge: { value: 0 },
      uShrineAxis: { value: new THREE.Vector2(1,0) },
      uDomainLight: { value: new THREE.Vector2() },
      uPurpleLight: { value: new THREE.Vector4() },
      uPurpleGain: { value: 0 },
      uLimitlessTint: { value: new THREE.Vector3(.61,.10,.91) },
      uVoxelBevelAo: { value: 1.0 },
    },
    side: THREE.FrontSide,
    depthWrite: true,
    depthTest: true,
  });

  const outlineMaterial = new THREE.ShaderMaterial({
    vertexShader: OUTLINE_VERTEX,
    fragmentShader: OUTLINE_FRAGMENT,
    uniforms: {
      uMaxScale: { value: maxScale },
      uOutlineExpand: { value: outlineExpand },
      uFlattenGround: { value: flattenGround ? 1.0 : 0.0 },
      uInkColor: { value: new THREE.Color(inkColor) },
      uFogColor: { value: fogColor },
      uFogNear: { value: fogNear },
      uFogFar: { value: fogFar },
    },
    side: THREE.BackSide,
    depthWrite: true,
    depthTest: true,
  });

  const fillMesh = new THREE.Mesh(geometry, fillMaterial);
  fillMesh.frustumCulled = false;
  fillMesh.renderOrder = 1;

  const outlineMesh = new THREE.Mesh(geometry, outlineMaterial);
  outlineMesh.frustumCulled = false;
  outlineMesh.renderOrder = 0;

  const group = new THREE.Group();
  group.add(outlineMesh);
  group.add(fillMesh);

  return {
    group,
    fillMesh,
    outlineMesh,
    geometry,
    fillMaterial,
    outlineMaterial,
    posArray,
    colorArray,
    posAttr,
    colorAttr,
    outerFloorArray,
    outerFloorAttr,
    materialArray,
    materialAttr,
    capacity,
    resize(nextCapacity) {
      const target = Math.max(nextCapacity, 1024);
      this.posArray = new Float32Array(target * 3);
      this.colorArray = new Uint8Array(target * 4);
      this.posAttr = new THREE.InstancedBufferAttribute(this.posArray, 3);
      this.posAttr.setUsage(THREE.DynamicDrawUsage);
      this.colorAttr = new THREE.InstancedBufferAttribute(this.colorArray, 4, true);
      this.colorAttr.setUsage(THREE.DynamicDrawUsage);
      this.geometry.setAttribute("instancePos", this.posAttr);
      this.geometry.setAttribute("instanceColorScale", this.colorAttr);
      this.outerFloorArray = new Uint8Array(target);
      this.outerFloorAttr = new THREE.InstancedBufferAttribute(this.outerFloorArray, 1);
      this.geometry.setAttribute("instanceOuterFloor", this.outerFloorAttr);
      this.materialArray = new Uint16Array(target);
      this.materialAttr = new THREE.InstancedBufferAttribute(this.materialArray, 1);
      this.materialAttr.setUsage(THREE.DynamicDrawUsage);
      this.geometry.setAttribute("instanceMaterial", this.materialAttr);
      this.capacity = target;
    },
    dispose() {
      this.detached?.dispose();
      this.visibleInstances?.dispose();
      this.geometry.dispose();
      this.fillMaterial.uniforms.uMaterialAtlas.value?.dispose();
      this.fillMaterial.dispose();
      this.outlineMaterial.dispose();
    },
  };
}

export class VectorArenaRenderer {
  setPurpleLight(point, range=0, gain=0, tint=null) {
    for (const layer of [this.envLayer,this.cityLayer,this.actorLayer]){
      const u=layer.fillMaterial.uniforms;
      u.uPurpleGain.value=gain;
      if(point){
        u.uPurpleLight.value.set(point.x,point.y,point.z,range);
        if(tint)u.uLimitlessTint.value.copy(tint);
      }
    }
  }

  constructor(scene, surfaceNormals = null, timberFinish = false, twFinish = null) {
    this.scene = scene;
    this.root = new THREE.Group();
    this.root.name = "vector-arena-root";
    this.scene.add(this.root);

    this.envLayer = createInstancedLayer({
      capacity: 100000,
      maxScale: ENV_MAX_SCALE,
      outlineExpand: 0.036,
      flattenGround: true,
      rimColor: 0x3b8cff,
      inkColor: 0x050712,
      emissiveBoost: 1.13,
      fogNear: 180.0,
      fogFar: 620.0,
    });

    if (timberFinish === true) this.envLayer.fillMaterial.defines.TIMBER_FINISH = 1;
    if (surfaceNormals) {
      const fill = this.envLayer.fillMaterial;
      const activate = maps => {
        if (!maps) return;
        fill.defines.SURFACE_NORMALS = 1;
        fill.uniforms.uSurfaceNormals = { value: maps.texture };
        fill.fragmentShader = maps.glsl + fill.fragmentShader;
        fill.needsUpdate = true;
        fill.addEventListener("dispose", () => maps.texture.dispose());
      };
      if (surfaceNormals.then) surfaceNormals.then(activate);
      else activate(surfaceNormals);
    }
    this.twFinish = null;
    if (twFinish) {
      const fill = this.envLayer.fillMaterial;
      const activateTw = bridge => {
        if (!bridge) return;
        this.twFinish = bridge;
        bridge.bindToMaterial(fill, THREE);
      };
      if (twFinish.then) twFinish.then(activateTw);
      else activateTw(twFinish);
    }

    this.actorLayer = createInstancedLayer({
      capacity: 28000,
      maxScale: ACTOR_MAX_SCALE,
      outlineExpand: 0.085,
      flattenGround: false,
      rimColor: 0x62f6ff,
      inkColor: 0x04050c,
      emissiveBoost: 1.75,
      fogNear: 200.0,
      fogFar: 650.0,
    });

    this.cityLayer = createInstancedLayer({
      capacity: 36000,
      maxScale: 6.0,
      outlineExpand: 0.032,
      flattenGround: false,
      rimColor: 0x4ca8ff,
      inkColor: 0x050712,
      emissiveBoost: 1.48,
      fogNear: 190.0,
      fogFar: 620.0,
    });

    this.root.add(this.envLayer.group);
    this.root.add(this.cityLayer.group);
    this.root.add(this.actorLayer.group);

    this.cityCount = 0;
    this.cityState = new Uint8Array(0); // 0=intact, 1=flying, 2=settled, 3=vaporized
    this.cityVel = new Float32Array(0);
    this.cityBuildingId = new Int16Array(0);
    this.cityBaseY = new Float32Array(0);
    this.cityDestroyed = 0;
    this.citySignature = "";
    this.processedBeams = new Set();
    this.processedSlashes = new Set();
    this.shrineSliceAccum = 0;

    this.enabled = true;
    this.actorsEnabled = true;
    this.envEnabled = true;
    this.hasReceivedFrame = false;

    this.stats = {
      envTotal: 0,
      envDeltaLast: 0,
      envDestroyed: 0,
      outerGroundPoints: 0,
      actorPoints: 0,
      binaryFrames: 0,
      lastBytes: 0,
    };
  }

  // A small palette arrives only at scene setup / new subcell ownership.
  // The matrix columns are the server's three basis vectors in world space.
  setBuildingFrames(table) {
    const layer = this.envLayer;
    const enabled = Boolean(table?.ranges?.length);
    const toggle = enabled !== !!layer.frameKeys;
    if (!enabled && !toggle) return;
    const ranges = enabled ? [...table.ranges, ...table.children] : [];
    const keys = enabled ? new Uint8Array(Math.max(layer.capacity, ...ranges.map(r => r[1]))) : null;
    for (const [start, stop, key] of ranges) keys.fill(key, start, stop);
    layer.frameKeys = keys;
    const palette = new Float32Array(16 * 9);
    if (enabled) table.bases.forEach((basis, i) => palette.set(basis, 9 * i));
    for (const m of [layer.fillMaterial, layer.outlineMaterial]) {
      if (enabled) {
        m.defines.BUILDING_FRAMES = 1;
        m.uniforms.uBuildingFrame = {value: palette};
      } else {
        delete m.defines.BUILDING_FRAMES;
        delete m.uniforms.uBuildingFrame;
      }
      if (toggle) m.needsUpdate = true;
    }
  }

  // Called immediately before rendering, after the last camera adjustment.
  // Queries, delta packet indices and destruction still see the entire world.
  prepareView(camera) {
    const layer = this.envLayer;
    if (!layer.group.visible || !this.hasReceivedFrame) return;
    if (layer.visibleInstances?.sourcePositions !== layer.posArray || layer.visibleInstances.framed !== !!layer.frameKeys) {
      layer.visibleInstances?.dispose();
      layer.visibleInstances = createVisibleInstances(layer);
      layer.fillMesh.geometry = layer.visibleInstances.fill;
      layer.outlineMesh.geometry = layer.visibleInstances.outline;
    }
    layer.visibleInstances.update(camera);
  }

  // Sample once when the shrine rises, including rooftops below the cast.
  supportBelow(x, z, ceiling) {
    const layer = this.envLayer;
    let top = -Infinity;
    const bases=layer.frameKeys && layer.fillMaterial.uniforms.uBuildingFrame.value;
    for (let i=0; i<layer.geometry.instanceCount; i++) {
      const half = layer.colorArray[i*4+3] / 255 * ENV_MAX_SCALE * .5;
      const j = i*3, y = layer.posArray[j+1];
      const flat = layer.outerFloorArray[i] || (y<.45 && y>-.35);
      const width = layer.outerFloorArray[i] ? CITY_OUTER_CELL_WIDTH*.5 : half;
      const surface = y + half * (flat ? .28 : 1);
      if (half>0 && surface<=ceiling && insideCellXZ(bases,layer.frameKeys?.[i],layer.posArray[j]-x,layer.posArray[j+2]-z,width)) top=Math.max(top,surface);
    }
    return Number.isFinite(top) ? top : null;
  }

  // Pick a rear staging point once, using the same visible vector blocks as
  // supportBelow. Bookkeeping is entirely visual; damage stays at cast centre.
  shrineFooting(origin, yaw, reach) {
    const [x,y,z]=origin, sin=Math.sin(yaw), cos=Math.cos(yaw);
    const candidates=[[0,-reach],[-7,-reach],[7,-reach],[0,-reach-7],[-6,-reach-7],[6,-reach-7]];
    const world=candidates.map(([u,v])=>[x+u*cos+v*sin,z-u*sin+v*cos]);
    const layer=this.envLayer, cells=layer.geometry.instanceCount, floors=Array(6).fill(-Infinity), blockers=new Uint8Array(6);
    const bases=layer.frameKeys && layer.fillMaterial.uniforms.uBuildingFrame.value;
    for(let i=0;i<cells;i++){
      const j=i*3,h=layer.colorArray[i*4+3]/255*ENV_MAX_SCALE*.5;
      if(!(h>0))continue;
      const [px,py,pz]=[layer.posArray[j],layer.posArray[j+1],layer.posArray[j+2]];
      const flat=layer.outerFloorArray[i]||(py<.45&&py>-.35);
      const width=layer.outerFloorArray[i]?CITY_OUTER_CELL_WIDTH*.5:h;
      const top=py+h*(flat?.28:1);
      if(top<y-12||py-h>y+8)continue;
      const dx=px-x,dz=pz-z;
      const uu=dx*cos-dz*sin,vv=dx*sin+dz*cos, ext=h*(Math.abs(sin)+Math.abs(cos));
      const key=layer.frameKeys?.[i];
      for(let k=0;k<6;k++){
        const [u,v]=candidates[k], [wx,wz]=world[k];
        if(top<=y+.14&&insideCellXZ(bases,key,px-wx,pz-wz,width))floors[k]=Math.max(floors[k],top);
        if(!flat&&top>y+.20&&py-h<y+7.8&&(key ? overlapsFootingXZ(bases,key,px-wx,pz-wz,uu-u,vv-v,cos,sin,h) : Math.abs(uu-u)<6.6+ext&&Math.abs(vv-v)<5.1+ext)){
          blockers[k]=1;
        }
      }
    }
    for(let k=0;k<6;k++)if(!blockers[k]&&Number.isFinite(floors[k]))
      return {x:candidates[k][0],z:candidates[k][1],y:floors[k]};
    return null;
  }

  setMode({ envEnabled = this.envEnabled, actorsEnabled = this.actorsEnabled } = {}) {
    this.envEnabled = Boolean(envEnabled);
    this.actorsEnabled = Boolean(actorsEnabled);
    this.enabled = this.envEnabled || this.actorsEnabled;
    this.envLayer.group.visible = this.envEnabled && this.hasReceivedFrame;
    this.cityLayer.group.visible = false;
    this.actorLayer.group.visible = this.actorsEnabled && this.hasReceivedFrame;
  }

  clear() {
    this.envLayer.detached?.reset();
    this.setBuildingFrames(null);
    this.hasReceivedFrame = false;
    this.envLayer.fillMaterial.uniforms.uMacroMaterials.value = 0;
    this.envLayer.geometry.instanceCount = 0;
    this.envLayer.fillMesh.geometry.instanceCount = 0;
    this.envLayer.outlineMesh.geometry.instanceCount = 0;
    this.cityLayer.geometry.instanceCount = 0;
    this.cityCount = 0;
    this.citySignature = "";
    this.cityDestroyed = 0;
    this.actorLayer.geometry.instanceCount = 0;
    this.stats.envTotal = 0;
    this.stats.actorPoints = 0;
    this.stats.envDestroyed = 0;
    this.stats.outerGroundPoints = 0;
  }

  applyBinaryFrame(buffer, sceneId) {
    const header = vectorFrameHeader(buffer);
    if (!header) return false;
    const flags = header[1];
    const fullEnv = (flags & 1) !== 0;
    const hasActors = (flags & 2) !== 0;
    const hasMaterials = (flags & 4) !== 0;
    const hasDeltaMaterials = (flags & 8) !== 0;
    const hasMat16 = (flags & VEC1_FLAG_MAT16) !== 0;
    const materialMode = (flags & VEC1_FLAG_MAT1024) ? 2 : Number(hasMat16);
    const envTotal = header[2];
    const envDeltaCount = header[3];
    const actorCount = header[4];
    const envDestroyed = header[5];

    const layer = this.envLayer;
    // Validate before resizing buffers, writing coordinates or flipping scenes.
    if (!fullEnv && (!this.hasReceivedFrame || envTotal !== this.stats.envTotal)) return false;
    const uniforms = layer.fillMaterial.uniforms;
    if (hasDeltaMaterials && (!uniforms.uMacroMaterials.value ||
        materialMode !== uniforms.uMat16Mode.value)) return false;
    let offset = 24;

    // 1. Environment layer (full upload on scene load/reset, sparse delta thereafter)
    if (fullEnv) {
      if (envTotal > this.envLayer.capacity) {
        this.envLayer.resize(Math.ceil(envTotal * 1.25));
      }
      const posBytes = envTotal * 12;
      const colorBytes = envTotal * 4;
      if (offset + posBytes + colorBytes > buffer.byteLength) return false;

      const srcPos = new Float32Array(buffer, offset, envTotal * 3);
      offset += posBytes;
      const srcColor = new Uint8Array(buffer, offset, colorBytes);
      offset += colorBytes;

      this.envLayer.posArray.set(srcPos, 0);
      this.envLayer.colorArray.set(srcColor, 0);
      const classifyFloor = sceneId === "tokyo_10km" ? classifyMacroCityFloor : classifyOuterCityFloor;
      this.stats.outerGroundPoints = classifyFloor(srcPos, this.envLayer.outerFloorArray, envTotal);
      this.envLayer.outerFloorAttr.needsUpdate = true;
      // Render 100% of the live backend VEC1 vector world (ground, craters, monumental
      // skyscrapers, and Python scene_destruction.py structural collapse & falling rubble)!
      queueVectorUpload(this.envLayer.posAttr);
      queueVectorUpload(this.envLayer.colorAttr);
      this.envLayer.geometry.instanceCount = envTotal;
      this.stats.envTotal = envTotal;
    } else if (envDeltaCount > 0) {
      const idxBytes = envDeltaCount * 4;
      const posBytes = envDeltaCount * 12;
      const colorBytes = envDeltaCount * 4;
      if (offset + idxBytes + posBytes + colorBytes > buffer.byteLength) return false;

      const deltaIdx = new Uint32Array(buffer, offset, envDeltaCount);
      this._lastDeltaIndices = deltaIdx;
      offset += idxBytes;
      const deltaPos = new Float32Array(buffer, offset, envDeltaCount * 3);
      offset += posBytes;
      const deltaColor = new Uint8Array(buffer, offset, colorBytes);
      offset += colorBytes;

      const dstPos = this.envLayer.posArray;
      const dstColor = this.envLayer.colorArray;
      // Material bytes follow all actor bytes. Use only this packet's indices.
      const deltaMat = hasDeltaMaterials
        ? (hasMat16
          ? new Uint16Array(buffer, buffer.byteLength - envDeltaCount * 2, envDeltaCount)
          : new Uint8Array(buffer, buffer.byteLength - envDeltaCount, envDeltaCount))
        : null;
      for (const index of deltaIdx) if (index >= envTotal) return false;
      const limit = envTotal;
      let minIdx = limit;
      let maxIdx = -1;
      for (let i = 0; i < envDeltaCount; i += 1) {
        const idx = deltaIdx[i];
        if (deltaMat) layer.materialArray[idx] = deltaMat[i];
        if (idx < minIdx) minIdx = idx;
        if (idx > maxIdx) maxIdx = idx;
        const p3 = idx * 3;
        const s3 = i * 3;
        dstPos[p3] = deltaPos[s3];
        dstPos[p3 + 1] = deltaPos[s3 + 1];
        dstPos[p3 + 2] = deltaPos[s3 + 2];
        const c4 = idx * 4;
        const s4 = i * 4;
        dstColor[c4] = deltaColor[s4];
        dstColor[c4 + 1] = deltaColor[s4 + 1];
        dstColor[c4 + 2] = deltaColor[s4 + 2];
        dstColor[c4 + 3] = deltaColor[s4 + 3];
      }
      if (maxIdx >= minIdx) {
        const span = maxIdx - minIdx + 1;
        queueVectorUpload(this.envLayer.posAttr, minIdx * 3, span * 3);
        queueVectorUpload(this.envLayer.colorAttr, minIdx * 4, span * 4);
        if (deltaMat) queueVectorUpload(layer.materialAttr, minIdx, span);
      }
    }

    // 2. Dynamic actor layer (sculpted Python 3D vector models + dismemberment + aura)
    if (hasActors) {
      if (actorCount > this.actorLayer.capacity) {
        this.actorLayer.resize(Math.ceil(actorCount * 1.35));
      }
      const posBytes = actorCount * 12;
      const colorBytes = actorCount * 4;
      if (offset + posBytes + colorBytes > buffer.byteLength) return false;

      if (actorCount > 0) {
        const srcPos = new Float32Array(buffer, offset, actorCount * 3);
        offset += posBytes;
        const srcColor = new Uint8Array(buffer, offset, colorBytes);
        offset += colorBytes;
        if (this.actorsEnabled) {
          this.actorLayer.posArray.set(srcPos, 0);
          this.actorLayer.colorArray.set(srcColor, 0);
          this.actorLayer.posAttr.needsUpdate = true;
          this.actorLayer.colorAttr.needsUpdate = true;
        }
      }
      this.actorLayer.geometry.instanceCount = actorCount;
      this.stats.actorPoints = actorCount;
    }

    // 3. The full frame owns the palette. Never inherit bytes from another map.
    if (fullEnv) {
      const material = layer.fillMaterial;
      const mega = hasMaterials && (hasMat16 || sceneId === "tokyo_10km");
      if (mega !== Boolean(material.defines.TOKYO_10KM_SURFACES)) {
        if (mega) material.defines.TOKYO_10KM_SURFACES = 1;
        else delete material.defines.TOKYO_10KM_SURFACES;
        material.needsUpdate = true;
      }
      const tokyo = hasMaterials && !mega && sceneId === "shibuya_tokyo";
      if (tokyo !== Boolean(material.defines.TOKYO_SURFACES)) {
        if (tokyo) material.defines.TOKYO_SURFACES = 1;
        else delete material.defines.TOKYO_SURFACES;
        material.needsUpdate = true;
      }
      material.uniforms.uMacroMaterials.value = Number(hasMaterials);
      material.uniforms.uMat16Mode.value = hasMaterials ? materialMode : 0;
      if (hasMaterials) {
        layer.materialArray.set(
          hasMat16
            ? new Uint16Array(buffer, offset, envTotal)
            : new Uint8Array(buffer, offset, envTotal)
        );
      } else {
        layer.materialArray.fill(0, 0, envTotal);
      }
      queueVectorUpload(layer.materialAttr);
    }

    this.hasReceivedFrame = true;
    this.envLayer.group.visible = this.envEnabled;
    this.actorLayer.group.visible = this.actorsEnabled;
    this.stats.envDeltaLast = envDeltaCount;
    this.stats.envDestroyed = envDestroyed;
    this.stats.binaryFrames += 1;
    this.stats.lastBytes = buffer.byteLength;
    return true;
  }


  buildVectorCity(buildings) {
    if (!Array.isArray(buildings) || buildings.length === 0) return;
    if (!this.cityLayer?.group?.visible) return;
    const sig = buildings.map((b) => `${b.id}:${b.pos.join(",")}:${b.size.join(",")}`).join("|");
    if (sig === this.citySignature && this.cityCount > 0) return;
    this.citySignature = sig;
    this.processedBeams.clear();
    this.processedSlashes.clear();
    this.cityDestroyed = 0;

    // Monumental Tokyo/Shibuya proportions relative to ~3.8m anime fighters (25x-30x taller than Gojo!)
    const step = 3.85;
    const voxelScale = 3.92;
    const scaleByte = Math.min(255, Math.max(1, Math.round((voxelScale / 6.0) * 255)));

    const positions = [];
    const colors = [];
    const bIds = [];

    const parseHex = (hex, fallback) => {
      const clean = String(hex || "").replace("#", "");
      if (clean.length === 6) {
        const n = parseInt(clean, 16);
        if (!Number.isNaN(n)) return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
      }
      return fallback;
    };

    for (let bi = 0; bi < buildings.length; bi += 1) {
      const item = buildings[bi];
      const [rawCx, , rawCz] = item.pos;
      const [rawW, rawH, rawD] = item.size;
      // Push skyscrapers slightly outward so Shibuya Crossing stays wide while towers loom massive overhead
      const rDist = Math.max(1.0, Math.hypot(rawCx, rawCz));
      const pushOut = 14.0;
      const cx = rawCx + (rawCx / rDist) * pushOut;
      const cz = rawCz + (rawCz / rDist) * pushOut;
      const w = Math.max(18.0, rawW * 1.55);
      const d = Math.max(18.0, rawD * 1.55);
      const h = Math.max(66.0, Math.min(rawH * 1.65, 112.0));
      const nx = Math.max(3, Math.round(w / step));
      const ny = Math.max(4, Math.round(h / step));
      const nz = Math.max(3, Math.round(d / step));
      const dx = w / nx;
      const dy = h / ny;
      const dz = d / nz;

      const wallRgb = parseHex(item.base_color, [42, 54, 78]);
      const glassRgb = parseHex(item.glass_color, [72, 214, 255]);
      let seed = (item.seed || (bi + 1) * 977) % 233280;
      const rnd = () => {
        seed = (seed * 9301 + 49297) % 233280;
        return seed / 233280;
      };

      const neonSignY = Math.max(2, Math.floor(ny * 0.28));
      const accentSign = bi % 3 === 0 ? [255, 76, 138] : bi % 3 === 1 ? [66, 224, 255] : [255, 212, 110];

      for (let iy = 0; iy < ny; iy += 1) {
        const py = (iy + 0.5) * dy;
        const isRoof = iy === ny - 1;
        for (let ix = 0; ix < nx; ix += 1) {
          const px = cx - w * 0.5 + (ix + 0.5) * dx;
          for (let iz = 0; iz < nz; iz += 1) {
            const onWall = ix === 0 || ix === nx - 1 || iz === 0 || iz === nz - 1;
            if (!onWall && !isRoof) continue;
            const pz = cz - d * 0.5 + (iz + 0.5) * dz;

            let r = wallRgb[0];
            let g = wallRgb[1];
            let b = wallRgb[2];

            if (isRoof) {
              // Roof concrete + glowing edge parapet
              const onEdge = ix === 0 || ix === nx - 1 || iz === 0 || iz === nz - 1;
              if (onEdge) {
                r = 28; g = 38; b = 58;
              } else {
                r = 22; g = 28; b = 44;
              }
            } else if (iy === neonSignY && (ix > 0 && ix < nx - 1 || iz > 0 && iz < nz - 1)) {
              // Iconic Shibuya horizontal neon billboard band
              r = accentSign[0]; g = accentSign[1]; b = accentSign[2];
            } else {
              // Crisp alternating window grid with glowing cyan / warm-gold / Shibuya-pink lit panes
              const isCorner = (ix === 0 || ix === nx - 1) && (iz === 0 || iz === nz - 1);
              const isWindowRow = iy > 0 && iy % 2 === 1;
              const isWindowCol = !isCorner && ((ix + iz) % 2 === 0);
              if (isWindowRow && isWindowCol) {
                const litRoll = rnd();
                if (litRoll > 0.42) {
                  if (litRoll > 0.86) {
                    r = 255; g = 96; b = 150; // Shibuya pink neon
                  } else if (litRoll > 0.64) {
                    r = glassRgb[0]; g = glassRgb[1]; b = glassRgb[2]; // Cool cyan glass
                  } else {
                    r = 255; g = 226; b = 152; // Warm office glow
                  }
                } else {
                  r = 22; g = 30; b = 48; // Dark unlit window
                }
              } else {
                // Concrete frame with subtle vertical gradient
                const shade = 0.84 + (iy / ny) * 0.28;
                r = Math.min(255, Math.round(wallRgb[0] * shade));
                g = Math.min(255, Math.round(wallRgb[1] * shade));
                b = Math.min(255, Math.round(wallRgb[2] * shade));
              }
            }

            positions.push(px, py, pz);
            colors.push(r, g, b, scaleByte);
            bIds.push(bi);
          }
        }
      }
    }

    const total = bIds.length;
    if (total > this.cityLayer.capacity) {
      this.cityLayer.resize(Math.ceil(total * 1.2));
    }
    this.cityLayer.posArray.set(positions, 0);
    this.cityLayer.colorArray.set(colors, 0);
    this.cityLayer.posAttr.needsUpdate = true;
    this.cityLayer.colorAttr.needsUpdate = true;
    this.cityLayer.geometry.instanceCount = total;
    this.cityLayer.group.visible = false;

    this.cityCount = total;
    this.cityState = new Uint8Array(total);
    this.cityVel = new Float32Array(total * 3);
    this.cityBuildingId = Int16Array.from(bIds);
    this.cityBaseY = new Float32Array(total);
    for (let i = 0; i < total; i += 1) {
      this.cityBaseY[i] = positions[i * 3 + 1];
    }
  }

  carveRay(origin, target, radius = 6.5, { mode = "blast", force = 26.0, tint = null } = {}) {
    if (this.cityCount <= 0 || !origin || !target) return 0;
    const ox = origin[0], oy = origin[1], oz = origin[2];
    const tx = target[0], ty = target[1], tz = target[2];
    const vx = tx - ox, vy = ty - oy, vz = tz - oz;
    const lenSq = Math.max(0.001, vx * vx + vy * vy + vz * vz);
    const rSq = radius * radius;
    const coreSq = (radius * 0.56) * (radius * 0.56);

    const pos = this.cityLayer.posArray;
    const col = this.cityLayer.colorArray;
    const st = this.cityState;
    const vel = this.cityVel;
    const bHit = new Set();
    let carved = 0;

    for (let i = 0; i < this.cityCount; i += 1) {
      if (st[i] !== 0) continue;
      const p3 = i * 3;
      const px = pos[p3], py = pos[p3 + 1], pz = pos[p3 + 2];
      const t = Math.max(0, Math.min(1, ((px - ox) * vx + (py - oy) * vy + (pz - oz) * vz) / lenSq));
      const cx = ox + vx * t;
      const cy = oy + vy * t;
      const cz = oz + vz * t;
      const dx = px - cx, dy = py - cy, dz = pz - cz;
      const dSq = dx * dx + dy * dy + dz * dz;
      if (dSq > rSq) continue;

      const c4 = i * 4;
      carved += 1;
      bHit.add(this.cityBuildingId[i]);
      if (dSq < coreSq && Math.random() < 0.52) {
        // Vaporize inner tunnel core cleanly so a jagged hole punches straight through the skyscraper!
        st[i] = 3;
        col[c4 + 3] = 0;
      } else {
        // Detach & launch glowing charred facade blocks outward with physics!
        st[i] = 1;
        const inv = 1.0 / Math.max(0.4, Math.sqrt(dSq));
        const spd = force * (0.45 + Math.random() * 0.85);
        vel[p3] = dx * inv * spd + (Math.random() - 0.5) * 8.0;
        vel[p3 + 1] = Math.abs(dy * inv) * spd * 0.45 + 5.0 + Math.random() * 9.0;
        vel[p3 + 2] = dz * inv * spd + (Math.random() - 0.5) * 8.0;
        // Shrink flying debris chunk slightly & sear edges with cursed energy glow
        col[c4 + 3] = Math.max(24, Math.round(col[c4 + 3] * (0.55 + Math.random() * 0.35)));
        if (tint) {
          col[c4] = Math.min(255, Math.round(col[c4] * 0.45 + tint[0] * 0.55));
          col[c4 + 1] = Math.min(255, Math.round(col[c4 + 1] * 0.45 + tint[1] * 0.55));
          col[c4 + 2] = Math.min(255, Math.round(col[c4 + 2] * 0.45 + tint[2] * 0.55));
        }
      }
    }

    // Secondary structural fracture: overhang blocks above carved slice crack loose and cascade!
    if (carved >= 12 && bHit.size > 0) {
      const cutY = (oy + ty) * 0.5;
      for (let i = 0; i < this.cityCount; i += 1) {
        if (st[i] !== 0) continue;
        if (!bHit.has(this.cityBuildingId[i])) continue;
        const p3 = i * 3;
        if (pos[p3 + 1] > cutY + radius * 0.4 && Math.random() < (mode === "shred" ? 0.22 : 0.14)) {
          st[i] = 1;
          vel[p3] = (Math.random() - 0.5) * 7.5;
          vel[p3 + 1] = -2.0 + Math.random() * 4.0;
          vel[p3 + 2] = (Math.random() - 0.5) * 7.5;
          col[i * 4 + 3] = Math.max(24, Math.round(col[i * 4 + 3] * 0.72));
          carved += 1;
        }
      }
    }

    if (carved > 0) {
      this.cityDestroyed += carved;
      this.cityLayer.colorAttr.needsUpdate = true;
    }
    return carved;
  }

  carveSphere(center, radius = 9.0, { mode = "blast", force = 22.0, tint = null } = {}) {
    if (!center) return 0;
    return this.carveRay(
      [center[0], center[1], center[2]],
      [center[0] + 0.01, center[1] + 0.01, center[2] + 0.01],
      radius,
      { mode, force, tint },
    );
  }

  syncCombatDestruction(payload, dt) {
    if (Number.isFinite(dt) && this.envLayer?.fillMaterial?.uniforms?.uTime) {
      this.envLayer.fillMaterial.uniforms.uTime.value += dt;
    }
    if (!payload) return;
    if (Array.isArray(payload.buildings) && payload.buildings.length > 0 && this.cityCount === 0) {
      this.buildVectorCity(payload.buildings);
    }

    // 1. Signature beams (Hollow Purple, World Slash, Fuga Flame, Red, Blue) carve skyscrapers along full ray!
    const beams = payload.director?.signature_beams || [];
    for (const beam of beams) {
      if (!beam || !beam.id || this.processedBeams.has(beam.id)) continue;
      this.processedBeams.add(beam.id);
      const isPurple = beam.kind === "hollow_purple" || beam.kind === "purple_beam";
      const isFuga = beam.kind === "fuga_flame";
      const isSlash = beam.kind === "world_slash";
      const radius = isPurple ? 9.5 : isFuga ? 11.0 : isSlash ? 6.5 : 7.0;
      const tint = isPurple ? [196, 102, 255] : isFuga ? [255, 132, 48] : isSlash ? [255, 58, 92] : [96, 224, 255];
      // Extend beam ray across the arena so distant Shibuya skyscrapers in the line of fire get blasted too!
      const o = beam.origin || [0, 4, 0];
      const t = beam.target || [0, 4, -40];
      const dx = t[0] - o[0], dy = t[1] - o[1], dz = t[2] - o[2];
      const dist = Math.max(0.1, Math.hypot(dx, dy, dz));
      const ext = Math.max(dist, 75.0) / dist;
      const farTarget = [o[0] + dx * ext, Math.max(2.0, o[1] + dy * ext), o[2] + dz * ext];
      this.carveRay(o, farTarget, radius, { mode: isSlash ? "shred" : "blast", force: isPurple ? 32 : 24, tint });
    }

    // 2. Malevolent Shrine continuously slices nearby skyscrapers with Cleave & Dismantle!
    const domains = payload.domains || [];
    const shrine = domains.find((d) => d.id === "malevolent_shrine");
    if (shrine) {
      this.shrineSliceAccum += dt;
      if (this.shrineSliceAccum >= 0.45) {
        this.shrineSliceAccum = 0;
        const c = shrine.center || [0, 0, 0];
        const a = Math.random() * Math.PI * 2;
        const h = 4.0 + Math.random() * 24.0;
        const r = 38.0;
        this.carveRay(
          [c[0] + Math.cos(a) * r, h, c[2] + Math.sin(a) * r],
          [c[0] - Math.cos(a) * r, h + (Math.random() - 0.5) * 8.0, c[2] - Math.sin(a) * r],
          5.2,
          { mode: "shred", force: 18.0, tint: [255, 56, 88] },
        );
      }
    }

    // 2a. Persistent Limitless Orbs (Blue pull, Traveling Hollow Purple tunnel, Unlimited Purple 360 nuke!)
    const orbs = payload.director?.limitless_orbs || [];
    for (const orb of orbs) {
      if (!orb || !orb.pos) continue;
      if (orb.kind === "purple_traveling" || orb.kind === "unlimited_purple") {
        this.carveSphere(orb.pos, Math.max(7.5, (orb.radius || 4.0) * 1.85), {
          mode: "blast",
          force: orb.kind === "unlimited_purple" ? 38.0 : 28.0,
          tint: [198, 102, 255],
        });
      } else if (orb.kind === "blue_persistent" && orb.output_mode !== "standby") {
        // Blue singularity gently pulls skyscraper blocks inward!
        this.carveSphere(orb.pos, 8.5, { mode: "blast", force: -14.0, tint: [72, 224, 255] });
      }
    }

    // 2b. Slashes, shockwaves, and projectiles also carve vector skyscrapers on impact!
    const slashes = payload.slashes || [];
    for (const sl of slashes) {
      if (!sl || !sl.id || this.processedSlashes.has(sl.id)) continue;
      this.processedSlashes.add(sl.id);
      if (sl.start && sl.end) {
        this.carveRay(sl.start, sl.end, 5.4, { mode: "shred", force: 22.0, tint: [255, 62, 96] });
      } else if (sl.pos) {
        this.carveSphere(sl.pos, 6.2, { mode: "shred", force: 20.0, tint: [255, 62, 96] });
      }
    }
    const projectiles = payload.projectiles || [];
    for (const pr of projectiles) {
      if (!pr || !pr.pos) continue;
      const r = Math.max(4.5, Number(pr.radius || 2.5) * 2.2);
      const isPurple = String(pr.kind || "").includes("purple");
      const tint = isPurple ? [196, 102, 255] : String(pr.kind || "").includes("red") ? [255, 68, 92] : [76, 224, 255];
      this.carveSphere(pr.pos, r, { mode: "blast", force: isPurple ? 30 : 20, tint });
    }

    // 3. Step 3D gravity + ground bounce physics for all detached skyscraper voxels
    this.updateCityPhysics(dt);
  }

  updateCityPhysics(dt) {
    if (this.cityCount <= 0 || this.cityDestroyed <= 0) return;
    const pos = this.cityLayer.posArray;
    const st = this.cityState;
    const vel = this.cityVel;
    let moved = false;
    const g = 34.0 * dt;

    for (let i = 0; i < this.cityCount; i += 1) {
      if (st[i] !== 1) continue;
      const p3 = i * 3;
      vel[p3 + 1] -= g;
      pos[p3] += vel[p3] * dt;
      pos[p3 + 1] += vel[p3 + 1] * dt;
      pos[p3 + 2] += vel[p3 + 2] * dt;
      if (pos[p3 + 1] <= 0.65) {
        pos[p3 + 1] = 0.65;
        vel[p3] *= 0.52;
        vel[p3 + 2] *= 0.52;
        vel[p3 + 1] = Math.abs(vel[p3 + 1]) > 4.2 ? -vel[p3 + 1] * 0.34 : 0;
        if (Math.abs(vel[p3]) < 0.45 && Math.abs(vel[p3 + 2]) < 0.45 && vel[p3 + 1] === 0) {
          st[i] = 2; // Settled rubble pile on Shibuya Crossing!
        }
      }
      moved = true;
    }

    if (moved) {
      this.cityLayer.posAttr.needsUpdate = true;
    }
  }

  setTwFinishEnabled(on) {
    return this.twFinish ? this.twFinish.setEnabled(on === true) : false;
  }

  setVoxelBevelAo(strength = 1.0) {
    const v = Math.max(0, Math.min(2.0, Number(strength) || 0));
    for (const layer of [this.envLayer, this.cityLayer, this.actorLayer]) {
      layer.fillMaterial.uniforms.uVoxelBevelAo.value = v;
    }
  }

  getStats() {
    return {
      enabled: this.enabled,
      envEnabled: this.envEnabled,
      actorsEnabled: this.actorsEnabled,
      ready: this.hasReceivedFrame,
      ...this.stats,
    };
  }
}
