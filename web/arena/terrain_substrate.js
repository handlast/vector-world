import * as THREE from "three";

const CHUNK = 24;
const chunkKey = (x,z) => `${Math.floor(x/CHUNK)},${Math.floor(z/CHUNK)}`;

function meshData(tiles) {
  const positions = [], indices = [], colors = [];
  for (const [, x, z, r, n, heights] of tiles.values()) {
    const start = positions.length / 3, stride = n + 1;
    for (let iz = 0; iz <= n; iz++) {
      for (let ix = 0; ix <= n; ix++) {
        const px = x - r + 2*r*ix/n, pz = z - r + 2*r*iz/n;
        positions.push(px, heights[iz*stride+ix], pz);
        const tint = .92 + .06*Math.sin(px*.53 + pz*.74);
        colors.push(tint, tint, tint);
        if (ix < n && iz < n) {
          const a = start + iz*stride + ix;
          indices.push(a, a+stride, a+1, a+1, a+stride, a+stride+1);
        }
      }
    }
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  geometry.setAttribute("color", new THREE.Float32BufferAttribute(colors, 3));
  geometry.setIndex(indices);
  geometry.computeVertexNormals();
  geometry.computeBoundingSphere();
  return geometry;
}

export class TerrainSubstrate {
  #chunks = new Map();
  #rows = new Map();
  constructor(scene) {
    this.root = new THREE.Group();
    this.root.name = "exposed-terrain-substrate";
    this.material = new THREE.MeshStandardMaterial({
      color: 0x7e6b57, emissive: 0x483b2f, emissiveIntensity: .42,
      roughness: 1, vertexColors: true,
      // The shallow coating can meet a live edge at grazing incidence;
      // prefer the original pavement when the depth buffer ties.
      polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 2,
    });
    this.material.onBeforeCompile = shader => {
      shader.vertexShader = "varying vec2 floorXZ;\n" + shader.vertexShader;
      shader.vertexShader = shader.vertexShader.replace(
        "#include <begin_vertex>", "#include <begin_vertex>\nfloorXZ=position.xz;");
      shader.fragmentShader = "varying vec2 floorXZ;\n" + shader.fragmentShader;
      shader.fragmentShader = shader.fragmentShader.replace("#include <color_fragment>", `
        #include <color_fragment>
        vec2 gritCell = floor(floorXZ*9.0);
        float grit = fract(sin(dot(gritCell,vec2(12.9898,78.233)))*43758.5453);
        float pale = sin(floorXZ.x*1.42)+cos(floorXZ.y*.81+floorXZ.x*.51);
        diffuseColor.rgb *= .81 + .17*grit + .045*pale;
      `);
    };
    scene.add(this.root);
  }
  apply(payload) {
    if (!payload) return;
    // Full snapshots are authoritative replacements, including zero tiles.
    // Ordinary partial updates never remove unrelated terrain.
    if (payload.full === true && Array.isArray(payload.add)) this.clear();
    const dirty = new Set();
    for (const id of payload.remove ?? []) {
      const key = this.#rows.get(id);
      if (key !== undefined) {
        this.#chunks.get(key).tiles.delete(id);
        this.#rows.delete(id);
        dirty.add(key);
      }
    }
    for (const face of payload.add ?? []) {
      const [id,x,z,r,n,heights] = face;
      if (!(Number.isFinite(x) && Number.isFinite(z) && r>0 && Number.isInteger(n)
          && n>=1 && n<=6 && heights?.length === (n+1)**2 && heights.every(Number.isFinite))) continue;
      const key = chunkKey(x,z);
      const prev = this.#rows.get(id);
      if (prev !== undefined && prev !== key) {
        this.#chunks.get(prev).tiles.delete(id);
        dirty.add(prev);
      }
      if (!this.#chunks.has(key)) this.#chunks.set(key, {tiles: new Map(), mesh: null});
      this.#chunks.get(key).tiles.set(id, face);
      this.#rows.set(id, key);
      dirty.add(key);
    }
    for (const key of dirty) {
      const chunk = this.#chunks.get(key);
      if (chunk.mesh) {
        this.root.remove(chunk.mesh);
        chunk.mesh.geometry.dispose();
      }
      if (chunk.tiles.size) {
        chunk.mesh = new THREE.Mesh(meshData(chunk.tiles), this.material);
        this.root.add(chunk.mesh);
      } else this.#chunks.delete(key);
    }
  }
  clear() {
    for (const {mesh} of this.#chunks.values()) mesh?.geometry.dispose();
    this.root.clear();
    this.#chunks.clear();
    this.#rows.clear();
  }
  get count() { return this.#rows.size; }
}
