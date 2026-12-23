import * as THREE from "three";
import { hash1 } from "../procedural_noise.js";
import { familyOf, fractureCells, drawCells } from "./detached_cells.js";

const MAX_VERTICES = 3 * 10000;
const MAX_MEMBERS = 96;
const MAX_RANGE = 30;
const STRIDE = 15;
const VARIANTS = 31;
const palette = new Map();

function getTemplate(seed, family) {
  const variant = seed % VARIANTS, key = family+variant;
  if (!palette.has(key)) palette.set(key,template(variant,family));
  return palette.get(key);
}

// Only this opt-in module owns the palette. Spread preparation over idle
// slices; early hits may synchronously request a missing template.
if (typeof requestIdleCallback === "function") {
  let next = 0;
  const warm = deadline => {
    do {
      getTemplate(next, next < VARIANTS ? "glass" : "concrete");
      next++;
    } while (next < 2*VARIANTS && deadline.timeRemaining() > 2);
    if (next < 2*VARIANTS) requestIdleCallback(warm);
  };
  requestIdleCallback(warm);
}

function seedFor(owner, local) {
  let h = 2166136261;
  for (let i=0; i<owner.length; i++) h = Math.imul(h ^ owner.charCodeAt(i), 16777619);
  return Math.imul(h ^ local, 16777619) >>> 0;
}

function template(seed, family) {
  const cells = fractureCells(seed,family);
  if (cells.length < 2) return null;
  const vertices = [];
  for (const [index,faces] of drawCells(cells,seed,family).entries()) {
    const tone = .75 + .42 * hash1(index+400,seed);
    for (const {cut, points} of faces) {
      const a = points[0];
      for (let k=2; k<points.length; k++) {
        const b = points[k-1], c = points[k];
        const n = new THREE.Vector3().subVectors(b,a).cross(c.clone().sub(a));
        if (!(n.lengthSq() > 1e-18)) return null;
        n.normalize();
        for (const p of [a,b,c]) vertices.push(p.x,p.y,p.z,n.x,n.y,n.z,cut ? tone : 0);
      }
    }
  }
  return new Float32Array(vertices);
}

// Snapshot, never a delta. Only a live part can name a slot, and a slot
// belongs to at most one body. Invalid ownership fails closed before drawing.
function bind(groups, lod) {
  if (!Array.isArray(groups) || groups.length > 96) return [];
  const seen = new Set(), bodies = [];
  for (const group of groups) {
    if (!Array.isArray(group)) return [];
    const [owner, start, rows] = group;
    if (typeof owner !== "string" || !owner || !Number.isInteger(start) ||
        !Array.isArray(rows) || rows.length < 2 || rows.length > 16) return [];
    const members = [];
    for (const row of rows) {
      if (!Array.isArray(row)) return [];
      const [i,base] = row;
      const part = lod.parts[lod.ownerByVoxel?.[i]];
      if (!Number.isInteger(i) || seen.has(i) || seen.size >= 192 ||
          part?.bldg_id !== owner || part.start !== start || i < start || i >= part.stop ||
          part.tier !== "destructible_entity") return [];
      seen.add(i);
      members.push({i, seed:seedFor(owner,i-start), family:familyOf(base)});
    }
    if (members.every(m => m.family)) bodies.push(members.sort((a,b) => a.i-b.i));
  }
  return bodies.sort((a,b) => a[0].i-b[0].i);
}

export class DetachedBatch {
  constructor(layer) {
    this.layer = layer;
    this.replaced = new Set();
    this.bodies = [];
    this.revision = 0;
    this.drawState = [];
    const buffer = new THREE.InterleavedBuffer(new Float32Array(MAX_VERTICES*STRIDE),STRIDE);
    this.buffer = buffer.setUsage(THREE.DynamicDrawUsage);
    const geometry = new THREE.BufferGeometry();
    for (const [name,size,offset] of [["position",3,0],["normal",3,3],["instancePos",3,6],
      ["instanceColorScale",4,9],["instanceMaterial",1,13],["instanceOuterFloor",1,14]]) {
      geometry.setAttribute(name,new THREE.InterleavedBufferAttribute(buffer,size,offset));
    }
    this.mesh = new THREE.Mesh(geometry,layer.fillMaterial);
    this.mesh.frustumCulled = this.mesh.visible = false;
    this.mesh.renderOrder = layer.fillMesh.renderOrder;
    this.mesh.name = "detached-cell-batch";
    geometry.setDrawRange(0,0);
    layer.group.add(this.mesh);
  }

  set(groups,lod) {
    const bodies = bind(groups,lod);
    if (bodies.length === this.bodies.length && bodies.every((members,k) => {
      const prev = this.bodies[k];
      return members.length === prev.length && members.every(({i,seed,family},j) =>
        i === prev[j].i && seed === prev[j].seed && family === prev[j].family);
    })) return;
    this.bodies = bodies;
    this.revision++;
  }

  dispose() {
    this.layer.group.remove(this.mesh);
    this.mesh.geometry.dispose(); // fillMaterial belongs to the shared layer
    this.reset();
  }

  reset() {
    this.set([],null);
    this.replaced.clear();
    this.drawState = [];
    this.mesh.visible = false;
    this.mesh.geometry.setDrawRange(0,0);
  }

  update(frustum, eye) {
    const layer = this.layer, data = this.buffer.array;
    const {posArray:pos, colorArray:color, materialArray:mat} = layer;
    const sphere = new THREE.Sphere(), max = layer.fillMaterial.uniforms.uMaxScale.value;
    const rgba = new Uint32Array(color.buffer,color.byteOffset,color.length/4);
    const draws = [], state = [];
    let vertices = 0;
    this.replaced.clear();
    body: for (const members of this.bodies) {
      if (this.replaced.size+members.length > MAX_MEMBERS) continue;
      let inView = false, groupVertices = 0;
      const group = [];
      for (const m of members) {
        const {i,seed,family} = m;
        if (i >= layer.geometry.instanceCount || layer.surveyCovered?.[i] ||
            !color[4*i+3] || layer.outerFloorArray[i]) continue body;
        sphere.center.fromArray(pos,3*i);
        if (!(sphere.center.distanceToSquared(eye) < MAX_RANGE**2)) continue body;
        sphere.radius = max*color[4*i+3]/255;
        if (frustum.intersectsSphere(sphere)) inView = true;
      }
      if (!inView) continue;
      for (const m of members) {
        const verts = getTemplate(m.seed,m.family);
        if (!verts || vertices + (groupVertices += verts.length/7) > MAX_VERTICES) continue body;
        group.push([m,verts]);
      }
      vertices += groupVertices;
      for (const entry of group) {
        const [{i},verts] = entry;
        this.replaced.add(i);
        draws.push(entry);
        state.push(i,verts,pos[3*i],pos[3*i+1],pos[3*i+2],rgba[i],mat[i],layer.frameKeys?.[i] ?? -1);
      }
    }

    // A moving camera often sees the same chips. Re-evaluate selection, but
    // don't regenerate or upload identical vertices. Equality is exact, per
    // selected slot: other objects can move without invalidating this batch.
    if (state.length===this.drawState.length && state.every((v,k)=>v===this.drawState[k])) {
      return vertices ? this.replaced : null;
    }
    this.drawState=state;
    // Only framed scenes with a visible detached body need this attribute.
    // Parent cubes and clipped triangles use the same local->world shader;
    // non-instanced triangles repeat the slot's frame key at each vertex.
    let frames = this.mesh.geometry.getAttribute("instanceFrame");
    if (vertices && layer.frameKeys && !frames) {
      frames = new THREE.BufferAttribute(new Uint8Array(MAX_VERTICES),1).setUsage(THREE.DynamicDrawUsage);
      this.mesh.geometry.setAttribute("instanceFrame",frames);
    }
    let count=0;
    for (const [{i,family},verts] of draws) {
      const glass = family === "glass", c = i*4;
      if (layer.frameKeys) frames.array.fill(layer.frameKeys[i],count,count+verts.length/7);
      for (let j=0; j<verts.length; j+=7) {
        const t = verts[j+6], k = count++*STRIDE;
        for (let a=0; a<6; a++) data[k+a] = verts[j+a];
        for (let a=0; a<3; a++) data[k+6+a] = pos[3*i+a];
        data[k+9] = t ? t*(glass ? .32 : .54) : color[c]/255;
        data[k+10] = t ? t*(glass ? .55 : .51) : color[c+1]/255;
        data[k+11] = t ? t*(glass ? .69 : .49) : color[c+2]/255;
        data[k+12] = color[c+3]/255;
        data[k+13] = t ? (glass ? 114 : 112) : mat[i];
      }
    }
    this.mesh.visible = count > 0;
    this.mesh.geometry.setDrawRange(0,count);
    if (count) {
      this.buffer.clearUpdateRanges();
      this.buffer.addUpdateRange(0,count*STRIDE);
      this.buffer.needsUpdate = true;
      if (layer.frameKeys) {
        frames.clearUpdateRanges();
        frames.addUpdateRange(0,count);
        frames.needsUpdate = true;
      }
    }
    return count ? this.replaced : null;
  }
}
