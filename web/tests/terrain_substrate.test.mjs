import assert from "node:assert/strict";
import { registerHooks } from "node:module";
import test from "node:test";
registerHooks({
  resolve(name, context, next) {
    return name === "three"
      ? {url: new URL("../vendor/three/build/three.module.min.js", import.meta.url).href, shortCircuit: true}
      : next(name, context);
  },
});
const T = await import("three");
const { TerrainSubstrate } = await import("../arena/terrain_substrate.js");

test("exposed earth draws only supplied terrain surfaces and retires old caps", () => {
  const substrate = new TerrainSubstrate(new T.Scene());
  const values = [-.018, -.018, -.018, -.018];
  substrate.apply({add:[[5,0,0,1,1,values],[6,2,0,1,1,values]],remove:[]});
  assert.equal(substrate.count,2);
  assert.equal(substrate.root.children.length,1); // Shared geometry for nearby faces.
  const old = substrate.root.children[0].geometry;
  assert.ok(old.attributes.normal.getY(0)> .999); // Seen from above.
  substrate.apply(undefined);
  assert.equal(substrate.root.children[0].geometry,old);
  let disposed = false;
  old.addEventListener("dispose",()=>disposed=true);
  substrate.apply({remove:[5], add:[[5,0,0,1,1,[-2.018,-2.018,-2.018,-2.018]]]});
  assert.ok(disposed);
  const mesh = substrate.root.children[0];
  assert.equal(mesh.geometry.attributes.position.count,8);
  assert.ok(mesh.geometry.boundingSphere.radius > 1);
  assert.equal(mesh.geometry.attributes.position.getY(4).toFixed(3),"-2.018");
  substrate.clear();
  assert.equal(substrate.count,0);
  assert.equal(substrate.root.children.length,0);
});

test("authoritative full snapshots remove lost caps, replace geometry and can clear to empty", () => {
  const substrate = new TerrainSubstrate(new T.Scene());
  const flat = [-.018, -.018, -.018, -.018];
  const changed = [-2.018, -2.018, -2.018, -2.018];
  const a = [5,0,0,1,1,flat], b = [6,26,0,1,1,flat], c = [7,52,0,1,1,flat];
  substrate.apply({full:true,add:[a,b,c],remove:[]});
  const oldMeshes = [...substrate.root.children];
  assert.equal(substrate.count,3);
  const nextB = [6,26,0,1,1,changed];
  // The remove of ID 5 was missed; the later normal delta changes ID 6.
  substrate.apply({add:[nextB],remove:[]});
  assert.equal(substrate.count,3); // unaffected IDs survive the delta
  let disposals=0;
  for (const m of substrate.root.children) m.geometry.addEventListener("dispose",()=>disposals++);
  substrate.apply({full:true,add:[nextB,c],remove:[]});
  assert.equal(disposals,3);
  assert.equal(substrate.count,2);
  assert.ok(!substrate.root.children.some(m=>oldMeshes.includes(m)));
  const fresh = new TerrainSubstrate(new T.Scene());
  fresh.apply({full:true,add:[nextB,c],remove:[]});
  const meshBytes = s => s.root.children.map(m=>[
    ...m.geometry.attributes.position.array,...m.geometry.index.array,
  ]);
  assert.deepEqual(meshBytes(substrate),meshBytes(fresh));
  // Test retained ID identity through the actual receiver's incremental removal.
  substrate.apply({remove:[6],add:[]});
  assert.equal(substrate.count,1);
  fresh.apply({remove:[6],add:[]});
  assert.deepEqual(meshBytes(substrate),meshBytes(fresh));
  substrate.apply({full:true,add:[],remove:[]});
  assert.equal(substrate.count,0);
  assert.equal(substrate.root.children.length,0);
});
