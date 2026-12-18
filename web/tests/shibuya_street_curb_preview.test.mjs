import assert from "node:assert/strict";
import {test} from "node:test";
import {readFileSync} from "node:fs";
import {registerHooks} from "node:module";
registerHooks({resolve(name,context,next){
 if(name==="three")return {url:new URL("../vendor/three/build/three.module.min.js",import.meta.url).href,shortCircuit:true};
 return next(name,context);
}});
const THREE=await import("three");
const {createStreetCurbPreviewMesh}=await import("../previews/shibuya-scramble/surfaces/street_curb_preview_mesh.js");
const data=JSON.parse(readFileSync(new URL("../previews/shibuya-scramble/street_curb_preview_geometry.json",import.meta.url)));
test("render-only curb and ramp layer retains ten flat mouths and explicit design heights",()=>{
 assert.equal(data.curb_count,25);
 assert.equal(data.source_observed_heights,0);
 assert.equal(data.pending_count,6);
 assert.equal(new Set(data.crosswalk_endpoints).size,10);
 const y=data.ramp_vertices.filter((_,i)=>i%3===1);
 assert.ok(y.some(v=>v===0) && y.some(v=>v>.05));
 assert.ok(y.every(v=>v>=0 && v<=data.design_height_m));
 const material=new THREE.MeshBasicMaterial();
 const group=createStreetCurbPreviewMesh(data,material,material);
 assert.equal(group.children.length,3);
 assert.throws(()=>createStreetCurbPreviewMesh({...data,ramp_vertices:[0,0,0]},material,material),/Invalid curb/);
});
