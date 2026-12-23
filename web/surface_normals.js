import * as THREE from "three";


// Base IDs from shibuya_materials_128. A shared procedural finish is not an
// identity (e.g. 114 shattered glass and 8 curtain glass use the same finish).
const families = [
  // Base material slots, tile width in metres, and tangent slope gain.
  { slots:[0,1,2,3,4,5,6,7,76,91], metres:1.6, gain:.42 }, // cast concrete
  { slots:[48,49,50,51], metres:1.2, gain:.46 }, // fired clay
  { slots:[24,25,26,27,28,29,74,77,83,85,86,88,89,92,93,102,110,120], metres:1.0, gain:.16 }, // brushed metal
  { slots:[15,32,33,104,109], metres:1.6, gain:.32 }, // asphalt
  { slots:[8,9,10,11,12,75,90,106], metres:2.4, gain:.09 }, // gentle glass waviness
];
export const normalLayer = slot => families.findIndex(f => f.slots.includes(slot));

const size = 128;
// Only requested by the ward opt-in. Store linear tangent normals as XY/Z so
// mip filtering averages slopes, and each family wraps without atlas bleeding.
export async function loadSurfaceNormals(fetchAsset = fetch) {
  // Integrity verifies the immutable asset, including layer order; failures keep base materials.
  const res = await fetchAsset(new URL("./assets/ward-surfaces-v1.rg8",import.meta.url),
                               {integrity:"sha256-YBJgwjz/UydUxm3gJ5ZWzyj3jjTioxW7ZfNKf/NXWZ4="});
  if (!res.ok) throw new Error("Surface normal asset HTTP " + res.status);
  return createSurfaceNormals(new Uint8Array(await res.arrayBuffer()));
}

export function createSurfaceNormals(data) {
  if (!(data instanceof Uint8Array) || data.byteLength !== size*size*2*families.length) {
    throw new Error("Invalid surface normal asset length");
  }
  const texture = new THREE.DataArrayTexture(data,size,size,families.length);
  texture.format = THREE.RGFormat;
  texture.colorSpace = THREE.NoColorSpace;
  texture.wrapS = texture.wrapT = THREE.RepeatWrapping;
  texture.magFilter = THREE.LinearFilter;
  texture.minFilter = THREE.LinearMipmapLinearFilter;
  texture.generateMipmaps = true;
  texture.needsUpdate = true;
  return { texture, glsl: /* glsl */ `
    uniform highp sampler2DArray uSurfaceNormals;
    vec3 normalProfile(int slot) {
      ${families.map(({slots,metres,gain},i) =>
        `if (${slots.map(id => "slot == "+id).join(" || ")}) return vec3(${i}.0,${(1/metres).toFixed(6)},${gain});`
      ).join("\n      ")}
      return vec3(0.);
    }

    // World metres anchored at the origin. The frame follows the actual
    // rotated face, including opposite walls. Never reset UV at voxel edges.
    vec3 surfaceSlope(vec3 p, vec3 n, int slot, float dist) {
      vec3 dx=dFdx(p), dy=dFdy(p);
      if (dist >= 36.) return vec3(0.);
      vec3 profile=normalProfile(slot);
      if (profile.z==0.) return vec3(0.);
      vec3 axis=abs(n.y)>.999 ? vec3(0.,0.,1.) : vec3(0.,1.,0.);
      vec3 T=normalize(cross(axis,n)), B=cross(n,T);
      mat3x2 uv=transpose(mat2x3(T,B))*profile.y;
      vec2 rg=textureGrad(uSurfaceNormals,vec3(uv*p,profile.x),uv*dx,uv*dy).rg;
      vec2 slope=(rg*255.-128.)*(profile.z/127.)*(1.-smoothstep(12.,36.,dist));
      return T*slope.x+B*slope.y;
    }
  ` };
}
