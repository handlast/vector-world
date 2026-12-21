/**
 * Skill-Agnostic Player-Exit Visual Evidence Sampler (Three-Fact Separation).
 *
 * Guarantees:
 * - Zero overhead when diagnostics are disabled (0 extra draws, 0 readbacks, 0 scans).
 * - On-demand locked-frame 3-pass `ON_1 -> ONLY_TARGET_OFF -> RESTORE (ON_2)` through
 *   the exact player rendering exit (`renderArenaFrame()` including post-processing
 *   and `fpsViewmodelPass`).
 * - Never hides a shared FX batch to fake attribution (`isolated_target_only` must be true).
 */
import * as THREE from "three";

const _box = new THREE.Box3();
const _leafBox = new THREE.Box3();
const _center = new THREE.Vector3();
const _ndc = new THREE.Vector3();

let _rtCache = null;
let _rtCacheKey = "";

function _getCaptureRt(width, height) {
  const key = `${width}x${height}`;
  if (_rtCache && _rtCacheKey === key) return _rtCache;
  if (_rtCache && typeof _rtCache.dispose === "function") _rtCache.dispose();
  _rtCache = new THREE.WebGLRenderTarget(width, height, {
    minFilter: THREE.LinearFilter,
    magFilter: THREE.LinearFilter,
    format: THREE.RGBAFormat,
    type: THREE.UnsignedByteType,
    depthBuffer: true,
    stencilBuffer: false,
  });
  _rtCacheKey = key;
  return _rtCache;
}

function _flipTopDown(buf, width, height) {
  const out = new Uint8Array(buf.length);
  const rowBytes = width * 4;
  for (let y = 0; y < height; y++) {
    const src = (height - 1 - y) * rowBytes;
    out.set(buf.subarray(src, src + rowBytes), y * rowBytes);
  }
  return out;
}

function _toBase64(bytes) {
  if (typeof Buffer !== "undefined" && typeof Buffer.from === "function") {
    return Buffer.from(bytes.buffer, bytes.byteOffset, bytes.byteLength).toString("base64");
  }
  let bin = "";
  const step = 0x8000;
  for (let i = 0; i < bytes.length; i += step) {
    bin += String.fromCharCode.apply(null, bytes.subarray(i, i + step));
  }
  return btoa(bin);
}

function _zone9(nx, ny) {
  const col = nx < -0.33 ? "L" : (nx > 0.33 ? "R" : "C");
  const row = ny > 0.33 ? "T" : (ny < -0.33 ? "B" : "M");
  return (row === "M" && col === "C") ? "C" : `${row}${col}`;
}

export function hashCameraPose(camera) {
  if (!camera || !camera.position || !camera.quaternion) return null;
  const p = camera.position;
  const q = camera.quaternion;
  const r = (v) => Number(v || 0).toFixed(4);
  return `${r(p.x)},${r(p.y)},${r(p.z)}|${r(q.x)},${r(q.y)},${r(q.z)},${r(q.w)}|${r(camera.fov)}|${r(camera.aspect)}`;
}

async function _readRtPixels(renderer, rt, w, h, preferAsync) {
  // Composer output is RGBA16F. WebGL requires a matching readback type.
  const half = rt.texture?.type === THREE.HalfFloatType;
  const raw = half ? new Uint16Array(w * h * 4) : new Uint8Array(w * h * 4);
  const asyncRead = preferAsync && typeof renderer.readRenderTargetPixelsAsync === "function";
  if (asyncRead) await renderer.readRenderTargetPixelsAsync(rt, 0, 0, w, h, raw);
  else renderer.readRenderTargetPixels(rt, 0, 0, w, h, raw);
  const buf = half ? Uint8ClampedArray.from(raw, x => 255 * THREE.DataUtils.fromHalfFloat(x)) : raw;
  return { buf, mode: asyncRead ? "readRenderTargetPixelsAsync" : "readRenderTargetPixelsSync" };
}

function _downsampleTopDown(src, srcW, srcH, dstW, dstH) {
  if (srcW === dstW && srcH === dstH) return src;
  const dst = new Uint8Array(dstW * dstH * 4);
  for (let y = 0; y < dstH; y++) {
    const sy = Math.min(srcH - 1, Math.floor((y + 0.5) * srcH / dstH));
    for (let x = 0; x < dstW; x++) {
      const sx = Math.min(srcW - 1, Math.floor((x + 0.5) * srcW / dstW));
      const so = (sy * srcW + sx) * 4;
      const doff = (y * dstW + x) * 4;
      dst[doff] = src[so];
      dst[doff + 1] = src[so + 1];
      dst[doff + 2] = src[so + 2];
      dst[doff + 3] = src[so + 3];
    }
  }
  return dst;
}

// Instrument only the requested player draw. Three calls onAfterRender even
// for empty draw ranges, so confirm a counter increment inside renderBufferDirect.
export function measurePlayerDraws(renderer, camera, scene, render) {
  const old = renderer?.renderBufferDirect;
  const lost = () => renderer?.getContext?.()?.isContextLost?.() === true;
  if (lost() || typeof old !== "function" || !Number.isSafeInteger(renderer.info?.render?.calls)) {
    return {value:render(), draws:null};
  }
  const draws = new Map();
  let observedWorld = false;
  renderer.renderBufferDirect = function(...args) {
    const [cam, world, , , leaf] = args;
    if (cam !== camera || world !== scene) return old.apply(this,args);
    observedWorld = true;
    const before = this.info.render.calls;
    const value = old.apply(this,args);
    if (this.info.render.calls > before && leaf) {
      const n = leaf.isBatchedMesh || leaf.geometry?.isInstancedBufferGeometry ? null :
        (leaf.isInstancedMesh ? leaf.count : 1);
      draws.set(leaf, n);
    }
    return value;
  };
  try {
    const value = render();
    return {value, draws:observedWorld && !lost() ? draws : null};
  } finally { renderer.renderBufferDirect = old; }
}

function belongsToScene(part,scene) {
  for (let p=part; p; p=p.parent) if (p===scene) return true;
  return false;
}
function ownedObjects(parts) {
  const objects = new Set();
  for (const part of parts) part.traverse(obj=>objects.add(obj));
  return objects;
}
const stampKeys = ["epoch","state_seq","render_frame_id","rendered_terrain_version"];
function observed(entry, receipts, camera, meta) {
  if (!entry?.isolatedTargetOnly || !entry.sourceEventId || !receipts?.draws ||
      camera !== receipts.camera || !camera.projectionMatrix.equals(receipts.projection) ||
      !camera.matrixWorld.equals(receipts.view) || !stampKeys.every(k =>
        Number.isSafeInteger(meta[k]) && meta[k] === receipts.meta[k])) return null;
  const claim = receipts.bindings.get(entry.instanceId);
  if (!claim || claim.source !== entry.sourceEventId || claim.owner?.[0] !== entry.owner?.[0] || claim.owner?.[1] !== entry.owner?.[1] || claim.parts.size !== entry.nodes.length ||
      !entry.nodes.every(p=>claim.parts.has(p) && belongsToScene(p,receipts.scene))) return null;
  const objects = ownedObjects(entry.nodes);
  if (objects.size !== claim.objects.size || [...objects].some(obj=>!claim.objects.has(obj))) return null;
  const leaves = new Map();
  for (const obj of objects) if (receipts.draws.has(obj)) leaves.set(obj,receipts.draws.get(obj));
  return leaves;
}

function instanceCount(leaves) {
  if (!leaves) return null;
  let sum = 0;
  for (const n of leaves.values()) {
    if (!Number.isSafeInteger(n) || n < 1) return null;
    sum += n;
  }
  return sum;
}

export class EvidenceTargetRegistry {
  constructor() {
    this._entries = new Map();
  }
  clear() {
    this._entries.clear();
  }
  register({ instanceId, sourceEventId, owner, phase, node, parts = [node], isolatedTargetOnly }) {
    if (!instanceId) return;
    const id = String(instanceId);
    const nodes = [...new Set(parts.filter(Boolean))];
    const entry = {
      instanceId: id, sourceEventId, owner: Array.isArray(owner) ? owner.slice() : null, phase, nodes,
      isolatedTargetOnly: isolatedTargetOnly === true && nodes.length > 0,
    };
    // A parent toggle also hides its descendants. Deny both conflicting claims.
    for (const other of this._entries.values()) {
      if (id === other.instanceId || nodes.some(a => other.nodes.some(b =>
        a === b || a.getObjectById?.(b.id) || b.getObjectById?.(a.id)))) {
        entry.isolatedTargetOnly = other.isolatedTargetOnly = false;
      }
    }
    // Keep every disputed part reserved until clear(), even if a duplicate ID
    // replaces the original entry before a third claim arrives.
    const previous = this._entries.get(id);
    if (previous) entry.nodes = [...new Set([...nodes, ...previous.nodes])];
    this._entries.set(id, entry);
  }
  get(instanceId) {
    return this._entries.get(String(instanceId)) || null;
  }
  measureFrame(renderer, camera, scene, meta, render) {
    const bindings = new Map();
    for (const ent of this._entries.values()) if (ent.isolatedTargetOnly && ent.nodes.every(p=>belongsToScene(p,scene))) {
      bindings.set(ent.instanceId,{source:ent.sourceEventId,owner:ent.owner,parts:new Set(ent.nodes),objects:ownedObjects(ent.nodes)});
    }
    const {draws} = measurePlayerDraws(renderer,camera,scene,render);
    return {camera, scene, projection:camera.projectionMatrix.clone(), view:camera.matrixWorld.clone(),
      meta:{...meta}, draws, bindings};
  }
  snapshotQuickObserve(camera, frameMeta = {}, receipts = null) {
    if (camera && typeof camera.updateMatrixWorld === "function") camera.updateMatrixWorld(true);
    const instances = [];
    for (const ent of this._entries.values()) {
      const leaves = observed(ent,receipts,camera,frameMeta);
      const drawn = instanceCount(leaves);
      const meshSubmitted = leaves ? leaves.size > 0 : null;
      let inFrustum = null;
      let zone = null;
      if (meshSubmitted && camera) {
        _box.makeEmpty();
        for (const leaf of leaves.keys()) {
          // Use only the submitted primitive; setFromObject would include hidden children.
          const indexed = leaf.isInstancedMesh ? leaf : leaf.geometry;
          if (!indexed) continue;
          if (!indexed.boundingBox || leaf.isInstancedMesh) indexed.computeBoundingBox?.();
          if (indexed.boundingBox) _box.union(_leafBox.copy(indexed.boundingBox).applyMatrix4(leaf.matrixWorld));
        }
        if (!_box.isEmpty()) {
          _box.getCenter(_center);
          _ndc.copy(_center).project(camera);
          inFrustum = _ndc.z >= -1 && _ndc.z <= 1 && Math.abs(_ndc.x) <= 1 && Math.abs(_ndc.y) <= 1;
          if (inFrustum) zone = _zone9(_ndc.x, _ndc.y);
        }
      }
      instances.push({
        instance_id: ent.instanceId,
        source_event_id: ent.sourceEventId,
        phase: ent.phase,
        isolated_target_only: ent.isolatedTargetOnly,
        mesh_submitted: meshSubmitted,
        drawn_instances: drawn,
        in_frustum: inFrustum,
        in_frustum_is_not_visible: true,
        screen_zone_9: zone,
      });
    }
    return {
      epoch: frameMeta.epoch ?? null,
      state_seq: frameMeta.state_seq ?? null,
      render_frame_id: frameMeta.render_frame_id ?? null,
      rendered_terrain_version: frameMeta.rendered_terrain_version ?? null,
      terrain_provenance: frameMeta.terrain_provenance,
      instances,
    };
  }
}

// A separate, unlit projection of the bound triangles. Never replace materials
// in the live scene, and never treat a post-process halo as geometry.
function projectGeometry(renderer, camera, nodes, rt, stamp) {
  if (!renderer.isWebGLRenderer) return null;
  const meshes = new Set();
  let supported = true;
  for (const root of nodes) {
    root.traverseVisible(object => {
      if (!object.layers.test(camera.layers) || object.isGroup) return;
      const m = object.material;
      // Unknown vertex transforms or fragment discards cannot safely be
      // reproduced by a white material. Reject the entire partial projection.
      if (!object.isMesh || object.isSkinnedMesh || object.isBatchedMesh ||
          object.morphTargetInfluences || !m?.isMeshBasicMaterial ||
          m.transparent || m.map || m.alphaMap || m.alphaTest || m.wireframe ||
          m.clippingPlanes?.length || m.onBeforeCompile !== THREE.Material.prototype.onBeforeCompile) {
        supported = false;
      } else if (m.visible) meshes.add(object);
    });
  }
  if (!supported || !meshes.size) return null;
  const projection = new THREE.Scene();
  projection.background = new THREE.Color(0);
  try {
    for (const mesh of meshes) {
      const white = new THREE.MeshBasicMaterial({side:mesh.material.side, toneMapped:false});
      const proxy = mesh.isInstancedMesh
        ? new THREE.InstancedMesh(mesh.geometry, white, mesh.count)
        : new THREE.Mesh(mesh.geometry, white);
      if (mesh.isInstancedMesh) {
        proxy.instanceMatrix.array.set(mesh.instanceMatrix.array.subarray(0, 16 * mesh.count));
      }
      proxy.matrixAutoUpdate = false;
      proxy.matrix.copy(mesh.matrixWorld);
      proxy.layers.mask = mesh.layers.mask;
      proxy.frustumCulled = false;
      projection.add(proxy);
    }
    const {width, height} = rt;
    renderer.setRenderTarget(rt);
    renderer.render(projection, camera);
    const rgba = new Uint8Array(width * height * 4);
    renderer.readRenderTargetPixels(rt, 0, 0, width, height, rgba);
    const mask = _flipTopDown(rgba, width, height).filter((_, i) => i % 4 === 0);
    return {
      kind:"isolated_projection", width, height, mask_b64:_toBase64(mask),
      instance_id:stamp.instance_id, source_event_id:stamp.source_event_id,
      scene_id:stamp.scene_id, part_ids:stamp.part_ids, camera_hash_before:stamp.camera_hash_before,
      epoch:stamp.epoch, state_seq:stamp.state_seq, render_frame_id:stamp.render_frame_id,
      rendered_terrain_version:stamp.rendered_terrain_version,
    };
  } finally {
    for (const proxy of projection.children) {
      proxy.material.dispose();
      if (proxy.isInstancedMesh) proxy.dispose();
    }
  }
}

export async function captureLockedFrameThreePass({
  renderer,
  camera,
  registry, instanceId, receipts = null,
  frameMeta = {},
  useComposer = false,
  fpsViewmodelIncluded = true,
  renderExitToTarget,
  renderExitToScreen = null,
  sampleWidth = 128,
  sampleHeight = 72,
  preferAsync = true,
}) {
  const t0 = performance.now();
  const camBefore = hashCameraPose(camera);
  const entry = registry.get(instanceId);
  const isolated = entry?.isolatedTargetOnly === true;
  const leaves = observed(entry,receipts,camera,frameMeta);
  const drawn = instanceCount(leaves);
  const meshSubmitted = leaves ? leaves.size > 0 : null;

  const base = {
    scene_id: receipts?.meta?.terrain_provenance?.scene_id ?? null,
    cast_id: receipts?.bindings?.get(instanceId)?.owner?.[0] ?? null,
    target_id: receipts?.bindings?.get(instanceId)?.owner?.[1] ?? null,
    epoch: frameMeta.epoch ?? null,
    state_seq: frameMeta.state_seq ?? null,
    render_frame_id: frameMeta.render_frame_id ?? null,
    rendered_terrain_version: frameMeta.rendered_terrain_version ?? null,
    terrain_provenance: frameMeta.terrain_provenance,
    instance_id: entry?.instanceId ?? null,
    source_event_id: entry?.sourceEventId ?? null,
    part_ids: entry?.nodes.map(part => part.uuid) ?? [],
    isolated_target_only: isolated,
    mesh_submitted: meshSubmitted,
    drawn_instances: drawn,
    postprocessing_active: Boolean(useComposer),
    fps_viewmodel_included: Boolean(fpsViewmodelIncluded),
    camera_hash_before: camBefore,
    camera_hash_after: camBefore,
    readback_mode: "none",
    capture_ms: 0,
    pixels: null,
  };

  // Refuse to toggle non-isolated targets or missing camera/renderer
  if (!entry?.sourceEventId || !isolated || !meshSubmitted || !drawn || !renderer || typeof renderExitToTarget !== "function" || !camBefore) {
    base.capture_ms = Number((performance.now() - t0).toFixed(2));
    return base;
  }

  // An explicit native-resolution readback avoids interpreting a pre-display
  // render target or a decimated thumbnail as the presented sRGB image.
  const gl = renderExitToScreen ? renderer.getContext() : null;
  const w = gl ? gl.drawingBufferWidth : Math.max(32, Math.min(256, Math.floor(Number(sampleWidth) || 128)));
  const h = gl ? gl.drawingBufferHeight : Math.max(18, Math.min(256, Math.floor(Number(sampleHeight) || 72)));
  if (gl && (w * h > 900000 || renderer.outputColorSpace !== THREE.SRGBColorSpace)) {
    throw new Error("Native sRGB capture requires an sRGB canvas of at most 900000 pixels for the socket payload");
  }
  const rt = _getCaptureRt(w, h);
  const prevRt = typeof renderer.getRenderTarget === "function" ? renderer.getRenderTarget() : null;
  const restore = entry.nodes.map(part => [part, part.visible]);
  let readMode = "none";
  let on1Raw, offRaw, on2Raw;
  let actualW = w, actualH = h;

  // Compare the exact submitted leaf set on both ON passes; observing a
  // different part of the same compound target does not validate these pixels.
  function checkedRender(render, on) {
    const {value,draws} = measurePlayerDraws(renderer,camera,receipts.scene,render);
    const current = observed(entry,{...receipts,draws},camera,frameMeta);
    const good = current && (on ? current.size === leaves.size &&
      [...leaves].every(([leaf,n]) => current.get(leaf) === n) : current.size === 0);
    if (!good) throw badReplay;
    return value;
  }
  const badReplay = new Error("Draw receipt changed in locked replay");
  const readPasses = [];
  async function drawAndRead(on) {
    if (gl) {
      renderer.setRenderTarget(null);
      checkedRender(renderExitToScreen,on);
      if (gl.isContextLost() || renderer.getRenderTarget() || gl.drawingBufferWidth !== w ||
          gl.drawingBufferHeight !== h) throw new Error("Canvas changed during capture");
      const pixels = new Uint8Array(w * h * 4);
      gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
      if (gl.getError() !== gl.NO_ERROR) throw new Error("Canvas readback failed");
      readMode = "canvas_srgb_rgba8";
      readPasses.push({width:w,height:h,mode:"canvas_sync"});
      return pixels;
    }
    const target = checkedRender(() => renderExitToTarget(rt),on) || rt;
    actualW = target.width || w;
    actualH = target.height || h;
    const read = await _readRtPixels(renderer, target, actualW, actualH, preferAsync);
    readMode = read.mode;
    readPasses.push({width:actualW,height:actualH,mode:readMode});
    return read.buf;
  }

  try {
    on1Raw = await drawAndRead(true);
    for (const [part] of restore) part.visible = false;
    offRaw = await drawAndRead(false);
    for (const [part, visible] of restore) part.visible = visible;
    on2Raw = await drawAndRead(true);
    base.geometry_mask = projectGeometry(renderer, camera, entry.nodes, rt, base);
  } catch (e) {
    if (e !== badReplay) throw e;
    return {...base, capture_ms:Number((performance.now()-t0).toFixed(2)), pixels:null};
  } finally {
    for (const [part, visible] of restore) part.visible = visible;
    if (typeof renderer.setRenderTarget === "function") {
      renderer.setRenderTarget(prevRt);
    }
  }

  const camAfter = hashCameraPose(camera);
  if (readPasses.some(p => p.width !== actualW || p.height !== actualH)) return {...base, pixels:null};
  const on1Top = _downsampleTopDown(_flipTopDown(on1Raw, actualW, actualH), actualW, actualH, w, h);
  const offTop = _downsampleTopDown(_flipTopDown(offRaw, actualW, actualH), actualW, actualH, w, h);
  const on2Top = _downsampleTopDown(_flipTopDown(on2Raw, actualW, actualH), actualW, actualH, w, h);

  // Commit the actual exported bytes in the still-held draw callback; a separately
  // persisted image triplet is later checked against this producer-side receipt.
  const ownerAtDraw = receipts?.bindings?.get(instanceId)?.owner;
  const id = {scene_id:base.scene_id,epoch:base.epoch,state_seq:base.state_seq,render_frame_id:base.render_frame_id,
    rendered_terrain_version:base.rendered_terrain_version, camera_hash:camBefore,
    instance_id:base.instance_id, source_event_id:base.source_event_id, part_ids:base.part_ids,
    cast_id:base.cast_id, target_id:base.target_id};
  let receipt = null;
  if (globalThis.crypto?.subtle && Array.isArray(ownerAtDraw) && ownerAtDraw.length === 2) {
    const hashes = await Promise.all([on1Top,offTop,on2Top].map(async a => {
      const b = new Uint8Array(await crypto.subtle.digest("SHA-256",a));
      return Array.from(b,x=>x.toString(16).padStart(2,"0")).join("");
    }));
    const mask = base.geometry_mask;
    receipt = {identity:id, width:w, height:h, hashes, read_passes:readPasses,
      mask_read:mask ? {width:mask.width,height:mask.height,mode:"geometry_sync"} : null};
  }
  return {
    ...base,
    draw_receipt:receipt,
    camera_hash_after: camAfter,
    readback_mode: readMode,
    capture_ms: Number((performance.now() - t0).toFixed(2)),
    pixels: {
      width: w,
      height: h,
      on1_b64: _toBase64(on1Top),
      off_b64: _toBase64(offTop),
      on2_b64: _toBase64(on2Top),
    },
  };
}
