#!/usr/bin/env node
// Generic offline frontage allocation exporter.
// Runs the Node allocation validator against any block's:
//   1. layout JSON (real footprints + heights)
//   2. allocation_manifest.json (verified part_id + source_group_id + template)
//   3. template_instances.json (data-only per-part template parameters)
// and exports ONLY verified, conflict-free template parts to static JSON for the
// browser preview (which never imports Node validators or `node:*`).

import {readFileSync, writeFileSync} from "node:fs";
import {fileURLToPath} from "node:url";

import {allocateFrontageParts} from "../../data/city-surveys/shibuya-scramble/frontage-allocation/part_fingerprint.mjs";
import {
  TEMPLATE_PROFILE_BUILDERS,
  buildProfileFromExportedRecord,
} from "../../web/previews/shibuya-scramble/facades/exported_allocation_resolver.js";

const DEFAULT_LAYOUT_PATH = fileURLToPath(
  new URL("../../web/previews/shibuya-scramble/scramble_source_layout.json", import.meta.url),
);
const DEFAULT_MANIFEST_PATH = fileURLToPath(
  new URL("../../data/city-surveys/shibuya-scramble/frontage-allocation/allocation_manifest.json", import.meta.url),
);
const DEFAULT_INSTANCES_PATH = fileURLToPath(
  new URL("../../data/city-surveys/shibuya-scramble/frontage-allocation/template_instances.json", import.meta.url),
);
const DEFAULT_OUTPUT_PATH = fileURLToPath(
  new URL("../../web/previews/shibuya-scramble/facades/exported_frontage_allocations.json", import.meta.url),
);

/**
 * Pure, reusable offline export builder. Works on any street/block dataset without code changes.
 */
export function buildExportedFrontageAllocations(layout, manifest, instancesDoc) {
  const allocated = allocateFrontageParts(layout.buildings, manifest);
  const instanceMap = instancesDoc?.instances || {};
  const allocations = {};
  const skippedConflicts = [];

  for (const [partId, entry] of allocated.entries()) {
    if (entry.conflict) {
      skippedConflicts.push({
        part_id: partId,
        conflict: entry.conflict,
        status: entry.status,
      });
      continue;
    }

    const template = entry.recommended_template;
    if (!template || !Object.hasOwn(TEMPLATE_PROFILE_BUILDERS, template)) {
      continue;
    }

    const instance = Object.hasOwn(instanceMap, partId) ? instanceMap[partId] : null;
    if (!instance) {
      throw new Error(
        `Manifest allocated part ${entry.label} (${partId}) to ${template}, but no entry exists in template_instances.json`,
      );
    }
    if (instance.template && instance.template !== template) {
      throw new Error(
        `Template mismatch for ${entry.label} (${partId}): manifest=${template}, instances=${instance.template}`,
      );
    }

    const record = {
      label: entry.label,
      source_group_id: entry.source_group_id,
      template,
      status: entry.status,
      instance_id: instance.instance_id || null,
      params: instance.params || {},
    };

    // Validate full template parameters & material slots (0..127) at export time
    const validated = buildProfileFromExportedRecord(record);
    if (!validated) {
      throw new Error(`Failed to build validated profile for ${entry.label} (${partId})`);
    }

    allocations[partId] = record;
  }

  return {
    schema_version: "1.1",
    data_version: manifest.data_version,
    corridor_name: manifest.corridor_name || "",
    exported_part_count: Object.keys(allocations).length,
    templates_used: [...new Set(Object.values(allocations).map((r) => r.template))].sort(),
    allocations,
    skipped_conflicts: skippedConflicts,
  };
}

const isMain = process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1];
if (isMain) {
  const [layoutArg, manifestArg, instancesArg, outputArg] = process.argv.slice(2);
  const layout = JSON.parse(readFileSync(layoutArg || DEFAULT_LAYOUT_PATH, "utf8"));
  const manifest = JSON.parse(readFileSync(manifestArg || DEFAULT_MANIFEST_PATH, "utf8"));
  const instancesDoc = JSON.parse(readFileSync(instancesArg || DEFAULT_INSTANCES_PATH, "utf8"));
  const exported = buildExportedFrontageAllocations(layout, manifest, instancesDoc);
  const outPath = outputArg || DEFAULT_OUTPUT_PATH;
  writeFileSync(outPath, `${JSON.stringify(exported, null, 2)}\n`, "utf8");
  const summary = Object.entries(exported.allocations)
    .map(([id, rec]) => `${rec.label}[${rec.template}](${id})`)
    .join(", ");
  console.log(`Exported ${exported.exported_part_count} verified parts: ${summary}`);
}
