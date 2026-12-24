// Independent feature toggles for /tw-buildings/city/. Mirrors finish/flags.mjs conventions.
export const FEATURES = [
  ['mat', '语义材质', 'World-meter concrete, ceramic tile, anodized metal, glazing, asphalt & signage materials'],
  ['detail', '细节凹凸', 'Procedural normal/roughness micro-detail, expansion joints, and asphalt grain'],
  ['lod', '细节层级', 'Per-block far geometry tier drop + pixel-footprint shader LOD fade'],
  ['geo', '精修构件', 'Fine window mullions, balcony railings, awnings, blade signs, rooftop mechanicals'],
  ['sun', '方向光', 'Directional sun/moon + hemisphere urban ambient'],
  ['shadow', '日影', 'Single shared district orthographic depth map baked from building massing hulls'],
  ['ao', '接触遮蔽', 'Shared coarse 3D urban-canyon occupancy volume + architectural crevice AO'],
  ['interior', '窗内层次', 'Recessed glazing with seeded per-room interior depth and warm/cool occupancy'],
  ['lights', '夜间光源', 'Baked 2D urban light field + top-16 local street/shop spill + emissive signs/windows'],
  ['street', '道路街面', 'Unified avenue/intersection asphalt, crosswalks, lane markings, curbs & tactile blocks'],
  ['props', '街景设施', 'Instanced streetlights, traffic signals, street trees, vehicles, vending machines & bollards'],
  ['sky', '天空与雾', 'Shared sky dome with urban night horizon glow and aerial perspective fog'],
];

export const FEATURE_KEYS = FEATURES.map(f => f[0]);

export function parseOff(search) {
  const p = new URLSearchParams(search);
  const off = new Set((p.get('off') ?? '').split(',').filter(Boolean));
  const on = {};
  for (const k of FEATURE_KEYS) on[k] = !off.has(k);
  return on;
}

export function flagString(on) {
  return FEATURE_KEYS.filter(k => !on[k]).join(',');
}

// Missing and blank URL parameters mean "use the documented default", not numeric zero.
export function parseDistrictParams(params) {
  const read = key => {
    const raw = params.get(key);
    return raw === null || raw.trim() === '' ? NaN : Number(raw);
  };
  const n = read('count'), s = read('seed');
  return {
    count: Number.isFinite(n) ? Math.max(1, Math.min(30, Math.round(n))) : 30,
    seed: Number.isSafeInteger(s) ? s : 11,
  };
}
