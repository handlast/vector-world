import assert from 'node:assert/strict';
import {registerHooks} from 'node:module';
import test from 'node:test';

const three = new URL('../vendor/three/build/three.module.min.js', import.meta.url);
registerHooks({resolve(specifier, context, next) {
  return next(specifier === 'three' ? three.href : specifier, context);
}});
const T = await import('three');
const {makeVoxelActor, VOXEL_ACTOR_PRESETS} = await import('./index.js');
const profiles = {
  gojo_satoru: [1.90, 0, 7, 'Forearm_R'],
  ryomen_sukuna: [1.87, 0, 7, 'Forearm_L'],
  mahoraga: [3.80, 0, null, 'AdaptationWheel'],
  merged_beast_agito: [2.46, 0, null, 'Forearm_R'],
  yuta_okkotsu: [1.80, 0, 6, 'Forearm_R'],
  rika: [2.85, .18, null, 'Jaw'],
};
const close = (a, b, e = 1e-5) => assert.ok(Math.abs(a - b) <= e, `${a} ~= ${b}`);
const ownedBy = (mesh, bone) => mesh.skeleton.bones[mesh.geometry.attributes.skinIndex.getX(0)] === bone;

for (const [name, [height, clearance, heads, mover]] of Object.entries(profiles)) {
  test(name + ': scale, joint hierarchy, sockets and rigid skin deformation', () => {
    const group = makeVoxelActor(name);
    assert.ok(group.isGroup);
    assert.equal(group.userData.voxelPreset, name);
    assert.ok(group.getObjectByName('Stature').isBone);
    for (const [socket, joint] of [['Socket_Cast_L','Hand_L'], ['Socket_Cast_R','Hand_R'], ['Socket_Head','Head']]) {
      assert.equal(group.getObjectByName(socket).parent.name, joint);
    }
    const profile = group.userData.characterProfile;
    assert.equal(profile.height, height);
    assert.equal(profile.clearance, clearance);
    if (heads === null) assert.equal(profile.heads, null);
    else close(profile.heads, heads, .15);

    group.updateMatrixWorld(true);
    const meshes = group.children.filter(child => child.isSkinnedMesh);
    assert.ok(meshes.length > 10);
    const bounds = new T.Box3();
    const vertex = new T.Vector3();
    for (const mesh of meshes) {
      const {position, skinIndex, skinWeight} = mesh.geometry.attributes;
      const boneId = skinIndex.getX(0);
      assert.ok(mesh.skeleton.bones[boneId].isBone);
      for (let i = 0; i < position.count; ++i) {
        assert.ok(skinIndex.getX(i) === boneId && skinWeight.getX(i) === 1 &&
          skinWeight.getY(i) === 0 && skinWeight.getZ(i) === 0 && skinWeight.getW(i) === 0);
      }
      let joint = mesh.skeleton.bones[boneId], exclude = false;
      for (;joint; joint = joint.parent) exclude ||= profile.heightExclusions.includes(joint.name);
      if (!exclude) bounds.union(new T.Box3().setFromObject(mesh, true));
    }
    close(bounds.max.y - bounds.min.y, height);
    close(bounds.min.y, clearance);
    const bone = group.getObjectByName(mover);
    assert.ok(bone.isBone);
    const attached = meshes.find(mesh => ownedBy(mesh, bone));
    const unaffected = meshes.find(mesh => ownedBy(mesh, group.getObjectByName('Torso')));
    assert.ok(attached && unaffected);
    if (name === 'mahoraga') {
      const wheel = new T.Box3().setFromObject(attached, true).getSize(vertex);
      assert.ok(wheel.y < .3 * Math.min(wheel.x, wheel.z), 'wheel lies flat');
    }
    const p = attached.getVertexPosition(0, new T.Vector3());
    const q = attached.getVertexPosition(1, new T.Vector3());
    const rest = unaffected.getVertexPosition(0, new T.Vector3());
    bone.rotateX(.7);
    group.updateMatrixWorld(true);
    const moved = attached.getVertexPosition(0, new T.Vector3());
    assert.ok(moved.distanceTo(p) > .005);
    close(moved.distanceTo(attached.getVertexPosition(1, vertex)), p.distanceTo(q));
    close(unaffected.getVertexPosition(0, vertex).distanceTo(rest), 0);
  });
}
test('exact roster with canonical names and Rika aliases; unknown actors use no voxel rig', () => {
  assert.deepEqual(VOXEL_ACTOR_PRESETS, Object.keys(profiles));
  assert.equal(makeVoxelActor('merlin'), null);
  const rika = makeVoxelActor('orimoto_rika'), rikaAgain = makeVoxelActor('rika_orimoto');
  assert.equal(rika.userData.voxelPreset, 'rika');
  assert.equal(rikaAgain.userData.voxelPreset, 'rika');
  assert.notEqual(rika.getObjectByName('Jaw'), rikaAgain.getObjectByName('Jaw'));
});
