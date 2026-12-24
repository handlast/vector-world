// Modern Tokyo day / dusk / night lighting presets built directly on ../finish/light.mjs conventions.
// Primary showcase target: layered Tokyo urban night (deep indigo zenith, warm-violet urban horizon glow,
// readable architectural silhouettes, wet-asphalt light-field reflections, zero white-screen bloom).
import { PRESETS as FINISH_PRESETS } from '../finish/light.mjs';

const norm = (v) => {
  const l = Math.hypot(v[0], v[1], v[2]);
  return [v[0] / l, v[1] / l, v[2] / l];
};

export const CITY_PRESETS = {
  day: {
    ...FINISH_PRESETS.day,
    label: '白天',
    sunDir: norm([0.52, 0.72, 0.46]),
    sunCol: [2.05, 1.88, 1.56],
    skyCol: [0.22, 0.42, 0.78],
    horCol: [0.56, 0.70, 0.84],
    gndCol: [0.16, 0.17, 0.19],
    ambI: 0.82,
    fogCol: [0.54, 0.66, 0.78],
    fogDen: 0.0022,
    exposure: 1.02,
    lampOn: 0.0,
    signOn: 0.12,
    wetness: 0.08,
    urbanGlow: [0.0, 0.0, 0.0],
    moon: 0,
  },
  dusk: {
    ...FINISH_PRESETS.dusk,
    label: '黄昏',
    sunDir: norm([0.78, 0.24, 0.58]),
    sunCol: [2.55, 1.18, 0.50],
    skyCol: [0.12, 0.18, 0.40],
    horCol: [0.76, 0.38, 0.28],
    gndCol: [0.14, 0.12, 0.14],
    ambI: 0.78,
    fogCol: [0.36, 0.24, 0.28],
    fogDen: 0.0034,
    exposure: 1.04,
    lampOn: 0.72,
    signOn: 0.85,
    wetness: 0.26,
    urbanGlow: [0.18, 0.11, 0.14],
    moon: 0,
  },
  night: {
    ...FINISH_PRESETS.night,
    label: '东京夜景',
    sunDir: norm([0.42, 0.74, 0.52]),
    sunCol: [0.16, 0.25, 0.54],
    skyCol: [0.005, 0.011, 0.036],
    horCol: [0.022, 0.032, 0.072],
    gndCol: [0.012, 0.017, 0.034],
    ambI: 0.56,
    fogCol: [0.016, 0.024, 0.056],
    fogDen: 0.0052,
    exposure: 1.08,
    lampOn: 1.0,
    signOn: 1.0,
    wetness: 0.54,
    urbanGlow: [0.045, 0.052, 0.095],
    moon: 1,
  },
};

export const CITY_PRESET_KEYS = ['night', 'dusk', 'day'];
