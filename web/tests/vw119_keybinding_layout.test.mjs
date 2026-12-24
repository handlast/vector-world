import test from "node:test";
import assert from "node:assert/strict";
import {
  ACTION_REGISTRY,
  FIGHTER_SKILL_PROFILES,
  LAYOUT_STORAGE_KEY,
  PRESET_LEGACY,
  PRESET_APEX,
  validateLayout,
  auditFighterReachability,
  resolveFighterAction,
  rebindAction,
  loadLayout,
  saveLayout,
  migrateStoredLayout,
  createKeybindingResolver,
  getActionDisplayLabel,
  normalizeInputCode,
} from "../keybinding_layout.js";
import { arenaKey, isDuelKey, roundKeyCommand } from "../fps_controls.js";

test("legacy (default) and apex presets are both valid and conflict-free", () => {
  const legacyCheck = validateLayout(PRESET_LEGACY);
  const apexCheck = validateLayout(PRESET_APEX);
  assert.equal(legacyCheck.valid, true, JSON.stringify(legacyCheck.errors));
  assert.equal(apexCheck.valid, true, JSON.stringify(apexCheck.errors));
  assert.deepEqual(legacyCheck.conflicts, []);
  assert.deepEqual(apexCheck.conflicts, []);
  assert.equal(PRESET_LEGACY.bindings.round_restart.length, 1);
  assert.equal(PRESET_APEX.bindings.round_restart.length, 1);
  assert.equal(PRESET_LEGACY.bindings.round_restart[0], "KeyN");
  assert.equal(PRESET_APEX.bindings.round_restart[0], "KeyN");
});

test("all fighters keep 100% of original skill slots and parkour actions in both presets", () => {
  for (const preset of [PRESET_LEGACY, PRESET_APEX]) {
    const audit = auditFighterReachability(preset);
    for (const fighter of Object.keys(FIGHTER_SKILL_PROFILES)) {
      assert.equal(audit[fighter].ok, true, `${preset.presetId}:${fighter} missing ${audit[fighter].missingSlots}`);
      assert.equal(audit[fighter].tacticalBound, true);
      assert.equal(audit[fighter].ultimateBound, true);
    }
    // Parkour reachability
    assert.ok(preset.bindings.sprint_traverse.length > 0);
    assert.ok(preset.bindings.move_jump.length > 0);
    assert.ok(preset.bindings.move_dash.length > 0);
    assert.ok(preset.bindings.move_slide.length > 0);
  }
  // Never fabricate ultimate slot for rift_runner
  const rrUlt = resolveFighterAction("skill_ultimate", "rift_runner");
  assert.equal(rrUlt.kind, "noop");
  assert.equal(rrUlt.reason, "unsupported_for_fighter");
  // Gojo / Sukuna / Yuta resolve tactical & ultimate to real slots
  for (const fighter of ["gojo_satoru", "ryomen_sukuna", "yuta_okkotsu"]) {
    assert.equal(resolveFighterAction("skill_tactical", fighter).slot, "1");
    assert.equal(resolveFighterAction("skill_ultimate", fighter).slot, "5");
  }
});

test("COUNTEREXAMPLE: validator rejects reusing round_restart key, forbidden restart keys, and Q/Z collisions", () => {
  // 1. Reusing KeyN for dash must be rejected
  const reusedN = rebindAction(PRESET_LEGACY, "move_dash", ["KeyN"]);
  assert.equal(reusedN.ok, false);
  assert.ok(reusedN.errors.some((e) => e.code === "RESTART_KEY_REUSED"));

  // 2. Binding round_restart to combat/movement key (KeyR or Space or KeyQ) must be rejected
  for (const badKey of ["KeyR", "Space", "KeyQ", "KeyZ", "KeyW", "Mouse0"]) {
    const res = rebindAction(PRESET_APEX, "round_restart", [badKey]);
    assert.equal(res.ok, false, `round_restart on ${badKey} must fail`);
  }

  // 3. Multi-key round_restart must be rejected
  const multiRestart = rebindAction(PRESET_LEGACY, "round_restart", ["KeyN", "KeyM"]);
  assert.equal(multiRestart.ok, false);
  assert.ok(multiRestart.errors.some((e) => e.code === "RESTART_MUST_BE_SINGLE_KEY"));

  // 4. Binding Apex Q tactical AND dash to KeyQ must be rejected
  const qCollision = rebindAction(PRESET_APEX, "move_dash", ["KeyQ"]);
  assert.equal(qCollision.ok, false);
  assert.ok(qCollision.errors.some((e) => e.code === "KEY_CONFLICT"));

  // 5. saveLayout must refuse invalid layout without writing to storage
  let writes = 0;
  const storage = { setItem() { writes++; } };
  const badSave = saveLayout({ schemaVersion: 1, presetId: "custom", bindings: { ...PRESET_APEX.bindings, move_dash: ["KeyQ"] } }, storage);
  assert.equal(badSave.ok, false);
  assert.equal(badSave.persisted, false);
  assert.equal(writes, 0);
});

test("multi-key combos (W+Shift+Ctrl, Space, Q, Z, mouse), physical digit normalization, and standalone Ctrl vs Ctrl+R", () => {
  const resolver = createKeybindingResolver(PRESET_APEX);
  const ctx = { cameraMode: "player", fighterPreset: "gojo_satoru" };

  // W + Shift + Ctrl combo
  const w = resolver.resolveKeyDown({ code: "KeyW", key: "w" }, ctx);
  const shift = resolver.resolveKeyDown({ code: "ShiftLeft", key: "Shift", shiftKey: true }, ctx);
  const ctrl = resolver.resolveKeyDown({ code: "ControlLeft", key: "Control", ctrlKey: true }, ctx);
  assert.equal(w.actionId, "move_forward");
  assert.equal(shift.actionId, "sprint_traverse");
  assert.equal(ctrl.reason, "wait_for_standalone_ctrl_release");
  assert.deepEqual(new Set(resolver.getHeldActions()), new Set(["move_forward", "sprint_traverse"]));

  // Browser combo Ctrl+R must NEVER trigger game rct_recovery or slide
  const ctrlR = resolver.resolveKeyDown({ code: "KeyR", key: "r", ctrlKey: true }, ctx);
  assert.equal(ctrlR.type, "ignore");
  assert.equal(ctrlR.reason, "ctrl_combo");

  // Alt+Tab must be ignored
  const altTab = resolver.resolveKeyDown({ code: "Tab", key: "Tab", altKey: true }, ctx);
  assert.equal(altTab.type, "ignore");
  assert.equal(altTab.reason, "os_modifier");

  // Space / Q / Z / E / V / LMB / RMB in Apex
  assert.equal(resolver.resolveKeyDown({ code: "Space", key: " " }, ctx).actionId, "move_jump");
  const q = resolver.resolveKeyDown({ code: "KeyQ", key: "q" }, ctx);
  assert.equal(q.actionId, "skill_tactical");
  assert.equal(q.slot, "1");
  const z = resolver.resolveKeyDown({ code: "KeyZ", key: "z" }, ctx);
  assert.equal(z.actionId, "skill_ultimate");
  assert.equal(z.slot, "5");
  assert.equal(resolver.resolveKeyDown({ code: "KeyE", key: "e" }, ctx).actionId, "move_dash");
  assert.equal(resolver.resolveKeyDown({ code: "KeyV", key: "v" }, ctx).actionId, "attack_primary");
  assert.equal(resolver.resolveKeyDown({ code: "Mouse0", button: 0 }, ctx).reason, "action_already_down");
  assert.equal(resolver.resolveKeyDown({ code: "Mouse2", button: 2 }, ctx).type, "noop");

  // Shift+2 asymmetric digit release matches fps_controls.arenaKey
  assert.equal(normalizeInputCode({ code: "Digit2", key: "@" }), "Digit2");
  assert.equal(arenaKey({ code: "Digit2", key: "@" }), "2");
  const d2 = resolver.resolveKeyDown({ code: "Digit2", key: "@", shiftKey: true }, ctx);
  assert.equal(d2.actionId, "skill_slot_2");
  assert.equal(d2.slot, "2");
  const d2Up = resolver.resolveKeyUp({ code: "Digit2", key: "2" });
  assert.equal(d2Up.reason, "discrete_release");

  // Auto-repeat suppressed on discrete restart & dash
  assert.equal(resolver.resolveKeyDown({ code: "KeyN", key: "n", repeat: true }, ctx).reason, "repeat_suppressed");
  assert.equal(resolver.resolveKeyDown({ code: "KeyE", key: "e", repeat: true }, ctx).reason, "repeat_suppressed");
});

test("blur, visibility hidden, Escape, pointerlock exit, chat input, IME, and disconnect release keys and prevent accidental restart", () => {
  const resolver = createKeybindingResolver(PRESET_LEGACY);
  const ctx = { cameraMode: "player", fighterPreset: "ryomen_sukuna" };

  // Chat input & IME typing never trigger actions (including N!)
  const inputTarget = { tagName: "INPUT", closest: () => ({}) };
  assert.equal(resolver.resolveKeyDown({ code: "KeyN", key: "n", target: inputTarget }, ctx).reason, "editable_target");
  assert.equal(resolver.resolveKeyDown({ code: "KeyQ", key: "q", isComposing: true }, ctx).reason, "ime_composing");

  // Hold movement + sprint + skill
  resolver.resolveKeyDown({ code: "KeyW", key: "w" }, ctx);
  resolver.resolveKeyDown({ code: "ShiftLeft", key: "Shift" }, ctx);
  assert.equal(resolver.getHeldActions().length, 2);

  // Escape releases held keys without restarting
  const esc = resolver.resolveKeyDown({ code: "Escape", key: "Escape" }, ctx);
  assert.equal(esc.type, "system_escape");
  assert.deepEqual(resolver.getHeldActions(), []);

  // Blur / visibilitychange / pointerlock / disconnect all clear held keys
  for (const trigger of ["onBlur", "onVisibilityHidden", "onPageHide", "onPointerLockExit", "onDisconnect", "onFocusInEditable"]) {
    resolver.resolveKeyDown({ code: "KeyW", key: "w" }, ctx);
    assert.equal(resolver.getHeldActions().length, 1);
    resolver[trigger]();
    assert.equal(resolver.getHeldActions().length, 0, `${trigger} must release held keys`);
  }

  // VW-114 disconnectedRound: combat/move keys blocked; ONLY explicit non-repeat N passes
  const dc = { cameraMode: "player", fighterPreset: "gojo_satoru", disconnectedRound: true };
  assert.equal(resolver.resolveKeyDown({ code: "KeyW", key: "w" }, dc).reason, "disconnected_round");
  assert.equal(resolver.resolveKeyDown({ code: "KeyR", key: "r" }, dc).reason, "disconnected_round");
  assert.equal(resolver.resolveKeyDown({ code: "KeyN", key: "n", repeat: true }, dc).reason, "disconnected_round");
  const validDcRestart = resolver.resolveKeyDown({ code: "KeyN", key: "n", repeat: false }, dc);
  assert.equal(validDcRestart.type, "action");
  assert.equal(validDcRestart.actionId, "round_restart");
  assert.equal(validDcRestart.restartAfterDisconnect, true);

  // Parity with fps_controls.roundKeyCommand & isDuelKey (VW-114 preserved)
  assert.deepEqual(roundKeyCommand("n", "player", { winner: "", actors: [] }, "p"), { type: "reset" });
  assert.equal(isDuelKey("n"), false);
  assert.equal(isDuelKey("r"), false);
  assert.equal(ACTION_REGISTRY.round_restart.canTransferControl, false);
  assert.equal(ACTION_REGISTRY.rct_recovery.canTransferControl, false);
});

test("storage errors, corrupt JSON, and v0 legacy migration fall back safely without throwing", () => {
  // Throwing storage
  const broken = {
    getItem() { throw new Error("SecurityError"); },
    setItem() { throw new Error("QuotaExceededError"); },
  };
  const loadedBroken = loadLayout(broken);
  assert.equal(loadedBroken.layout.presetId, "legacy");
  assert.equal(loadedBroken.source, "fallback_error");

  const saveBroken = saveLayout(PRESET_APEX, broken);
  assert.equal(saveBroken.ok, true);
  assert.equal(saveBroken.persisted, false);
  assert.match(saveBroken.warning, /storage_write_failed/);

  // Corrupt JSON
  const corrupt = { getItem: () => "{not-json" };
  assert.equal(loadLayout(corrupt).layout.presetId, "legacy");

  // v0 migration
  const mig = migrateStoredLayout({ preset: "apex", overrides: { dash: "KeyE" } });
  assert.equal(mig.migrated, true);
  assert.equal(mig.layout.presetId, "apex");
  assert.deepEqual(mig.layout.bindings.move_dash, ["KeyE"]);

  // Tampered stored conflict falls back to safe base preset
  const tampered = migrateStoredLayout({
    schemaVersion: 1,
    presetId: "apex",
    bindings: { ...PRESET_APEX.bindings, move_dash: ["KeyN"] },
  });
  assert.equal(tampered.migrated, true);
  assert.equal(validateLayout(tampered.layout).valid, true);
  assert.deepEqual(tampered.layout.bindings.move_dash, ["KeyE"]);

  // HUD label helper stays synchronized
  assert.equal(getActionDisplayLabel(PRESET_LEGACY, "move_dash"), "Q");
  assert.equal(getActionDisplayLabel(PRESET_LEGACY, "move_slide"), "Z");
  assert.equal(getActionDisplayLabel(PRESET_APEX, "move_dash"), "E");
  assert.equal(getActionDisplayLabel(PRESET_APEX, "move_slide"), "Ctrl");
  assert.equal(getActionDisplayLabel(PRESET_APEX, "skill_tactical"), "Q");
  assert.equal(getActionDisplayLabel(PRESET_APEX, "skill_ultimate"), "Z");
  assert.equal(LAYOUT_STORAGE_KEY, "vw.keybinding.v1");
});
