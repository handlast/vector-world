// Appended only in the isolated /playtest acceptance browser. No GPU readback.
// Snapshot any simple registered isolated target mesh at its actual draw call
// without hardcoding a skill name or filtering strictly to "flight".
let cameraOnlySubject = null;
window.registerCameraOnlyProp = () => {
  const p = state.practice_prop;
  if (!p?.instance_id || !p.event_id || p.cast_id != null || cameraOnlySubject)
    throw new Error("Expected one uncast fixture prop");
  window.practiceProp();
  cameraOnlySubject = Object.freeze({id:p.instance_id,event_id:p.event_id});
  return cameraOnlySubject;
};
const cameraOnlyPoseByReceipt = new WeakMap();
const measureCameraOnlyDraw = evidenceRegistry.measureFrame.bind(evidenceRegistry);
evidenceRegistry.measureFrame = (renderer, drawCamera, drawScene, meta, render) => {
  const allowed = new Set(), poses = new Map();
  const ent = cameraOnlySubject && evidenceRegistry.get(cameraOnlySubject.id);
  if (ent?.isolatedTargetOnly && ent.sourceEventId === cameraOnlySubject.event_id) {
    for (const root of ent.nodes) root.traverse(node => {
      if (allowed.size < 64 && node.isMesh && !node.isInstancedMesh &&
          !node.isBatchedMesh && !node.geometry?.isInstancedBufferGeometry) allowed.add(node);
    });
  }
  const drawOriginalBuffer = renderer.renderBufferDirect;
  if (typeof drawOriginalBuffer !== "function" || !allowed.size) {
    return measureCameraOnlyDraw(renderer, drawCamera, drawScene, meta, render);
  }
  renderer.renderBufferDirect = function(...args) {
    const [cam, world, , , node] = args;
    if (cam !== drawCamera || world !== drawScene || !allowed.has(node)) {
      return drawOriginalBuffer.apply(this, args);
    }
    const before = this.info.render.calls, matrix = Array.from(node.matrixWorld.elements);
    const value = drawOriginalBuffer.apply(this, args);
    if (this.info.render.calls > before) {
      const earlier = poses.get(node);
      if (earlier === undefined) poses.set(node, matrix);
      else if (!earlier || earlier.some((x, i) => x !== matrix[i])) poses.set(node, null);
    }
    return value;
  };
  try {
    const receipt = measureCameraOnlyDraw(renderer, drawCamera, drawScene, meta, render);
    cameraOnlyPoseByReceipt.set(receipt, poses);
    return receipt;
  } finally {
    renderer.renderBufferDirect = drawOriginalBuffer;
  }
};
window.readCameraOnlyDraw = ({after, waitMs}) => {
  let timer, expired = false;
  const missing = new Promise((_, reject) => {
    timer = setTimeout(() => {
      expired = true;
      reject(new Error("No requested player draw in time"));
    }, waitMs);
  });
  return Promise.race([missing, __vwDiag.withRenderedFrame(async () => {
    if (expired) return null;
    const obs = await __vwDiag.quickObserve();
    const stamp = obs.frame_id, h = __vwDiag.frameHistory();
    if (obs.snapshot_status !== "matched_frame" || !h.enabled ||
        !Number.isSafeInteger(stamp?.render_frame_id) ||
        stamp.state_seq <= after) return null;
    const found = __vwDiag.frameHistory({segment:h.segment, render_frame_id:stamp.render_frame_id});
    const row = found.status === "ok" && found.frames.length === 1 ? found.frames[0] : null;
    const draw = playerDrawReceipts;
    const keys = ["epoch", "state_seq", "render_frame_id", "rendered_terrain_version"];
    const prov = ["status", "reason", "scene_id", "applied_state_seq"];
    const equal = (a, b) => a?.length === 16 && b?.length === 16 && a.every((x, i) => Number.isFinite(x) && x === b[i]);
    if (!playerActorId || !row || !draw?.draws || row.terrain_alignment !== "matched" ||
        !keys.every(k => Number.isSafeInteger(row[k]) && row[k] === draw.meta[k] &&
          row[k] === stamp[k === "rendered_terrain_version" ? "terrain_version" : k]) ||
        !prov.every(k => row.terrain_provenance?.[k] === obs.terrain_provenance?.[k] &&
          row.terrain_provenance?.[k] === draw.meta.terrain_provenance?.[k]) ||
        !equal(row.camera?.world, draw.view?.elements) || !equal(row.camera?.projection, draw.projection?.elements)) return null;
    const object = obs.objects.find(o => cameraOnlySubject && o.id === cameraOnlySubject.id &&
       o.event_id === cameraOnlySubject.event_id && o.source_event_id === cameraOnlySubject.event_id &&
       o.cast_id === null && o.render_state === "submitted_isolated");
    const binding = object && draw.bindings.get(object.id);
    if (!binding || binding.source !== object.event_id) return null;
    const leaves = [], drawnPoses = cameraOnlyPoseByReceipt.get(draw);
    for (const node of binding.objects) {
      if (!draw.draws.has(node)) continue;
      if (draw.draws.get(node) !== 1 || !node.isMesh || node.isInstancedMesh ||
          node.isSkinnedMesh || node.morphTargetInfluences?.length || node.isBatchedMesh ||
          node.geometry?.isInstancedBufferGeometry) return null;
      const world = drawnPoses?.get(node);
      if (!world) return null;
      if (!equal(world, world)) return null;
      leaves.push({id:node.uuid, world_matrix:world, world_xyz:world.slice(12,15)});
    }
    return leaves.length > 0 ? {frame:row, draw_receipt:{
      ...Object.fromEntries(keys.map(k=>[k,draw.meta[k]])), scene_id:draw.meta.terrain_provenance.scene_id,
      applied_state_seq:draw.meta.terrain_provenance.applied_state_seq,
      observer_actor_id:playerActorId, instance_id:cameraOnlySubject.id, source_event_id:binding.source
    }, object:{
      id:object.id, event_id:object.event_id, source_event_id:object.source_event_id, cast_id:object.cast_id,
      phase:object.phase, screen_zone_9:object.screen_zone_9, in_frustum:object.in_frustum,
      render_state:object.render_state, submitted_mesh_world_poses:leaves.sort((a,b)=>a.id.localeCompare(b.id))
    }} : null;
  })]).finally(() => clearTimeout(timer));
};
