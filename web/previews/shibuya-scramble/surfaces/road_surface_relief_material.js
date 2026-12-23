import * as THREE from "three";

// Shader-only height fields. The 1024 registry still supplies the surface PBR.
export const ROAD_RELIEF_PRESETS=Object.freeze({
  asphalt: Object.freeze({slot:32,kind:0,height:.014}),
  granite: Object.freeze({slot:35,kind:1,height:.022}),
  paint: Object.freeze({slot:34,kind:2,height:.002}),
});

export function roadSurfaceReliefMaterial(registry, key, color, strength, surfaceNormals=null) {
  const layer=ROAD_RELIEF_PRESETS[key];
  const mat=new THREE.MeshStandardMaterial({
    color,roughness:registry[layer.slot*4]/255,metalness:registry[layer.slot*4+1]/255,
    side:THREE.DoubleSide,
  });
  if (surfaceNormals?.then) {
    const pending = surfaceNormals;
    surfaceNormals = null; // never expose an unpopulated sampler
    pending.then(maps => {
      if (!maps) return;
      surfaceNormals = maps;
      mat.defines.SURFACE_NORMALS=1;
      mat.needsUpdate=true;
    });
  } else if(surfaceNormals) mat.defines.SURFACE_NORMALS=1;
  mat.onBeforeCompile=shader=>{
    if(surfaceNormals) shader.uniforms.uSurfaceNormals={value:surfaceNormals.texture};
    shader.uniforms.uRoadRelief=strength;
    shader.uniforms.uRoadLayer={value:new THREE.Vector2(layer.kind,layer.height)};
    shader.vertexShader=shader.vertexShader
      .replace("#include <common>","#include <common>\nvarying vec2 vRoadXZ;")
      .replace("#include <begin_vertex>","#include <begin_vertex>\nvRoadXZ=(modelMatrix*vec4(position,1.)).xz;");
    shader.fragmentShader=shader.fragmentShader.replace("#include <common>",`#include <common>
      ${surfaceNormals?.glsl ?? ""}
      varying vec2 vRoadXZ;
      uniform float uRoadRelief;
      uniform vec2 uRoadLayer;
      float roadHash(vec2 p){
        vec3 q=fract(p.xyx*vec3(.1031,.11369,.13787));
        q+=dot(q,q.yzx+19.19);
        return fract((q.x+q.y)*q.z);
      }
      float roadNoise(vec2 p) {
        vec2 c=floor(p), f=fract(p);
        f=f*f*(3.-2.*f);
        return mix(mix(roadHash(c),roadHash(c+vec2(1,0)),f.x),
             mix(roadHash(c+vec2(0,1)),roadHash(c+1.),f.x),f.y);
      }
      vec2 roadTile(vec2 p) {
        vec2 tile=p/vec2(1.10,.66);
        tile.x+=.5*mod(floor(tile.y),2.);
        return tile;
      }
      float roadGrout(vec2 p) {
        vec2 st=fract(roadTile(p));
        vec2 d=min(st,1.-st)*vec2(1.10,.66);
        return smoothstep(.009,.034,min(d.x,d.y));
      }
      float heightAt(vec2 p, float medium, float fine) {
        if(uRoadLayer.x>.5 && uRoadLayer.x<1.5) {
          float fill=roadGrout(p);
          return fill*(.78+.22*roadNoise(p*11.5)*fine) + .04*roadNoise(p*2.)*medium;
        }
        float coarse=roadNoise(p*vec2(4.7,5.6))*.33*medium;
        return coarse+roadNoise(p*vec2(18.8,23.3))*.67*fine;
      }
    `).replace("#include <color_fragment>",`#include <color_fragment>
      float px=max(length(dFdx(vRoadXZ)),length(dFdy(vRoadXZ)));
      float roadFine=1.-smoothstep(.034,.12,px);
      float roadMedium=1.-smoothstep(.12,.40,px);
      if(uRoadRelief>0.) {
        float grain=roadNoise(vRoadXZ*17.5);
        float wear=roadNoise(vRoadXZ*vec2(.48,.20));
        float tone=1.+.12*(wear-.5)*roadMedium+(.14*(grain-.5))*roadFine;
        if(uRoadLayer.x>.5 && uRoadLayer.x<1.5){
          float stone=roadHash(floor(roadTile(vRoadXZ)));
          tone=mix(.69, .90+stone*.23, mix(1.,roadGrout(vRoadXZ),roadMedium))
               *(1.+.10*(grain-.5)*roadFine);
        }
        if(uRoadLayer.x>1.5) tone=1.+.064*(grain-.5)*roadFine;
        diffuseColor.rgb*=mix(1.,tone,uRoadRelief);
      }
    `).replace("#include <normal_fragment_maps>",`#include <normal_fragment_maps>
      #ifdef SURFACE_NORMALS
        vec3 micro=surfaceSlope(vec3(vRoadXZ.x,0.,vRoadXZ.y),vec3(0.,1.,0.),${layer.slot},length(vViewPosition));
      #endif
      if(uRoadRelief>0. && roadMedium>.001){
        float eps=.025;
        float base=heightAt(vRoadXZ,roadMedium,roadFine);
        vec2 slope=(vec2(heightAt(vRoadXZ+vec2(eps,0.),roadMedium,roadFine),
                        heightAt(vRoadXZ+vec2(0.,eps),roadMedium,roadFine))-base)
                   *(uRoadLayer.y*uRoadRelief*roadMedium/eps);
        slope=clamp(slope,vec2(-.46),vec2(.46));
        vec3 reliefN=normalize(vec3(-slope.x,1.,-slope.y));
        #ifdef SURFACE_NORMALS
          reliefN+=micro*uRoadRelief*roadMedium;
        #endif
        normal=normalize(mat3(viewMatrix)*reliefN);
      }
    `);
  };
  mat.customProgramCacheKey=()=>surfaceNormals?"shibuya-road-normals-v1":"shibuya-road-surface-relief-v1";
  return mat;
}
