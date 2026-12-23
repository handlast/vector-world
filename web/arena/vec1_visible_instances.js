import * as THREE from "three";

// Keep the authoritative VEC1 slots untouched. Only these two draw buffers are
// compacted, in source order (including coplanar faces). A moving fragment can
// enter the view on the same frame as its delta. No spatial cache to invalidate.
export const OUTLINE_RANGE = 110;

function drawStream(source, fill) {
  const geometry = new THREE.InstancedBufferGeometry();
  // Independent tiny cube buffers: disposing one draw must not invalidate
  // another draw's VAO or the unculled fallback geometry.
  geometry.index = source.geometry.index.clone();
  geometry.setAttribute("position", source.geometry.attributes.position.clone());
  geometry.setAttribute("normal", source.geometry.attributes.normal.clone());
  function attribute(name, array, size, normalized = false) {
    const attr = new THREE.InstancedBufferAttribute(array, size, normalized);
    geometry.setAttribute(name, attr.setUsage(THREE.DynamicDrawUsage));
    return array;
  }
  const n = source.capacity;
  // Only scenes with authored frames allocate this byte per visible instance.
  const frames = source.frameKeys ? attribute("instanceFrame", new Uint8Array(n), 1) : null;
  const positions = attribute("instancePos", new Float32Array(n * 3), 3);
  const colors = attribute("instanceColorScale", new Uint8Array(n * 4), 4, true);
  const floors = attribute("instanceOuterFloor", new Uint8Array(n), 1);
  const materials = fill ? attribute("instanceMaterial", new Uint16Array(n), 1) : null;
  const rgba = new Uint32Array(colors.buffer);
  const slots = new Int32Array(n).fill(-1);
  const attributes = Object.values(geometry.attributes).filter(a => a.isInstancedBufferAttribute);
  geometry.instanceCount = 0;
  let first = n, last = -1, count = 0;
  return {
    geometry,
    emit(i, x, y, z, color, floor, material) {
      const j = count++, k = j * 3;
      if (slots[j] === i && (!frames || frames[j] === source.frameKeys[i]) && positions[k] === x && positions[k + 1] === y && positions[k + 2] === z &&
          rgba[j] === color && floors[j] === floor && (!materials || materials[j] === material)) return;
      slots[j] = i;
      if (frames) frames[j] = source.frameKeys[i];
      positions[k] = x;
      positions[k + 1] = y;
      positions[k + 2] = z;
      rgba[j] = color;
      floors[j] = floor;
      if (materials) materials[j] = material;
      if (first > j) first = j;
      last = j;
    },
    finish() {
      geometry.instanceCount = count;
      count = 0;
      if (last < first) return;
      for (const attr of attributes) {
        // A hidden layer may skip a draw; retain any pending dirty interval.
        const range = attr.updateRanges[0];
        const start = Math.min(first * attr.itemSize, range?.start ?? Infinity);
        const end = Math.max((last + 1) * attr.itemSize, range ? range.start + range.count : 0);
        attr.clearUpdateRanges();
        attr.addUpdateRange(start, end - start);
        attr.needsUpdate = true;
      }
      first = n;
      last = -1;
    },
  };
}

export function createVisibleInstances(source) {
  const fill = drawStream(source, true), outline = drawStream(source, false);
  const {posArray: pos, colorArray: color, materialArray, outerFloorArray} = source;
  const rgba = new Uint32Array(color.buffer);
  const matrix = new THREE.Matrix4(), lastMatrix = new THREE.Matrix4();
  let lastVersion = -1, lastFrames = null, lastDebris;
  const frustum = new THREE.Frustum();
  const eye = new THREE.Vector3();
  const outlineRangeSq = (OUTLINE_RANGE + 0.01) ** 2;
  return {
    fill: fill.geometry,
    outline: outline.geometry,
    sourcePositions: pos,
    framed: !!source.frameKeys,
    update(camera) {
      camera.updateWorldMatrix(true, false);
      eye.setFromMatrixPosition(camera.matrixWorld);
      matrix.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse);
      // Every full packet and every position/color/material delta queues a
      // posAttr update. Even when the camera stops, authoritative changes win.
      if (lastDebris === source.detached?.revision && lastVersion === source.posAttr.version && lastFrames === source.frameKeys && lastMatrix.equals(matrix)) return;
      lastDebris = source.detached?.revision;
      lastFrames = source.frameKeys;
      lastVersion = source.posAttr.version;
      lastMatrix.copy(matrix);
      frustum.setFromProjectionMatrix(matrix, camera.coordinateSystem);
      const replaced = source.detached?.update(frustum, eye);
      const planes = frustum.planes;
      const total = source.geometry.instanceCount;
      // A cube fits in sqrt(3)/2 * scale plus one outline expansion.
      // Outer ground may be 11.90m wide irrespective of the encoded scale.
      const maxScale = source.fillMaterial.uniforms.uMaxScale.value;
      const extent = maxScale * (Math.sqrt(3) / 2 + source.outlineMaterial.uniforms.uOutlineExpand.value) / 255;
      const covered = source.surveyCovered;
      next: for (let i = 0; i < total; i++) {
        const scale = color[i * 4 + 3];
        if (!scale || covered?.[i]) continue;
        const k = i * 3;
        const x = pos[k], y = pos[k + 1], z = pos[k + 2];
        const floor = outerFloorArray[i];
        const radius = floor ? 10 : scale * extent + 0.01;
        for (let p = 0; p < 6; p++) {
          const { normal, constant } = planes[p];
          if (normal.x * x + normal.y * y + normal.z * z + constant < -radius) continue next;
        }
        if (replaced?.has(i)) continue;
        fill.emit(i, x, y, z, rgba[i], floor, materialArray[i]);
        const dx = x - eye.x, dy = y - eye.y, dz = z - eye.z;
        if (dx * dx + dy * dy + dz * dz <= outlineRangeSq)
          outline.emit(i, x, y, z, rgba[i], floor, 0);
      }
      fill.finish();
      outline.finish();
    },
    dispose() {
      fill.geometry.dispose();
      outline.geometry.dispose();
    },
  };
}
