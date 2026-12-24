// VW-119: Decoupled, rebindable unified input layout resolver & validator.
// Standalone module (opt-in integration; default remains "legacy" layout).
// Preserves all fighter skills, parkour actions, and VW-114 restart isolation.

export const LAYOUT_STORAGE_KEY = "vw.keybinding.v1";
export const LAYOUT_SCHEMA_VERSION = 1;

/**
 * Canonical action registry.
 * Physical keys bind to action IDs rather than hardcoded fighter skills.
 */
export const ACTION_REGISTRY = Object.freeze({
  // Movement & parkour (holdable axes + discrete traversal)
  move_forward: { id: "move_forward", category: "movement", label: "前进", holdable: true, duelControl: true, canTransferControl: true, exclusive: false, allowedInDisconnect: false },
  move_backward: { id: "move_backward", category: "movement", label: "后退", holdable: true, duelControl: true, canTransferControl: true, exclusive: false, allowedInDisconnect: false },
  move_left: { id: "move_left", category: "movement", label: "左移", holdable: true, duelControl: true, canTransferControl: true, exclusive: false, allowedInDisconnect: false },
  move_right: { id: "move_right", category: "movement", label: "右移", holdable: true, duelControl: true, canTransferControl: true, exclusive: false, allowedInDisconnect: false },
  sprint_traverse: { id: "sprint_traverse", category: "movement", label: "疾跑／垂向瞬步", holdable: true, duelControl: true, canTransferControl: true, exclusive: false, allowedInDisconnect: false },
  move_jump: { id: "move_jump", category: "movement", label: "跳跃／蹬墙", holdable: false, duelControl: true, canTransferControl: true, exclusive: false, allowedInDisconnect: false },
  move_dash: { id: "move_dash", category: "movement", label: "冲刺闪避", holdable: false, duelControl: true, canTransferControl: true, exclusive: false, allowedInDisconnect: false },
  move_slide: { id: "move_slide", category: "movement", label: "滑铲", holdable: false, duelControl: true, canTransferControl: true, exclusive: false, allowedInDisconnect: false },

  // Primary & secondary combat
  attack_primary: { id: "attack_primary", category: "combat", label: "平A／主攻击", holdable: false, duelControl: true, canTransferControl: true, exclusive: false, allowedInDisconnect: false },
  attack_secondary: { id: "attack_secondary", category: "combat", label: "副槽／瞄准次操作", holdable: false, duelControl: true, canTransferControl: true, exclusive: false, allowedInDisconnect: false },
  target_lock: { id: "target_lock", category: "combat", label: "锁定目标", holdable: false, duelControl: false, canTransferControl: false, exclusive: false, allowedInDisconnect: false },

  // Semantic Apex-aligned ability shortcuts (resolve per fighter without fabricating missing skills)
  skill_tactical: { id: "skill_tactical", category: "skill", label: "战术术式", holdable: true, duelControl: true, canTransferControl: true, exclusive: false, allowedInDisconnect: false, semanticSlot: "tactical" },
  skill_ultimate: { id: "skill_ultimate", category: "skill", label: "领域／终极", holdable: false, duelControl: true, canTransferControl: true, exclusive: false, allowedInDisconnect: false, semanticSlot: "ultimate" },

  // Explicit numbered skill slots (all extra techniques & parkour vault stay reachable)
  skill_slot_1: { id: "skill_slot_1", category: "skill", label: "术式 1", holdable: true, duelControl: true, canTransferControl: true, exclusive: false, allowedInDisconnect: false, slot: "1" },
  skill_slot_2: { id: "skill_slot_2", category: "skill", label: "术式 2", holdable: true, duelControl: true, canTransferControl: true, exclusive: false, allowedInDisconnect: false, slot: "2" },
  skill_slot_3: { id: "skill_slot_3", category: "skill", label: "术式 3", holdable: false, duelControl: true, canTransferControl: true, exclusive: false, allowedInDisconnect: false, slot: "3" },
  skill_slot_4: { id: "skill_slot_4", category: "skill", label: "术式 4", holdable: false, duelControl: true, canTransferControl: true, exclusive: false, allowedInDisconnect: false, slot: "4" },
  skill_slot_5: { id: "skill_slot_5", category: "skill", label: "术式 5（领域）", holdable: false, duelControl: true, canTransferControl: true, exclusive: false, allowedInDisconnect: false, slot: "5" },
  skill_slot_6: { id: "skill_slot_6", category: "skill", label: "术式 6", holdable: false, duelControl: true, canTransferControl: true, exclusive: false, allowedInDisconnect: false, slot: "6" },
  skill_slot_7: { id: "skill_slot_7", category: "skill", label: "术式 7（落花）", holdable: false, duelControl: true, canTransferControl: true, exclusive: false, allowedInDisconnect: false, slot: "7" },
  skill_slot_8: { id: "skill_slot_8", category: "skill", label: "术式 8（缩域）", holdable: false, duelControl: true, canTransferControl: true, exclusive: false, allowedInDisconnect: false, slot: "8" },
  skill_slot_9: { id: "skill_slot_9", category: "skill", label: "术式 9（借楼）", holdable: false, duelControl: true, canTransferControl: true, exclusive: false, allowedInDisconnect: false, slot: "9" },

  // Contextual owned-anchor controls (blue_focus_controls.js)
  blue_focus_softer: { id: "blue_focus_softer", category: "context", label: "苍·缓引", holdable: false, duelControl: true, canTransferControl: false, exclusive: false, allowedInDisconnect: false },
  blue_focus_stronger: { id: "blue_focus_stronger", category: "context", label: "苍·凝引", holdable: false, duelControl: true, canTransferControl: false, exclusive: false, allowedInDisconnect: false },
  blue_focus_ride: { id: "blue_focus_ride", category: "context", label: "苍·借势", holdable: false, duelControl: true, canTransferControl: false, exclusive: false, allowedInDisconnect: false },

  // Round lifecycle (strict isolation!)
  rct_recovery: { id: "rct_recovery", category: "round", label: "反转术式恢复", holdable: false, duelControl: false, canTransferControl: false, exclusive: false, allowedInDisconnect: false },
  round_restart: { id: "round_restart", category: "round", label: "重开战局（独立）", holdable: false, duelControl: false, canTransferControl: false, exclusive: true, allowedInDisconnect: true },

  // Camera, presentation & UI
  switch_actor: { id: "switch_actor", category: "camera", label: "切换角色", holdable: false, duelControl: false, canTransferControl: false, exclusive: false, allowedInDisconnect: false },
  camera_cycle: { id: "camera_cycle", category: "camera", label: "切换镜头模式", holdable: false, duelControl: false, canTransferControl: false, exclusive: false, allowedInDisconnect: false },
  camera_fixed: { id: "camera_fixed", category: "camera", label: "固定机位", holdable: false, duelControl: false, canTransferControl: false, exclusive: false, allowedInDisconnect: false },
  camera_orbit_up: { id: "camera_orbit_up", category: "camera", label: "环绕镜头上升", holdable: true, duelControl: false, canTransferControl: false, exclusive: false, allowedInDisconnect: false },
  camera_orbit_down: { id: "camera_orbit_down", category: "camera", label: "环绕镜头下降", holdable: true, duelControl: false, canTransferControl: false, exclusive: false, allowedInDisconnect: false },
  toggle_player_fps: { id: "toggle_player_fps", category: "camera", label: "切换玩家第一视角", holdable: false, duelControl: false, canTransferControl: false, exclusive: false, allowedInDisconnect: false },
  toggle_spectate: { id: "toggle_spectate", category: "camera", label: "切换 AI 观战", holdable: false, duelControl: false, canTransferControl: false, exclusive: false, allowedInDisconnect: false },
  vector_mode_toggle: { id: "vector_mode_toggle", category: "ui", label: "切换向量／简模", holdable: false, duelControl: false, canTransferControl: false, exclusive: false, allowedInDisconnect: false },
  slowmo_toggle: { id: "slowmo_toggle", category: "ui", label: "子弹时间／恢复原速", holdable: false, duelControl: false, canTransferControl: false, exclusive: false, allowedInDisconnect: false },
  audio_mute: { id: "audio_mute", category: "ui", label: "音效静音", holdable: false, duelControl: false, canTransferControl: false, exclusive: false, allowedInDisconnect: false },
  cinema_clean: { id: "cinema_clean", category: "ui", label: "纯净观战画面", holdable: false, duelControl: false, canTransferControl: false, exclusive: false, allowedInDisconnect: false },
  xray_toggle: { id: "xray_toggle", category: "debug", label: "向量透视模式", holdable: false, duelControl: false, canTransferControl: false, exclusive: false, allowedInDisconnect: false },
  fps_feel_toggle: { id: "fps_feel_toggle", category: "debug", label: "第一人称反馈开关", holdable: false, duelControl: false, canTransferControl: false, exclusive: false, allowedInDisconnect: false },
  visual_bench_toggle: { id: "visual_bench_toggle", category: "debug", label: "画质基准面板", holdable: false, duelControl: false, canTransferControl: false, exclusive: false, allowedInDisconnect: false },
});

/**
 * Per-fighter available numbered slots & semantic mapping.
 * Missing skills are never fabricated.
 */
export const FIGHTER_SKILL_PROFILES = Object.freeze({
  gojo_satoru: Object.freeze({
    slots: Object.freeze(["1", "2", "3", "5", "6", "7", "8", "9"]),
    tactical: "1", // 苍 · 点按引爆／按住操控
    ultimate: "5", // 无量空处
    secondaryHint: "RMB（仅在 vector_loadouts[id].RMB 存在时生效）",
  }),
  ryomen_sukuna: Object.freeze({
    slots: Object.freeze(["1", "2", "3", "5", "6", "9"]),
    tactical: "1", // 解 · 按住
    ultimate: "5", // 伏魔御厨子
    secondaryHint: "RMB（仅在 vector_loadouts[id].RMB 存在时生效）",
  }),
  yuta_okkotsu: Object.freeze({
    slots: Object.freeze(["1", "2", "3", "4", "5", "6", "9"]),
    tactical: "1", // 里香
    ultimate: "5", // 真贋相愛
    secondaryHint: "RMB（仅在 vector_loadouts[id].RMB 存在时生效）",
  }),
  rift_runner: Object.freeze({
    slots: Object.freeze(["1", "2", "9"]),
    tactical: "1", // 解 · 7 km
    ultimate: null, // 无领域/终极，严禁伪造
    secondaryHint: "RMB（仅在 vector_loadouts[id].RMB 存在时生效）",
  }),
});

/**
 * Preset 1: Legacy (DEFAULT — zero behavior change when integrated).
 */
export const PRESET_LEGACY = Object.freeze({
  schemaVersion: LAYOUT_SCHEMA_VERSION,
  presetId: "legacy",
  label: "原有布局（默认）",
  bindings: Object.freeze({
    move_forward: ["KeyW", "ArrowUp"],
    move_backward: ["KeyS", "ArrowDown"],
    move_left: ["KeyA", "ArrowLeft"],
    move_right: ["KeyD", "ArrowRight"],
    sprint_traverse: ["ShiftLeft", "ShiftRight"],
    move_jump: ["Space"],
    move_dash: ["KeyQ"],
    move_slide: ["KeyZ"],
    attack_primary: ["Mouse0", "KeyJ"],
    attack_secondary: ["Mouse2"],
    target_lock: ["Tab"],
    skill_tactical: [],
    skill_ultimate: [],
    skill_slot_1: ["Digit1"],
    skill_slot_2: ["Digit2"],
    skill_slot_3: ["Digit3"],
    skill_slot_4: ["Digit4"],
    skill_slot_5: ["Digit5"],
    skill_slot_6: ["Digit6"],
    skill_slot_7: ["Digit7", "KeyB"],
    skill_slot_8: ["Digit8"],
    skill_slot_9: ["Digit9"],
    blue_focus_softer: ["BracketLeft"],
    blue_focus_stronger: ["BracketRight"],
    blue_focus_ride: ["Backslash"],
    rct_recovery: ["KeyR"],
    round_restart: ["KeyN"],
    switch_actor: ["KeyG"],
    camera_cycle: ["KeyC"],
    camera_fixed: ["KeyF"],
    camera_orbit_up: ["PageUp"],
    camera_orbit_down: ["PageDown"],
    toggle_player_fps: ["KeyP"],
    toggle_spectate: ["KeyO"],
    vector_mode_toggle: ["KeyV"],
    slowmo_toggle: ["KeyT"],
    audio_mute: ["KeyM"],
    cinema_clean: ["KeyH"],
    xray_toggle: ["KeyX"],
    fps_feel_toggle: ["F8"],
    visual_bench_toggle: ["F9"],
  }),
});

/**
 * Preset 2: Apex-style unified layout (opt-in).
 * Inspired by Apex PC HCI principles (WASD/Shift/Space/Ctrl-slide/Q-tactical/Z-ult/V-melee).
 * Preserves dash (E) and ALL extra Vector World techniques (1-9, B, [, ], \).
 * Keeps round_restart strictly isolated on KeyN.
 */
export const PRESET_APEX = Object.freeze({
  schemaVersion: LAYOUT_SCHEMA_VERSION,
  presetId: "apex",
  label: "Apex 风格（可选）",
  bindings: Object.freeze({
    move_forward: ["KeyW", "ArrowUp"],
    move_backward: ["KeyS", "ArrowDown"],
    move_left: ["KeyA", "ArrowLeft"],
    move_right: ["KeyD", "ArrowRight"],
    sprint_traverse: ["ShiftLeft", "ShiftRight"],
    move_jump: ["Space"],
    move_dash: ["KeyE"],
    move_slide: ["ControlLeft", "KeyC"],
    attack_primary: ["Mouse0", "KeyV", "KeyJ"],
    attack_secondary: ["Mouse2"],
    target_lock: ["Tab"],
    skill_tactical: ["KeyQ"],
    skill_ultimate: ["KeyZ"],
    skill_slot_1: ["Digit1"],
    skill_slot_2: ["Digit2"],
    skill_slot_3: ["Digit3"],
    skill_slot_4: ["Digit4"],
    skill_slot_5: ["Digit5"],
    skill_slot_6: ["Digit6"],
    skill_slot_7: ["Digit7", "KeyB"],
    skill_slot_8: ["Digit8"],
    skill_slot_9: ["Digit9"],
    blue_focus_softer: ["BracketLeft"],
    blue_focus_stronger: ["BracketRight"],
    blue_focus_ride: ["Backslash"],
    rct_recovery: ["KeyR"],
    round_restart: ["KeyN"],
    switch_actor: ["KeyG"],
    camera_cycle: ["KeyK"],
    camera_fixed: ["KeyF"],
    camera_orbit_up: ["PageUp"],
    camera_orbit_down: ["PageDown"],
    toggle_player_fps: ["KeyP"],
    toggle_spectate: ["KeyO"],
    vector_mode_toggle: ["KeyU"],
    slowmo_toggle: ["KeyT"],
    audio_mute: ["KeyM"],
    cinema_clean: ["KeyH"],
    xray_toggle: ["KeyX"],
    fps_feel_toggle: ["F8"],
    visual_bench_toggle: ["F9"],
  }),
});

export const PRESETS = Object.freeze({
  legacy: PRESET_LEGACY,
  apex: PRESET_APEX,
});

const VALID_CODE_RE = /^(Key[A-Z]|Digit[0-9]|F([1-9]|1[0-2])|Space|Tab|ShiftLeft|ShiftRight|ControlLeft|ControlRight|ArrowUp|ArrowDown|ArrowLeft|ArrowRight|PageUp|PageDown|BracketLeft|BracketRight|Backslash|Mouse0|Mouse1|Mouse2)$/;

const CODE_DISPLAY = Object.freeze({
  Mouse0: "LMB",
  Mouse1: "MMB",
  Mouse2: "RMB",
  ShiftLeft: "Shift",
  ShiftRight: "R-Shift",
  ControlLeft: "Ctrl",
  ControlRight: "R-Ctrl",
  BracketLeft: "[",
  BracketRight: "]",
  Backslash: "\\",
  ArrowUp: "↑",
  ArrowDown: "↓",
  ArrowLeft: "←",
  ArrowRight: "→",
  PageUp: "PgUp",
  PageDown: "PgDn",
  Space: "Space",
  Tab: "Tab",
});

export function cloneLayout(layout = PRESET_LEGACY) {
  const bindings = {};
  for (const actionId of Object.keys(ACTION_REGISTRY)) {
    const raw = layout?.bindings?.[actionId];
    bindings[actionId] = Array.isArray(raw) ? [...raw] : [];
  }
  return {
    schemaVersion: LAYOUT_SCHEMA_VERSION,
    presetId: layout?.presetId && Object.hasOwn(PRESETS, layout.presetId) ? layout.presetId : "custom",
    label: typeof layout?.label === "string" && layout.label ? layout.label : "自定义布局",
    bindings,
  };
}

/**
 * Normalize a KeyboardEvent or MouseEvent into a canonical physical code.
 * Matches fps_controls.js arenaKey physical digit row rule (Shift+2 / "@" -> "Digit2").
 */
export function normalizeInputCode(event) {
  if (!event) return "";
  if (typeof event.code === "string" && event.code) {
    if (/^Digit[1-9]$/.test(event.code)) return event.code;
    if (event.code === "Numpad0") return "Digit0";
    if (VALID_CODE_RE.test(event.code)) return event.code;
    return event.code;
  }
  if (typeof event.button === "number") {
    return `Mouse${event.button}`;
  }
  if (typeof event.key === "string" && event.key) {
    const k = event.key;
    if (/^[0-9]$/.test(k)) return `Digit${k}`;
    if (k.length === 1 && /^[a-zA-Z]$/.test(k)) return `Key${k.toUpperCase()}`;
    if (k === " ") return "Space";
    if (k === "Shift") return "ShiftLeft";
    if (k === "Control") return "ControlLeft";
    if (k === "[") return "BracketLeft";
    if (k === "]") return "BracketRight";
    if (k === "\\") return "Backslash";
    return k;
  }
  return "";
}

export function formatCodeLabel(code) {
  if (!code) return "未绑定";
  if (CODE_DISPLAY[code]) return CODE_DISPLAY[code];
  if (code.startsWith("Key")) return code.slice(3);
  if (code.startsWith("Digit")) return code.slice(5);
  return code;
}

export function getActionDisplayLabel(layout, actionId, index = 0) {
  const codes = layout?.bindings?.[actionId];
  if (!Array.isArray(codes) || codes.length === 0) return "未绑定";
  return formatCodeLabel(codes[index] ?? codes[0]);
}

/**
 * Resolve a semantic action for a specific fighter preset without fabricating missing skills.
 */
export function resolveFighterAction(actionId, fighterPreset, { vectorLoadout } = {}) {
  if (!Object.hasOwn(ACTION_REGISTRY, actionId)) return { kind: "noop", reason: "unknown_action" };
  const meta = ACTION_REGISTRY[actionId];
  const profile = Object.hasOwn(FIGHTER_SKILL_PROFILES, fighterPreset) ? FIGHTER_SKILL_PROFILES[fighterPreset] : null;
  if (actionId === "attack_secondary" && !vectorLoadout?.RMB) {
    return { kind: "noop", reason: "secondary_slot_unavailable" };
  }
  if (meta.semanticSlot && !profile) return { kind: "noop", reason: "unknown_fighter" };
  const slot = meta.semanticSlot ? (profile[meta.semanticSlot] ?? (meta.semanticSlot === "ultimate" && vectorLoadout?.["5"] ? "5" : null)) : meta.slot;
  if (meta.semanticSlot && !slot && !(meta.semanticSlot === "ultimate" && vectorLoadout?.["5"])) {
    return { kind: "noop", reason: "unsupported_for_fighter", fighterPreset, actionId };
  }
  if (slot) {
    const custom = /^[1-5]$/.test(slot) && Boolean(vectorLoadout?.[slot]);
    if (!custom && !profile?.slots.includes(slot)) {
      return { kind: "noop", reason: profile ? "slot_not_in_kit" : "unknown_fighter", fighterPreset, slot };
    }
    return { kind: "slot", slot, fighterPreset, actionId };
  }
  return { kind: "action", actionId };
}

/**
 * Validate a layout for conflicts, invalid codes, missing required bindings,
 * and strict round_restart isolation.
 */
export function validateLayout(layout) {
  const errors = [];
  const warnings = [];
  const conflicts = [];
  const bindings = layout?.bindings;

  if (!bindings || typeof bindings !== "object" || Array.isArray(bindings)) {
    return {
      valid: false,
      errors: [{ code: "INVALID_SCHEMA", message: "bindings 必须是对象" }],
      warnings,
      conflicts,
    };
  }

  const codeToActions = new Map();

  for (const [actionId, codes] of Object.entries(bindings)) {
    if (!Object.hasOwn(ACTION_REGISTRY, actionId)) {
      errors.push({ code: "UNKNOWN_ACTION", actionId, message: `未知行为 ID: ${actionId}` });
      continue;
    }
    if (!Array.isArray(codes)) {
      errors.push({ code: "INVALID_BINDING_LIST", actionId, message: `${actionId} 的按键列表必须是数组` });
      continue;
    }
    const seenForAction = new Set();
    for (const code of codes) {
      if (typeof code !== "string" || !VALID_CODE_RE.test(code)) {
        errors.push({ code: "INVALID_KEY_CODE", actionId, keyCode: code, message: `无效按键代码: ${String(code)}` });
        continue;
      }
      if ((code === "ControlLeft" || code === "ControlRight") && actionId !== "move_slide") {
        errors.push({ code: "CTRL_RESERVED", actionId, keyCode: code, message: "Ctrl 单键仅允许绑定滑铲" });
        continue;
      }
      if (seenForAction.has(code)) {
        errors.push({ code: "DUPLICATE_IN_ACTION", actionId, keyCode: code, message: `${actionId} 重复绑定 ${code}` });
        continue;
      }
      seenForAction.add(code);
      if (!codeToActions.has(code)) codeToActions.set(code, []);
      codeToActions.get(code).push(actionId);
    }
  }

  // Round restart must exist, be single/explicit, and never share keys or use common duel keys
  const restartCodes = bindings.round_restart;
  if (!Array.isArray(restartCodes) || restartCodes.length !== 1) {
    errors.push({
      code: "RESTART_MUST_BE_SINGLE_KEY",
      actionId: "round_restart",
      message: "重开战局必须且只能绑定一个独立明确按键",
    });
  } else if (restartCodes[0] !== "KeyN") {
    errors.push({
      code: "RESTART_FORBIDDEN_KEY",
      actionId: "round_restart",
      keyCode: restartCodes[0],
      message: "重开战局仅允许独占 N",
    });
  }

  // Detect cross-action key collisions
  for (const [code, actions] of codeToActions.entries()) {
    if (actions.length <= 1) continue;
    const involvesExclusive = actions.some((id) => ACTION_REGISTRY[id]?.exclusive);
    conflicts.push({ keyCode: code, actions: [...actions], exclusive: involvesExclusive });
    errors.push({
      code: involvesExclusive ? "RESTART_KEY_REUSED" : "KEY_CONFLICT",
      keyCode: code,
      actions: [...actions],
      message: involvesExclusive
        ? `重开键 ${code} 禁止与其它行为复用: ${actions.join(", ")}`
        : `按键冲突 ${code}: ${actions.join(", ")}`,
    });
  }

  // Check essential movement & combat reachability
  const requiredIds = Object.keys(PRESET_LEGACY.bindings).filter(id => PRESET_LEGACY.bindings[id].length > 0);
  for (const requiredId of requiredIds) {
    const list = bindings[requiredId];
    if (!Array.isArray(list) || list.length === 0) {
      errors.push({
        code: "MISSING_REQUIRED_BINDING",
        actionId: requiredId,
        message: `必须保留按键绑定: ${requiredId}`,
      });
    }
  }

  return {
    valid: errors.length === 0,
    errors,
    warnings,
    conflicts,
  };
}

/**
 * Check whether every fighter skill slot in FIGHTER_SKILL_PROFILES remains reachable.
 */
export function auditFighterReachability(layout) {
  const report = {};
  for (const [preset, profile] of Object.entries(FIGHTER_SKILL_PROFILES)) {
    const missing = [];
    for (const slot of profile.slots) {
      const actionId = `skill_slot_${slot}`;
      const bound = layout?.bindings?.[actionId];
      if (!Array.isArray(bound) || bound.length === 0) missing.push(slot);
    }
    report[preset] = {
      ok: missing.length === 0,
      totalSlots: profile.slots.length,
      missingSlots: missing,
      tacticalBound: !profile.tactical || (layout?.bindings?.skill_tactical?.length ?? 0) > 0 || (layout?.bindings?.[`skill_slot_${profile.tactical}`]?.length ?? 0) > 0,
      ultimateBound: !profile.ultimate || (layout?.bindings?.skill_ultimate?.length ?? 0) > 0 || (layout?.bindings?.[`skill_slot_${profile.ultimate}`]?.length ?? 0) > 0,
    };
  }
  return report;
}

/**
 * Migrate legacy / v0 saved payloads into schema v1.
 */
export function migrateStoredLayout(raw) {
  if (!raw || typeof raw !== "object") {
    return { layout: cloneLayout(PRESET_LEGACY), migrated: false, warnings: ["invalid_payload_fallback_legacy"] };
  }
  const warnings = [];
  if (raw.schemaVersion === LAYOUT_SCHEMA_VERSION && raw.bindings) {
    const check = validateLayout(raw);
    if (check.valid) return { layout: cloneLayout(raw), migrated: false, warnings };
    // Check the saved shape before cloneLayout normalizes it.
    const base = Object.hasOwn(PRESETS, raw.presetId) ? PRESETS[raw.presetId] : PRESET_LEGACY;
    warnings.push(...check.errors.map((e) => `fallback:${e.code}`));
    return { layout: cloneLayout(base), migrated: true, warnings };
  }
  if (raw.schemaVersion !== undefined && raw.schemaVersion !== 0) {
    return { layout: cloneLayout(PRESET_LEGACY), migrated: true, warnings: ["unsupported_schema_fallback_legacy"] };
  }
  // v0 migration: preset, with optional overrides.
  const presetId = raw.preset === "apex" || raw.presetId === "apex" ? "apex" : "legacy";
  const base = cloneLayout(PRESETS[presetId]);
  const legacyAliases = {
    dash: "move_dash",
    slide: "move_slide",
    jump: "move_jump",
    sprint: "sprint_traverse",
    restart: "round_restart",
    rct: "rct_recovery",
    tactical: "skill_tactical",
    ultimate: "skill_ultimate",
  };
  if (raw.overrides && typeof raw.overrides === "object") {
    for (const [k, v] of Object.entries(raw.overrides)) {
      const targetId = Object.hasOwn(legacyAliases, k) ? legacyAliases[k] : (Object.hasOwn(ACTION_REGISTRY, k) ? k : null);
      if (!targetId) {
        warnings.push(`ignored_unknown_override:${k}`);
        continue;
      }
      base.bindings[targetId] = Array.isArray(v) ? v : [v];
    }
  }
  const check = validateLayout(base);
  if (!check.valid) {
    warnings.push(...check.errors.map((e) => `v0_rejected:${e.code}`));
    return { layout: cloneLayout(PRESETS[presetId]), migrated: true, warnings };
  }
  return { layout: base, migrated: true, warnings: [...warnings, "migrated_from_v0"] };
}

export function loadLayout(storage = null) {
  if (!storage || typeof storage.getItem !== "function") {
    return { layout: cloneLayout(PRESET_LEGACY), source: "default", warnings: [] };
  }
  try {
    const rawText = storage.getItem(LAYOUT_STORAGE_KEY);
    if (!rawText) return { layout: cloneLayout(PRESET_LEGACY), source: "default", warnings: [] };
    const parsed = JSON.parse(rawText);
    const { layout, migrated, warnings } = migrateStoredLayout(parsed);
    return { layout, source: migrated ? "migrated" : "storage", warnings };
  } catch (err) {
    return {
      layout: cloneLayout(PRESET_LEGACY),
      source: "fallback_error",
      warnings: [`storage_read_failed:${err?.name || "Error"}`],
    };
  }
}

export function saveLayout(layout, storage = null) {
  const check = validateLayout(layout);
  if (!check.valid) {
    return { ok: false, errors: check.errors, conflicts: check.conflicts, persisted: false };
  }
  const normalized = cloneLayout(layout);
  if (!storage || typeof storage.setItem !== "function") {
    return { ok: true, layout: normalized, errors: [], conflicts: [], persisted: false, warning: "no_storage" };
  }
  try {
    storage.setItem(LAYOUT_STORAGE_KEY, JSON.stringify(normalized));
    return { ok: true, layout: normalized, errors: [], conflicts: [], persisted: true };
  } catch (err) {
    return {
      ok: true,
      layout: normalized,
      errors: [],
      conflicts: [],
      persisted: false,
      warning: `storage_write_failed:${err?.name || "Error"}`,
    };
  }
}

export function rebindAction(layout, actionId, nextCodes) {
  if (!Object.hasOwn(ACTION_REGISTRY, actionId)) {
    return { ok: false, layout: cloneLayout(layout), errors: [{ code: "UNKNOWN_ACTION", actionId, message: `未知行为 ID: ${actionId}` }] };
  }
  const candidate = cloneLayout(layout);
  candidate.presetId = "custom";
  candidate.label = "自定义布局";
  candidate.bindings[actionId] = Array.isArray(nextCodes) ? [...nextCodes] : [nextCodes];
  const check = validateLayout(candidate);
  if (!check.valid) {
    return { ok: false, layout: cloneLayout(layout), errors: check.errors, conflicts: check.conflicts };
  }
  return { ok: true, layout: candidate, errors: [], conflicts: [] };
}

function isEditableTarget(target) {
  if (!target) return false;
  if (typeof target.closest === "function") {
    if (target.closest("input, textarea, select, [contenteditable=true], [contenteditable=''], [contenteditable], dialog")) {
      return true;
    }
  }
  const tag = typeof target.tagName === "string" ? target.tagName.toUpperCase() : "";
  return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || Boolean(target.isContentEditable);
}

/**
 * Stateful keybinding resolver handling:
 * - Multi-key combos (W+Shift+Ctrl, W+D+Space, etc.)
 * - IME / chat input / modal / skillAB isolation
 * - Standalone ControlLeft slide vs Ctrl+<key> browser shortcuts
 * - Blur, visibilitychange, pagehide, Escape, pointerlock exit, disconnect releases
 * - VW-114 disconnectedRound restart-only gating
 */
export function createKeybindingResolver(initialLayout = PRESET_LEGACY) {
  const checked = validateLayout(initialLayout);
  let layout = checked.valid ? cloneLayout(initialLayout) : cloneLayout(PRESET_LEGACY);
  const reverseMap = new Map();
  const byCode = new Map();
  const byAction = new Map();
  let pendingCtrl = null;

  function rebuildIndex() {
    reverseMap.clear();
    for (const [actionId, codes] of Object.entries(layout.bindings)) {
      for (const code of codes) reverseMap.set(code, actionId);
    }
  }
  rebuildIndex();

  function held() {
    return [...byAction.values()].filter((edge) => edge.holdable);
  }

  function setLayout(nextLayout) {
    const check = validateLayout(nextLayout);
    if (!check.valid) return { ok: false, errors: check.errors, conflicts: check.conflicts };
    const cancel = releaseAll("layout_changed");
    layout = cloneLayout(nextLayout);
    rebuildIndex();
    return { ok: true, ...cancel, layout: cloneLayout(layout) };
  }

  function releaseAll(reason = "manual") {
    const released = held().map(({ actionId, slot, sourceCode }) => ({ actionId, slot, sourceCode }));
    byCode.clear();
    byAction.clear();
    pendingCtrl = null;
    return { type: "release_all", reason, released, releasedActions: released.map(({ actionId }) => actionId) };
  }

  function activate(code, context, actionId, edgeOnly = false) {
    const resolved = resolveFighterAction(actionId, context.fighterPreset, context);
    const slot = resolved.slot ?? null;
    const meta = ACTION_REGISTRY[actionId];
    // Match the production keydown handlers: Gojo 1 (unless overridden) and
    // Sukuna 1/2 have press/release tokens, Yuta/runner numbered casts do not.
    const holdable = slot ? (
      (context.fighterPreset === "gojo_satoru" && slot === "1" && !context.vectorLoadout?.["1"]) ||
      (context.fighterPreset === "ryomen_sukuna" && (slot === "1" || slot === "2"))
    ) : meta.holdable;
    if (resolved.kind === "noop") return { type: "noop", actionId, code, reason: resolved.reason };
    const identity = slot ? `skill:${slot}` : actionId;
    const prior = byAction.get(identity);
    if (prior) {
      if (!edgeOnly) {
        prior.codes.add(code);
        byCode.set(code, prior);
      }
      return { type: "ignore", reason: "action_already_down", code };
    }
    if (!edgeOnly) {
      const edge = { identity, actionId, slot, sourceCode: code, holdable, codes: new Set([code]) };
      byAction.set(identity, edge);
      byCode.set(code, edge);
    }
    return {
      type: resolved.kind, actionId, slot, code, sourceCode: code, repeat: false, holdable,
      heldActions: held().map((edge) => edge.actionId),
    };
  }

  function resolveKeyDown(event, context = {}) {
    if (!event) return { type: "ignore", reason: "empty_event" };
    const code = normalizeInputCode(event);
    const isCtrl = code === "ControlLeft" || code === "ControlRight";
    if (pendingCtrl && pendingCtrl !== code) pendingCtrl = null;
    if (event.isComposing) return { type: "ignore", reason: "ime_composing", code };
    if (isEditableTarget(event.target)) return { type: "ignore", reason: "editable_target", code };
    if (code === "Escape") {
      const released = releaseAll("escape");
      return { ...released, type: "system_escape" };
    }
    if (event.metaKey || event.altKey) return { type: "ignore", reason: "os_modifier", code };
    const movementChord = Boolean(event.ctrlKey && !isCtrl && context.allowMovementChord &&
      ["move_forward","move_backward","move_left","move_right"].includes(reverseMap.get(code)));
    if (event.ctrlKey && !isCtrl && !movementChord) return { type: "ignore", reason: "ctrl_combo", code };
    if (code === "Tab" && event.shiftKey) return { type: "ignore", reason: "shift_tab", code };

    const actionId = reverseMap.get(code) ?? null;
    if (!actionId) return { type: "ignore", reason: "unbound", code };
    const meta = ACTION_REGISTRY[actionId];
    if (actionId === "round_restart" && event.shiftKey) {
      return { type: "ignore", reason: "restart_modifier", code };
    }
    if (context.hidden || context.promptDockOpen || context.skillAbDockOpen || context.menuOpen) {
      return { type: "blocked", reason: "ui_overlay_open", actionId, code };
    }
    if (context.disconnectedRound) {
      if (!meta.allowedInDisconnect || event.repeat) return { type: "blocked", reason: "disconnected_round", actionId, code };
      if (byCode.has(code)) return { type: "ignore", reason: "code_already_down", code };
      return { ...activate(code, context, actionId), restartAfterDisconnect: true };
    }
    if (context.skillAbActive || context.skillAbRequest) return { type: "blocked", reason: "skill_ab_active", actionId, code };
    if (event.repeat || byCode.has(code)) return { type: "ignore", reason: "repeat_suppressed", actionId, code };
    if (code === "Space" && event.target?.closest?.("button, summary")) return { type: "ignore", reason: "button_space_activation", code };
    if ((context.cameraMode === "spectate" || context.sceneFramePending) && meta.duelControl) {
      return { type: "blocked", reason: "non_player_or_scene_pending", actionId, code };
    }
    if (isCtrl) {
      // KeyDown cannot know a later Ctrl+R/C/W. Only an isolated Ctrl release
      // can slide; C is the immediate alternative. Do not consume OS chords.
      if (actionId === "move_slide") pendingCtrl = code;
      return { type: "ignore", reason: "wait_for_standalone_ctrl_release", code };
    }
    return {...activate(code, context, actionId), movementChord};
  }

  function resolveKeyUp(event, context = {}) {
    if (!event) return { type: "ignore", reason: "empty_event" };
    const code = normalizeInputCode(event);
    if (pendingCtrl === code) {
      pendingCtrl = null;
      if (!event.isComposing && !event.altKey && !event.metaKey && !isEditableTarget(event.target)
        && context.cameraMode === "player" && !context.hidden && !context.disconnectedRound
        && !context.promptDockOpen && !context.skillAbDockOpen && !context.menuOpen
        && !context.sceneFramePending && !context.skillAbActive && !context.skillAbRequest) {
        return activate(code, context, "move_slide", true);
      }
    }
    const edge = byCode.get(code);
    if (!edge) return { type: "ignore", reason: "key_not_active", code };
    byCode.delete(code);
    edge.codes.delete(code);
    if (!edge.codes.size) byAction.delete(edge.identity);
    if (!edge.holdable) return { type: "ignore", reason: "discrete_release", code };
    return {
      type: "release", actionId: edge.actionId, slot: edge.slot, code, sourceCode: edge.sourceCode,
      stillHeld: edge.codes.size > 0, heldActions: held().map((entry) => entry.actionId),
    };
  }

  return {
    getLayout: () => cloneLayout(layout),
    setLayout,
    getHeldActions: () => held().map((edge) => edge.actionId),
    getHeldCodes: () => [...byCode].filter(([, edge]) => edge.holdable).map(([code]) => code),
    resolveKeyDown,
    resolveKeyUp,
    releaseAll,
    onBlur: () => releaseAll("blur"),
    onVisibilityHidden: () => releaseAll("visibility_hidden"),
    onPageHide: () => releaseAll("pagehide"),
    onPointerLockExit: () => releaseAll("pointerlock_exit"),
    onDisconnect: () => releaseAll("disconnect"),
    onFocusInEditable: () => releaseAll("focus_editable"),
    getLabel: (actionId) => getActionDisplayLabel(layout, actionId),
  };
}

/**
 * Optional, non-auto-mounted settings UI hook for Astra review/wiring.
 * Renders preset selector (legacy / apex), one-click reset, and conflict status.
 */
export function mountKeybindingSettings(container, { storage = null, onChange = null } = {}) {
  if (!container) return null;
  const loaded = loadLayout(storage);
  let current = loaded.layout;
  const doc = container.ownerDocument ?? globalThis.document;
  const root = doc.createElement("div");
  root.className = "vw-keybind-settings";

  const statusEl = doc.createElement("small");
  statusEl.className = "vw-keybind-status";

  const presetSelect = doc.createElement("select");
  presetSelect.setAttribute("aria-label", "操作布局方案");
  for (const preset of Object.values(PRESETS)) {
    const opt = doc.createElement("option");
    opt.value = preset.presetId;
    opt.textContent = preset.label;
    presetSelect.append(opt);
  }

  const resetBtn = doc.createElement("button");
  resetBtn.type = "button";
  resetBtn.textContent = "恢复原有布局";

  function sync() {
    presetSelect.value = PRESETS[current.presetId] ? current.presetId : "legacy";
    const check = validateLayout(current);
    statusEl.textContent = check.valid
      ? `${current.label} · 无冲突 · 重开仅 ${getActionDisplayLabel(current, "round_restart")}`
      : `冲突：${check.errors.map((e) => e.message).join("；")}`;
  }

  function commit(nextLayout) {
    const res = saveLayout(nextLayout, storage);
    if (!res.ok) {
      statusEl.textContent = `未保存：${res.errors.map((e) => e.message).join("；")}`;
      return;
    }
    current = res.layout;
    sync();
    onChange?.(cloneLayout(current));
  }

  presetSelect.addEventListener("change", () => {
    const preset = PRESETS[presetSelect.value];
    if (preset) commit(preset);
  });
  resetBtn.addEventListener("click", () => commit(PRESET_LEGACY));

  root.append(presetSelect, resetBtn, statusEl);
  container.append(root);
  sync();

  return {
    element: root,
    getLayout: () => cloneLayout(current),
    destroy: () => root.remove(),
  };
}

// Keyboard-only adapter: convert an accepted physical edge into an existing
// arena command. Never synthesize DOM events or issue a network command here.
const arenaActionKeys = Object.freeze({
  move_forward:"w", move_backward:"s", move_left:"a", move_right:"d",
  sprint_traverse:"shift", move_jump:" ", move_dash:"q", move_slide:"z",
  attack_primary:"j", target_lock:"tab", rct_recovery:"r", round_restart:"n",
  switch_actor:"g", camera_cycle:"c", camera_fixed:"f", camera_orbit_up:"pageup",
  camera_orbit_down:"pagedown", toggle_player_fps:"p", toggle_spectate:"o",
  vector_mode_toggle:"v", slowmo_toggle:"t", audio_mute:"m",
});
export function legacyArenaKey(edge) {
  if (!edge || !["slot","action","release"].includes(edge.type)) return null;
  return edge.slot || arenaActionKeys[edge.actionId] || null;
}
