// Appended only in the isolated /playtest acceptance browser. No GPU readback.
const originalPoseByReceipt = new WeakMap();
const measureOriginalDraw = evidenceRegistry.measureFrame.bind(evidenceRegistry);
const sameOriginalValues = (a, b, n) => a?.length === n && b?.length === n &&
  a.every((x, i) => Number.isFinite(x) && x === b[i]);
evidenceRegistry.measureFrame = (renderer, drawCamera, drawScene, meta, render) => {
  const allowed = new Map(), poses = new Map();
  for (const ent of evidenceRegistry._entries.values()) {
    if (!ent.isolatedTargetOnly || ent.phase !== "flight") continue;
    for (const root of ent.nodes) root.traverse(node => {
      if (allowed.size < 64 && node.isMesh && !node.isInstancedMesh && !node.isSkinnedMesh &&
          !node.morphTargetInfluences?.length && !node.isBatchedMesh &&
          !node.geometry?.isInstancedBufferGeometry) allowed.set(node, ent.instanceId);
    });
  }
  const drawOriginalBuffer = renderer.renderBufferDirect;
  if (typeof drawOriginalBuffer !== "function" || !allowed.size) {
    return measureOriginalDraw(renderer, drawCamera, drawScene, meta, render);
  }
  const snapshot = {poses, segment:__vwDiag.frameHistory().segment, observer:playerActorId,
    mode:cameraMode, viewport:[renderer.domElement.width, renderer.domElement.height]};
  renderer.renderBufferDirect = function(...args) {
    const [cam, world, , , node] = args;
    if (cam !== drawCamera || world !== drawScene || !allowed.has(node)) {
      return drawOriginalBuffer.apply(this, args);
    }
    const before = this.info.render.calls;
    const pose = {id:node.uuid, instance:allowed.get(node), matrix:Array.from(node.matrixWorld.elements),
      view:Array.from(cam.matrixWorld.elements), projection:Array.from(cam.projectionMatrix.elements)};
    const value = drawOriginalBuffer.apply(this, args);
    if (this.info.render.calls > before) {
      const earlier = poses.get(node);
      if (earlier === undefined) poses.set(node, pose);
      else if (!earlier || earlier.id !== pose.id ||
               !["matrix","view","projection"].every(k=>sameOriginalValues(earlier[k], pose[k], 16))) {
        poses.set(node, null);
      }
    }
    return value;
  };
  try {
    const receipt = measureOriginalDraw(renderer, drawCamera, drawScene, meta, render);
    originalPoseByReceipt.set(receipt, snapshot);
    return receipt;
  } finally {
    renderer.renderBufferDirect = drawOriginalBuffer;
  }
};

// Commit to the joined identity and original geometry before releasing the
// frame. Header values are strings, safe integers and arrays of those values.
async function originalDrawDigest(receipt, pageMs, draw, leaves) {
  const header = new TextEncoder().encode(JSON.stringify(receipt, Object.keys(receipt).sort()));
  const values = [pageMs, ...draw.view.elements, ...draw.projection.elements,
    ...leaves.flatMap(p=>p.world_matrix)];
  const bytes = new Uint8Array(header.length + values.length * 8);
  bytes.set(header);
  const view = new DataView(bytes.buffer, header.length);
  values.forEach((v,i)=>view.setFloat64(i * 8, v === 0 ? 0 : v, true)); // JSON loses negative zero
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
  return Array.from(digest, x=>x.toString(16).padStart(2,"0")).join("");
}

window.readOriginalDraw = ({after, target, waitMs}) => {
  let timer, expired = false;
  const missing = new Promise((_, reject) => {
    timer = setTimeout(() => {
      expired = true;
      reject(new Error("No requested player draw in time"));
    }, waitMs);
  });
  return Promise.race([missing, __vwDiag.withRenderedFrame(async () => {
    if (expired) return null;
    clearTimeout(timer);
    const draw = playerDrawReceipts, captured = originalPoseByReceipt.get(draw);
    if (!captured?.observer || captured.mode !== "player" || !draw?.draws) return null;
    const obs = await __vwDiag.quickObserve();
    const stamp = obs.frame_id, h = __vwDiag.frameHistory();
    if (draw !== playerDrawReceipts || captured.observer !== playerActorId || captured.segment !== h.segment ||
        obs.snapshot_status !== "matched_frame" || !h.enabled ||
        !Number.isSafeInteger(stamp?.render_frame_id) || stamp.render_frame_id <= after) return null;
    const found = __vwDiag.frameHistory({segment:h.segment, render_frame_id:stamp.render_frame_id});
    const row = found.status === "ok" && found.frames.length === 1 ? found.frames[0] : null;
    const keys = ["epoch", "state_seq", "render_frame_id", "rendered_terrain_version"];
    const prov = ["status", "reason", "scene_id", "applied_state_seq"];
    if (!row || row.segment !== captured.segment || row.terrain_alignment !== "matched" ||
        row.camera?.mode !== captured.mode || !sameOriginalValues(captured.viewport,row.camera.viewport_px,2) ||
        !keys.every(k => Number.isSafeInteger(row[k]) && row[k] === draw.meta[k] &&
          row[k] === stamp[k === "rendered_terrain_version" ? "terrain_version" : k]) ||
        !prov.every(k => row.terrain_provenance?.[k] === obs.terrain_provenance?.[k] &&
          row.terrain_provenance?.[k] === draw.meta.terrain_provenance?.[k]) ||
        !sameOriginalValues(row.camera.world, draw.view?.elements, 16) ||
        !sameOriginalValues(row.camera.projection, draw.projection?.elements, 16)) return null;
    const object = obs.objects.find(o => o.id && o.event_id && o.source_event_id === o.event_id &&
       o.render_state === "submitted_isolated" && o.phase === "flight" && o.cast_id &&
       (!target || (o.id === target.id && o.event_id === target.event_id && o.cast_id === target.cast_id)));
    const binding = object && draw.bindings.get(object.id);
    if (!binding || binding.source !== object.event_id || binding.owner?.[0] !== object.cast_id) return null;
    const leaves = [];
    for (const node of binding.objects) {
      if (!draw.draws.has(node)) continue;
      const pose = captured.poses.get(node);
      if (draw.draws.get(node) !== 1 || !pose || pose.instance !== object.id || pose.id !== node.uuid ||
          !sameOriginalValues(pose.view, draw.view.elements, 16) ||
          !sameOriginalValues(pose.projection, draw.projection.elements, 16) ||
          !pose.matrix.every(Number.isFinite)) return null;
      leaves.push({id:pose.id, world_matrix:pose.matrix, world_xyz:pose.matrix.slice(12,15)});
    }
    if (!leaves.length || new Set(leaves.map(p=>p.id)).size !== leaves.length) return null;
    leaves.sort((a,b)=>a.id.localeCompare(b.id));
    const receipt = {
      ...Object.fromEntries(keys.map(k=>[k,draw.meta[k]])), segment:captured.segment,
      scene_id:draw.meta.terrain_provenance.scene_id, applied_state_seq:draw.meta.terrain_provenance.applied_state_seq,
      observer_actor_id:captured.observer, instance_id:object.id, source_event_id:binding.source,
      cast_id:binding.owner[0], viewport_px:captured.viewport, part_ids:leaves.map(p=>p.id),
    };
    receipt.geometry_sha256 = await originalDrawDigest(receipt, row.page_ms, draw, leaves);
    return {frame:row, draw_receipt:receipt, object:{
      id:object.id, event_id:object.event_id, source_event_id:object.source_event_id, cast_id:object.cast_id,
      phase:object.phase, screen_zone_9:object.screen_zone_9, in_frustum:object.in_frustum,
      render_state:object.render_state, submitted_mesh_world_poses:leaves
    }};
  })]).finally(() => clearTimeout(timer));
};
