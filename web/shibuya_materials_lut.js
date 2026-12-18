import * as THREE from "three";
import { buildMaterialAtlas } from "./material_atlas.js";

// 0..63: Exact original 64 Tokyo PBR material slots (zero visual regression)
const BASE_64_PBR = [
  // 0..7 Concrete & Structural
  [0.84, 0.04, 0.00, 0.35], [0.90, 0.02, 0.00, 0.42], [0.76, 0.06, 0.00, 0.65], [0.82, 0.05, 0.00, 0.28],
  [0.86, 0.04, 0.00, 0.32], [0.92, 0.02, 0.00, 0.25], [0.84, 0.05, 0.00, 0.48], [0.94, 0.02, 0.00, 0.55],
  // 8..15 Curtain Glass, Water, Rain-soaked Asphalt
  [0.10, 0.16, 0.00, 1.00], [0.07, 0.28, 0.00, 1.15], [0.14, 0.12, 0.00, 0.92], [0.28, 0.08, 0.00, 0.80],
  [0.16, 0.16, 0.00, 0.85], [0.06, 0.18, 0.00, 1.00], [0.09, 0.15, 0.00, 1.30], [0.20, 0.05, 0.00, 0.23],
  // 16..23 Neon / LED / Emissive Storefront
  [0.20, 0.00, 1.35, 1.00], [0.22, 0.00, 1.32, 1.10], [0.24, 0.00, 1.25, 0.95], [0.18, 0.00, 1.38, 1.05],
  [0.16, 0.00, 1.45, 0.90], [0.20, 0.00, 1.28, 0.85], [0.14, 0.00, 1.55, 1.00], [0.28, 0.04, 0.96, 1.00],
  // 24..31 Metals, Aluminum & Transit
  [0.28, 0.86, 0.00, 0.60], [0.38, 0.78, 0.00, 0.85], [0.32, 0.84, 0.00, 0.70], [0.18, 0.94, 0.00, 0.85],
  [0.14, 0.96, 0.00, 1.10], [0.24, 0.88, 0.00, 0.75], [0.12, 0.72, 0.00, 0.50], [0.10, 0.68, 0.00, 0.45],
  // 32..39 Asphalt, Stone & Ground
  [0.30, 0.05, 0.00, 0.18], [0.34, 0.04, 0.00, 0.22], [0.66, 0.02, 0.00, 0.12], [0.68, 0.05, 0.00, 1.15],
  [0.70, 0.04, 0.00, 0.90], [0.74, 0.04, 0.00, 0.80], [0.62, 0.06, 0.00, 1.05], [0.78, 0.03, 0.00, 1.45],
  // 40..47 Ceramic & Porcelain Facade Tile
  [0.38, 0.08, 0.00, 1.40], [0.34, 0.10, 0.00, 1.60], [0.30, 0.12, 0.00, 1.30], [0.46, 0.06, 0.00, 1.50],
  [0.52, 0.04, 0.00, 1.25], [0.36, 0.10, 0.00, 1.45], [0.28, 0.14, 0.00, 2.10], [0.42, 0.08, 0.00, 1.80],
  // 48..55 Brick, Masonry & Timber
  [0.80, 0.03, 0.00, 1.80], [0.76, 0.04, 0.00, 1.95], [0.82, 0.02, 0.00, 1.65], [0.86, 0.02, 0.00, 1.75],
  [0.62, 0.04, 0.00, 3.20], [0.74, 0.03, 0.00, 2.80], [0.66, 0.03, 0.00, 2.40], [0.58, 0.05, 0.00, 3.00],
  // 56..63 Nature, Foliage & Park Turf
  [0.90, 0.00, 0.00, 2.60], [0.86, 0.00, 0.00, 2.80], [0.84, 0.00, 0.00, 3.00], [0.94, 0.00, 0.00, 2.20],
  [0.92, 0.00, 0.00, 3.40], [0.90, 0.00, 0.00, 3.20], [0.88, 0.00, 0.00, 2.90], [0.95, 0.00, 0.00, 4.00],
];

// 64..127: Shibuya Dedicated 64 New PBR Material Slots
const SHIBUYA_64_127_PBR = [
  // 64..71 Shibuya Jumbo Screens & Commercial Media
  [0.14, 0.08, 1.65, 1.80], [0.08, 0.20, 1.48, 1.40], [0.22, 0.04, 1.42, 2.40], [0.18, 0.02, 1.28, 1.10],
  [0.16, 0.00, 1.72, 1.35], [0.20, 0.12, 1.50, 1.25], [0.18, 0.05, 1.58, 2.80], [0.36, 0.18, 0.92, 2.60],
  // 72..79 Shibuya Metro & Fukutoshin B1F-B5F
  [0.62, 0.02, 0.00, 2.60], [0.26, 0.08, 0.00, 2.20], [0.22, 0.90, 0.00, 0.95], [0.10, 0.22, 0.00, 1.05],
  [0.88, 0.04, 0.00, 0.55], [0.44, 0.72, 0.00, 1.30], [0.18, 0.00, 1.52, 0.90], [0.16, 0.10, 0.00, 1.60],
  // 80..87 Shibuya Street Micro-Furniture
  [0.20, 0.16, 1.12, 1.40], [0.22, 0.04, 1.38, 1.20], [0.58, 0.04, 0.00, 0.32], [0.26, 0.76, 0.00, 0.85],
  [0.34, 0.08, 0.14, 1.15], [0.46, 0.82, 0.00, 2.50], [0.28, 0.64, 0.00, 0.95], [0.14, 0.18, 0.00, 0.88],
  // 88..95 Landmark Architectural Skins (Scramble Square / Hikarie / 109)
  [0.20, 0.92, 0.00, 0.90], [0.26, 0.94, 0.00, 1.05], [0.34, 0.12, 0.00, 1.10], [0.72, 0.04, 0.00, 0.75],
  [0.32, 0.84, 0.00, 2.80], [0.08, 0.98, 0.00, 0.70], [0.90, 0.02, 0.00, 1.65], [0.78, 0.04, 0.00, 0.45],
  // 96..103 Commercial Interiors & Windows
  [0.36, 0.04, 1.08, 1.50], [0.24, 0.08, 1.18, 1.30], [0.54, 0.02, 0.78, 2.20], [0.30, 0.06, 1.02, 1.45],
  [0.24, 0.10, 0.00, 0.40], [0.48, 0.06, 0.00, 1.35], [0.20, 0.92, 0.00, 1.15], [0.56, 0.04, 0.42, 0.80],
  // 104..111 Rainy Night Wet Surfaces
  [0.08, 0.14, 0.00, 0.26], [0.12, 0.12, 0.00, 0.24], [0.06, 0.24, 0.00, 1.40], [0.20, 0.10, 0.00, 0.95],
  [0.26, 0.06, 0.00, 1.30], [0.11, 0.18, 0.00, 0.35], [0.18, 0.86, 0.00, 0.90], [0.18, 0.12, 0.08, 1.05],
  // 112..119 Destruction Fracture & Battle Damage
  [0.95, 0.02, 0.00, 2.20], [0.36, 0.88, 0.00, 3.10], [0.12, 0.26, 0.00, 3.40], [0.96, 0.02, 0.00, 1.85],
  [0.30, 0.12, 1.85, 1.75], [0.92, 0.03, 0.00, 2.40], [0.06, 0.38, 0.08, 0.30], [0.88, 0.02, 0.00, 2.00],
  // 120..127 Shibuya Landmarks & Jujutsu Specials
  [0.34, 0.86, 0.00, 1.40], [0.64, 0.04, 0.00, 2.60], [0.76, 0.04, 0.00, 1.15], [0.22, 0.70, 0.00, 0.65],
  [0.10, 0.24, 0.82, 1.60], [0.42, 0.14, 0.74, 2.20], [0.14, 0.12, 1.88, 1.90], [0.84, 0.04, 0.00, 0.40],
];

// Eight finishes per authored surface. Order matches shibuya_surfaces.FINISHES.
export const SHIBUYA_MATERIAL_COUNT = 1024;
export const MATERIAL_LUT_CAPACITY = SHIBUYA_MATERIAL_COUNT;
const TOKYO_FINISHES = [
  // roughness, metallic, emission, texture frequency
  [1,1,1,1], [.48,1.06,1.08,.94], [.30,1.12,1,1.16], [1.08,1.1,.95,1.62],
  [1.21,.74,.78,1.10], [.79,.88,.94,.82], [.62,1.04,1.18,1.09], [1.04,.58,.67,.65],
];

export function buildMaterial1024LutData() {
  const bases = BASE_64_PBR.concat(SHIBUYA_64_127_PBR);
  const data = new Uint8Array(MATERIAL_LUT_CAPACITY * 4);
  for (let i = 0; i < MATERIAL_LUT_CAPACITY; i++) {
    const base = bases[i & 127], finish = TOKYO_FINISHES[i >> 7];
    for (let c = 0; c < 4; c++) {
      const range = c === 2 ? 2 : c === 3 ? 4.5 : 1;
      data[4*i+c] = Math.min(255, Math.round(255 * base[c] * finish[c] / range));
    }
  }
  return data;
}

export function buildMaterial1024LutTexture() {
  const tokyo = buildMaterialAtlas([{ offset: 0, rgba: buildMaterial1024LutData() }],
                                   { slots: SHIBUYA_MATERIAL_COUNT });
  return makeTexture(tokyo.data, tokyo.width, tokyo.height);
}

export function buildMaterial256LutData() {
  const MATERIAL_LUT_CAPACITY = 256;
  const data = new Uint8Array(MATERIAL_LUT_CAPACITY * 4);
  const all = BASE_64_PBR.concat(SHIBUYA_64_127_PBR);
  for (let i = 0; i < MATERIAL_LUT_CAPACITY; i++) {
    const entry = i < all.length ? all[i] : [0.84, 0.04, 0.00, 0.40];
    const o = i * 4;
    data[o] = Math.max(0, Math.min(255, Math.round(entry[0] * 255)));
    data[o + 1] = Math.max(0, Math.min(255, Math.round(entry[1] * 255)));
    data[o + 2] = Math.max(0, Math.min(255, Math.round((entry[2] / 2.0) * 255)));
    data[o + 3] = Math.max(0, Math.min(255, Math.round((entry[3] / 4.5) * 255)));
  }
  return data;
}

export function buildMaterial256LutTexture() {
  return makeTexture(buildMaterial256LutData());
}

function makeTexture(data, width = data.length / 4, height = 1) {
  if (typeof THREE.DataTexture !== "function") return null;
  const tex = new THREE.DataTexture(data, width, height, THREE.RGBAFormat);
  tex.minFilter = THREE.NearestFilter;
  tex.magFilter = THREE.NearestFilter;
  tex.wrapS = THREE.ClampToEdgeWrapping;
  tex.wrapT = THREE.ClampToEdgeWrapping;
  tex.generateMipmaps = false;
  tex.needsUpdate = true;
  return tex;
}
