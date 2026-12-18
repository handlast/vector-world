import test from "node:test";
import assert from "node:assert/strict";
import { arenaKey, isDuelKey, roundKeyCommand } from "../fps_controls.js";

const live = { actors: [{ id: "p", domain_status: {} }], winner: "" };

test("N alone restarts, even when a living player still controls the winner", () => {
  for (const mode of ["player", "spectate", "cinematic", "fixed", "orbit"]) {
    for (const winner of ["", "GOJO SATORU", "RYOMEN SUKUNA", "DRAW"]) {
      const state = { ...live, winner };
      assert.deepEqual(roundKeyCommand("n", mode, state, "p"), { type: "reset" });
      assert.equal(roundKeyCommand("f", mode, state, "p"), null);
      const expected = mode === "player" && !winner ? { type: "rct_ct_recovery", actor_id: "p" } : null;
      assert.deepEqual(roundKeyCommand("r", mode, state, "p"), expected);
    }
  }
  assert.equal(roundKeyCommand("r", "player", live, ""), null);
});

test("R preserves burnout priority over simultaneous arm recovery", () => {
  const domain_status = { arm_rct: { remaining: 2.4 }, burnout_remaining: 18 };
  const state = { actors: [{ id: "p", domain_status }] };
  assert.equal(roundKeyCommand("r", "player", state, "p").type, "rct_ct_recovery");
  domain_status.burnout_remaining = 0;
  assert.equal(roundKeyCommand("r", "player", state, "p").type, "rct_arm_recovery");
});

test("sprinting preserves every physical skill digit across asymmetric release", () => {
  for (const [i, key] of [..."!@#$%^&*("].entries()) {
    const digit = String(i + 1), code = "Digit" + digit;
    assert.equal(arenaKey({ code, key }), digit);
    assert.equal(arenaKey({ code, key: digit }), digit);
    assert.equal(isDuelKey(digit), true);
  }
  assert.equal(arenaKey({ code:"KeyN", key:"N" }), "n");
  assert.equal(arenaKey({ code:"KeyR", key:"R" }), "r");
  for (const key of [..."wasdqejb ", "shift", "arrowleft"]) assert.ok(isDuelKey(key));
  for (const key of "rcgonf") assert.equal(isDuelKey(key), false);
});
