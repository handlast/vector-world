import * as THREE from "three";
import { computePartFingerprint } from "../previews/shibuya-scramble/facades/part_fingerprint_browser.js";

export const SCRAMBLE = "shibuya_scramble";
const resource = async path => {
  const response = await fetch(new URL("../previews/shibuya-scramble/" + path, import.meta.url));
  if (!response.ok) throw new Error("Missing survey: " + path);
  return response.json();
};

// Never infer contact ownership from array order, centroid or bounding box.
export function indexScrambleOwners(layout, manifest, count) {
  const byId = new Map(layout.buildings.map((b, i) => [computePartFingerprint(b), i]));
  const { parts, floor_count: floorCount, tile } = manifest;
  const [x,z,X,Z] = layout.bounds;
  const cols = Math.ceil((X-x)/tile), rows = Math.ceil((Z-z)/tile);
  if (floorCount !== cols*rows || parts.length !== byId.size || parts.length !== layout.buildings.length)
    throw new Error("Incompatible survey footprint");
  const owner = new Int16Array(count).fill(-1);
  const seen = new Set();
  let next = floorCount;
  for (const part of parts) {
    const index = byId.get(part.part_id);
    if (index == null || seen.has(index) || layout.buildings[index].source_key !== part.source_key ||
        part.start !== next || !Number.isInteger(part.stop) || part.stop <= next || part.stop > count)
      throw new Error("Invalid survey ownership");
    seen.add(index);
    owner.fill(index, part.start, part.stop);
    next = part.stop;
  }
  return { owner, cols, rows };
}

// One texel per ground cell clips road, white paint and curb together when
// terrain deforms; neighbouring intact crosswalk stripes keep their shape.
function clipGround(group, buildings, texture, soot, bounds, radius) {
  const materials = new Set();
  for (const child of group.children) {
    if (child !== buildings) child.traverse(obj => { if (obj.isMesh) materials.add(obj.material); });
  }
  for (const mat of materials) {
    const original = mat.onBeforeCompile.bind(mat);
    const key = mat.customProgramCacheKey();
    mat.customProgramCacheKey = () => key + ":battle-street-mask-v2";
    mat.onBeforeCompile = (shader, renderer) => {
      original(shader, renderer);
      shader.uniforms.streetDamage = {value: texture};
      shader.uniforms.streetSoot = {value: soot};
      shader.uniforms.streetGrid = {value: bounds};
      shader.uniforms.arenaLimit = {value: radius};
      shader.vertexShader = "varying vec2 battleStreet;\n" + shader.vertexShader.replace(
        "#include <begin_vertex>", "#include <begin_vertex>\nbattleStreet=(modelMatrix*vec4(position,1.)).xz;");
      shader.fragmentShader = "varying vec2 battleStreet; uniform float arenaLimit; uniform vec4 streetGrid; uniform sampler2D streetDamage; uniform sampler2D streetSoot;\n" +
        shader.fragmentShader.replace("#include <color_fragment>", "#include <color_fragment>\n" +
          `vec2 battleUv=(battleStreet-streetGrid.xy)/streetGrid.zw;
          if(texture2D(streetDamage,battleUv).r>.5)discard;
          // Soot darkens authored asphalt, ramps and markings together, but
          // does not replace an unmoved street with coarse terrain voxels.
          float ash=texture2D(streetSoot,battleUv).r;
          float dust=.32+.11*fract(sin(dot(floor(battleStreet*5.),vec2(12.9898,78.233)))*43758.5453);
          diffuseColor.rgb=mix(diffuseColor.rgb,diffuseColor.rgb*dust+vec3(.025,.018,.014),ash);
          float rim=abs(length(battleStreet)-arenaLimit);
          diffuseColor.rgb=mix(diffuseColor.rgb,vec3(.85,.52,.12),1.-smoothstep(.04,.12,rim));`);
    };
  }
}

export class ScrambleBattleLod {
  constructor(layer) {
    this.layer = layer;
    this.reset(null);
  }
  reset(manifest) {
    if (this.group) {
      this.group.removeFromParent();
      const mats = new Set();
      this.group.traverse(o => {
        if (!o.isMesh) return;
        o.geometry.dispose();
        for (const m of [o.material].flat()) mats.add(m);
      });
      for (const mat of mats) mat.dispose();
      this.texture.dispose();
      this.sootTexture.dispose();
    }
    this.layer.surveyCovered = null;
    this.group = this.texture = this.index = this.original = this.buildings = this.sootTexture = null;
    this.manifest = manifest;
    this.diagnostics = manifest ? { ready: false } : null;
  }
  sync(packet,offset = 0) {
    if (!this.manifest) return;
    const header = new Uint32Array(packet, offset, 6);
    const count = header[2], full = header[1] & 1;
    const layer = this.layer;
    if (!this.original && full) {
      if (this.manifest.parts.at(-1)?.stop > count) return;
      this.original = {
        pos: layer.posArray.slice(0, count*3), mat: layer.materialArray.slice(0, count),
        color: new Uint32Array(layer.colorArray.buffer, 0, count).slice(),
      };
      const baseline = this.original;
      this.mount(this.manifest, count).catch(err => {
        if (baseline === this.original) console.warn("调查外观不可用，保留实时体素", err);
      });
      return;
    }
    if (!this.index) return; // mount reconciles all in-flight updates
    this.refresh(full ? null : new Uint32Array(packet, offset + 24, header[3]));
  }
  async mount(manifest, count) {
    const [{buildScrambleSurfaces}, layout, curb, fronts] = await Promise.all([
      import("../previews/shibuya-scramble/scramble_surfaces.js"),
      resource("scramble_source_layout.json"), resource("street_curb_preview_geometry.json"),
      resource("facades/exported_frontage_allocations.json"),
    ]);
    if (manifest !== this.manifest) return;
    const index = indexScrambleOwners(layout, manifest, count);
    const {cols, rows} = index;
    const texture = new THREE.DataTexture(new Uint8Array(cols*rows), cols, rows, THREE.RedFormat);
    texture.needsUpdate = true;
    const soot = new THREE.DataTexture(new Uint8Array(cols*rows), cols, rows, THREE.RedFormat);
    soot.needsUpdate = true;
    const group = new THREE.Group();
    group.name = "scramble-intact-surfaces";
    const {blockGroup, decorated} = buildScrambleSurfaces(group, layout, curb, fronts);
    for (const {mesh, styled} of decorated) mesh.material = styled;
    const [x,z] = layout.bounds;
    clipGround(group, blockGroup, texture, soot, new THREE.Vector4(x,z,cols*manifest.tile,rows*manifest.tile),manifest.playable_radius);
    this.group = group;
    this.texture = texture;
    this.sootTexture = soot;
    this.index = index;
    this.buildings = blockGroup.children;
    this.layer.surveyCovered = new Uint8Array(count);
    this.layer.group.add(group);
    this.diagnostics = { ready:true, parts:this.buildings.length, facades:decorated.length,
      crosswalks:layout.marks.length, rampEnds:curb.crosswalk_endpoints.length };
    this.refresh(null);
    // An asynchronous LOD swap must also repack the draw list for fixed cameras.
    this.layer.posAttr.needsUpdate = true;
  }
  refresh(delta) {
    const layer = this.layer, covered = layer.surveyCovered;
    const original = this.original, {owner} = this.index;
    const damaged = this.texture.image.data;
    const soot = this.sootTexture?.image.data;
    const color = new Uint32Array(layer.colorArray.buffer);
    const changed = i => {
      const k = 3*i;
      return !layer.colorArray[4*i+3] || color[i] !== original.color[i] || original.mat[i] !== layer.materialArray[i]
        || original.pos[k] !== layer.posArray[k] || original.pos[k+1] !== layer.posArray[k+1]
        || original.pos[k+2] !== layer.posArray[k+2];
    };
    const dirty = new Set();
    let updateTexture = false;
    const check = i => {
      if (i < damaged.length) {
        const k = 3*i;
        // Slot 115 is Fuga carbon in both extended VEC1 layouts. Keep
        // authored ground only if it is still at the same XYZ and active.
        const charred = (layer.materialArray[i] & 127) === 115;
        const heatOnly = charred && !!layer.colorArray[4*i+3] &&
          original.pos[k] === layer.posArray[k] && original.pos[k+1] === layer.posArray[k+1]
          && original.pos[k+2] === layer.posArray[k+2];
        const show = (!changed(i) || heatOnly) && Math.abs(layer.posArray[k+1]-this.manifest.floor_y) < .001;
        if (soot) soot[i] = show && charred ? 255 : 0;
        covered[i] = Number(show);
        damaged[i] = show ? 0 : 255;
        updateTexture = true;
      } else if (owner[i] >= 0) dirty.add(owner[i]);
    };
    if (delta) for (const i of delta) check(i);
    else for (let i=0; i<owner.length; ++i) check(i);
    if (updateTexture) {
      this.texture.needsUpdate = true;
      if (this.sootTexture) this.sootTexture.needsUpdate = true;
    }
    for (const {start,stop} of this.manifest.parts) {
      const index = owner[start];
      if (!dirty.has(index)) continue;
      let intact = true;
      for (let i=start; i<stop; ++i) {
        if (changed(i)) { intact = false; break; }
      }
      this.buildings[index].visible = intact;
      covered.fill(Number(intact), start, stop);
    }
    this.diagnostics.exposed = this.manifest.parts.filter(p => !covered[p.start]).map(p => p.part_id);
  }
}
