import assert from "node:assert/strict";
import {test} from "node:test";
import {registerHooks} from "node:module";
registerHooks({resolve(name,context,next) {
 if(name==="three")return {url:new URL("../vendor/three/build/three.module.min.js",import.meta.url).href,shortCircuit:true};
 return next(name,context);
}});
const {ROAD_RELIEF_PRESETS,roadSurfaceReliefMaterial}=await import("../previews/shibuya-scramble/surfaces/road_surface_relief_material.js");

test("ground layers use registry material values and share one runtime switch",()=>{
 const registry=new Uint8Array(1024*4);
 registry[32*4]=153;
 registry[32*4+1]=26;
 const strength={value:1};
 const material=roadSurfaceReliefMaterial(registry,"asphalt",0x3c444b,strength);
 assert.equal(material.roughness,153/255);
 assert.equal(material.metalness,26/255);
 assert.equal(material.displacementMap,null);
 assert.equal(material.bumpMap,null);
 assert.deepEqual(Object.values(ROAD_RELIEF_PRESETS).map(s=>s.slot),[32,35,34]);
 assert.ok(ROAD_RELIEF_PRESETS.granite.height>ROAD_RELIEF_PRESETS.asphalt.height);
 assert.ok(ROAD_RELIEF_PRESETS.asphalt.height>ROAD_RELIEF_PRESETS.paint.height);
 const shader={uniforms:{},vertexShader:"#include <common>\n#include <begin_vertex>",
   fragmentShader:"#include <common>\n#include <color_fragment>\n#include <normal_fragment_maps>"};
 material.onBeforeCompile(shader);
 assert.equal(shader.uniforms.uRoadRelief,strength);
 assert.ok(shader.vertexShader.includes("vRoadXZ=(modelMatrix*vec4(position,1.)).xz"));
 assert.ok(!shader.vertexShader.includes("transformed.y"));
});
