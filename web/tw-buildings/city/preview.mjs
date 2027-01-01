// Static preview only. Keep CITY_PRESETS and its production consumers on the three stock keys.
import { CITY_PRESETS, CITY_PRESET_KEYS } from './light.mjs';

// Validate once when publishing an immutable preset. Linear sunlight can exceed 1.
export function definePreset(input) {
  const p = { __proto__: null, ...input };
  const inRange = (x, lo, hi) => Number.isFinite(x) && x >= lo && x <= hi;
  for (const k of ['sunDir', 'sunCol', 'skyCol', 'horCol', 'gndCol', 'fogCol', 'urbanGlow']) {
    const v = p[k];
    const [lo, hi] = k === 'sunDir' ? [-1, 1] : [0, k === 'sunCol' ? 4 : 1];
    if (!Array.isArray(v) || v.length !== 3 || ![0, 1, 2].every(i => Object.hasOwn(v, i) && inRange(v[i], lo, hi)))
      throw new RangeError('Invalid lighting vector ' + k);
    p[k] = Object.freeze([v[0], v[1], v[2]]);
  }
  // The light-space basis crosses the direction with world up.
  if (Math.abs(Math.hypot(...p.sunDir) - 1) > 1e-6 || p.sunDir[1] <= 0 || p.sunDir[1] >= 1 ||
      Math.hypot(p.sunDir[0], p.sunDir[2]) < 1e-6)
    throw new RangeError('Invalid sun elevation');
  if (!inRange(p.exposure, 0, 2.5) || p.exposure === 0 || !inRange(p.ambI, .2, 2) ||
      !inRange(p.fogDen, 0, .02) || !['night', 'lampOn', 'signOn', 'wetness', 'moon'].every(k => inRange(p[k], 0, 1)))
    throw new RangeError('Invalid lighting scalar');
  return Object.freeze(p);
}

// VW-632/291. Retain the parent fog colour, window occupancy and lamp/sign response.
const norm = v => {
  const length = Math.hypot(...v);
  return v.map(x => x / length);
};
const presets = Object.freeze({
  ...Object.fromEntries(CITY_PRESET_KEYS.map(k => [k, definePreset(CITY_PRESETS[k])])),
  neutral_clear_day: definePreset({
    ...CITY_PRESETS.day, label: '中性晴日', sharedSky: true,
    sunDir: norm([.56, .70, .44]), sunCol: [2, 1.92, 1.76],
    skyCol: [.24, .46, .82], horCol: [.60, .73, .86], gndCol: [.20, .21, .22],
    ambI: .88, fogDen: .0018, exposure: 1,
  }),
  warm_oblique_dusk: definePreset({
    ...CITY_PRESETS.dusk, label: '温暖斜阳', sharedSky: true,
    sunDir: norm([.82, .28, .50]), sunCol: [2.35, 1.28, .62],
    skyCol: [.14, .22, .46], horCol: [.78, .44, .30], gndCol: [.18, .14, .16],
    ambI: .84, fogDen: .0028, exposure: 1.02,
  }),
});

export const previewKeys = Object.freeze(Object.keys(presets));
export function previewPreset(key) {
  if (typeof key !== 'string' || !Object.hasOwn(presets, key)) throw new RangeError('INVALID_PRESET_KEY');
  return presets[key];
}
