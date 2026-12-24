// Every finishing feature is independent. `?off=shadow,ao` in the URL or the UI check boxes switch them off.
export const FEATURES = [
  ['mat', '语义材质', 'Role-driven albedo, low-frequency drift, world-metre UV'],
  ['detail', '细节凹凸', 'Procedural normal/roughness detail (plaster, stone, grain, tile pan, louvers)'],
  ['lod', '细节层级', 'Pixel-footprint octave/bump fade, bounded; off = raw detail everywhere'],
  ['geo', '精修构件', 'Real tile courses, fascia, verge, gutters, downspout, door lantern, window boxes'],
  ['sun', '方向光', 'Directional sun / moon + hemisphere ambient'],
  ['shadow', '日影', 'Baked orthographic depth map (CPU once per preset, zero per-frame passes)'],
  ['ao', '接触遮蔽', 'Voxelised real triangles -> 3D occupancy texture, 5 taps per pixel'],
  ['interior', '窗内暗部', 'Rooms from real layer bounds; daylight only through real openings'],
  ['lights', '夜间光源', 'Opening + door lantern semantic lights (<=16), no extra draw call'],
  ['land', '地面混合', 'Organic grass/path/stone/shore blend from the real land cells'],
  ['props', '植物与装饰', 'Seeded grass, bushes, vines, flowers, rocks, fence, steps (instanced)'],
  ['water', '水面', 'Animated normals, fresnel, shore foam'],
  ['sky', '天空与雾', 'Sky dome with sun/moon/stars + aerial fog'],
];
export const FEATURE_KEYS = FEATURES.map(f => f[0]);
export function parseOff(search) {
  const p = new URLSearchParams(search), off = new Set((p.get('off') ?? '').split(',').filter(Boolean));
  const on = {};
  for (const k of FEATURE_KEYS) on[k] = !off.has(k);
  return on;
}
export function flagString(on) { return FEATURE_KEYS.filter(k => !on[k]).join(','); }
