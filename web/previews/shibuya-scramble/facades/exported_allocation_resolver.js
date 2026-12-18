// Pure-browser data-driven resolver for offline-exported verified frontage allocations.
// Supports multiple reusable templates (`street-commercial`, `low-rise-retail`) via registry,
// never imports Node validators or `node:*` modules, and never falls back to array index,
// footprint area, or bare `source_key`.

import {LAYOUT_DATA_VERSION, computePartFingerprint} from "./part_fingerprint_browser.js";
import {buildStreetCommercialProfile} from "./street_commercial_template.js";
import {LOW_RISE_RETAIL_TEMPLATE_ID, buildLowRiseRetailProfile} from "./low_rise_retail_template.js";

export const TEMPLATE_PROFILE_BUILDERS = Object.freeze({
  "street-commercial": buildStreetCommercialProfile,
  [LOW_RISE_RETAIL_TEMPLATE_ID]: buildLowRiseRetailProfile,
});

export function buildProfileFromExportedRecord(record) {
  if (!record || typeof record !== "object") return null;
  const builder = Object.hasOwn(TEMPLATE_PROFILE_BUILDERS, record.template)
    ? TEMPLATE_PROFILE_BUILDERS[record.template]
    : null;
  if (!builder) return null;
  return builder({
    id: record.instance_id || null,
    params: record.params || {},
  });
}

/**
 * Resolves each building in `buildings` strictly by verified `part_id` + `source_group_id`
 * from an offline-exported `exportedAllocations` table.
 *
 * Conflict / non-match rules (always return `null` -> leave gray):
 * - Duplicate `part_id` appearing >1 time in `buildings` -> conflict -> `null`
 * - `part_id` absent from `exportedAllocations.allocations` -> `null`
 * - `building.source_key !== record.source_group_id` -> conflict -> `null`
 * - Unknown / unsupported template name -> `null`
 */
export function resolveExportedFrontageAllocations(buildings, exportedAllocations) {
  const dataVersion = exportedAllocations?.data_version || LAYOUT_DATA_VERSION;
  const records = exportedAllocations?.allocations || {};

  const partIds = buildings.map((building) => computePartFingerprint(building, dataVersion));
  const counts = new Map();
  for (const partId of partIds) {
    counts.set(partId, (counts.get(partId) || 0) + 1);
  }

  return buildings.map((building, i) => {
    const partId = partIds[i];
    if ((counts.get(partId) || 0) > 1) return null;

    const record = Object.hasOwn(records, partId) ? records[partId] : null;
    if (!record) return null;
    if (building.source_key !== record.source_group_id) return null;

    return buildProfileFromExportedRecord(record);
  });
}
