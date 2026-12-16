"""Universal Tactical Counterplay & Power-Scale Arbitration Engine.

Eliminates chaotic cooldown-spam combat by introducing two general, character-agnostic rules:
1. Power-Scale Arbitration (量级判定):
   When an attacker's effective scale (base fighter tier * skill lethality) overwhelmingly
   exceeds the defender's scale (ratio >= OVERWHELMING_RATIO) — or executes a lethal finisher
   on a critically broken, unguarded target — counterplay is bypassed and the attack resolves
   as an immediate OVERWHELMING OBLITERATION (秒杀).
2. Mandatory Tactical Counterplay (拆招与攻防回合):
   Between peer-tier combatants, incoming telegraphed attacks are classified by threat
   archetype (domain, beam_ultimate, slash_barrage, spatial_pull, melee_strike). The defender
   reads the telegraph and commits to a real counter (Domain Clash / Anti-Domain, Lateral
   Flash-Step Evade, Parry / Domain Amplification Guard, or Riposte). Successful counters
   open a Punish Window (破绽) on the attacker and transfer combat initiative cleanly.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

OVERWHELMING_RATIO = 3.20

# Base power-scale tier by preset (extensible; unknown actors auto-derive from max_hp & size)
PRESET_POWER_SCALE: dict[str, float] = {
    "gojo_satoru": 10.0,
    "yuta_okkotsu": 9.1,
    "rift_runner": 9.3,
    "rika": 8.1,
    "ryomen_sukuna": 10.0,
    "mahoraga": 8.4,
    "merged_beast_agito": 6.2,
    "abyss_leviathan": 9.0,
    "cyber_titan": 8.5,
}

# Skill lethality multiplier & threat archetype
SKILL_TACTICAL_META: dict[str, tuple[float, str]] = {
    # (lethality_multiplier, threat_archetype)
    "hollow_purple": (2.35, "beam_ultimate"),
    "unlimited_purple": (2.65, "beam_ultimate"),
    "world_cutting_slash": (2.55, "beam_ultimate"),
    "fuga_flame": (2.25, "beam_ultimate"),
    "unlimited_void": (2.40, "domain_expansion"),
    "malevolent_shrine": (2.40, "domain_expansion"),
    "reversal_red": (1.45, "spatial_blast"),
    "lapse_blue": (1.35, "spatial_pull"),
    "cleave": (1.45, "slash_barrage"),
    "dismantle": (1.30, "slash_barrage"),
    "melee_strike": (1.00, "melee_strike"),
    "domain_amplification": (1.10, "melee_strike"),
    "agito_nue_lightning": (1.20, "spatial_blast"),
    "agito_serpent_lash": (1.15, "melee_strike"),
    "agito_deer_rct": (0.50, "support"),
    "summon_mahoraga": (0.80, "support"),
    "summon_agito": (0.80, "support"),
    "rika_link": (.80, "support"),
    "pair_beam": (1.65, "beam_ultimate"),
    "authentic_mutual_love": (2.1, "domain_expansion"),
    "copied_cut": (1.15, "slash_barrage"),
    "thin_ice": (1.2, "spatial_blast"),
}


@dataclass
class ScaleArbitration:
    attacker_scale: float
    defender_scale: float
    ratio: float
    overwhelming: bool
    reason: str


@dataclass
class CounterDecision:
    action: str          # "none", "evade_lateral", "parry_guard", "clash_counter", "brace_break"
    label_zh: str
    damage_mult: float   # Multiplier applied to incoming damage if counter succeeds
    punish_window: float # Seconds of recovery vulnerability opened on attacker
    dash_lateral: float  # Lateral flash-step distance (meters)
    counter_damage: float  # Immediate riposte chip/counter damage


def actor_power_scale(actor) -> float:
    """Compute a normalized universal power scale for any actor."""
    preset = str(getattr(actor, "preset", "")).lower()
    if preset in PRESET_POWER_SCALE:
        base = PRESET_POWER_SCALE[preset]
    else:
        max_hp = float(getattr(actor, "max_hp", 400.0))
        size = float(getattr(actor, "size", 1.0))
        # ~1800 HP -> ~9.0, 500 HP -> ~3.8, 120 HP fodder -> ~1.4
        base = max(1.0, min(11.0, (max_hp / 220.0) * (0.85 + 0.15 * min(2.5, size))))

    # Intrinsic power-scale tier (status effects like stun/burnout do NOT downgrade a Special Grade boss into fodder!)
    return round(base, 2)


def skill_meta(skill_name: str) -> tuple[float, str]:
    """Return (lethality_multiplier, threat_archetype) for any skill."""
    key = str(skill_name or "").lower()
    if key in SKILL_TACTICAL_META:
        return SKILL_TACTICAL_META[key]
    if "domain" in key or "void" in key or "shrine" in key:
        return (2.20, "domain_expansion")
    if "purple" in key or "beam" in key or "fuga" in key or "world" in key:
        return (2.10, "beam_ultimate")
    if "slash" in key or "cleave" in key or "dismantle" in key:
        return (1.40, "slash_barrage")
    if "blue" in key or "pull" in key or "gravity" in key:
        return (1.30, "spatial_pull")
    return (1.15, "melee_strike")


def evaluate_power_scale(attacker, defender, skill_name: str) -> ScaleArbitration:
    """Arbitrate whether attacker's move is overwhelmingly above defender (no counterplay -> instant kill)."""
    a_base = actor_power_scale(attacker)
    d_base = max(0.5, actor_power_scale(defender))
    lethality, archetype = skill_meta(skill_name)
    if archetype == "support":
        return ScaleArbitration(a_base, d_base, 0.0, False, "support_skill")

    eff_attack = a_base * lethality
    ratio = eff_attack / d_base

    tier_gap = a_base / d_base
    # Case 1: True Overwhelming Power-Scale Gap (e.g., Special Grade 10.0 vs low/mid-tier <= 4.5)
    # Peer bosses (tier_gap < 2.2, e.g. Gojo 10.0 vs Sukuna 10.0) NEVER get one-shot from high HP!
    if tier_gap >= 2.20 and ratio >= OVERWHELMING_RATIO:
        return ScaleArbitration(
            eff_attack, d_base, ratio, True,
            f"量级碾压 ({eff_attack:.1f} vs {d_base:.1f}, {ratio:.2f}x) — 无需拆招，直接秒杀！",
        )

    # Case 2: True Finisher Execute ONLY when target is genuinely near death (<= 14% HP)
    hp_ratio = float(getattr(defender, "hp", 1.0)) / max(1.0, float(getattr(defender, "max_hp", 1.0)))
    if archetype == "beam_ultimate" and hp_ratio <= 0.14:
        return ScaleArbitration(
            eff_attack, d_base, ratio, True,
            f"残血终结判定 ({skill_name} 斩杀 <=14% HP 目标) — 直接终结！",
        )

    return ScaleArbitration(eff_attack, d_base, ratio, False, "peer_exchange")


def plan_tactical_counter(defender, attacker, incoming_skill: str, dist: float) -> CounterDecision:
    """Mandatory tactical counter-response when facing a peer-tier telegraphed attack."""
    # Cannot counter if frozen/stunned by Unlimited Void or already on counter cooldown
    if (
        getattr(defender, "_void_lock_sources", None)
        or float(getattr(defender, "freeze_remaining", 0.0)) > 0.0
        or float(getattr(defender, "time_lock_remaining", 0.0)) > 0.0
    ):
        return CounterDecision("none", "", 1.0, 0.0, 0.0, 0.0)

    if float(getattr(defender, "_tactical_counter_cd", 0.0)) > 0.0:
        return CounterDecision("none", "", 1.0, 0.0, 0.0, 0.0)

    # First check power scale — if overwhelmed, no counterplay is possible!
    arb = evaluate_power_scale(attacker, defender, incoming_skill)
    if arb.overwhelming:
        return CounterDecision("none", "量级压制", 1.0, 0.0, 0.0, 0.0)

    _, archetype = skill_meta(incoming_skill)
    if archetype == "support":
        return CounterDecision("none", "", 1.0, 0.0, 0.0, 0.0)

    if archetype == "beam_ultimate":
        # Flash-step sideways out of the annihilation corridor & open punish window!
        return CounterDecision(
            action="evade_lateral",
            label_zh="瞬步闪避 · 侧翼反打",
            damage_mult=0.18,
            punish_window=1.05,
            dash_lateral=8.5,
            counter_damage=0.0,
        )

    if archetype == "slash_barrage":
        # Guard / Domain Amplification parry to neutralize slashes and riposte!
        return CounterDecision(
            action="parry_guard",
            label_zh="展延招架 · 防反",
            damage_mult=0.25,
            punish_window=0.85,
            dash_lateral=2.2,
            counter_damage=28.0,
        )

    if archetype in ("spatial_pull", "spatial_blast"):
        # Brace & burst out of the pull/blast radius
        return CounterDecision(
            action="brace_break",
            label_zh="强行挣脱 · 拆招",
            damage_mult=0.35,
            punish_window=0.75,
            dash_lateral=6.0,
            counter_damage=18.0,
        )

    if archetype == "melee_strike":
        # Direct parry / clash riposte!
        return CounterDecision(
            action="clash_counter",
            label_zh="体术拼刀 · 弹反",
            damage_mult=0.22,
            punish_window=0.95,
            dash_lateral=1.5,
            counter_damage=36.0,
        )

    return CounterDecision("none", "", 1.0, 0.0, 0.0, 0.0)


def step_tactical_timers(actor, dt: float):
    """Decay per-actor tactical counter, recovery-open, and initiative timers."""
    for attr in ("_tactical_counter_cd", "_tactical_recovery_open", "_tactical_active_timer", "_tactical_punish_buff"):
        val = float(getattr(actor, attr, 0.0))
        if val > 0.0:
            nxt = max(0.0, val - dt)
            setattr(actor, attr, nxt)
            if nxt <= 0.0 and attr == "_tactical_active_timer":
                actor._tactical_state = "neutral"
                actor._tactical_tag = ""


def record_tactical_event(game, summary: str, kind: str = "counter"):
    """Store compact structured tactical telemetry (low-token audit log)."""
    log = getattr(game, "_tactical_log", None)
    if log is None:
        log = []
        game._tactical_log = log
    log.append({
        "t": round(float(getattr(game, "elapsed", 0.0)), 2),
        "kind": kind,
        "text": summary,
    })
    if len(log) > 24:
        del log[:-24]
    vre = getattr(game, "vector_rule_engine", None)
    if vre is not None and hasattr(vre, "record_rule"):
        k = str(kind or "").lower()
        if "overwhelm" in k or "秒杀" in summary:
            rid = "R58"
        elif "punish" in k or "破防" in summary:
            rid = "R51"
        elif "parry" in k or "弹反" in summary:
            rid = "R44"
        elif "clash" in k or "对波" in summary:
            rid = "R47"
        elif "evade" in k or "闪避" in summary:
            rid = "R42"
        elif "brace" in k or "格挡" in summary:
            rid = "R45"
        else:
            rid = "R41"
        vre.record_rule(
            rid,
            summary[:48],
            outcome=k or "tactical",
            elapsed=float(getattr(game, "elapsed", 0.0)),
            cooldown=0.45,
        )
