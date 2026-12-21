// One source of terrain truth, independent of history storage. VEC1 remains
// unchanged: a negotiated socket places a 16-byte VWT1 identity before it.
import { vectorFrameHeader } from "./vec1_scene_snapshot_gate.js";

export const TERRAIN_ENVELOPE_MAGIC = 0x31545756; // VWT1
const HEADER_BYTES = 16;
const uint = v => Number.isSafeInteger(v) && v >= 0;
const valid = (stamp, scene) => uint(stamp?.epoch) && uint(stamp?.state_seq) &&
  uint(stamp?.terrain_version) && typeof stamp.expects_vector_frame === "boolean" &&
  typeof scene === "string" && scene.length > 0 && stamp.scene_id === scene;
const idOf = (stamp,scene) => valid(stamp,scene) ?
  {epoch:stamp.epoch,seq:stamp.state_seq,version:stamp.terrain_version,
    expects:stamp.expects_vector_frame,scene} : null;
const equals = (a,b) => a && b && a.epoch === b.epoch && a.seq === b.seq &&
  a.version === b.version && a.scene === b.scene;

export class TerrainApplyReceipt {
  constructor() { this.boundary("no_connection"); }
  boundary(reason) {
    this.lastWire = this.pending = this.current = this.applied = null;
    this.fault = reason;
  }
  worldCleared(scene) {
    this.applied = null;
    this.current = null;
    this.fault ??= "waiting_for_full_snapshot";
    // Staged scene commit must not discard the exact already-received full frame.
    if (this.lastWire?.scene !== scene) this.pending = null;
  }
  wireState(stamp,scene) {
    if (this.pending) this.fault = "missing_vector";
    const next = idOf(stamp,scene);
    if (this.lastWire && next && next.seq <= this.lastWire.seq) {
      this.fault = "non_monotonic_state";
      this.pending = this.lastWire = null;
      return;
    }
    this.lastWire = next;
    this.pending = next?.expects ? next : null;
    if (!next) this.fault = "missing_state_stamp";
  }
  state(stamp,scene) { this.current = idOf(stamp,scene); }

  // A packet is passed as an object through staging; its exact decoded VEC1
  // buffer is consumed by both renderer and receipt, never paired by timing.
  receive(raw) {
    const view = new DataView(raw);
    const tagged = raw.byteLength >= 4 && view.getUint32(0,true) === TERRAIN_ENVELOPE_MAGIC;
    if (!tagged) {
      this.fault = "untagged_vector";
      return {buffer:raw,offset:0,identity:null,header:vectorFrameHeader(raw)};
    }
    if (raw.byteLength < HEADER_BYTES + 24) {
      this.fault = "invalid_vector_envelope";
      return {buffer:null,offset:0,identity:null,header:null};
    }
    const header = vectorFrameHeader(raw, HEADER_BYTES);
    const [epoch,seq,version] = [4,8,12].map(offset=>view.getUint32(offset,true));
    const expected = this.pending;
    const exact = Boolean(expected && epoch === expected.epoch && seq === expected.seq && version === expected.version);
    let identity = null;
    if (!header) this.fault = "invalid_vec1_layout";
    else if (!exact) this.fault = expected ? "wrong_vector_identity" :
      this.lastWire && seq === this.lastWire.seq ? "duplicate_or_unexpected_vector" : "no_matching_state_for_vector";
    else { identity = expected; this.pending = null; }
    return {buffer:raw,offset:HEADER_BYTES,identity,header};
  }

  noteApply(packet,scene,success) {
    const {identity,header} = packet;
    if (packet.consumed) { this.fault = "reused_applied_packet"; return; }
    packet.consumed = true;
    const full = Boolean(header && (header[1] & 1));
    if (!success) { this.fault = "vector_apply_rejected"; return; }
    if (!identity) { this.fault ??= "unidentified_applied_vector"; return; }
    if (scene !== identity.scene || !equals(this.current,identity)) {
      this.fault = "vector_state_or_scene_mismatch";
      return;
    }
    if (full) {
      this.applied = identity;
      this.fault = null;
      return;
    }
    if (!this.applied || this.applied.scene !== scene || this.applied.epoch !== identity.epoch) {
      this.fault ??= "missing_full_baseline";
      return;
    }
    if (identity.version !== this.applied.version+1 || identity.seq <= this.applied.seq) {
      this.fault ??= "vector_version_gap";
      return;
    }
    // A delta cannot clear an earlier ambiguous application or missing frame.
    if (!this.fault) this.applied = identity;
  }

  frame(renderFrameId,scene) {
    const s = this.current, a = this.applied;
    const aligned = !this.fault && s && a && s.scene === scene &&
      s.epoch === a.epoch && s.scene === a.scene && s.version === a.version &&
      (s.seq === a.seq || (s.seq > a.seq && !s.expects)) &&
      (!this.pending || s.seq < this.pending.seq);
    const reason = aligned ? null : this.pending ?
      (this.fault && !["new_connection","restart_ack","waiting_for_full_snapshot"].includes(this.fault) ?
        this.fault : "waiting_for_vector") :
      this.fault ?? (!s ? "missing_applied_state" : "applied_terrain_mismatch");
    return {
      epoch:s?.epoch ?? null, state_seq:s?.seq ?? null, render_frame_id:renderFrameId,
      state_terrain_version:s?.version ?? null, rendered_terrain_version:aligned ? a.version : null,
      terrain_alignment:aligned ? "matched" : "unknown",
      terrain_provenance:{status:aligned ? "matched" : "unknown",reason,scene_id:scene,
        applied_state_seq:aligned ? a.seq : null},
    };
  }
}
