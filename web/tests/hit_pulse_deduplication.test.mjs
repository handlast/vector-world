import test from "node:test";
import assert from "node:assert/strict";
import { ImpactPulseTracker } from "../arena/hit_pulse_deduplication.js";

test("each confirmed hit plays once regardless of changing captions", () => {
  const track = new ImpactPulseTracker();
  assert.equal(track.consume({ seq: 7, kind: "black_flash", remaining: 0.08 }), "black_flash");
  assert.equal(track.consume({ seq: 7, kind: "black_flash", remaining: 0.04, message: "different caption" }), null);
  assert.equal(track.consume(null), null);
  assert.equal(track.consume({ seq: 7, kind: "black_flash", remaining: 0.04 }), null);
  assert.equal(track.consume({ seq: 8, kind: "black_flash", remaining: 0.06 }), "black_flash");
  assert.equal(track.consume({ seq: 9, kind: "impact", remaining: 0.05 }), "impact");
});

test("legacy active timers use a rising edge and reset on a new scene", () => {
  const track = new ImpactPulseTracker();
  assert.equal(track.consume({ kind: "impact", remaining: 0.05 }), "impact");
  assert.equal(track.consume({ kind: "black_flash", remaining: 0.04 }), null);
  track.consume(null);
  assert.equal(track.consume({ kind: "black_flash", remaining: 0.04 }), "black_flash");
  track.consume({ seq: 8, kind: "impact", remaining: 0.04 });
  track.reset();
  assert.equal(track.consume({ seq: 1, kind: "impact", remaining: 0.04 }), "impact");
});
