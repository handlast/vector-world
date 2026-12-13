import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {test} from "node:test";

import {
  LAYOUT_DATA_VERSION,
  allocateFrontageParts,
  computePartFingerprint,
} from "../../data/city-surveys/shibuya-scramble/frontage-allocation/part_fingerprint.mjs";

const layout = JSON.parse(
  readFileSync(new URL("../previews/shibuya-scramble/scramble_source_layout.json", import.meta.url), "utf8"),
);
const manifest = JSON.parse(
  readFileSync(new URL("../../data/city-surveys/shibuya-scramble/frontage-allocation/allocation_manifest.json", import.meta.url), "utf8"),
);
const planSvg = readFileSync(
  new URL("../../data/city-surveys/shibuya-scramble/frontage-allocation/frontage_allocation_plan.svg", import.meta.url),
  "utf8",
);

function deterministicShuffle(items, seed) {
  const arr = [...items];
  let s = seed >>> 0;
  for (let i = arr.length - 1; i > 0; i -= 1) {
    s = (Math.imul(1664525, s) + 1013904223) >>> 0;
    const j = s % (i + 1);
    [arr[i], arr[j]] = [arr[j], arr[i]];
  }
  return arr;
}

function serializeMap(map) {
  return [...map.entries()];
}

test("All scene building parts produce unique, winding- and rotation-invariant part_id fingerprints", () => {
  const ids = layout.buildings.map((b) => computePartFingerprint(b, LAYOUT_DATA_VERSION));
  assert.equal(new Set(ids).size, layout.buildings.length);
  for (const id of ids) {
    assert.match(id, /^shibuya2025-layout-v1:[0-9a-f]{12}$/);
  }

  const sample = layout.buildings[9];
  const outer = sample.rings[0];
  const rotatedReversed = {
    ...sample,
    rings: [[...outer.slice(4), ...outer.slice(0, 4)].reverse()],
  };
  assert.equal(
    computePartFingerprint(rotatedReversed, LAYOUT_DATA_VERSION),
    computePartFingerprint(sample, LAYOUT_DATA_VERSION),
  );
});

test("Main parts idx=9 and idx=16 hit street-commercial, idx=10 and idx=15 stay gray, and only P08 is first-batch candidate", () => {
  const allocated = allocateFrontageParts(layout.buildings, manifest);

  const id9 = computePartFingerprint(layout.buildings[9], manifest.data_version);
  const id10 = computePartFingerprint(layout.buildings[10], manifest.data_version);
  const id15 = computePartFingerprint(layout.buildings[15], manifest.data_version);
  const id16 = computePartFingerprint(layout.buildings[16], manifest.data_version);
  const id17 = computePartFingerprint(layout.buildings[17], manifest.data_version);
  const id18 = computePartFingerprint(layout.buildings[18], manifest.data_version);
  const id22 = computePartFingerprint(layout.buildings[22], manifest.data_version);

  assert.equal(allocated.get(id9).recommended_template, "street-commercial");
  assert.equal(allocated.get(id9).conflict, null);
  assert.equal(allocated.get(id10).recommended_template, null);
  assert.equal(allocated.get(id10).status, "excluded_gray_sliver");

  assert.equal(allocated.get(id16).recommended_template, "street-commercial");
  assert.equal(allocated.get(id16).conflict, null);
  assert.equal(allocated.get(id15).recommended_template, null);
  assert.equal(allocated.get(id15).status, "excluded_gray_sliver");

  // Only P08 (idx=22) is first-batch candidate for street-commercial; P06/P07 await low-rise retail template
  const firstBatch = manifest.parts.filter((p) => p.status === "proposed_first_batch");
  assert.deepEqual(firstBatch.map((p) => p.label), ["P08"]);
  assert.equal(allocated.get(id22).recommended_template, "street-commercial");

  assert.equal(allocated.get(id18).label, "P06");
  assert.equal(allocated.get(id18).recommended_template, null);
  assert.equal(allocated.get(id18).status, "deferred_low_rise_retail_template");
  assert.equal(allocated.get(id17).label, "P07");
  assert.equal(allocated.get(id17).recommended_template, null);
  assert.equal(allocated.get(id17).status, "deferred_low_rise_retail_template");
});

test("Shuffling or reversing input building order leaves every part_id allocation unchanged", () => {
  const baseline = serializeMap(allocateFrontageParts(layout.buildings, manifest));
  const variants = [
    [...layout.buildings].reverse(),
    deterministicShuffle(layout.buildings, 42),
    deterministicShuffle(layout.buildings, 20261213),
    deterministicShuffle(layout.buildings, 99991),
  ];

  for (const variant of variants) {
    assert.deepEqual(serializeMap(allocateFrontageParts(variant, manifest)), baseline);
  }
});

test("Conflict negative case 1: duplicate part_id in input is flagged conflict and left gray regardless of input order", () => {
  const id9 = computePartFingerprint(layout.buildings[9], manifest.data_version);
  // Duplicate idx=9 (once with original key, once with another key or same key)
  const withDup = [
    ...layout.buildings,
    {...layout.buildings[9], source_key: "shibuya2025:-57.64:33.12"},
  ];
  const res = allocateFrontageParts(withDup, manifest);
  const rec = res.get(id9);
  assert.equal(rec.conflict, "duplicate_part_id");
  assert.equal(rec.status, "conflict_duplicate_part_id");
  assert.equal(rec.recommended_template, null);
  assert.equal(rec.needs_building_override, false);
  assert.equal(rec.occurrence_count, 2);

  // Order invariance holds even when duplicate part_id is present
  const baseline = serializeMap(res);
  for (const variant of [[...withDup].reverse(), deterministicShuffle(withDup, 777), deterministicShuffle(withDup, 31415)]) {
    assert.deepEqual(serializeMap(allocateFrontageParts(variant, manifest)), baseline);
  }
});

test("Conflict negative case 2: fingerprint hit with mismatched source_key is flagged conflict and left gray regardless of input order", () => {
  const id16 = computePartFingerprint(layout.buildings[16], manifest.data_version);
  const mismatched = layout.buildings.map((b, idx) =>
    idx === 16 ? {...b, source_key: "shibuya2025:0.00:0.00"} : b,
  );
  const res = allocateFrontageParts(mismatched, manifest);
  const rec = res.get(id16);
  assert.equal(rec.conflict, "source_key_mismatch");
  assert.equal(rec.status, "conflict_source_key_mismatch");
  assert.equal(rec.recommended_template, null);
  assert.equal(rec.needs_building_override, false);
  assert.equal(rec.expected_source_group_id, "shibuya2025:-55.62:-38.55");
  assert.equal(rec.source_group_id, "shibuya2025:0.00:0.00");

  // Order invariance holds even when source_key mismatch is present
  const baseline = serializeMap(res);
  for (const variant of [[...mismatched].reverse(), deterministicShuffle(mismatched, 1234), deterministicShuffle(mismatched, 5678)]) {
    assert.deepEqual(serializeMap(allocateFrontageParts(variant, manifest)), baseline);
  }
});

test("Manifest counts report source groups (not real building counts) separately from applied parts and link to SVG", () => {
  assert.ok(manifest.parts.length >= 8 && manifest.parts.length <= 12);
  const distinctGroups = new Set(manifest.parts.map((p) => p.source_group_id));
  const appliedParts = manifest.parts.filter((p) => p.recommended_template !== null);
  const appliedGroups = new Set(appliedParts.map((p) => p.source_group_id));
  const grayParts = manifest.parts.filter((p) => p.recommended_template === null);

  assert.equal(manifest.counts.inventoried_source_groups, distinctGroups.size);
  assert.equal(manifest.counts.inventoried_parts_total, manifest.parts.length);
  assert.equal(manifest.counts.applied_source_groups, appliedGroups.size);
  assert.equal(manifest.counts.applied_parts_total, appliedParts.length);
  assert.equal(manifest.counts.gray_or_deferred_parts_total, grayParts.length);

  for (const part of manifest.parts) {
    assert.ok(planSvg.includes(`data-label="${part.label}"`), `Missing SVG polygon for ${part.label}`);
    assert.ok(planSvg.includes(`data-part-id="${part.part_id}"`), `Missing SVG part_id for ${part.label}`);
    assert.ok(planSvg.includes(`data-badge="${part.label}"`), `Missing SVG badge for ${part.label}`);
  }
});
