// Deterministic, order-independent building-part identity based on data version
// and normalized footprint geometry + height fingerprint.
// Never uses array index, footprint area, or centroid position as unique identity.

import {createHash} from "node:crypto";

export const LAYOUT_DATA_VERSION = "shibuya2025-layout-v1";

function quantizeCoord(value) {
  return Math.round(Number(value) * 100); // 0.01 m integer grid
}

function signedArea2(ring) {
  let sum = 0;
  for (let i = 0; i < ring.length; i += 1) {
    const [x1, z1] = ring[i];
    const [x2, z2] = ring[(i + 1) % ring.length];
    sum += x1 * z2 - x2 * z1;
  }
  return sum;
}

function canonicalizeRing(rawRing, wantCCW) {
  if (!Array.isArray(rawRing) || rawRing.length === 0) return [];
  const pts = rawRing.map(([x, z]) => [quantizeCoord(x), quantizeCoord(z)]);
  while (pts.length > 1 && pts[0][0] === pts[pts.length - 1][0] && pts[0][1] === pts[pts.length - 1][1]) {
    pts.pop();
  }
  const dedup = [];
  for (const pt of pts) {
    const prev = dedup[dedup.length - 1];
    if (!prev || prev[0] !== pt[0] || prev[1] !== pt[1]) {
      dedup.push(pt);
    }
  }
  if (dedup.length < 3) return dedup;

  const area2 = signedArea2(dedup);
  const oriented = (wantCCW && area2 < 0) || (!wantCCW && area2 > 0) ? [...dedup].reverse() : dedup;

  let minIdx = 0;
  for (let i = 1; i < oriented.length; i += 1) {
    const a = oriented[i];
    const b = oriented[minIdx];
    if (a[0] < b[0] || (a[0] === b[0] && a[1] < b[1])) {
      minIdx = i;
    }
  }
  return [...oriented.slice(minIdx), ...oriented.slice(0, minIdx)];
}

/**
 * Computes a stable, order- and winding-invariant part ID:
 *   `${dataVersion}:${sha256_12}`
 */
export function computePartFingerprint(building, dataVersion = LAYOUT_DATA_VERSION) {
  const rings = Array.isArray(building?.rings) ? building.rings : [];
  const outer = rings.length > 0 ? canonicalizeRing(rings[0], true) : [];
  const holes = rings
    .slice(1)
    .map((hole) => canonicalizeRing(hole, false))
    .map((ring) => ring.map(([x, z]) => `${x},${z}`).join(";"))
    .sort();

  const outerStr = outer.map(([x, z]) => `${x},${z}`).join(";");
  const heightDeciM = Math.round(Number(building?.height ?? 0) * 10);
  const payload = `${dataVersion}|h=${heightDeciM}|outer=${outerStr}|holes=${holes.join("|")}`;
  const digest = createHash("sha256").update(payload).digest("hex").slice(0, 12);
  return `${dataVersion}:${digest}`;
}

/**
 * Allocates templates to an arbitrary-order array of building parts strictly by `part_id`.
 * Conflict rules (always marked conflict + left gray, never silently overwritten or matched):
 *   1. Duplicate `part_id` appearing >1 time in input -> `conflict_duplicate_part_id` (template=null)
 *   2. Fingerprint matches manifest `part_id` but `source_key` disagrees with manifest `source_group_id`
 *      -> `conflict_source_key_mismatch` (template=null)
 * Returns a Map keyed by `part_id` sorted deterministically so output is invariant to input order.
 */
export function allocateFrontageParts(buildings, manifest) {
  const byPartId = new Map();
  for (const record of manifest.parts) {
    if (byPartId.has(record.part_id)) {
      throw new Error(`Duplicate part_id in allocation manifest: ${record.part_id}`);
    }
    byPartId.set(record.part_id, record);
  }

  // Group all input items by part_id first so duplicates are detected regardless of input order
  const grouped = new Map();
  for (const building of buildings) {
    const partId = computePartFingerprint(building, manifest.data_version);
    if (!grouped.has(partId)) grouped.set(partId, []);
    grouped.get(partId).push(building);
  }

  const results = new Map();
  for (const partId of [...grouped.keys()].sort()) {
    const items = grouped.get(partId);
    const entry = byPartId.get(partId) || null;
    const distinctSourceKeys = [...new Set(items.map((b) => String(b.source_key ?? "")))].sort();

    // Conflict 1: duplicate part_id in input -> never overwrite or silently hit
    if (items.length > 1) {
      results.set(partId, {
        part_id: partId,
        source_group_id: distinctSourceKeys.length === 1 ? distinctSourceKeys[0] : null,
        source_group_ids: distinctSourceKeys,
        occurrence_count: items.length,
        in_inventory: Boolean(entry),
        label: entry ? entry.label : null,
        recommended_template: null,
        status: "conflict_duplicate_part_id",
        conflict: "duplicate_part_id",
        needs_building_override: false,
      });
      continue;
    }

    const building = items[0];
    const actualSourceKey = building.source_key;

    // Conflict 2: part_id hits manifest, but source_key does not match manifest's source_group_id
    if (entry && actualSourceKey !== entry.source_group_id) {
      results.set(partId, {
        part_id: partId,
        source_group_id: actualSourceKey,
        expected_source_group_id: entry.source_group_id,
        occurrence_count: 1,
        in_inventory: true,
        label: entry.label,
        recommended_template: null,
        status: "conflict_source_key_mismatch",
        conflict: "source_key_mismatch",
        needs_building_override: false,
      });
      continue;
    }

    results.set(partId, {
      part_id: partId,
      source_group_id: actualSourceKey,
      occurrence_count: 1,
      in_inventory: Boolean(entry),
      label: entry ? entry.label : null,
      recommended_template: entry ? entry.recommended_template : null,
      status: entry ? entry.status : "outside_corridor_gray",
      conflict: null,
      needs_building_override: entry ? entry.needs_building_override : false,
    });
  }
  return results;
}
