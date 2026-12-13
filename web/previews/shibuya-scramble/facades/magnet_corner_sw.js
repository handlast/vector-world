import {attachQfrontScrambleArcU, buildPolylineSegments} from "./qfront_scramble_arc.js";

export const MAGNET_SOURCE_KEY = "shibuya2025:34.20:-37.54";
export const MAGNET_CORNER_WALL_ID = "MAGNET-W1-CORNER-SW";

// Single-segment SW chamfered corner frontage from
// data/city-surveys/shibuya-scramble/facade-reference/frontage_annotations.json
// Ordered left-to-right (u = 0 -> 1) when facing MAGNET from the Scramble Crossing.
export const MAGNET_CORNER_POLYLINE = Object.freeze([
  Object.freeze([20.73, -19.91]),
  Object.freeze([29.22, -11.23]),
]);

const MAGNET_CORNER_METRICS = buildPolylineSegments(MAGNET_CORNER_POLYLINE);
const FORUM_VISION_WIDTH_M = 8.64;
const FORUM_VISION_CENTER_U = 0.50;
const FORUM_VISION_HALF_U = (FORUM_VISION_WIDTH_M / MAGNET_CORNER_METRICS.totalLength) * 0.5;

// Single bounded 109 Forum Vision main screen on MAGNET-W1-CORNER-SW.
// Net screen dimensions (8.64m x 4.80m) follow public OOH specs;
// horizontal centering and 5F-6F installation elevation (above 1F retail,
// 2F Hoshino Coffee, and 3F glass band) are marked approximate ("近似").
export const MAGNET_FORUM_VISION_SPEC = Object.freeze({
  id: "MG-W1-SGN-01",
  wallId: MAGNET_CORNER_WALL_ID,
  sourceKey: MAGNET_SOURCE_KEY,
  widthM: FORUM_VISION_WIDTH_M,
  heightM: 4.8,
  arcTotalLengthM: Number(MAGNET_CORNER_METRICS.totalLength.toFixed(2)),
  uRange: Object.freeze([
    Number((FORUM_VISION_CENTER_U - FORUM_VISION_HALF_U).toFixed(4)),
    Number((FORUM_VISION_CENTER_U + FORUM_VISION_HALF_U).toFixed(4)),
  ]),
  yRange: Object.freeze([17.5, 22.3]),
  bezelWidthM: 0.34,
  horizontalConfidence: "近似",
  elevationConfidence: "近似",
  screenMaterialId: 66, // pixel_billboard in engine/shibuya_materials_128.py
  frameMaterialId: 24,  // structural_steel in engine/shibuya_materials_128.py
});

// Attaches normalized u in [0, 1] and active=1 strictly to MAGNET-W1-CORNER-SW,
// reusing the exact polyline projection logic without touching shell vertices or normals.
export function attachMagnetCornerSwU(geometry, polyline = MAGNET_CORNER_POLYLINE) {
  return attachQfrontScrambleArcU(geometry, polyline);
}
