/**
 * Toggleable bounded (~30s at 60Hz, >=300 frames at 244Hz) ring-buffer
 * freeze/stall and unexpected round-restart diagnostics for Vector World frontend.
 * Zero per-frame console spam or screenshots. Aligns keydown/keyup -> WS send ->
 * ACK -> first_move by monotonic input_seq and world tick, plus RAF gaps,
 * LongTasks, state-frame gaps, and a sanitized lifecycle event chain (page
 * navigation/visibility, JS/WebGL context loss, socket open/close/error codes,
 * resync/reset/scene commits, player HP & destroyed_ref anchors).
 */

const RAF_CAP = 1800;
const STATE_CAP = 1800;
const TRACE_CAP = 160;
const LONGTASK_CAP = 96;
const FREEZE_CAP = 16;
const EVENT_CAP = 240;

function pct(values, p) {
  if (!values.length) return 0;
  const s = values.slice().sort((a, b) => a - b);
  const idx = Math.min(s.length - 1, Math.max(0, Math.ceil(p * s.length) - 1));
  return Number(s[idx].toFixed(3));
}

function summarize(values) {
  if (!values.length) return { n: 0, p95: 0, p99: 0, max: 0 };
  return {
    n: values.length,
    p95: pct(values, 0.95),
    p99: pct(values, 0.99),
    max: Number(Math.max(...values).toFixed(3)),
  };
}

class Ring {
  constructor(cap) {
    this.cap = cap;
    this.buf = [];
    this.head = 0;
  }
  push(item) {
    if (this.buf.length < this.cap) { this.buf.push(item); return null; }
    const old = this.buf[this.head];
    this.buf[this.head] = item;
    this.head = (this.head + 1) % this.cap;
    return old;
  }
  clear() {
    this.buf.length = 0; this.head = 0;
  }
  toArray() {
    return this.tail(this.buf.length);
  }
  tail(n) {
    const size = this.buf.length;
    const from = Math.max(0, size - n);
    const out = [];
    for (let i = from; i < size; i++) out.push(this.buf[(this.head + i) % size]);
    return out;
  }
}

export function createFreezeDiag(initialEnabled = false) {
  let enabled = Boolean(initialEnabled);
  let seq = 0;
  let lastRafAt = 0;
  let lastStateAt = 0;
  let lastVecAt = 0;
  let lastTick = null;
  let lastSceneId = null;
  let activeKeySeq = 0;
  let maxRafGapMs = 0;
  let maxStateGapMs = 0;
  let stallCount = 0;
  let eventCount = 0;
  const storageKey = "vw.freeze_diag.v114.tab.v1";
  const timeOrigin = performance.timeOrigin;
  let previousDocument = null, lastSave = -Infinity, serverPid = null, serverConn = null;
  function readPrevious() {
    try {
      const raw = sessionStorage.getItem(storageKey);
      if (!raw || raw.length > 24576) return;
      const prev = JSON.parse(raw);
      if (prev.v === 1 && Number.isFinite(prev.timeOrigin) && prev.timeOrigin !== timeOrigin &&
          Array.isArray(prev.events) && Array.isArray(prev.states)) previousDocument = prev;
    } catch { /* Browser policy or full/absent storage: still works in memory. */ }
  }
  if (enabled) readPrevious();
  let ctxConnId = null;
  let ctxSceneId = null;
  let ctxRoundId = null;

  const rafRing = new Ring(RAF_CAP);
  const stateRing = new Ring(STATE_CAP);
  const longTasks = new Ring(LONGTASK_CAP);
  const traces = new Ring(TRACE_CAP);
  const freezes = new Ring(FREEZE_CAP);
  const events = new Ring(EVENT_CAP);
  const traceBySeq = new Map();

  function recordTrace(rec) {
    const evicted = traces.push(rec);
    if (evicted) traceBySeq.delete(evicted.input_seq);
    traceBySeq.set(rec.input_seq, rec);
  }
  function boundary() {
    activeKeySeq = 0;
    traceBySeq.clear(); // Old traces remain readable; late ACKs cannot complete them.
  }
  let longTaskObserver = null;
  function ensureLongTaskObserver() {
    if (longTaskObserver || typeof PerformanceObserver === "undefined") return;
    try {
      const supported = PerformanceObserver.supportedEntryTypes || [];
      if (!supported.includes("longtask")) return;
      longTaskObserver = new PerformanceObserver((list) => {
        if (!enabled) return;
        for (const entry of list.getEntries()) {
          longTasks.push({
            t: Number(entry.startTime.toFixed(2)),
            duration_ms: Number(entry.duration.toFixed(2)),
            name: entry.name || "longtask",
          });
        }
      });
      longTaskObserver.observe({ entryTypes: ["longtask"] });
    } catch {
      longTaskObserver = null;
    }
  }
  if (enabled) ensureLongTaskObserver();

  function captureFreeze(kind, detail) {
    stallCount += 1;
    freezes.push({
      t: Number(performance.now().toFixed(2)),
      conn_id: ctxConnId,
      scene_id: ctxSceneId,
      round: ctxRoundId,
      kind,
      detail,
      event_tail: events.tail(24),
      raf_tail: rafRing.tail(24),
      state_tail: stateRing.tail(24),
      trace_tail: traces.tail(20),
      longtasks_tail: longTasks.tail(10),
    });
  }

  function recordEvent(kind, detail = null) {
    if (!enabled) return;
    eventCount += 1;
    const rec = {
      t: Number(performance.now().toFixed(2)),
      kind: String(kind),
      conn_id: detail?.conn_id ?? ctxConnId,
      server_conn_id: serverConn, server_pid: serverPid,
      scene_id: detail?.scene_id ?? ctxSceneId,
      round: detail?.round ?? ctxRoundId,
    };
    if (detail && typeof detail === "object") {
      const clean = {};
      for (const [k, v] of Object.entries(detail)) {
        if (k === "conn_id" || k === "scene_id" || k === "round") continue;
        clean[k] = v;
      }
      if (Object.keys(clean).length) rec.detail = clean;
    }
    events.push(rec);
  }

  // Tab-scoped and opt-in. Never persist key presses, text, URLs or images.
  // Save tiny periodic checkpoints, not a full-ring export on the render thread.
  function checkpoint(force = false) {
    if (!enabled || !Number.isFinite(timeOrigin)) return;
    const now = performance.now();
    if (!force && now - lastSave < 2000) return;
    lastSave = now;
    try {
      const rec = {v:1,timeOrigin,at:now,conn:serverConn,pid:serverPid,
        round:ctxRoundId, tick:lastTick, scene:lastSceneId,
        events:events.tail(24),states:stateRing.tail(6),raf:rafRing.tail(6)};
      const raw = JSON.stringify(rec);
      if (raw.length <= 24576) sessionStorage.setItem(storageKey, raw);
    } catch { /* Disabled or full quota: no gameplay effect. */ }
  }
  const api = {
    isEnabled() {
      return enabled;
    },
    boundary,
    setContext(ctx = {}) {
      if (ctx.connId !== undefined) { ctxConnId = ctx.connId; serverConn = null; serverPid = null; ctxRoundId = null; }
      if (ctx.sceneId !== undefined) ctxSceneId = ctx.sceneId;
      if (ctx.roundId !== undefined) ctxRoundId = ctx.roundId;
    },
    recordEvent, checkpoint,
    setEnabled(next) {
      if (enabled !== Boolean(next)) boundary();
      enabled = Boolean(next);
      if (enabled) { ensureLongTaskObserver(); readPrevious(); }
      else { previousDocument = null; try { sessionStorage.removeItem(storageKey); } catch {} }
    },
    clear() {
      previousDocument = null; lastSave = -Infinity;
      try { sessionStorage.removeItem(storageKey); } catch {}
      rafRing.clear();
      stateRing.clear();
      longTasks.clear();
      traces.clear();
      freezes.clear();
      events.clear();
      boundary();
      lastRafAt = 0;
      lastStateAt = 0;
      lastVecAt = 0;
      lastTick = null;
      lastSceneId = null;
      maxRafGapMs = 0;
      maxStateGapMs = 0;
      stallCount = 0;
      eventCount = 0;
    },
    onKey(eventType, key, ctx) {
      if (!enabled || !/^(?:[wasd]|n|r|shift|q|e|z|[1-9]| |arrow(?:up|down|left|right))$/.test(key)) return 0;
      seq += 1;
      const id = seq;
      activeKeySeq = id;
      const rec = {
        input_seq: id,
        event: eventType,
        key,
        physical_code: typeof ctx.physicalCode === "string" ? ctx.physicalCode.slice(0,24) : null,
        key_actor: ctx.actor ?? null,
        conn_id: ctxConnId,
        scene_id: ctxSceneId,
        round: ctxRoundId,
        t_key: Number(performance.now().toFixed(2)),
        camera: ctx.camera,
        fps_enabled: Boolean(ctx.fpsEnabled),
        scene_pending: Boolean(ctx.scenePending),
        cmd: null,
        t_send: null,
        t_ack: null,
        ack_ok: null,
        ack_reason: null,
        ack_blocked: null,
        server_tick: null,
        t_first_move: null,
        move_latency_ms: null,
        tick_moved: null,
        pos_at_send: ctx.pos ? ctx.pos.map((v) => Number(v.toFixed(3))) : null,
      };
      recordTrace(rec);
      return id;
    },
    attachSend(command, ctx) {
      if (!enabled) return null;
      const now = Number(performance.now().toFixed(2));
      let id = command.input_seq;
      if (!id) {
        const key = traceBySeq.get(activeKeySeq);
        const axis = key?.key === "w" ? command.forward : key?.key === "s" ? -command.forward
          : key?.key === "d" ? command.strafe : key?.key === "a" ? -command.strafe : 0;
        if (key && key.t_send == null && key.event === "keydown" && key.fps_enabled && !key.scene_pending
            && key.key_actor && key.key_actor === command.actor_id && command.continuous_walk && axis > 0) {
          id = activeKeySeq;
        } else {
          seq += 1;
          id = seq;
          const rec = {
            input_seq: id,
            event: "send_only",
            key: null,
            conn_id: ctxConnId,
            scene_id: ctxSceneId,
            round: ctxRoundId,
            t_key: null,
            camera: ctx.camera,
            fps_enabled: Boolean(ctx.fpsEnabled),
            scene_pending: Boolean(ctx.scenePending),
            cmd: command.type,
            t_send: null,
            t_ack: null,
            ack_ok: null,
            ack_reason: null,
            ack_blocked: null,
            server_tick: null,
            t_first_move: null,
            move_latency_ms: null,
            tick_moved: null,
            pos_at_send: ctx.pos ? ctx.pos.map((v) => Number(v.toFixed(3))) : null,
          };
          recordTrace(rec);
        }
      }
      const rec = traceBySeq.get(id);
      if (rec) {
        rec.cmd = command.type;
        rec.t_send = now;
        rec.ws_buffered = ctx.wsBuffered ?? 0;
        if (!rec.pos_at_send && ctx.pos) rec.pos_at_send = ctx.pos.map((v) => Number(v.toFixed(3)));
        rec.actor = command.actor_id ?? null;
        rec.live_walk = command.type === "player_control" && command.continuous_walk === true;
      }
      return id;
    },
    onAck(payload) {
      if (!enabled) return;
      if (Number.isInteger(payload?.diag_round)) ctxRoundId = payload.diag_round;
      const id = payload?.input_seq;
      if (!id) return;
      const rec = traceBySeq.get(id);
      if (!rec) return;
      const now = Number(performance.now().toFixed(2));
      rec.t_ack = now;
      rec.ack_ms = rec.t_send != null ? Number((now - rec.t_send).toFixed(2)) : null;
      rec.ack_ok = Boolean(payload.ok);
      rec.ack_reason = payload.reason ?? null;
      rec.ack_skill = payload.skill ?? null;
      rec.ack_blocked = typeof payload.blocked === "boolean" ? payload.blocked : null;
      rec.ack_actor = payload.actor ?? null;
      rec.ack_round = payload.diag_round ?? null;
      if (typeof payload.tick === "number") rec.server_tick = payload.tick;
    },
    onStateFrame(payload, ctx) {
      if (!enabled) return;
      const now = performance.now();
      const gap = lastStateAt > 0 ? now - lastStateAt : 0;
      lastStateAt = now;
      if (gap > maxStateGapMs) maxStateGapMs = gap;
      const session = payload?.diag_session;
      if (session && [session.pid, session.conn, session.round].every(Number.isInteger)) {
        serverPid = session.pid; serverConn = session.conn; ctxRoundId = session.round;
      }
      const sceneId = payload?.scene_id ?? ctxSceneId;
      const tick = payload?.tick ?? null;
      if (sceneId != null) ctxSceneId = sceneId;
      const envDestroyed = Number.isFinite(payload?.vector_stats?.env_destroyed)
        ? payload.vector_stats.env_destroyed : null;
      const hp = Number.isFinite(ctx.hp) ? Number(ctx.hp.toFixed(1)) : null;
      const pos = ctx.pos ? ctx.pos.map((v) => Number(v.toFixed(3))) : null;
      const rec = {
        t: Number(now.toFixed(2)),
        conn_id: ctxConnId,
        server_conn_id: serverConn, server_pid: serverPid,
        round: ctxRoundId,
        scene_id: sceneId,
        gap_ms: Number(gap.toFixed(2)),
        tick,
        sim_t: Number.isFinite(payload?.world_time) ? Number(payload.world_time.toFixed(4)) : null,
        time_scale: typeof payload?.time_scale === "number" ? Number(payload.time_scale.toFixed(3)) : null,
        camera: ctx.camera,
        scene_pending: Boolean(ctx.scenePending),
        player_controlled: ctx.playerControlled ?? null,
        pos,
        hp,
        destroyed_ref: envDestroyed,
        vec_gap_ms: lastVecAt > 0 ? Number((now - lastVecAt).toFixed(2)) : 0,
      };
      stateRing.push(rec);
      if (tick != null && lastTick != null && (tick < lastTick || (sceneId != null && lastSceneId != null && sceneId !== lastSceneId))) {
        recordEvent("state_epoch_change", {
          prev_tick: lastTick,
          tick,
          prev_scene: lastSceneId,
          scene_id: sceneId,
          hp,
          destroyed_ref: envDestroyed,
          pos,
        });
      }
      if (tick != null) lastTick = tick;
      if (sceneId != null) lastSceneId = sceneId;
      if (gap >= 200) {
        captureFreeze("state_gap", { gap_ms: rec.gap_ms, tick: rec.tick, scene_pending: rec.scene_pending });
      }
      // A new position alone proves nothing: the prior command, knockback, or
      // another fighter can move in the same frame. The walk integrator tags its own step.
      checkpoint();
      const step = payload?.diag_walk;
      const tr = step && traceBySeq.get(step.input_seq);
      if (tr?.live_walk && tr.ack_ok === true && tr.t_first_move == null
          && ctx.playerControlled && ctx.actor && ctx.actor === tr.actor && step.actor === tr.actor
          && tr.ack_actor === tr.actor && Number.isInteger(tr.ack_round) && step.round === tr.ack_round
          && Number.isInteger(tr.server_tick) && rec.tick > tr.server_tick
          && Number.isFinite(step.displacement_m) && step.displacement_m > 0) {
        tr.t_first_move = Number(now.toFixed(2));
        tr.send_to_move_ms = Number((now - tr.t_send).toFixed(2));
        if (tr.t_key != null) tr.move_latency_ms = Number((now - tr.t_key).toFixed(2));
        tr.tick_moved = rec.tick;
        tr.pos_after = pos;
        if (tr.move_latency_ms >= 350) captureFreeze("input_move_stall",
          { input_seq: tr.input_seq, move_latency_ms: tr.move_latency_ms, cmd: tr.cmd });
      }
    },
    onVecFrame(byteLength) {
      if (!enabled) return;
      lastVecAt = performance.now();
    },
    onRaf(frameStart, workMs, ctx) {
      if (!enabled) return;
      const gap = lastRafAt > 0 ? frameStart - lastRafAt : 0;
      lastRafAt = frameStart;
      if (gap > maxRafGapMs) maxRafGapMs = gap;
      const rec = {
        t: Number(frameStart.toFixed(2)),
        raf_ms: Number(gap.toFixed(2)),
        work_ms: Number(workMs.toFixed(2)),
        camera: ctx.camera,
        scene_pending: Boolean(ctx.scenePending),
        full_frame_timed_out: Boolean(ctx.fullFrameTimedOut),
        state_tick: ctx.stateTick ?? null,
        ws_buffered: ctx.wsBuffered ?? 0,
      };
      rafRing.push(rec);
      if (gap >= 120) {
        captureFreeze("raf_stall", { raf_ms: rec.raf_ms, work_ms: rec.work_ms, scene_pending: rec.scene_pending });
      }
    },
    dump() {
      const rafArr = rafRing.toArray();
      const stateArr = stateRing.toArray();
      const traceArr = traces.toArray();
      const moveLats = traceArr.map((x) => x.move_latency_ms).filter((v) => typeof v === "number");
      return {
        enabled,
        previous_document: previousDocument,
        meta: {
          conn_id: ctxConnId, // page-local socket sequence, not the server ID
          server_conn_id: serverConn, server_pid: serverPid, time_origin_ms: timeOrigin,
          scene_id: ctxSceneId,
          round: ctxRoundId,
          raf_cap: RAF_CAP,
          state_cap: STATE_CAP,
          event_cap: EVENT_CAP,
        },
        indexed_traces: traceBySeq.size,
        stall_count: stallCount,
        total_events: eventCount,
        max_raf_gap_ms: Number(maxRafGapMs.toFixed(2)),
        max_state_gap_ms: Number(maxStateGapMs.toFixed(2)),
        summary: {
          raf_ms: summarize(rafArr.map((x) => x.raf_ms).filter((v) => v > 0)),
          work_ms: summarize(rafArr.map((x) => x.work_ms)),
          state_gap_ms: summarize(stateArr.map((x) => x.gap_ms).filter((v) => v > 0)),
          input_to_move_ms: summarize(moveLats),
          send_to_move_ms: summarize(traceArr.map(t => t.send_to_move_ms).filter(Number.isFinite)),
          longtasks_count: longTasks.toArray().length,
        },
        events: events.toArray(),
        raf: rafArr,
        longtasks: longTasks.toArray(),
        state_frames: stateArr,
        input_traces: traceArr,
        freezes: freezes.toArray(),
      };
    },
  };
  return api;
}
