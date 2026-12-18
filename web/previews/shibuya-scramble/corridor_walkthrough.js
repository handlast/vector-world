// Smooth street-level walking camera path along the Shibuya corridor:
// Ekimae Building (P01) -> Scramble West Curb & Crosswalks -> Nishimura/Taiseido (P04)
// -> Center-gai Entrance (P08, P07, P06) -> QFRONT (P10) & MAGNET.

export const CORRIDOR_WAYPOINTS = Object.freeze([
  // 0.00: Standing in front of Ekimae Building (P01) looking north across Scramble curb & crosswalks
  {t: 0.0, pos: [-26.0, 3.8, 36.0], look: [-47.0, 12.0, 18.0], label: "涩谷站前楼（P01）"},
  // 0.22: Passing Ekimae chamfer corner, Scramble crosswalks, west curb, P04, P06/P07 & QFRONT
  {t: 0.22, pos: [-28.0, 3.4, 8.0], look: [-43.0, 10.5, -28.0], label: "站前转角与斑马线"},
  // 0.45: Crossing west curb toward Nishimura/Taiseido (P04) with Center-gai mouth opening ahead
  {t: 0.45, pos: [-27.0, 3.4, -14.0], look: [-43.0, 10.0, -40.0], label: "西村·大盛堂（P04）"},
  // 0.66: Entering Center-gai mouth between P04 and QFRONT, framing P06/P07 low-rise shops + P08
  {t: 0.66, pos: [-37.0, 3.8, -28.0], look: [-44.0, 9.5, -55.0], label: "中心街入口（P06/P07/P08）"},
  // 0.82: Sweeping past Center-gai street corner to showcase P08 (7F) and P06/P07 rhythm cleanly
  {t: 0.82, pos: [-34.0, 4.4, -22.0], look: [-41.0, 10.5, -50.0], label: "中心街商办与低层店面"},
  // 1.00: Turning back toward QFRONT arc screen, MAGNET corner screen & Scramble crosswalks
  {t: 1.0, pos: [-30.0, 4.8, -12.0], look: [-14.0, 14.0, -34.0], label: "QFRONT 弧面主屏与路口"},
]);

function catmullRom(p0, p1, p2, p3, u) {
  const u2 = u * u;
  const u3 = u2 * u;
  return 0.5 * (
    (2 * p1) +
    (-p0 + p2) * u +
    (2 * p0 - 5 * p1 + 4 * p2 - p3) * u2 +
    (-p0 + 3 * p1 - 3 * p2 + p3) * u3
  );
}

function sampleVec3(waypoints, key, idx, u) {
  const n = waypoints.length;
  const p0 = waypoints[Math.max(0, idx - 1)][key];
  const p1 = waypoints[idx][key];
  const p2 = waypoints[Math.min(n - 1, idx + 1)][key];
  const p3 = waypoints[Math.min(n - 1, idx + 2)][key];
  return [
    catmullRom(p0[0], p1[0], p2[0], p3[0], u),
    catmullRom(p0[1], p1[1], p2[1], p3[1], u),
    catmullRom(p0[2], p1[2], p2[2], p3[2], u),
  ];
}

export function sampleCorridorPose(tRaw, waypoints = CORRIDOR_WAYPOINTS) {
  const t = Math.max(0, Math.min(1, Number.isFinite(tRaw) ? tRaw : 0));
  let idx = 0;
  for (let i = 0; i < waypoints.length - 1; i += 1) {
    if (t >= waypoints[i].t && t <= waypoints[i + 1].t) {
      idx = i;
      break;
    }
  }
  const a = waypoints[idx];
  const b = waypoints[Math.min(waypoints.length - 1, idx + 1)];
  const span = Math.max(1e-6, b.t - a.t);
  const u = Math.max(0, Math.min(1, (t - a.t) / span));
  return {
    pos: sampleVec3(waypoints, "pos", idx, u),
    look: sampleVec3(waypoints, "look", idx, u),
    label: u < 0.5 ? a.label : b.label,
  };
}
