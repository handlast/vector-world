// VW-609 R3, adapted to the shared preview uniforms. Stage the bake before publishing
// any light values. A dispose listener may throw after the new state is already live.
import { DataTexture, Vector3, FloatType, RedFormat } from 'three';
import { bakeDistrictSunDepth } from './volumes.mjs';
import { previewPreset } from './preview.mjs';

export function applyPresetAtomic({ state, uniforms, buildings }, key, {
  occluders, shadowSize = 1024, bakeShadowFn = bakeDistrictSunDepth,
} = {}) {
  const p = previewPreset(key);
  const old = state.sun, previousKey = state.preset;
  const times = state.bakes.shadow_ms, length = times.length;
  let sun;
  try {
    sun = bakeShadowFn(occluders ?? buildings.flatMap(b => b.occluders), p.sunDir, shadowSize);
    const image = sun?.tex?.image;
    if (!(sun?.tex instanceof DataTexture) || sun.tex.type !== FloatType ||
        sun.tex.format !== RedFormat || typeof sun.tex.dispose !== 'function' || !(image?.data instanceof Float32Array) ||
        !Number.isInteger(sun.S) || sun.S <= 0 || image.width !== sun.S || image.height !== sun.S ||
        image.data.length !== sun.S ** 2 || sun.bytes !== image.data.byteLength ||
        ![sun.U, sun.V, sun.min, sun.scale].every(v => v instanceof Vector3 && v.toArray().every(Number.isFinite)) ||
        !Number.isFinite(sun.texelWorld) || sun.texelWorld <= 0 || !Number.isFinite(sun.ms) || sun.ms < 0)
      throw new TypeError('INVALID_SHADOW_BAKE_RESULT');

    const values = {
      uSunDir: p.sunDir, uSunCol: p.sunCol, uSkyCol: p.skyCol, uHorCol: p.horCol,
      uGndCol: p.gndCol, uFogCol: p.fogCol, uUrbanGlow: p.urbanGlow, uFogDen: p.fogDen,
      uExposure: p.exposure, uNight: p.night, uAmbI: p.ambI, uLampOn: p.lampOn,
      uSignOn: p.signOn, uWetness: p.wetness, uMoon: p.moon, uSharedSky: p.sharedSky ? 1 : 0,
      uShadow: sun.tex, uShU: sun.U, uShV: sun.V, uShMin: sun.min, uShScale: sun.scale,
      uShTexel: sun.texelWorld,
    };
    const previous = [];
    try {
      for (const [name, next] of Object.entries(values)) {
        const u = uniforms[name];
        if (u.value?.isVector3) {
          const vector = u.value, saved = vector.clone();
          previous.push(() => vector.set(saved.x, saved.y, saved.z));
          if (Array.isArray(next)) vector.fromArray(next);
          else vector.copy(next);
        } else {
          const saved = u.value;
          u.value = next;
          previous.push(() => { u.value = saved; });
        }
      }
      times.push(Math.round(sun.ms * 100) / 100);
      state.sun = sun;
      state.preset = key;
    } catch (error) {
      for (const restore of previous.reverse()) restore();
      state.sun = old;
      state.preset = previousKey;
      if (times.length !== length) times.length = length;
      throw error;
    }
  } catch (error) {
    error.rolledBack = true;
    error.candidateDisposed = false;
    if (sun?.tex && sun.tex !== old?.tex) {
      try { sun.tex.dispose(); error.candidateDisposed = true; }
      catch (cleanupError) { error.cleanupError = cleanupError; }
    }
    throw error;
  }

  const replacedOldTexture = Boolean(old && old.tex !== sun.tex);
  const result = { ok: true, committed: true, rolledBack: false, preset: key, replacedOldTexture };
  if (replacedOldTexture) {
    try { old.tex.dispose(); }
    catch (error) { result.cleanupError = error; }
  }
  return result;
}
