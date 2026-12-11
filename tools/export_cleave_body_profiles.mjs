// Regenerate server-side bind-space combat part bounds from the same voxel asset
// factory used by the browser. Usage: node tools/export_cleave_body_profiles.mjs
import {registerHooks} from "node:module";
import {writeFileSync} from "node:fs";
registerHooks({resolve(name,ctx,next){
  if(name==="three")return {url:new URL("../web/vendor/three/build/three.module.min.js",import.meta.url).href,shortCircuit:true};
  return next(name,ctx);
}});
const {makeVoxelActor,VOXEL_ACTOR_PRESETS}=await import("../web/voxel_models/index.js");
const parts={};
for (const preset of VOXEL_ACTOR_PRESETS) {
  const model=makeVoxelActor(preset);
  const rows={};
  model.traverse(node=>{
    if(!node.isSkinnedMesh) return;
    const index=node.geometry.getAttribute("skinIndex")?.getX(0);
    const part=node.skeleton.bones[index]?.name;
    if (!part || /wheel|weapon|sword|sleeve|accessory/i.test(part)) return;
    node.geometry.computeBoundingBox();
    const b=node.geometry.boundingBox;
    const numbers=[...b.min.toArray(),...b.max.toArray()].map(v=>Number(v.toFixed(5)));
    rows[part]=numbers;
  });
  parts[preset]=rows;
}
const json = "{\n" + Object.entries(parts).map(([name,p]) =>
  "  " + JSON.stringify(name) + ": {\n" + Object.entries(p).map(([part,b]) =>
    "    " + JSON.stringify(part) + ": [" + b.join(", ") + "]").join(",\n")
  + "\n  }").join(",\n") + "\n}\n";
writeFileSync(new URL("../engine/data/cleave_voxel_body_bounds.json",import.meta.url),json);
