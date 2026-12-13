import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import {fileURLToPath} from "node:url";

import {
  LAYOUT_DATA_VERSION,
  computePartFingerprint,
} from "../../data/city-surveys/shibuya-scramble/frontage-allocation/part_fingerprint.mjs";
import {
  buildExportedFrontageAllocations,
} from "../../scripts/tokyo_survey/export_frontage_allocation.mjs";
import {
  computePartFingerprint as computePartFingerprintBrowser,
} from "../previews/shibuya-scramble/facades/part_fingerprint_browser.js";
import {
  resolveExportedFrontageAllocations,
} from "../previews/shibuya-scramble/facades/exported_allocation_resolver.js";
import {
  STREET_COMMERCIAL_STYLE_ID,
} from "../previews/shibuya-scramble/facades/street_commercial_template.js";
import {
  LOW_RISE_RETAIL_TEMPLATE_ID,
} from "../previews/shibuya-scramble/facades/low_rise_retail_template.js";
import {
  CORRIDOR_WAYPOINTS,
  sampleCorridorPose,
} from "../previews/shibuya-scramble/corridor_walkthrough.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, "../..");

const LAYOUT = JSON.parse(
  fs.readFileSync(
    path.join(REPO_ROOT, "web/previews/shibuya-scramble/scramble_source_layout.json"),
    "utf8",
  ),
);
const MANIFEST = JSON.parse(
  fs.readFileSync(
    path.join(REPO_ROOT, "data/city-surveys/shibuya-scramble/frontage-allocation/allocation_manifest.json"),
    "utf8",
  ),
);
const INSTANCES_DOC = JSON.parse(
  fs.readFileSync(
    path.join(REPO_ROOT, "data/city-surveys/shibuya-scramble/frontage-allocation/template_instances.json"),
    "utf8",
  ),
);
const EXPORTED_JSON = JSON.parse(
  fs.readFileSync(
    path.join(REPO_ROOT, "web/previews/shibuya-scramble/facades/exported_frontage_allocations.json"),
    "utf8",
  ),
);

const P01_ID = "shibuya2025-layout-v1:f34fbe3d3adf"; // idx=9 Ekimae (street-commercial)
const P02_ID = "shibuya2025-layout-v1:e72291fdce40"; // idx=10 gray sliver
const P03_ID = "shibuya2025-layout-v1:7ca0dd26cb69"; // idx=13 gray boundary
const P04_ID = "shibuya2025-layout-v1:373b9ca9e165"; // idx=16 Nishimura/Taiseido (street-commercial)
const P05_ID = "shibuya2025-layout-v1:103db8bc9a4e"; // idx=15 gray sliver
const P06_ID = "shibuya2025-layout-v1:993d9eae99f2"; // idx=18 Center-gai east 2F (low-rise-retail)
const P07_ID = "shibuya2025-layout-v1:16e20327b344"; // idx=17 Center-gai west 3F (low-rise-retail)
const P08_ID = "shibuya2025-layout-v1:bfd350f9cfad"; // idx=22 Quattro 7F (street-commercial)
const P09_ID = "shibuya2025-layout-v1:bda38a74fde2"; // idx=19 gray north merged

test("browser pure-JS part_id matches Node SHA-256 fingerprint across all layout buildings", () => {
  assert.equal(LAYOUT.buildings.length, 23);
  for (const building of LAYOUT.buildings) {
    assert.equal(
      computePartFingerprintBrowser(building, LAYOUT_DATA_VERSION),
      computePartFingerprint(building, LAYOUT_DATA_VERSION),
    );
  }
});

test("browser preview and resolver modules have zero node:* or Node validator imports", () => {
  const browserFiles = [
    "web/previews/shibuya-scramble/shibuya_scramble_preview.js",
    "web/previews/shibuya-scramble/facades/exported_allocation_resolver.js",
    "web/previews/shibuya-scramble/facades/part_fingerprint_browser.js",
    "web/previews/shibuya-scramble/facades/low_rise_retail_template.js",
    "web/previews/shibuya-scramble/corridor_walkthrough.js",
  ];
  for (const relPath of browserFiles) {
    const src = fs.readFileSync(path.join(REPO_ROOT, relPath), "utf8");
    assert.doesNotMatch(src, /from\s+['"]node:/, `${relPath} must not import node:*`);
    assert.doesNotMatch(src, /from\s+['"][^'"]*scripts\/tokyo_survey\//);
    assert.doesNotMatch(src, /from\s+['"][^'"]*part_fingerprint\.mjs['"]/);
  }
});

test("offline export matches live exporter and exports P01/P04/P08 (street-commercial) + P06/P07 (low-rise-retail) only", () => {
  const fresh = buildExportedFrontageAllocations(LAYOUT, MANIFEST, INSTANCES_DOC);
  assert.deepEqual(EXPORTED_JSON, fresh);
  assert.equal(EXPORTED_JSON.exported_part_count, 5);
  assert.deepEqual(EXPORTED_JSON.templates_used, ["low-rise-retail", "street-commercial"]);
  assert.deepEqual(EXPORTED_JSON.skipped_conflicts, []);

  assert.deepEqual(
    Object.keys(EXPORTED_JSON.allocations).sort(),
    [P01_ID, P04_ID, P06_ID, P07_ID, P08_ID].sort(),
  );
  for (const grayId of [P02_ID, P03_ID, P05_ID, P09_ID]) {
    assert.equal(EXPORTED_JSON.allocations[grayId], undefined);
  }
});

test("P06 and P07 share low-rise-retail template purely via config with distinct 2F vs 3F rhythms and palettes", () => {
  const profiles = resolveExportedFrontageAllocations(LAYOUT.buildings, EXPORTED_JSON);
  const p06 = profiles[18];
  const p07 = profiles[17];
  const p08 = profiles[22];

  assert.equal(p06.templateId, LOW_RISE_RETAIL_TEMPLATE_ID);
  assert.equal(p07.templateId, LOW_RISE_RETAIL_TEMPLATE_ID);
  assert.equal(p06.style, STREET_COMMERCIAL_STYLE_ID);
  assert.equal(p07.style, STREET_COMMERCIAL_STYLE_ID);
  assert.equal(p08.style, STREET_COMMERCIAL_STYLE_ID);

  // Distinct floor height, bay width, glazing ratio, and color between P06 (2F glass) and P07 (3F concrete)
  assert.notEqual(p06.podiumHeight, p07.podiumHeight);
  assert.notEqual(p06.upperPitch, p07.upperPitch);
  assert.notEqual(p06.upperBay, p07.upperBay);
  assert.notEqual(p06.color, p07.color);
  assert.notEqual(p06.dividerColor, p07.dividerColor);

  // Slivers and uncertain parts stay gray
  for (const grayIdx of [10, 13, 15, 19]) {
    assert.equal(profiles[grayIdx], null);
  }
});

test("shuffling layout.buildings preserves exact 5 styled parts and leaves conflicts/impersonators gray", () => {
  const expectedIds = [P01_ID, P04_ID, P06_ID, P07_ID, P08_ID].sort();
  const perms = [
    [...LAYOUT.buildings].reverse(),
    [...LAYOUT.buildings.slice(12), ...LAYOUT.buildings.slice(0, 12)],
    [...LAYOUT.buildings].sort((a, b) => (a.height ?? 0) - (b.height ?? 0)),
  ];

  for (const shuffled of perms) {
    const profiles = resolveExportedFrontageAllocations(shuffled, EXPORTED_JSON);
    const styled = shuffled
      .map((b, i) => (profiles[i] ? computePartFingerprintBrowser(b, LAYOUT_DATA_VERSION) : null))
      .filter(Boolean)
      .sort();
    assert.deepEqual(styled, expectedIds);
  }

  // Duplicate part_id -> both gray
  const withDupP06 = [...LAYOUT.buildings, structuredClone(LAYOUT.buildings[18])];
  const dupProfiles = resolveExportedFrontageAllocations(withDupP06, EXPORTED_JSON);
  assert.equal(dupProfiles[18], null);
  assert.equal(dupProfiles[withDupP06.length - 1], null);

  // source_key mismatch -> gray
  const withMismatchP07 = LAYOUT.buildings.map((b, i) =>
    i === 17 ? {...b, source_key: "shibuya2025:-99.00:-99.00"} : b,
  );
  const mmProfiles = resolveExportedFrontageAllocations(withMismatchP07, EXPORTED_JSON);
  assert.equal(mmProfiles[17], null);
});

test("next-block data-swap proof: a brand-new synthetic street runs through the exact same pipeline with zero code changes", () => {
  const nextDataVersion = "shinjuku-demo-v1";
  const bOffice = {
    source_key: "shinjuku:10.00:20.00",
    height: 26.0,
    rings: [[[0, 0], [18, 0], [18, 14], [0, 14]]],
  };
  const bShop = {
    source_key: "shinjuku:30.00:20.00",
    height: 9.8,
    rings: [[[20, 0], [30, 0], [30, 12], [20, 12]]],
  };
  const bSliver = {
    source_key: "shinjuku:10.00:20.00", // same source_key as bOffice, different footprint -> must stay gray
    height: 26.0,
    rings: [[[-4, 0], [-1, 0], [-1, 6], [-4, 6]]],
  };

  const idOffice = computePartFingerprint(bOffice, nextDataVersion);
  const idShop = computePartFingerprint(bShop, nextDataVersion);
  const idSliver = computePartFingerprint(bSliver, nextDataVersion);

  const nextLayout = {buildings: [bOffice, bShop, bSliver]};
  const nextManifest = {
    data_version: nextDataVersion,
    corridor_name: "Next-Block Synthetic Street Demo",
    parts: [
      {
        label: "N01",
        source_group_id: bOffice.source_key,
        part_id: idOffice,
        recommended_template: "street-commercial",
        status: "active",
        needs_building_override: false,
      },
      {
        label: "N02",
        source_group_id: bShop.source_key,
        part_id: idShop,
        recommended_template: "low-rise-retail",
        status: "active",
        needs_building_override: false,
      },
      {
        label: "N03",
        source_group_id: bSliver.source_key,
        part_id: idSliver,
        recommended_template: null,
        status: "excluded_gray_sliver",
        needs_building_override: false,
      },
    ],
  };
  const nextInstances = {
    instances: {
      [idOffice]: {
        instance_id: "nextblock-office-n01",
        template: "street-commercial",
        params: {podiumHeight: 8.0, upperPitch: 3.6, upperBay: 3.0, color: 0xbfc6cc},
      },
      [idShop]: {
        instance_id: "nextblock-shop-n02",
        template: "low-rise-retail",
        params: {shopHeight: 4.0, upperFloorHeight: 2.8, upperBay: 2.5, color: 0xd4be9c},
      },
    },
  };

  // Run exact same offline exporter + browser resolver on reversed input order
  const exported = buildExportedFrontageAllocations(nextLayout, nextManifest, nextInstances);
  assert.equal(exported.exported_part_count, 2);
  assert.deepEqual(exported.templates_used, ["low-rise-retail", "street-commercial"]);

  const reversed = [bSliver, bShop, bOffice];
  const resolved = resolveExportedFrontageAllocations(reversed, exported);
  assert.equal(resolved[0], null); // sliver stays gray
  assert.equal(resolved[1]?.templateId, "low-rise-retail");
  assert.equal(resolved[2]?.style, STREET_COMMERCIAL_STYLE_ID);
  assert.equal(resolved[2]?.podiumHeight, 8.0);
});

test("corridor walkthrough path samples smoothly across Ekimae -> Nishimura/Taiseido -> Center-gai -> QFRONT", () => {
  assert.ok(CORRIDOR_WAYPOINTS.length >= 5);
  for (const t of [0, 0.25, 0.5, 0.75, 1]) {
    const pose = sampleCorridorPose(t);
    assert.equal(pose.pos.length, 3);
    assert.equal(pose.look.length, 3);
    for (const v of [...pose.pos, ...pose.look]) {
      assert.ok(Number.isFinite(v));
    }
    assert.ok(pose.label.length > 0);
  }
});
