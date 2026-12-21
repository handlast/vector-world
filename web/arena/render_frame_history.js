// Optional record of completed player draws, not a recording of pixels or presentation.
const CAPACITY = 180, EXPORT_LIMIT = 24;
const uint = n => Number.isSafeInteger(n) && n >= 0;
const matrix = a => a?.length === 16 && Array.prototype.every.call(a, Number.isFinite) ? Array.from(a) : null;

export function createRenderFrameHistory() {
  const ring = new Array(CAPACITY);
  const session = Array.from(crypto.getRandomValues(new Uint32Array(4)), n => n.toString(16).padStart(8,'0')).join('');
  let generation = 0, segment = session + '/0', epoch = null;
  let next = 0, size = 0, evicted = 0;
  const at = i => ring[(next - size + i + CAPACITY) % CAPACITY];
  function reset() {
    ring.fill(undefined);
    segment = session + '/' + (++generation); epoch = null; next = size = evicted = 0;
  }
  function info() {
    return {enabled:true, segment, epoch, capacity:CAPACITY, export_limit:EXPORT_LIMIT, retained:size, evicted,
      first_render_frame_id:size ? at(0).render_frame_id : null,
      last_render_frame_id:size ? at(size-1).render_frame_id : null};
  }
  function read(q) {
    if (q == null) return info();
    const result = (status, frames=[], truncated=false) => ({status, frames:structuredClone(frames), truncated,
      earlier_records_evicted: q.segment === segment && evicted > 0 && size > 0 && Number.isFinite(q.from_ms) && q.from_ms < at(0).page_ms});
    if (q.segment !== segment) return result('unknown_segment');
    const exact = q.render_frame_id !== undefined;
    if (exact && (!uint(q.render_frame_id) || q.from_ms !== undefined || q.to_ms !== undefined)) return result('invalid_query');
    if (!exact && !(Number.isFinite(q.from_ms) && Number.isFinite(q.to_ms) && q.from_ms <= q.to_ms)) return result('invalid_query');
    const rows = [];
    for (let i=0; i<size; ++i) {
      const f = at(i);
      if (exact ? f.render_frame_id === q.render_frame_id : f.page_ms >= q.from_ms && f.page_ms <= q.to_ms) {
        if (rows.length === EXPORT_LIMIT) return result('ok', rows, true);
        rows.push(f);
      }
    }
    return result(rows.length ? 'ok' : 'not_retained', rows);
  }
  return {
    read, reset,
    record(receipt, ms, camera, canvas, mode) {
      if (!uint(receipt?.render_frame_id) || !Number.isFinite(ms)) return;
      if (uint(receipt.epoch) && epoch !== null && receipt.epoch !== epoch) reset();
      if (uint(receipt.epoch)) epoch = receipt.epoch;
      const frame = {...receipt, terrain_provenance:{...receipt.terrain_provenance}, segment, page_ms:ms,
        camera:{mode:typeof mode === 'string' && mode.length <= 24 ? mode : null,
          world:matrix(camera?.matrixWorld?.elements), projection:matrix(camera?.projectionMatrix?.elements),
          viewport_px:uint(canvas?.width) && uint(canvas?.height) ? [canvas.width, canvas.height] : null},
        pixel_contribution:'not_measured'};
      if (size === CAPACITY) ++evicted; else ++size;
      ring[next] = frame; next = (next+1)%CAPACITY;
    },
  };
}
