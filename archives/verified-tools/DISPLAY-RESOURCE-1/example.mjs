import assert from 'node:assert/strict';
import {resolve} from 'node:path';
import {Mesh,MeshBasicMaterial,DataTexture,Box3} from 'three';
const {createPreview,plannedRecipe} = await import(resolve('research/preview/preview.mjs'));
const {createDisplayResources,captureRendererInfo} = await import(resolve('research/preview/display_resource.mjs'));

const preview = createPreview(), display = createDisplayResources();
const texture = new DataTexture(new Uint8Array([255,255,255,255]),1,1);
const material = new MeshBasicMaterial({map:texture});
const events = [];
const watch = (obj,name)=>obj.addEventListener('dispose',()=>events.push(name));
watch(material,'material');
watch(texture,'texture');
function load(seed) {
  const {bridge,recipe} = preview.load(plannedRecipe(seed).json);
  const result = display.swap({bridge,id:recipe.lotId,material});
  assert.ok(result.ok);
  watch(display.getActive().sector.geometry,seed);
  return result;
}
const a = load(11);
const model = display.acquireReader(a.id), bounds = display.acquireReader(a.id);
const mesh = new Mesh(model.read().sector.geometry,model.read().sector.material);
const b = load(17);
assert.notEqual(a.vertexCount,b.vertexCount);
assert.equal(mesh.geometry,bounds.read().sector.geometry);
model.release();
assert.equal(model.read(),null);
const box = new Box3().setFromBufferAttribute(bounds.read().sector.geometry.attributes.position);
assert.equal(box.isEmpty(),false);
assert.deepEqual(events,[]);
bounds.release();
assert.deepEqual(events,[11]);
preview.dispose();
display.dispose();
assert.deepEqual(events,[11,17,'material','texture']);
console.log(JSON.stringify({vertices:[a.vertexCount,b.vertexCount],oldMin:box.min.toArray(),
  disposed:events,renderer:captureRendererInfo(null).status}));
