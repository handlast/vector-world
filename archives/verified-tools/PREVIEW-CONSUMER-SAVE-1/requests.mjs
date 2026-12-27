// Offline data only. No renderer, files or pixels supplied to the receipt validator.
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';
import {writeFileSync,readFileSync,mkdtempSync} from 'node:fs';
import {tmpdir} from 'node:os';
const {createPreview,plannedRecipe,saveRecipe} =
  await import(pathToFileURL(resolve('research/preview/preview.mjs')));
const session=createPreview(), dir=mkdtempSync(resolve(tmpdir(),'pcs-save-'));
const requests=[];
for (const seed of [11,17,23]) {
  const a=plannedRecipe(seed);
  const b=saveRecipe({...a.recipe,paletteOverride:{glass:0xffffff}});
  const path=resolve(dir,seed+'.json');
  writeFileSync(path,a.json);
  for (const stage of ['A1','B','A2']) {
    const {bridge,recipe}=session.load(stage==='B'?b.json:readFileSync(path,'utf8'));
    const id=recipe.lotId;
    const request=session.requestCapture(stage);
    assert.deepEqual(request.displayHashes,bridge.readBuffers(id).hashes);
    assert.equal(request.status,'WAIT_INPUT');
    requests.push(request);
  }
  assert.deepEqual(requests.at(-1).displayHashes,requests.at(-3).displayHashes);
  assert.notEqual(requests.at(-1).objectRev,requests.at(-3).objectRev);
  assert.notEqual(requests.at(-1).displayHashes.color,requests.at(-2).displayHashes.color);
}
session.dispose();
console.log(JSON.stringify(requests,null,2));
