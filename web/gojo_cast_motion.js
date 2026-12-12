// Presentation only. The caller supplies an authoritative windup or release;
// sampling an animation never emits a game action.
const smooth = (t, a, b) => {
  const x = Math.max(0, Math.min(1, (t-a)/(b-a)));
  return x*x*(3-2*x);
};
const skills = Object.freeze({
  lapse_blue: "blue", reversal_red: "red", hollow_purple: "purple",
  unlimited_purple: "purple", unlimited_void: "void",
});
export function gojoCastKind(skill) {
  return Object.hasOwn(skills, skill) ? skills[skill] : null;
}
export function gojoCastBeat(kind, phase, progress) {
  const t = Number.isFinite(progress) ? Math.max(0, Math.min(1, progress)) : 0;
  const released = phase === "release";
  const shape = released ? 1-smooth(t, .42, 1) : smooth(t, 0, .34);
  const gather = released ? shape : smooth(t, .10, .86);
  const merge = released ? 1 : smooth(t, .16, .79);
  const pulse = released ? 1-smooth(t, .08, .72) : 0;
  return {
    shape, gather, merge, released,
    pull: kind === "blue" ? (.35*shape+.65*gather) : 0,
    kick: kind === "red" ? pulse : 0,
    drive: kind === "purple" ? pulse : 0,
  };
}
