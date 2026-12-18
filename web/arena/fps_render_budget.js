// Presentation budget only: CSS size, camera matrices, input and VEC1 slots
// are never changed. Moderate resolution changes beat dropping input frames.
const SCALES = [1, 0.85, 0.72, 0.62];
export const fpsRenderRatio = (baseRatio, tier) => Math.round(baseRatio * SCALES[tier] * 100) / 100;

// Canvas allocation can synchronously wait on GPU work. The automatic
// budget can recommend a new ratio during combat, not resize the canvas.
export function createSceneDrawingRatio(initial, onCommit) {
  let requested = initial, applied = initial;
  return {
    request(value) { requested = value; },
    commit() {
      if (requested === applied) return false;
      onCommit(requested);
      applied = requested;
      return true;
    },
    get state() { return { requested, applied }; },
  };
}

const MIN_DOWNSHIFT_MS = 500;
const MIN_UPSHIFT_MS = 4800;

export function createFpsRenderBudget({ baseRatio, mode = "auto", onRatio }) {
  let tier = 0;
  let active = false;
  let since = 0;
  let down = 0;
  let up = 0;
  let events = 0;

  const ratioFor = (i) => fpsRenderRatio(baseRatio, i);
  function apply(next, now) {
    down = 0;
    up = 0;
    since = now;
    if (tier === next) return;
    tier = next;
    events++;
    onRatio(ratioFor(tier));
  }

  return {
    sample(now, intervalMs, eligible) {
      if (!eligible || mode === "fixed") {
        if (active) apply(0, now);
        active = false;
        return;
      }
      if (!active) {
        active = true;
        apply(mode === "fast" ? 2 : 0, now);
        return;
      }
      // A background tab, initialization, and one-off shader compilation
      // must not ratchet the default resolution down.
      if (mode === "fast") return;
      if (!Number.isFinite(intervalMs) || intervalMs <= 0 || intervalMs > 420) {
        down = up = 0;
        return;
      }
      down = intervalMs > 22 ? down + intervalMs : Math.max(0, down - intervalMs * 2);
      up = intervalMs < 18.5 ? up + intervalMs : 0;
      if (tier < SCALES.length - 1 && down >= 145 && now - since >= MIN_DOWNSHIFT_MS) {
        apply(tier + 1, now);
      } else if (tier > 0 && up >= 2800 && now - since >= MIN_UPSHIFT_MS) {
        apply(tier - 1, now);
      }
    },
    get state() { return { mode, tier, ratio: ratioFor(tier), changes: events }; },
  };
}
