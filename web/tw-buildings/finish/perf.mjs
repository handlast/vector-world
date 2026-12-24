// Measurement helpers: GPU timer queries, upload byte counters, percentile summaries, long-task capture.
export class UploadMeter {
  constructor() { this.bytes = 0; this.calls = 0; this.by = {}; this._mark = { bytes: 0, calls: 0, by: {} }; }
  install() {
    const P = WebGL2RenderingContext.prototype, self = this;
    if (P.__meterInstalled) return P.__meter;
    const size = (v, fallback = 0) => (v && v.byteLength !== undefined) ? v.byteLength : fallback;
    const wrap = (name, f) => { const o = P[name]; P[name] = function (...a) { let b = 0; try { b = f(a); } catch { b = 0; } self.bytes += b; self.calls++; self.by[name] = (self.by[name] ?? 0) + b; return o.apply(this, a); }; };
    wrap('bufferData', a => typeof a[1] === 'number' ? a[1] : size(a[1]));
    wrap('bufferSubData', a => size(a[2]));
    wrap('texImage2D', a => a.length >= 9 ? size(a[8], a[3] * a[4] * 4) : (a[5]?.width ?? 0) * (a[5]?.height ?? 0) * 4);
    wrap('texSubImage2D', a => a.length >= 9 ? size(a[8], a[4] * a[5] * 4) : (a[6]?.width ?? 0) * (a[6]?.height ?? 0) * 4);
    wrap('texImage3D', a => size(a[9], a[3] * a[4] * a[5] * 4));
    wrap('texSubImage3D', a => size(a[10], a[5] * a[6] * a[7] * 4));
    P.__meterInstalled = true; P.__meter = this;
    return this;
  }
  mark() {
    const d = { bytes: this.bytes - this._mark.bytes, calls: this.calls - this._mark.calls, by: {} };
    for (const k of Object.keys(this.by)) { const v = this.by[k] - (this._mark.by[k] ?? 0); if (v) d.by[k] = v; }
    this._mark = { bytes: this.bytes, calls: this.calls, by: { ...this.by } };
    return d;
  }
}

export function pct(arr, p) {
  if (!arr.length) return null;
  const a = [...arr].sort((x, y) => x - y);
  return a[Math.min(a.length - 1, Math.max(0, Math.ceil(p * a.length) - 1))];
}
export function summarize(arr) {
  if (!arr.length) return { n: 0, p50: 'UNTESTED', p95: 'UNTESTED', p99: 'UNTESTED', max: 'UNTESTED' };
  const r = (v) => Math.round(v * 1000) / 1000;
  return { n: arr.length, p50: r(pct(arr, .5)), p95: r(pct(arr, .95)), p99: r(pct(arr, .99)), max: r(Math.max(...arr)), mean: r(arr.reduce((s, v) => s + v, 0) / arr.length) };
}

export class FramePerf {
  constructor(renderer) {
    this.r = renderer; this.gl = renderer.getContext();
    this.ext = this.gl.getExtension('EXT_disjoint_timer_query_webgl2');
    this.pending = []; this.reset();
    this.longTasks = [];
    try { new PerformanceObserver(l => { for (const e of l.getEntries()) this.longTasks.push({ t: e.startTime, d: e.duration }); }).observe({ entryTypes: ['longtask'] }); } catch { /* unsupported */ }
  }
  reset() { this.cpuRender = []; this.cpuFrame = []; this.gpu = []; this.interval = []; this.calls = []; this.tris = []; this.disjoint = 0; this.last = 0; this.longTasks = this.longTasks ?? []; }
  beginFrame(now) { if (this.last) this.interval.push(now - this.last); this.last = now; this.f0 = performance.now(); }
  beginRender() {
    this.r0 = performance.now();
    if (this.ext && this.pending.length < 8) { const q = this.gl.createQuery(); this.gl.beginQuery(this.ext.TIME_ELAPSED_EXT, q); this.q = q; } else this.q = null;
  }
  endRender() {
    if (this.q) { this.gl.endQuery(this.ext.TIME_ELAPSED_EXT); this.pending.push(this.q); this.q = null; }
    this.cpuRender.push(performance.now() - this.r0);
    const info = this.r.info.render; this.calls.push(info.calls); this.tris.push(info.triangles);
    this.poll();
  }
  endFrame() { this.cpuFrame.push(performance.now() - this.f0); }
  poll() {
    if (!this.ext) return;
    const gl = this.gl;
    const dis = gl.getParameter(this.ext.GPU_DISJOINT_EXT);
    while (this.pending.length) {
      const q = this.pending[0];
      if (!gl.getQueryParameter(q, gl.QUERY_RESULT_AVAILABLE)) break;
      this.pending.shift();
      if (dis) this.disjoint++; else this.gpu.push(gl.getQueryParameter(q, gl.QUERY_RESULT) / 1e6);
      gl.deleteQuery(q);
    }
  }
  report(longMs = 25) {
    const lf = this.interval.filter(v => v > longMs).length;
    return {
      cpu_render_ms: summarize(this.cpuRender), cpu_frame_ms: summarize(this.cpuFrame),
      gpu_ms: this.ext ? summarize(this.gpu) : 'UNTESTED (EXT_disjoint_timer_query_webgl2 missing)',
      frame_interval_ms: summarize(this.interval),
      draw_calls: summarize(this.calls), triangles: summarize(this.tris),
      long_frames: { threshold_ms: longMs, count: lf, of: this.interval.length },
      long_tasks_ge50ms: { count: this.longTasks.length, max_ms: this.longTasks.length ? Math.round(Math.max(...this.longTasks.map(t => t.d)) * 10) / 10 : 0 },
      gpu_disjoint_samples_dropped: this.disjoint,
    };
  }
  raw() { return { cpu_render_ms: this.cpuRender, cpu_frame_ms: this.cpuFrame, gpu_ms: this.gpu, frame_interval_ms: this.interval, draw_calls: this.calls, triangles: this.tris }; }
}
