import test from 'node:test';
import assert from 'node:assert/strict';
import { registerHooks } from 'node:module';

const cityDir = new URL('../tw-buildings/city/', import.meta.url);

registerHooks({
  resolve(s, c, next) {
    return s === 'three'
      ? { url: new URL('../vendor/three/build/three.module.min.js', import.meta.url).href, shortCircuit: true }
      : next(s, c);
  },
});

const THREE = await import('three');
const { FEATURES, FEATURE_KEYS, parseOff, flagString, parseDistrictParams } = await import(new URL('flags.mjs', cityDir));
const { CITY_ROLE_SEM, urbanAlbedoFor, isEmissiveRole } = await import(new URL('palette.mjs', cityDir));
const { ARCHETYPES, MAX_BUILDINGS, planDistrict } = await import(new URL('district.mjs', cityDir));
const { generateBuilding } = await import(new URL('grammar.mjs', cityDir));
const { buildStreetscape } = await import(new URL('streetscape.mjs', cityDir));
const { bakeSector } = await import(new URL('bake.mjs', cityDir));
const { bakeDistrictSunDepth, bakeDistrictAO, bakeUrbanLightField, selectLocalLights, MAX_CITY_LOCAL_LIGHTS } = await import(new URL('volumes.mjs', cityDir));
const { createCity } = await import(new URL('render.mjs', cityDir));

const SEEDS = [11, 23, 47];

test('district plan produces 30 contiguous non-overlapping lots with nested 1/10/30 slices and all 5 archetypes', () => {
  assert.equal(MAX_BUILDINGS, 30);
  for (const seed of SEEDS) {
    const d1 = planDistrict(seed, 1);
    const d10 = planDistrict(seed, 10);
    const d30 = planDistrict(seed, 30);

    assert.equal(d1.lots.length, 1);
    assert.equal(d10.lots.length, 10);
    assert.equal(d30.lots.length, 30);

    // Strictly nested ordering for same-camera 1 / 10 / 30 comparisons
    assert.equal(d1.lots[0].id, d10.lots[0].id);
    for (let i = 0; i < 10; i++) {
      assert.equal(d10.lots[i].id, d30.lots[i].id);
    }

    // All 5 archetypes present in both 10-building and 30-building districts
    for (const arch of ARCHETYPES) {
      assert.ok(d10.archetypeCounts[arch] >= 1, `seed ${seed} count=10 missing archetype ${arch}`);
      assert.ok(d30.archetypeCounts[arch] >= 2, `seed ${seed} count=30 has too few ${arch}: ${d30.archetypeCounts[arch]}`);
    }

    // Zero overlapping building footprints across all 30 lots
    for (let i = 0; i < d30.lots.length; i++) {
      const a = d30.lots[i];
      for (let j = i + 1; j < d30.lots.length; j++) {
        const b = d30.lots[j];
        const overlapX = a.x0 < b.x1 - 0.05 && a.x1 > b.x0 + 0.05;
        const overlapZ = a.z0 < b.z1 - 0.05 && a.z1 > b.z0 + 0.05;
        assert.equal(overlapX && overlapZ, false, `seed ${seed} lots ${a.id} and ${b.id} overlap`);
      }
    }
  }
});

test('unified parametric grammar builds real vector members across all 5 archetypes and 3 seeds', () => {
  for (const seed of SEEDS) {
    const d = planDistrict(seed, 30);
    const seenBalcony = { mansion: 0 };
    const seenSign = { shopfront: 0, department: 0 };
    const seenBeacon = { total: 0 };

    for (const lot of d.lots) {
      const b = generateBuilding(lot, seed);
      assert.ok(b.parts.length >= 40, `${lot.id} (${lot.archetype}) has too few real vector parts: ${b.parts.length}`);
      assert.ok(b.occluders.length >= 1, `${lot.id} missing massing occluder`);

      const roles = new Set(b.parts.map(p => p.role));
      assert.ok(roles.has('glass') || roles.has('storefront'), `${lot.id} missing real recessed glazing`);
      assert.ok(roles.has('roof'), `${lot.id} missing roof deck`);
      assert.ok(b.parts.some(p => p.id.includes('/roof/penthouse')), `${lot.id} missing rooftop penthouse`);
      assert.ok(b.parts.some(p => p.id.includes('/canopy')), `${lot.id} missing ground entrance canopy`);

      if (lot.archetype === 'mansion') {
        assert.ok(b.parts.some(p => p.id.includes('/balSlab')), `${lot.id} mansion missing real 3D balcony slab`);
        assert.ok(b.parts.some(p => p.id.includes('/balRail')), `${lot.id} mansion missing real 3D balcony rail`);
        seenBalcony.mansion++;
      }
      if (lot.archetype === 'shopfront' || lot.archetype === 'department') {
        assert.ok(roles.has('sign'), `${lot.id} ${lot.archetype} missing real 3D signage`);
        seenSign[lot.archetype]++;
      }
      if (b.instances.beacons.length > 0) seenBeacon.total++;

      // Every role maps cleanly & non-emissive albedos stay within calibrated physical linear ceiling
      for (const p of b.parts) {
        assert.ok(Object.hasOwn(CITY_ROLE_SEM, p.role), `unmapped role ${p.role} in ${p.id}`);
        const alb = urbanAlbedoFor(p.role, p.color);
        const ceiling = isEmissiveRole(p.role) ? 0.98 : 0.75;
        for (const ch of alb) {
          assert.ok(Number.isFinite(ch) && ch > 0 && ch <= ceiling, `albedo ${ch} out of bounds for ${p.role}`);
        }
      }
    }

    assert.ok(seenBalcony.mansion >= 2, `seed ${seed} expected >=2 mansions with balconies`);
    assert.ok(seenSign.shopfront >= 2, `seed ${seed} expected >=2 shopfronts with signs`);
    assert.ok(seenSign.department >= 1, `seed ${seed} expected >=1 department with signs`);
    assert.ok(seenBeacon.total >= 2, `seed ${seed} expected >=2 tall towers with rooftop aviation beacons`);
  }
});

test('streetscape generates unified roads, sidewalks, crosswalks, streetlights, trees, vehicles, and facilities', () => {
  const d = planDistrict(11, 30);
  const st = buildStreetscape(d, 11);
  const roles = new Set(st.parts.map(p => p.role));
  assert.ok(roles.has('asphalt'), 'missing road asphalt');
  assert.ok(roles.has('sidewalk'), 'missing raised sidewalks');
  assert.ok(roles.has('curb'), 'missing curbs');
  assert.ok(roles.has('paint'), 'missing crosswalks / lane markings');
  assert.ok(roles.has('tactile'), 'missing Tokyo yellow tactile paving blocks');

  assert.ok(st.instances.streetlights.length >= 16, 'expected >=16 streetlights');
  assert.equal(st.instances.signals.length, 4, 'expected 4 intersection traffic signals');
  assert.ok(st.instances.trees.length >= 12, 'expected >=12 street trees');
  assert.ok(st.instances.treeCanopies.length >= 48, 'expected stylized street tree canopies');
  assert.ok(st.instances.vehicles.length >= 8, 'expected >=8 vehicles/taxis');
  assert.ok(st.instances.vending.length >= 4, 'expected >=4 Tokyo vending machines');
  assert.ok(st.instances.bollards.length >= 16, 'expected >=16 corner bollards');
  assert.ok(st.emitters.length >= 24, 'expected street semantic emitters');
});

test('determinism across same seed and controlled variation across seeds 11, 23, 47', () => {
  const a1 = createCity({ seed: 11, count: 30, on: parseOff(''), presetKey: 'night' });
  const a2 = createCity({ seed: 11, count: 30, on: parseOff(''), presetKey: 'night' });
  const b = createCity({ seed: 23, count: 30, on: parseOff(''), presetKey: 'night' });
  const c = createCity({ seed: 47, count: 30, on: parseOff(''), presetKey: 'night' });

  const infoA1 = a1.info(), infoA2 = a2.info(), infoB = b.info(), infoC = c.info();
  assert.deepEqual(infoA1.archetypeCounts, infoA2.archetypeCounts);
  assert.deepEqual(infoA1.tris, infoA2.tris);
  assert.equal(infoA1.buildingsParts, infoA2.buildingsParts);

  const posA1 = a1.blockBatches[0].baked.geometry.getAttribute('position').array;
  const posA2 = a2.blockBatches[0].baked.geometry.getAttribute('position').array;
  assert.equal(Buffer.from(posA1.buffer).equals(Buffer.from(posA2.buffer)), true, 'same seed must be byte-identical');

  assert.notEqual(infoA1.buildingsParts, infoB.buildingsParts, 'seed 23 should vary building parts');
  assert.notEqual(infoB.buildingsParts, infoC.buildingsParts, 'seed 47 should vary building parts');

  for (const x of [a1, a2, b, c]) x.dispose();
});

test('LOD/detail toggle updates only index buffer drawRange without re-uploading vertices', () => {
  const d = planDistrict(11, 10);
  const parts = d.lots.flatMap(l => generateBuilding(l, 11).parts);
  const sector = bakeSector(parts, { owner: 'test-sector' });

  const posAttr = sector.geometry.getAttribute('position');
  const v0 = posAttr.version;
  const fullTris = sector.tris({ macro: true, detail: true });
  const macroTris = sector.tris({ macro: true, detail: false });
  assert.ok(fullTris > macroTris, 'expected detail triangles beyond macro');

  sector.apply({ macro: true, detail: false });
  assert.equal(sector.geometry.drawRange.count, macroTris * 3);
  assert.equal(posAttr.version, v0, 'vertex attribute must never be re-uploaded on LOD toggle');

  sector.apply({ macro: true, detail: true });
  assert.equal(sector.geometry.drawRange.count, fullTris * 3);
  assert.equal(posAttr.version, v0);
  sector.geometry.dispose();
});

test('district volume bakes (shadow, coarse 3D AO, 2D urban light field) are fast, finite, and bounded', () => {
  const d = planDistrict(11, 30);
  const buildings = d.lots.map(l => generateBuilding(l, 11));
  const street = buildStreetscape(d, 11);
  const occluders = buildings.flatMap(b => b.occluders);
  const emitters = [...street.emitters, ...buildings.flatMap(b => b.emitters)];

  const sh = bakeDistrictSunDepth(occluders, [0.42, 0.74, 0.52], 512);
  assert.equal(sh.tex.image.data.length, 512 * 512);
  let nzSh = 0;
  for (let i = 0; i < sh.tex.image.data.length; i++) {
    const v = sh.tex.image.data[i];
    assert.ok(Number.isFinite(v) && v >= 0 && v <= 1);
    if (v > 0) nzSh++;
  }
  assert.ok(nzSh > 1000, 'expected rasterized building shadows');

  const ao = bakeDistrictAO(occluders, d.bounds, 1.6);
  assert.ok(ao.dim[0] <= 96 && ao.dim[1] <= 44 && ao.dim[2] <= 96, 'AO grid must stay bounded for city scale');
  assert.ok(ao.bytes < 600_000, `AO bytes should stay compact (<600 KB), got ${ao.bytes}`);

  const lf = bakeUrbanLightField(emitters, d.bounds, 128);
  assert.equal(lf.tex.image.data.length, 128 * 128 * 4);
  let maxLum = 0;
  for (let i = 0; i < lf.tex.image.data.length; i++) {
    const v = lf.tex.image.data[i];
    assert.ok(Number.isFinite(v) && v >= 0 && v <= 2.61);
    if (v > maxLum) maxLum = v;
  }
  assert.ok(maxLum > 0.25, 'expected non-zero urban night light field');

  const local = selectLocalLights(emitters);
  assert.ok(local.length > 0 && local.length <= MAX_CITY_LOCAL_LIGHTS);

  sh.tex.dispose();
  ao.tex.dispose();
  lf.tex.dispose();
});

test('feature flags parseOff and flagString round-trip for every FEATURES key', () => {
  assert.deepEqual(FEATURES.map(f => f[0]), FEATURE_KEYS);
  const allOn = parseOff('');
  for (const k of FEATURE_KEYS) assert.equal(allOn[k], true);
  assert.equal(flagString(allOn), '');

  for (const k of FEATURE_KEYS) {
    const parsed = parseOff(`?off=${k}`);
    assert.equal(parsed[k], false);
    assert.equal(flagString(parsed), k);
  }
  const multi = parseOff('?off=shadow,ao,lights,props');
  assert.equal(flagString(multi), 'shadow,ao,lights,props');
});

test('city entry defaults missing, empty and invalid query parameters without treating an explicit zero as missing', () => {
  for (const [query, count, seed] of [
    ['',30,11], ['?count=&seed=',30,11], ['?count=%20&seed=%20',30,11],
    ['?count=NaN&seed=3.8',30,11], ['?count=Infinity&seed=9007199254740992',30,11],
    ['?count=0&seed=0',1,0], ['?count=10&seed=-47',10,-47], ['?count=30&seed=11',30,11],
    ['?count=300&seed=23',30,23], ['?count=9.8',10,11],
  ]) assert.deepEqual(parseDistrictParams(new URLSearchParams(query)), { count, seed }, query);
});

test('varying display count never replaces an existing facade, roof or building', () => {
  for (const seed of [0, 11, 23, 47]) {
    const full = planDistrict(seed, 30);
    const hero = generateBuilding(full.lots[0], seed);
    for (let count = 1; count <= 30; count++) {
      const subset = planDistrict(seed, count);
      assert.deepEqual(subset.lots, full.lots.slice(0, count), 'district lot prefix ' + seed + ':' + count);
      if ([1, 5, 10].includes(count)) assert.deepEqual(generateBuilding(subset.lots[0], seed).parts, hero.parts);
    }
  }
});

test('a real ray at the intersection does not pick hidden street geometry', () => {
  const on = parseOff(''), c = createCity({seed: 11, count: 1, on, presetKey: 'night'});
  const ray = new THREE.Raycaster(new THREE.Vector3(0, 5, 0), new THREE.Vector3(0, -1, 0));
  try {
    c.group.updateMatrixWorld(true);
    assert.equal(c.pickMember(ray), 'street/asphalt/base');
    c.setFlags({...on, street: false});
    assert.equal(c.pickMember(ray), null);
    c.setFlags(on);
    assert.equal(c.pickMember(ray), 'street/asphalt/base');
  } finally { c.dispose(); }
});

test('city shaders preserve baked source attributes and block cobblestone/lava-noise/shadow-speckle regressions', async () => {
  const { CITY_VS, CITY_FS } = await import(new URL('shaders.mjs', cityDir));
  assert.match(CITY_VS, /attribute vec3 aCol;attribute vec2 aUv;attribute vec4 aSem;/);
  assert.doesNotMatch(CITY_FS, /vn\(vec2\(uv\.x\*3\.6\+seed\*19\./, 'signage must not regress to low-freq value-noise clouds');
  assert.doesNotMatch(CITY_FS, /\.86\+\.26\*rnd/, 'cladding must not regress to high-variance Minecraft tile jitter');
  assert.doesNotMatch(CITY_FS, /v\+=step\(d,uv\.z\+bias\)/, 'sunShadow must use smooth PCF instead of binary step speckle');
  assert.doesNotMatch(CITY_FS, /fract\(wp\.y\/floorH\)/, 'glass parallax must not wrap floor slabs across mid-pane');
  assert.match(CITY_FS, /float soffit=smoothstep\(/, 'volAO must preserve architectural soffit contact occlusion');
});

