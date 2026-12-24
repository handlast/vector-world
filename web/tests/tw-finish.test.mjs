import test from 'node:test';
import assert from 'node:assert/strict';
import { registerHooks } from 'node:module';
import { readFileSync } from 'node:fs';

const formDir = new URL('../tw-buildings/form/', import.meta.url);
const finishDir = new URL('../tw-buildings/finish/', import.meta.url);

registerHooks({
  resolve(s, c, next) {
    return s === 'three'
      ? { url: new URL('../vendor/three/build/three.module.min.js', import.meta.url).href, shortCircuit: true }
      : next(s, c);
  },
});

const THREE = await import('three');
const { compose } = await import(new URL('layout.mjs', formDir));
const { deriveOpenings, finishMembers, clearOfOpenings, rooms } = await import(new URL('geometry.mjs', finishDir));
const { buildEnv } = await import(new URL('env.mjs', finishDir));
const { bakeFinish } = await import(new URL('bake.mjs', finishDir));
const { ROLE_SEM, EXTRA_COLOR, albedoFor } = await import(new URL('palette.mjs', finishDir));
const { PRESETS, MAX_LIGHTS, buildLights } = await import(new URL('light.mjs', finishDir));
const { FEATURES, FEATURE_KEYS, parseOff, flagString } = await import(new URL('flags.mjs', finishDir));
const { bakeSunDepth, bakeAO, proxyTriangles, flatTris } = await import(new URL('volumes.mjs', finishDir));

const sources = JSON.parse(readFileSync(new URL('sources.json', formDir)));
const targetIds = ['lakeside_cottage', 'gable_inn_2f'];

function assemble(src, seed = 11) {
  const composed = compose(src, seed);
  const openings = deriveOpenings(composed.parts, src);
  const fin = finishMembers(src, composed, openings);
  const env = buildEnv({ src, composed, openings, fin, voxels: [], seed });
  const parts = [
    ...composed.parts.map(p => ({ ...p, cat: 'base' })),
    ...fin.geo.map(p => ({ ...p, cat: 'geo' })),
    ...[...fin.props, ...env.propParts].map(p => ({ ...p, cat: 'props' })),
  ];
  const bk = bakeFinish(parts, { owner: composed.owner });
  return { composed, openings, fin, env, parts, bk };
}

function byteEqual(a, b) {
  const ba = Buffer.from(a.buffer, a.byteOffset, a.byteLength);
  const bb = Buffer.from(b.buffer, b.byteOffset, b.byteLength);
  return ba.equals(bb);
}

test('target samples exist in sources.json', () => {
  for (const id of targetIds) {
    assert.ok(sources.some(s => s.id === id), `missing sample ${id}`);
  }
});

for (const id of targetIds) {
  const src = sources.find(s => s.id === id);

  test(`${id}: finish pipeline never mutates compose(src, 11) output`, () => {
    const srcSnap = structuredClone(src);
    const composed = compose(src, 11);
    const partsSnap = structuredClone(composed.parts);
    const boundsSnap = structuredClone(src.bounds);
    const openingCount = composed.openings.length;
    const unboundCount = composed.unbound.length;

    const openings = deriveOpenings(composed.parts, src);
    const fin = finishMembers(src, composed, openings);
    const env = buildEnv({ src, composed, openings, fin, voxels: [], seed: 11 });
    const parts = [
      ...composed.parts.map(p => ({ ...p, cat: 'base' })),
      ...fin.geo.map(p => ({ ...p, cat: 'geo' })),
      ...[...fin.props, ...env.propParts].map(p => ({ ...p, cat: 'props' })),
    ];
    const bk = bakeFinish(parts, { owner: composed.owner });

    assert.deepEqual(src, srcSnap, 'source object mutated');
    assert.deepEqual(src.bounds, boundsSnap, 'source bounds mutated');
    assert.deepEqual(composed.parts, partsSnap, 'composed.parts mutated');
    assert.equal(composed.openings.length, openingCount, 'composed.openings length changed');
    assert.equal(composed.unbound.length, unboundCount, 'composed.unbound length changed');
    bk.geometry.dispose();
  });

  test(`${id}: ray clearance across all openings, solid jamb walls, and both roof slopes`, () => {
    const { composed, bk } = assemble(src, 11);
    bk.apply({ base: true, geo: true, props: true });
    const mat = new THREE.MeshBasicMaterial();
    const mesh = new THREE.Mesh(bk.geometry, mat);
    const ray = (p, d, far) =>
      new THREE.Raycaster(new THREE.Vector3(...p), new THREE.Vector3(...d), 0, far)
        .intersectObject(mesh)
        .map(h => bk.memberAt(h));

    for (const q of composed.openings) {
      const [x, y, z] = q.center;
      const [nx, , nz] = q.out;
      const testAt = (u, dy) => ray([x + nx * 0.55 + nz * u, y + dy, z + nz * 0.55 - nx * u], [-nx, 0, -nz], 1);
      for (const u of [-0.22, 0.23]) {
        assert.deepEqual(testAt(u, 0), [], `${q.id} leaf u=${u} must be clear`);
      }
      const solid = testAt(q.width * 0.5 + 0.2, 0);
      assert.ok(solid.some(mid => mid && mid.includes('/panel/')), `${q.id} adjacent solid wall hit expected`);
    }

    const top = src.layers.at(-1);
    const [xl, xr, zf, zb] = top.bounds;
    const z = (zf + zb) / 2;
    for (const dz of [-0.55, 0.65]) {
      const hits = new THREE.Raycaster(new THREE.Vector3((xl + xr) / 2, 40, z + dz), new THREE.Vector3(0, -1, 0)).intersectObject(mesh);
      assert.ok(hits.length > 0, `roof slope ray dz=${dz} missed`);
      const hitId = bk.memberAt(hits[0]);
      assert.match(hitId, /(\/roof\/|\/finish\/.*course\/)/, `unexpected roof hit id: ${hitId}`);
    }

    bk.geometry.dispose();
    mat.dispose();
  });

  test(`${id}: clearOfOpenings negative control rejects parts inside real doorway and window`, () => {
    const { composed, openings } = assemble(src, 11);
    const door = openings.find(o => o.door);
    const win = openings.find(o => !o.door);
    assert.ok(door, 'expected at least one door opening');
    assert.ok(win, 'expected at least one window opening');

    for (const o of [door, win]) {
      const blocker = {
        id: `${composed.owner}/synthetic/blocker/${o.id}`,
        role: 'wood',
        color: 0xffffff,
        origin: [...o.origin],
        yaw: o.yaw,
        z: [0.05, 0.25],
        poly: [
          [o.c - 0.1, o.b + 0.1],
          [o.c + 0.1, o.b + 0.1],
          [o.c + 0.1, o.top - 0.1],
          [o.c - 0.1, o.top - 0.1],
        ],
      };
      assert.equal(clearOfOpenings(blocker, openings), false, `expected clearOfOpenings=false inside ${o.id}`);
    }

    const farPart = {
      id: `${composed.owner}/synthetic/far`,
      role: 'wood',
      color: 0xffffff,
      origin: [100, 100],
      yaw: 0,
      z: [0, 0.5],
      poly: [[0, 0], [0.5, 0], [0.5, 0.5], [0, 0.5]],
    };
    assert.equal(clearOfOpenings(farPart, openings), true, 'far synthetic part should be clear');
  });

  test(`${id}: determinism across same seed (11) and controlled variation for seed (17)`, () => {
    const a = assemble(src, 11);
    const b = assemble(src, 11);
    const c = assemble(src, 17);

    assert.deepEqual(a.fin, b.fin, 'finishMembers must be identical for seed 11');
    assert.ok(byteEqual(a.env.grass, b.env.grass), 'env.grass float buffer must be byte-identical');
    assert.ok(byteEqual(a.env.blobs, b.env.blobs), 'env.blobs float buffer must be byte-identical');
    assert.deepEqual(a.env.propParts, b.env.propParts, 'env.propParts must be identical for seed 11');
    assert.ok(byteEqual(a.bk.pos, b.bk.pos), 'bakeFinish vertex positions must be byte-identical');

    const diffSeed =
      !byteEqual(a.env.grass, c.env.grass) ||
      !byteEqual(a.env.blobs, c.env.blobs) ||
      !byteEqual(a.bk.pos, c.bk.pos);
    assert.ok(diffSeed, 'seed 17 should change seeded outputs deterministically');
    assert.ok(!byteEqual(a.env.grass, c.env.grass), 'env.grass should differ between seed 11 and 17');
    assert.ok(!byteEqual(a.bk.pos, c.bk.pos), 'baked vertex positions should differ between seed 11 and 17');

    // Verify seed 17 is itself deterministic on repeat.
    const c2 = assemble(src, 17);
    assert.ok(byteEqual(c.env.grass, c2.env.grass));
    assert.ok(byteEqual(c.env.blobs, c2.env.blobs));
    assert.ok(byteEqual(c.bk.pos, c2.bk.pos));

    for (const r of [a, b, c, c2]) r.bk.geometry.dispose();
  });

  test(`${id}: semantic roles map cleanly and linear albedos stay within (0, 0.75]`, () => {
    const { composed, fin, env, bk } = assemble(src, 11);
    const allParts = [...composed.parts, ...fin.geo, ...fin.props, ...env.propParts];
    const roles = new Set(allParts.map(p => p.role));
    for (const role of roles) {
      assert.ok(Object.hasOwn(ROLE_SEM, role), `role "${role}" missing from ROLE_SEM`);
    }
    for (const p of allParts) {
      const hex = p.color ?? EXTRA_COLOR[p.role];
      const alb = albedoFor(p.role, hex, bk.key);
      assert.equal(alb.length, 3);
      for (const ch of alb) {
        assert.ok(Number.isFinite(ch), `non-finite albedo for ${p.id}`);
        assert.ok(ch > 0 && ch <= 0.75, `albedo ${ch} out of (0, 0.75] for ${p.role} (${p.id})`);
      }
    }
    bk.geometry.dispose();
  });

  test(`${id}: lights respect MAX_LIGHTS <= 16 and rooms match layer bounds`, () => {
    const { openings, fin, bk } = assemble(src, 11);
    assert.ok(MAX_LIGHTS <= 16, `MAX_LIGHTS must be <= 16, got ${MAX_LIGHTS}`);
    const lights = buildLights(openings, fin.lanterns);
    assert.ok(lights.length <= MAX_LIGHTS);
    const openingIds = new Set(openings.map(o => o.key));
    const lanternIds = new Set(fin.lanterns.map(l => l.id));
    for (const l of lights) {
      assert.ok(
        openingIds.has(l.id) || lanternIds.has(l.id),
        `light id ${l.id} does not match any opening or lantern`
      );
      assert.ok(l.pos.every(Number.isFinite) && l.out.every(Number.isFinite));
    }

    const rms = rooms(src);
    assert.equal(rms.length, src.layers.length);
    for (let i = 0; i < rms.length; i++) {
      const r = rms[i];
      const ly = src.layers[i];
      const [xl, xr, zf, zb] = ly.bounds;
      assert.equal(r.level, i);
      for (let a = 0; a < 3; a++) assert.ok(r.min[a] < r.max[a], `room ${i} axis ${a} inverted`);
      assert.ok(r.min[0] >= xl - 0.35 && r.max[0] <= xr + 0.35);
      assert.ok(r.min[1] >= ly.lo - 0.5 && r.max[1] <= ly.hi + 0.5);
      assert.ok(r.min[2] >= zf - 0.35 && r.max[2] <= zb + 0.35);
    }
    bk.geometry.dispose();
  });

  test(`${id}: category toggle shrinks draw range to exact base tris without vertex re-upload`, () => {
    const { composed, bk } = assemble(src, 11);
    const posAttr = bk.geometry.getAttribute('position');
    const initialPosVersion = posAttr.version;
    const baseTris = bk.tris({ base: true, geo: false, props: false });
    const allTris = bk.tris({ base: true, geo: true, props: true });
    assert.ok(allTris > baseTris, 'expected finishing triangles beyond base');

    bk.apply({ base: true, geo: true, props: true });
    assert.equal(bk.geometry.drawRange.count, allTris * 3);

    const changed = bk.apply({ base: true, geo: false, props: false });
    assert.equal(changed, true);
    assert.equal(bk.geometry.drawRange.count, baseTris * 3);
    assert.equal(posAttr.version, initialPosVersion, 'vertex position attribute must not be re-uploaded');

    const mat = new THREE.MeshBasicMaterial();
    const mesh = new THREE.Mesh(bk.geometry, mat);
    const q = composed.openings[0];
    const [x, y, z] = q.center;
    const [nx, , nz] = q.out;
    const u = q.width * 0.5 + 0.2;
    const hits = new THREE.Raycaster(
      new THREE.Vector3(x + nx * 0.55 + nz * u, y, z + nz * 0.55 - nx * u),
      new THREE.Vector3(-nx, 0, -nz),
      0,
      1
    ).intersectObject(mesh);
    assert.ok(hits.length > 0, 'expected hit on base wall with finish disabled');
    const picked = bk.memberAt(hits[0]);
    assert.ok(picked && picked.includes('/panel/'), `expected base panel id, got ${picked}`);
    assert.ok(!picked.includes('/finish/'), 'disabled finish id must not be picked');

    bk.geometry.dispose();
    mat.dispose();
  });

  test(`${id}: CPU bakes (bakeSunDepth, bakeAO) produce finite bounded grids`, () => {
    const { env, bk } = assemble(src, 11);
    const tris = flatTris(bk.pos, bk.allIndex);
    const casterTris = proxyTriangles(env.casters);
    const combined = new Float32Array(tris.length + casterTris.length);
    combined.set(tris, 0);
    combined.set(casterTris, tris.length);

    const sh = bakeSunDepth(combined, PRESETS.day.sunDir, 128);
    const depth = sh.tex.image.data;
    assert.equal(depth.length, 128 * 128);
    let nonZeroDepth = 0;
    for (let i = 0; i < depth.length; i++) {
      const v = depth[i];
      assert.ok(Number.isFinite(v), `non-finite depth at ${i}`);
      assert.ok(v >= 0 && v <= 1, `depth ${v} out of [0, 1] at ${i}`);
      if (v > 0) nonZeroDepth++;
    }
    assert.ok(nonZeroDepth > 0, 'expected rasterized depth texels');

    const ao = bakeAO(tris, env.casters, bk.aabb, 0.25, 1.5);
    const occ = ao.tex.image.data;
    assert.equal(occ.length, ao.dim[0] * ao.dim[1] * ao.dim[2]);
    let nonZeroAO = 0;
    for (let i = 0; i < occ.length; i++) {
      const v = occ[i];
      assert.ok(Number.isFinite(v) && v >= 0 && v <= 255, `AO value ${v} out of [0, 255] at ${i}`);
      if (v > 0) nonZeroAO++;
    }
    assert.ok(nonZeroAO > 0, 'expected occupied AO voxels');

    sh.tex.dispose();
    ao.tex.dispose();
    bk.geometry.dispose();
  });
}

test('feature flags parseOff and flagString round-trip for every FEATURES key', () => {
  assert.deepEqual(
    FEATURES.map(f => f[0]),
    FEATURE_KEYS
  );
  const allOn = parseOff('');
  for (const k of FEATURE_KEYS) assert.equal(allOn[k], true);
  assert.equal(flagString(allOn), '');

  for (const k of FEATURE_KEYS) {
    const parsed = parseOff(`?off=${k}`);
    assert.equal(parsed[k], false, `${k} should be false`);
    for (const other of FEATURE_KEYS) {
      if (other !== k) assert.equal(parsed[other], true, `${other} should remain true`);
    }
    assert.equal(flagString(parsed), k, `flagString round-trip failed for ${k}`);
  }

  const multi = parseOff('?off=shadow,ao,sky');
  assert.equal(flagString(multi), 'shadow,ao,sky');
  assert.deepEqual(parseOff('?off=' + flagString(multi)), multi);
});
