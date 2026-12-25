// Phase-1 Single-Building Real Geometry Capture (Node 22/24, offline CPU only).
// Runs real planDistrict -> generateBuilding -> Three.js bakeSector and exports
// versioned JSON metadata + raw little-endian TypedArray binary buffers.
// Never mutates production assets, never fakes default 1x1x1 boxes, never conflates LOD tier with material role.

import { createHash } from 'node:crypto';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import * as moduleNs from 'node:module';
import { join, resolve } from 'node:path';
import { performance } from 'node:perf_hooks';
import { pathToFileURL } from 'node:url';

const SOURCE_FILES = [
  'web/tw-buildings/city/district.mjs',
  'web/tw-buildings/city/grammar.mjs',
  'web/tw-buildings/city/bake.mjs',
  'web/tw-buildings/city/palette.mjs',
  'web/tw-buildings/finish/rng.mjs',
  'web/tw-buildings/finish/palette.mjs',
  'web/vendor/three/build/three.module.min.js',
  'web/vendor/three/build/three.core.min.js',
];

function parseStrictInt(raw, flagName) {
  if (typeof raw !== 'string' || !/^-?\d+$/.test(raw.trim())) {
    throw new Error(`invalid ${flagName}: ${raw}`);
  }
  const n = Number(raw.trim());
  if (!Number.isSafeInteger(n)) throw new Error(`invalid ${flagName}: ${raw}`);
  return n;
}

function parseArgs(argv) {
  const args = {
    repoRoot: '.',
    outDir: null,
    seed: 11,
    count: 1,
    buildingId: 'nw_01',
    sceneRevision: 1,
    worldId: 'tw-city-tokyo',
  };
  for (let i = 0; i < argv.length; i++) {
    const k = argv[i];
    const v = argv[i + 1];
    if (k === '--repo-root') { args.repoRoot = v; i++; }
    else if (k === '--out-dir') { args.outDir = v; i++; }
    else if (k === '--seed') { args.seed = parseStrictInt(v, '--seed'); i++; }
    else if (k === '--count') { args.count = parseStrictInt(v, '--count'); i++; }
    else if (k === '--building-id') { args.buildingId = v; i++; }
    else if (k === '--scene-revision') { args.sceneRevision = parseStrictInt(v, '--scene-revision'); i++; }
    else if (k === '--world-id') { args.worldId = v; i++; }
    else { throw new Error(`unknown argument: ${k}`); }
  }
  if (!args.outDir) throw new Error('missing required --out-dir');
  if (!Number.isSafeInteger(args.seed) || args.seed < 0 || args.seed > 0xffffffff) {
    throw new Error(`invalid --seed: ${args.seed}`);
  }
  if (!Number.isSafeInteger(args.count) || args.count < 1 || args.count > 30) {
    throw new Error(`invalid --count: ${args.count}`);
  }
  if (!Number.isSafeInteger(args.sceneRevision) || args.sceneRevision < 1) {
    throw new Error(`invalid --scene-revision: ${args.sceneRevision}`);
  }
  if (typeof args.buildingId !== 'string' || !args.buildingId.trim() || args.buildingId !== args.buildingId.trim()) {
    throw new Error(`invalid --building-id: ${args.buildingId}`);
  }
  if (typeof args.worldId !== 'string' || !args.worldId.trim() || args.worldId !== args.worldId.trim()) {
    throw new Error(`invalid --world-id: ${args.worldId}`);
  }
  return args;
}

function sha256Bytes(buf) {
  return createHash('sha256').update(buf).digest('hex');
}

function gitBlobSha1(buf) {
  return createHash('sha1').update(`blob ${buf.byteLength}\0`).update(buf).digest('hex');
}

function asUint8View(typedArray) {
  return new Uint8Array(typedArray.buffer, typedArray.byteOffset, typedArray.byteLength);
}

function detectEndianness() {
  const b = new ArrayBuffer(2);
  new DataView(b).setInt16(0, 256, true);
  return new Int16Array(b)[0] === 256 ? 'little' : 'big';
}

async function main() {
  const endian = detectEndianness();
  if (endian !== 'little') {
    throw new Error(`unsupported host endianness: ${endian} (expected little)`);
  }

  const args = parseArgs(process.argv.slice(2));
  const root = resolve(args.repoRoot);
  const outDir = resolve(args.outDir);
  const buffersDir = join(outDir, 'buffers');
  mkdirSync(buffersDir, { recursive: true });

  const wallStart = performance.now();
  const cpuStart = process.cpuUsage();

  // Hash all actual working-tree source files BEFORE importing.
  const sourceFiles = [];
  const bundleHash = createHash('sha256');
  for (const relPath of SOURCE_FILES) {
    const absPath = resolve(root, relPath);
    const bytes = readFileSync(absPath);
    const sha256 = sha256Bytes(bytes);
    const gitBlob = gitBlobSha1(bytes);
    sourceFiles.push({
      path: relPath,
      bytes: bytes.byteLength,
      sha256,
      git_blob_sha1: gitBlob,
    });
    bundleHash.update(`${relPath}\0${bytes.byteLength}\0${sha256}\n`);
  }
  const sourceBundleSha256 = bundleHash.digest('hex');

  // Resolve vendored Three.js cleanly in Node 22/24 without external npm packages.
  if (typeof moduleNs.registerHooks === 'function') {
    const threeUrl = pathToFileURL(resolve(root, 'web/vendor/three/build/three.module.min.js')).href;
    moduleNs.registerHooks({
      resolve(specifier, context, next) {
        if (specifier === 'three') {
          return { url: threeUrl, format: 'module', shortCircuit: true };
        }
        return next(specifier, context);
      },
    });
  }

  const imp = (rel) => import(pathToFileURL(resolve(root, rel)).href);
  const { planDistrict } = await imp('web/tw-buildings/city/district.mjs');
  const { generateBuilding } = await imp('web/tw-buildings/city/grammar.mjs');
  const { bakeSector } = await imp('web/tw-buildings/city/bake.mjs');
  const { CITY_ROLE_SEM } = await imp('web/tw-buildings/city/palette.mjs');

  const district = planDistrict(args.seed, args.count);
  const lot = district.lots.find((l) => l.id === args.buildingId);
  if (!lot) {
    throw new Error(
      `building "${args.buildingId}" not found in planDistrict(seed=${args.seed}, count=${args.count}); ` +
      `available: ${district.lots.map((l) => l.id).join(', ')}`
    );
  }

  const building = generateBuilding(lot, args.seed);
  if (!Array.isArray(building.parts) || building.parts.length === 0) {
    throw new Error(`generateBuilding produced empty parts for ${lot.id}`);
  }

  const baked = bakeSector(building.parts, {
    keyColors: building.paletteColors,
    owner: lot.id,
  });

  try {
    const geom = baked.geometry;
    const posAttr = geom.getAttribute('position');
    const norAttr = geom.getAttribute('normal');
    const colAttr = geom.getAttribute('aCol');
    const uvAttr = geom.getAttribute('aUv');
    const semAttr = geom.getAttribute('aSem');
    const idxAttr = geom.getIndex();

    if (!posAttr || !norAttr || !colAttr || !uvAttr || !semAttr || !idxAttr) {
      throw new Error('bakeSector geometry missing required attributes');
    }

    const posArr = posAttr.array;
    const norArr = norAttr.array;
    const colArr = colAttr.array;
    const uvArr = uvAttr.array;
    const semArr = semAttr.array;
    const idxArr = idxAttr.array;

    const macroCount = baked.lists.macro.length;
    const detailCount = baked.lists.detail.length;
    const totalIndexCount = idxArr.length;

    if (totalIndexCount !== macroCount + detailCount) {
      throw new Error(`index length mismatch: ${totalIndexCount} !== ${macroCount} + ${detailCount}`);
    }
    if (totalIndexCount === 0 || totalIndexCount % 3 !== 0) {
      throw new Error(`invalid index length: ${totalIndexCount}`);
    }
    if (geom.drawRange.start !== 0 || geom.drawRange.count !== totalIndexCount) {
      throw new Error(`unexpected drawRange: [${geom.drawRange.start}, ${geom.drawRange.count}] vs ${totalIndexCount}`);
    }
    if (baked.ranges.length !== building.parts.length) {
      throw new Error(`ranges/parts length mismatch: ${baked.ranges.length} !== ${building.parts.length}`);
    }

    const totalTriangles = totalIndexCount / 3;
    const triMember = new Uint32Array(totalTriangles);
    const triOwned = new Uint8Array(totalTriangles);

    const seenIds = new Set();
    const members = [];
    const roleCounts = {};
    const semCounts = {};
    let macroMembers = 0;
    let detailMembers = 0;

    for (let i = 0; i < building.parts.length; i++) {
      const part = building.parts[i];
      const range = baked.ranges[i];
      if (typeof part.id !== 'string' || !part.id.startsWith(`${lot.id}/`)) {
        throw new Error(`member id "${part.id}" does not belong to building "${lot.id}"`);
      }
      if (seenIds.has(part.id)) {
        throw new Error(`duplicate member id: ${part.id}`);
      }
      seenIds.add(part.id);

      if (range.id !== part.id) {
        throw new Error(`range order mismatch at ${i}: ${range.id} !== ${part.id}`);
      }
      const expectedTier = part.lod === 'detail' ? 'detail' : 'macro';
      if (range.tier !== expectedTier) {
        throw new Error(`tier mismatch for ${part.id}: ${range.tier} !== ${expectedTier}`);
      }
      const expectedSem = CITY_ROLE_SEM[part.role];
      if (expectedSem === undefined || range.sem !== expectedSem) {
        throw new Error(`semantic mismatch for ${part.id}: role=${part.role}, range.sem=${range.sem}`);
      }

      // Compute exact GLOBAL index range using actual bakeSector apply() concatenation order:
      // [ ...lists.macro, ...lists.detail ]
      const tierOffset = range.tier === 'macro' ? 0 : macroCount;
      const globalStart = tierOffset + range.start;
      const globalEnd = tierOffset + range.end;
      const idxLen = globalEnd - globalStart;
      if (idxLen <= 0 || idxLen % 3 !== 0 || globalStart < 0 || globalEnd > totalIndexCount) {
        throw new Error(`invalid global index range for ${part.id}: [${globalStart}, ${globalEnd}]`);
      }

      if (range.tier === 'macro') macroMembers++;
      else detailMembers++;

      const lo = [Infinity, Infinity, Infinity];
      const hi = [-Infinity, -Infinity, -Infinity];
      let firstCol = null;

      for (let j = globalStart; j < globalEnd; j += 3) {
        const triIdx = j / 3;
        if (triOwned[triIdx] !== 0) {
          throw new Error(`overlapping triangle ownership at tri=${triIdx} for ${part.id}`);
        }
        const ownerId = baked.memberAt({ faceIndex: triIdx });
        if (ownerId !== part.id) {
          throw new Error(`memberAt mismatch at tri=${triIdx}: ${ownerId} !== ${part.id}`);
        }
        triOwned[triIdx] = 1;
        triMember[triIdx] = i;

        for (let k = 0; k < 3; k++) {
          const vIdx = idxArr[j + k];
          const pOff = vIdx * 3;
          const x = posArr[pOff], y = posArr[pOff + 1], z = posArr[pOff + 2];
          if (x < lo[0]) lo[0] = x;
          if (y < lo[1]) lo[1] = y;
          if (z < lo[2]) lo[2] = z;
          if (x > hi[0]) hi[0] = x;
          if (y > hi[1]) hi[1] = y;
          if (z > hi[2]) hi[2] = z;

          const sOff = vIdx * 4;
          if (semArr[sOff] !== expectedSem) {
            throw new Error(`aSem mismatch for ${part.id} at vertex ${vIdx}: ${semArr[sOff]} !== ${expectedSem}`);
          }
          if (firstCol === null) {
            firstCol = [colArr[pOff], colArr[pOff + 1], colArr[pOff + 2]];
          }
        }
      }

      roleCounts[part.role] = (roleCounts[part.role] ?? 0) + 1;
      const semKey = String(expectedSem);
      semCounts[semKey] = (semCounts[semKey] ?? 0) + 1;

      members.push({
        member_index: i,
        member_id: part.id,
        building_id: lot.id,
        world_id: args.worldId,
        scene_revision: args.sceneRevision,
        role: part.role,
        sem_id: expectedSem,
        color_hex: part.color,
        albedo_linear: firstCol,
        emis: part.emis ?? 0,
        room: part.room ?? 0,
        seed_val: part.seedVal ?? null,
        lod_tier: range.tier,
        tier_local_index_range: [range.start, range.end],
        global_index_range: [globalStart, globalEnd],
        triangle_range: [globalStart / 3, globalEnd / 3],
        triangle_count: idxLen / 3,
        source_geometry: {
          origin: [part.origin[0], part.origin[1]],
          yaw: part.yaw,
          poly: part.poly.map((pt) => [pt[0], pt[1]]),
          z: [part.z[0], part.z[1]],
        },
        baked_aabb: { lo, hi },
        provenance: {
          stage: 'DisplayGeometry',
          parent_stage: 'VectorMember',
          source_part_index: i,
          irreversible_losses: ['float64_to_float32_vertex_quantization'],
        },
      });
    }

    // Ensure EVERY single triangle in the baked index buffer is covered exactly once.
    for (let t = 0; t < totalTriangles; t++) {
      if (triOwned[t] !== 1) {
        throw new Error(`unowned triangle at index ${t}`);
      }
    }

    // Write raw binary TypedArrays (zero text bloat for geometry/normal/color/UV/semantic/index).
    const bufferSpecs = [
      ['position', 'buffers/position.f32', 'float32', 3, posArr],
      ['normal', 'buffers/normal.f32', 'float32', 3, norArr],
      ['aCol', 'buffers/aCol.f32', 'float32', 3, colArr],
      ['aUv', 'buffers/aUv.f32', 'float32', 2, uvArr],
      ['aSem', 'buffers/aSem.f32', 'float32', 4, semArr],
      ['index', 'buffers/index.u32', 'uint32', 1, idxArr],
      ['triangle_member', 'buffers/triangle_member.u32', 'uint32', 1, triMember],
    ];

    const buffersMeta = {};
    for (const [name, relPath, dtype, itemSize, arr] of bufferSpecs) {
      const view = asUint8View(arr);
      writeFileSync(join(outDir, relPath), view);
      buffersMeta[name] = {
        path: relPath,
        dtype,
        item_size: itemSize,
        count: arr.length / itemSize,
        element_count: arr.length,
        bytes: view.byteLength,
        sha256: sha256Bytes(view),
        endianness: 'little',
      };
    }

    const wallMs = performance.now() - wallStart;
    const cpuDelta = process.cpuUsage(cpuStart);
    const cpuMs = (cpuDelta.user + cpuDelta.system) / 1000;

    const record = {
      schema: 'vw-unified-building-record-v1',
      schema_version: 1,
      stage: 'DisplayGeometry',
      authoritative_source_stage: 'VectorMember',
      authority: 'OFFLINE_PREP_DISPLAY_DERIVED',
      may_write_authoritative: false,
      world_id: args.worldId,
      scene_revision: args.sceneRevision,
      seed: args.seed,
      district_count: args.count,
      building_id: lot.id,
      block: lot.block,
      archetype: building.archetype,
      lot: {
        id: lot.id,
        block: lot.block,
        zone: lot.zone,
        archetype: lot.archetype,
        cx: lot.cx,
        cz: lot.cz,
        baseY: lot.baseY,
        x0: lot.x0,
        x1: lot.x1,
        z0: lot.z0,
        z1: lot.z1,
        frontYaw: lot.frontYaw,
        cornerYaw: lot.cornerYaw,
        seed: lot.seed,
      },
      units: 'meters',
      coordinate_basis: 'Y_UP_RIGHT_HANDED',
      endianness: 'little',
      runtime: {
        node_version: process.version,
        platform: process.platform,
        arch: process.arch,
      },
      source_files: sourceFiles,
      source_bundle_sha256: sourceBundleSha256,
      palette_colors: building.paletteColors,
      lod_tiers: {
        order: ['macro', 'detail'],
        macro: {
          index_offset: 0,
          index_count: macroCount,
          triangle_count: macroCount / 3,
          member_count: macroMembers,
        },
        detail: {
          index_offset: macroCount,
          index_count: detailCount,
          triangle_count: detailCount / 3,
          member_count: detailMembers,
        },
      },
      buffers: buffersMeta,
      geometry_summary: {
        vertex_count: posAttr.count,
        index_count: totalIndexCount,
        triangle_count: totalTriangles,
        member_count: members.length,
        vertex_bytes: baked.vertexBytes,
        index_bytes: baked.indexBytes,
        total_cpu_geometry_bytes: baked.vertexBytes + baked.indexBytes,
        aabb_lo: baked.aabb.lo,
        aabb_hi: baked.aabb.hi,
        role_counts: roleCounts,
        distinct_role_count: Object.keys(roleCounts).length,
        sem_counts: semCounts,
        distinct_sem_count: Object.keys(semCounts).length,
      },
      provenance_graph: [
        { node_id: 'src:city-js', stage: 'SourceAsset', parents: [], authority: 'READ_ONLY_SOURCE' },
        { node_id: `vm:${lot.id}`, stage: 'VectorMember', parents: ['src:city-js'], authority: 'OFFLINE_AUTHORITATIVE_SNAPSHOT' },
        { node_id: `dg:${lot.id}`, stage: 'DisplayGeometry', parents: [`vm:${lot.id}`], authority: 'OFFLINE_PREP_DISPLAY_DERIVED' },
      ],
      members,
    };

    const recordJson = JSON.stringify(record, null, 2) + '\n';
    const recordBytes = Buffer.from(recordJson, 'utf8');
    writeFileSync(join(outDir, 'record.json'), recordBytes);

    process.stdout.write(JSON.stringify({
      ok: true,
      out_dir: outDir,
      record_path: join(outDir, 'record.json'),
      record_bytes: recordBytes.byteLength,
      record_sha256: sha256Bytes(recordBytes),
      source_bundle_sha256: sourceBundleSha256,
      building_id: lot.id,
      seed: args.seed,
      scene_revision: args.sceneRevision,
      member_count: members.length,
      vertex_count: posAttr.count,
      triangle_count: totalTriangles,
      buffers: Object.fromEntries(
        Object.entries(buffersMeta).map(([k, v]) => [k, { bytes: v.bytes, sha256: v.sha256 }])
      ),
      wall_ms: wallMs,
      cpu_ms: cpuMs,
      node_version: process.version,
    }) + '\n');
  } finally {
    baked.geometry.dispose();
  }
}

main().catch((err) => {
  process.stderr.write(`capture_building_error: ${err?.stack || err}\n`);
  process.exit(1);
});
