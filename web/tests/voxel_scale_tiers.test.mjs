import assert from 'node:assert/strict';
import {test} from 'node:test';
import {registerHooks} from 'node:module';
import {tierSize, nearestTier, pickSteppedSize, VOXEL_SCALE_TIERS} from '../voxel_scale_tiers.js';

registerHooks({resolve(name, context, next) {
  if (name === 'three') return {
    url: new URL('../vendor/three/build/three.module.min.js', import.meta.url).href,
    shortCircuit: true,
  };
  return next(name, context);
}});
const {MicroVoxelPool} = await import('../micro_voxel_pool.js');

test('tier sizes, fractional indices and geometric midpoints match the backend', () => {
  assert.equal(VOXEL_SCALE_TIERS.length, 8);
  for (let i = 0; i < 8; i++) {
    assert.equal(tierSize(i), 0.02 * 2 ** i);
    assert.equal(nearestTier(tierSize(i)), i);
    assert.equal(tierSize(i + .9), tierSize(i));
    assert.equal(pickSteppedSize(i / 8, 0, 7), tierSize(i));
  }
  assert.equal(nearestTier(.02 * Math.SQRT2), 1);
  assert.equal(pickSteppedSize(1, 0, 7), 2.56);
  assert.equal(pickSteppedSize(0, NaN, 4), .02);
  assert.equal(pickSteppedSize(0), .04);
  assert.equal(pickSteppedSize(1), .32);
});

test('single-tier bursts keep exact edges and rotated boxes above ground', () => {
  const pool = new MicroVoxelPool(8);
  for (let i = 0; i < 8; i++) {
    pool.emitTieredBurst(2, 0, 5, 0xff5500, {minTier: i, maxTier: i, count: 1});
    for (const edge of pool.baseScale.subarray(i*3, i*3+3)) {
      assert.equal(edge, Math.fround(tierSize(i)));
    }
  }
  pool.vel.fill(0);
  pool.update(.01);
  assert.equal(pool.mesh.count, 8);
  const m = pool.mesh.instanceMatrix.array;
  for (let j = 0; j < m.length; j += 16) {
    const halfHeight = (Math.abs(m[j+1]) + Math.abs(m[j+5]) + Math.abs(m[j+9])) / 2;
    assert.ok(m[j+13] - halfHeight >= .08 - 1e-6);
  }
  assert.equal(pool.emitTieredBurst(0, 0, 0, 0xffffff, {count: 500}), 8);
  assert.equal(pool.activeCount, 8);
});
