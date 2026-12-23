import * as THREE from "three";
import { NightLightField, NIGHT_LIGHT_FIELD_GLSL, crossingSpillSources } from "./night_light_field.js";

const sampleGLSL = NIGHT_LIGHT_FIELD_GLSL + `
 vec3 nightBounce(vec3 lit, vec3 base, vec3 p, vec3 n) {
   vec3 f=sampleNightLightField(p,n,0.);
   // Reflected light follows the receiver, not the sky/actors or a screen-space filter.
   return lit+f*(.045+.95*clamp(base,0.,1.))*clamp(1.-max(max(lit.r,lit.g),lit.b),0.,1.);
 }
`;
export async function loadWardNightLight() {
  const response=await fetch(new URL("./previews/shibuya-scramble/scramble_source_layout.json",import.meta.url));
  if(!response.ok) throw new Error("No crossing layout");
  const layout=await response.json();
  return createWardNightLight(layout);
}
export function createWardNightLight(layout) {
  const field=new NightLightField({enabled:true,layout,emitters:crossingSpillSources(layout),strength:.85});
  const size=2*field.tileCells;
  const tex=new THREE.DataTexture(null,size,size,THREE.RGBAFormat,THREE.UnsignedByteType);
  tex.colorSpace=THREE.NoColorSpace;
  tex.minFilter=tex.magFilter=THREE.LinearFilter; tex.generateMipmaps=false;
  const uniforms={
    uNightLightTex:{value:tex},uNightLightOriginSize:{value:new THREE.Vector4()},
    uNightLightFocus:{value:new THREE.Vector3(0,0,field.reach)},
    uNightLightParams:{value:new THREE.Vector4(field.strength,field.heightFalloff,field.maxIntensity,field.interiorSuppression)}
  };
  const seen=new WeakSet();
  let active=false;
  // Avoid touching program hooks on any actor, HUD, skills, outlines or shared renderer globals.
  function bindPrimitive(m) {
    if(seen.has(m)) return; seen.add(m); Object.assign(m.uniforms,uniforms);
    m.defines={...m.defines,WARD_NIGHT_BOUNCE:1};
    m.fragmentShader=sampleGLSL+m.fragmentShader; m.needsUpdate=true;
  }
  function bindStandard(m) {
    if(seen.has(m) || (!m.isMeshBasicMaterial && !m.isMeshStandardMaterial)) return;
    seen.add(m);
    const previous=m.onBeforeCompile;
    const cacheKey=m.customProgramCacheKey.bind(m);
    // THREE default key reads this.onBeforeCompile; snapshot original when not overridden.
    const stock=m.customProgramCacheKey===THREE.Material.prototype.customProgramCacheKey ? cacheKey() : null;
    m.onBeforeCompile=function(shader,renderer) {
      previous.call(this,shader,renderer);
      Object.assign(shader.uniforms,uniforms);
      shader.vertexShader="varying vec3 vWardLightP,vWardLightN;\n"+shader.vertexShader
        .replace("#include <project_vertex>","#include <project_vertex>\nvec4 wardP=vec4(transformed,1.); vec3 wardN=normal;\n#ifdef USE_INSTANCING\nwardP=instanceMatrix*wardP; wardN=mat3(instanceMatrix)*wardN;\n#endif\nvWardLightP=(modelMatrix*wardP).xyz; vWardLightN=mat3(modelMatrix)*wardN;");
      shader.fragmentShader="varying vec3 vWardLightP,vWardLightN;\n"+sampleGLSL+shader.fragmentShader.replace(
        "#include <opaque_fragment>","outgoingLight=nightBounce(outgoingLight,diffuseColor.rgb,vWardLightP,normalize(vWardLightN));\n#include <opaque_fragment>");
    };
    m.customProgramCacheKey=()=>(stock??cacheKey())+"|ward-night-bounce-v1";
    m.needsUpdate=true;
  }
  function bindGroup(root) {
    root?.traverse(o=>{if(o.isMesh) for(const m of Array.isArray(o.material)?o.material:[o.material]) bindStandard(m);});
  }
  return {field,bindPrimitive,bindStandard,bindGroup,
    update(x,z,use=true){
      active=use;
      if(use){
        if (field.updateFocus(x,z)) {tex.image.data=field.windowData; tex.needsUpdate=true;}
        uniforms.uNightLightFocus.value.set(x,z,field.reach);
      }
      uniforms.uNightLightOriginSize.value.set(field.windowOriginX,field.windowOriginZ,field.windowGridSize*field.cellSize,Number(use&&field.windowGridSize>0));
    },
    setStrength(n){uniforms.uNightLightParams.value.x=n?field.strength:0;},
    describe(){return {active,provenance:"inferred_non_survey",sources:field.renderSources.length,
      cpuFieldBytes:field.stats.memoryBytes,textureBytes:field.windowData?.byteLength??0,uploads:field.stats.windowBlits,
      updates:field.stats.tileBuilds,textureVersion:tex.version,reach:field.reach};},
    dispose(){tex.dispose();field.setEnabled(false);}
  };
}
