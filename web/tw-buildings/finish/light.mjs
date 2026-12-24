// Day / dusk / night presets. One table drives sun, sky, ambient, fog, exposure and the semantic lights.
// Linear light, exposure applied before an ACES-style curve in the shader.
// Sun angles use 3/4 cross-lighting relative to the default camera (-x, +y, -z) so visible facades separate into warm sunlit vs cool sky-lit planes.
const n = (v) => { const l = Math.hypot(...v); return v.map(x => x / l); };
export const PRESETS = {
  day: {
    label: '白天', night: 0,
    sunDir: n([.56, .70, -.58]), sunCol: [2.15, 1.88, 1.44],
    skyCol: [.24, .44, .82], horCol: [.58, .74, .88], gndCol: [.17, .16, .11],
    ambI: .84, fogCol: [.56, .70, .84], fogDen: .0024, exposure: 1.04, lampOn: 0, windowDay: 1.0, moon: 0,
  },
  dusk: {
    label: '黄昏', night: .52,
    sunDir: n([.82, .26, -.50]), sunCol: [2.75, 1.24, .46],
    skyCol: [.14, .20, .44], horCol: [.82, .40, .24], gndCol: [.16, .11, .095],
    ambI: .80, fogCol: [.48, .28, .25], fogDen: .0038, exposure: 1.02, lampOn: .78, windowDay: .30, moon: 0,
  },
  night: {
    label: '夜间', night: 1,
    sunDir: n([.44, .74, .50]), sunCol: [.26, .38, .78],
    skyCol: [.012, .025, .075], horCol: [.040, .068, .155], gndCol: [.016, .024, .042],
    ambI: .70, fogCol: [.026, .044, .098], fogDen: .0036, exposure: 1.12, lampOn: 1.0, windowDay: 0, moon: 1,
  },
};
export const PRESET_KEYS = Object.keys(PRESETS);

// Local lights come only from semantic members that exist in the model:
//   window / door openings (interior lamp + exterior spill) and the door lanterns from geometry.mjs.
export const MAX_LIGHTS = 16;
export function buildLights(openings, lanterns) {
  const L = [];
  for (const o of openings) L.push({ kind: o.door ? 1 : 0, pos: [...o.center], out: [...o.out], size: o.width * o.height, id: o.key });
  for (const l of lanterns) L.push({ kind: 2, pos: [...l.pos], out: [...l.out], size: .05, id: l.id });
  return L.slice(0, MAX_LIGHTS);
}
