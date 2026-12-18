"""Canonical Shinjuku Showdown 3v1 characters, Smooth-SDF sculpts & balanced combat mechanics:
- Gojo Satoru (五条悟): 1800 HP, Infinity passive (-80% non-piercing), Lapse Blue (3.2x vs Agito),
  Reversal Red, Black Flash (+95 HP RCT & +25% next-cast zone), Unlimited Void (authoritative domain timing),
  Unlimited Hollow Purple (165 dmg AoE erasure).
- Ryomen Sukuna (两面宿傩): 1850 HP, Domain Amplification (pierces Infinity), Dismantle, Cleave,
  Malevolent Shrine (Domain Clash), prepared Mahoraga rescue & tactical Agito support, Fuga Flame, World-Cutting Slash (built up through Dismantle/Cleave in this duel).
- Merged Beast Agito (嵌合兽·颚吐): 720 HP, Smooth-SDF Nue wings + Great Serpent tail + Round Deer
  antlers, Round Deer RCT healing (+55 self / +45 ally), Nue Lightning, Serpent Lash.
"""

from __future__ import annotations

import math
from collections import defaultdict
from functools import lru_cache
from dataclasses import dataclass

import numpy as np

import boss_ai
import melee_combos
import duel_policy
import mesh_sculptor
import scene_destruction
import skill_scene_interactions as scene_skills
from ten_shadows import observe_hit as observe_shadow_hit, release_shadow, step_ten_shadows, ten_shadows_status
import tactical_combat
import universal_combat_rules
import world_boss
import world_runtime


GOJO_PRESET = "gojo_satoru"
SUKUNA_PRESET = "ryomen_sukuna"
AGITO_PRESET = "merged_beast_agito"


# ---------------------------------------------------------------------------
# Smooth-SDF 3D Character Sculpts (Gojo, Sukuna, Merged Beast Agito)
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _gojo_surface():
    def gojo_sdf(p: np.ndarray):
        d_chest = mesh_sculptor._sd_ellipsoid(p, (0.0, 10.2, 0.1), (1.75, 1.55, 1.10))
        d_waist = mesh_sculptor._sd_capsule(p, (0.0, 6.4, 0.0), (0.0, 9.6, 0.1), 1.05, 1.48)
        d_neck = mesh_sculptor._sd_capsule(p, (0.0, 11.4, 0.1), (0.0, 12.6, 0.2), 0.58, 0.50)
        d_shirt = mesh_sculptor._smin(mesh_sculptor._smin(d_chest, d_waist, 0.45), d_neck, 0.35)

        d_head = mesh_sculptor._sd_ellipsoid(p, (0.0, 13.5, 0.25), (0.88, 1.05, 0.92))
        d_hair = mesh_sculptor._sd_ellipsoid(p, (0.0, 14.3, 0.05), (1.05, 0.72, 1.05))
        for sp_x, sp_y, sp_z in (
            (-0.85, 15.1, 0.2), (-0.35, 15.4, 0.4), (0.35, 15.4, 0.4),
            (0.85, 15.1, 0.2), (0.0, 15.2, -0.7),
        ):
            d_hair = mesh_sculptor._smin(
                d_hair,
                mesh_sculptor._sd_capsule(p, (sp_x * 0.5, 14.2, 0.0), (sp_x * 1.45, sp_y, sp_z), 0.36, 0.08),
                0.22,
            )

        d_arm_r = mesh_sculptor._smin(
            mesh_sculptor._sd_capsule(p, (1.85, 10.6, 0.1), (2.9, 9.8, 1.5), 0.62, 0.48),
            mesh_sculptor._sd_capsule(p, (2.9, 9.8, 1.5), (2.4, 10.8, 3.8), 0.48, 0.36),
            0.30,
        )
        d_arm_l = mesh_sculptor._smin(
            mesh_sculptor._sd_capsule(p, (-1.85, 10.6, 0.1), (-3.1, 8.6, -0.3), 0.62, 0.48),
            mesh_sculptor._sd_capsule(p, (-3.1, 8.6, -0.3), (-3.4, 6.8, 0.8), 0.48, 0.38),
            0.30,
        )
        d_skin = np.minimum(d_head, np.minimum(d_arm_r, d_arm_l))

        d_pants = mesh_sculptor._smin(
            mesh_sculptor._sd_ellipsoid(p, (0.0, 5.8, 0.0), (1.35, 0.95, 1.05)),
            mesh_sculptor._sd_capsule(p, (-0.85, 5.6, 0.0), (-1.55, 0.4, 0.7), 0.85, 0.58),
            0.35,
        )
        d_pants = mesh_sculptor._smin(
            d_pants,
            mesh_sculptor._sd_capsule(p, (0.85, 5.6, 0.0), (1.45, 0.4, -0.6), 0.85, 0.58),
            0.35,
        )
        d_orb = mesh_sculptor._sd_ellipsoid(p, (2.4, 11.1, 4.7), (0.72, 0.72, 0.72))

        stack = np.stack((d_shirt, d_skin, d_hair, d_pants, d_orb), axis=1)
        return np.min(stack, axis=1), np.argmin(stack, axis=1)

    pts, normals, pids = mesh_sculptor._extract_sdf_surface(
        gojo_sdf, (-4.2, -0.2, -2.5), (4.2, 16.0, 5.8), (48, 72, 36), band=0.20
    )
    # Only read-only rest geometry is reused by live actors.
    for array in (pts, normals, pids):
        array.setflags(write=False)
    return pts, normals, pids


def add_gojo_satoru(
    builder,
    ground_fn,
    x=world_boss.ARENA_CENTER[0],
    z=world_boss.ARENA_CENTER[1],
    identifier="gojo-satoru",
):
    """Smooth-SDF sculpted Gojo Satoru (Shinjuku compression shirt, spiky white hair, Six Eyes aura)."""
    start, base, parts = len(builder.glyphs), ground_fn(x, z), defaultdict(list)

    pts, normals, pids = _gojo_surface()
    part_meta = {
        0: ("gojo-torso", (75, 165, 225), (170, 245, 255), 0.28),
        1: ("gojo-arm", (236, 224, 214), (160, 225, 255), 0.05),
        2: ("gojo-head-hair", (255, 255, 255), (190, 245, 255), 0.45),
        3: ("gojo-legs", (210, 235, 255), (160, 235, 255), 0.18),
        4: ("gojo-infinity-orb", (145, 228, 255), (220, 170, 255), 0.45),
    }
    chars = " .:-=+*#%@"
    for pid, (pname, rgb, rim, emissive) in part_meta.items():
        mask = pids == pid
        if not np.any(mask):
            continue
        sub_pts, sub_norm = pts[mask], normals[mask]
        colors = mesh_sculptor._sculpt_shade_hex(rgb, sub_norm, rim_rgb=rim, emissive=emissive)
        lit = np.clip(sub_norm @ np.array([0.42, 0.70, 0.58], np.float32), 0.0, 1.0)
        for i in range(len(sub_pts)):
            ch = "@" if pid == 4 else chars[min(9, max(4, int(lit[i] * 6) + 4))]
            world_boss._add_glyph(
                builder, parts,
                (x + float(sub_pts[i, 0]), base + float(sub_pts[i, 1]), z + float(sub_pts[i, 2])),
                (float(sub_norm[i, 0]), float(sub_norm[i, 1]), float(sub_norm[i, 2])),
                ch, colors[i], pname,
            )

    actor = world_boss._make_boss_actor(
        builder, start, base, x, z, GOJO_PRESET, identifier,
        1800.0, 520.0, 1.38, 7.5, (1.0, 0.0), 3.0, parts,
    )
    actor.ai_archetype = "gojo_satoru"
    return actor


@lru_cache(maxsize=1)
def _sukuna_surface():
    def sukuna_sdf(p: np.ndarray):
        d_haori = mesh_sculptor._smin(
            mesh_sculptor._sd_ellipsoid(p, (0.0, 10.4, 0.0), (2.25, 1.85, 1.35)),
            mesh_sculptor._sd_capsule(p, (0.0, 6.8, 0.0), (0.0, 10.0, 0.0), 1.45, 1.95),
            0.50,
        )
        d_obi = mesh_sculptor._sd_ellipsoid(p, (0.0, 7.0, 0.05), (1.68, 0.72, 1.38))

        d_head = mesh_sculptor._sd_ellipsoid(p, (0.0, 13.5, 0.2), (0.90, 1.06, 0.94))
        d_hair = mesh_sculptor._sd_ellipsoid(p, (0.0, 14.3, -0.15), (1.02, 0.68, 1.06))
        for sp_x, sp_y, sp_z in ((-0.75, 15.1, -0.6), (0.0, 15.3, -0.8), (0.75, 15.1, -0.6)):
            d_hair = mesh_sculptor._smin(
                d_hair,
                mesh_sculptor._sd_capsule(p, (sp_x * 0.5, 14.2, -0.1), (sp_x * 1.4, sp_y, sp_z), 0.35, 0.09),
                0.22,
            )

        d_arm_l = mesh_sculptor._smin(
            mesh_sculptor._sd_capsule(p, (-2.1, 10.8, 0.0), (-3.2, 9.2, 1.2), 0.72, 0.55),
            mesh_sculptor._sd_capsule(p, (-3.2, 9.2, 1.2), (-1.4, 9.8, 2.8), 0.55, 0.42),
            0.35,
        )
        d_arm_r = mesh_sculptor._smin(
            mesh_sculptor._sd_capsule(p, (2.1, 10.8, 0.0), (3.4, 9.0, 1.3), 0.72, 0.55),
            mesh_sculptor._sd_capsule(p, (3.4, 9.0, 1.3), (1.5, 9.8, 2.9), 0.55, 0.42),
            0.35,
        )
        d_haori = mesh_sculptor._smin(mesh_sculptor._smin(d_haori, d_arm_l, 0.38), d_arm_r, 0.38)

        d_hakama = mesh_sculptor._smin(
            mesh_sculptor._sd_capsule(p, (-0.95, 6.2, 0.0), (-1.75, 0.4, 0.6), 1.15, 0.75),
            mesh_sculptor._sd_capsule(p, (0.95, 6.2, 0.0), (1.75, 0.4, -0.5), 1.15, 0.75),
            0.42,
        )
        d_aura = mesh_sculptor._sd_torus_xy(p, (0.0, 11.8, -1.6), 2.8, 0.20, tilt_x=0.12)

        stack = np.stack((d_haori, d_obi, d_head, d_hair, d_hakama, d_aura), axis=1)
        return np.min(stack, axis=1), np.argmin(stack, axis=1)

    pts, normals, pids = mesh_sculptor._extract_sdf_surface(
        sukuna_sdf, (-4.4, -0.2, -2.6), (4.4, 16.0, 3.8), (48, 72, 34), band=0.20
    )
    # Only read-only rest geometry is reused by live actors.
    for array in (pts, normals, pids):
        array.setflags(write=False)
    return pts, normals, pids


def add_ryomen_sukuna(
    builder,
    ground_fn,
    x=world_boss.ARENA_CENTER[0],
    z=world_boss.ARENA_CENTER[1],
    identifier="ryomen-sukuna",
):
    """Smooth-SDF sculpted Ryomen Sukuna (Shinjuku kimono haori, dark obi, crimson aura, pink hair)."""
    start, base, parts = len(builder.glyphs), ground_fn(x, z), defaultdict(list)

    pts, normals, pids = _sukuna_surface()
    part_meta = {
        0: ("sukuna-haori", (232, 224, 218), (255, 110, 125), 0.04),
        1: ("sukuna-obi", (34, 24, 34), (255, 95, 115), 0.0),
        2: ("sukuna-head", (236, 216, 206), (255, 120, 130), 0.05),
        3: ("sukuna-hair", (245, 138, 164), (255, 185, 205), 0.18),
        4: ("sukuna-hakama", (28, 24, 36), (220, 80, 105), 0.0),
        5: ("sukuna-shrine-aura", (255, 58, 78), (255, 180, 150), 0.42),
    }
    chars = " .:-=+*#%@"
    for pid, (pname, rgb, rim, emissive) in part_meta.items():
        mask = pids == pid
        if not np.any(mask):
            continue
        sub_pts, sub_norm = pts[mask], normals[mask]
        colors = mesh_sculptor._sculpt_shade_hex(rgb, sub_norm, rim_rgb=rim, emissive=emissive)
        lit = np.clip(sub_norm @ np.array([0.42, 0.70, 0.58], np.float32), 0.0, 1.0)
        for i in range(len(sub_pts)):
            ch = "*" if pid == 5 else chars[min(9, max(4, int(lit[i] * 6) + 4))]
            world_boss._add_glyph(
                builder, parts,
                (x + float(sub_pts[i, 0]), base + float(sub_pts[i, 1]), z + float(sub_pts[i, 2])),
                (float(sub_norm[i, 0]), float(sub_norm[i, 1]), float(sub_norm[i, 2])),
                ch, colors[i], pname,
            )

    actor = world_boss._make_boss_actor(
        builder, start, base, x, z, SUKUNA_PRESET, identifier,
        1850.0, 540.0, 1.35, 7.6, (1.0, 0.0), 3.0, parts,
    )
    actor.ai_archetype = "ryomen_sukuna"
    return actor


@lru_cache(maxsize=1)
def _agito_surface():
    def agito_sdf(p: np.ndarray):
        # Agile predatory torso + muscular shoulders
        d_body = mesh_sculptor._smin(
            mesh_sculptor._sd_ellipsoid(p, (0.0, 10.6, 0.2), (1.75, 1.65, 1.25)),
            mesh_sculptor._sd_capsule(p, (0.0, 6.8, 0.0), (0.0, 10.0, 0.2), 1.02, 1.48),
            0.48,
        )
        # Clawed limbs
        d_arms = np.minimum(
            mesh_sculptor._sd_capsule(p, (-1.9, 10.8, 0.2), (-3.8, 8.2, 2.2), 0.62, 0.36),
            mesh_sculptor._sd_capsule(p, (1.9, 10.8, 0.2), (3.8, 8.2, 2.2), 0.62, 0.36),
        )
        d_legs = np.minimum(
            mesh_sculptor._sd_capsule(p, (-0.9, 6.6, 0.0), (-1.7, 0.5, 0.6), 0.82, 0.52),
            mesh_sculptor._sd_capsule(p, (0.9, 6.6, 0.0), (1.7, 0.5, -0.5), 0.82, 0.52),
        )
        d_body = mesh_sculptor._smin(mesh_sculptor._smin(d_body, d_arms, 0.35), d_legs, 0.38)

        # Skull mask + Round Deer branching antlers
        d_head = mesh_sculptor._sd_ellipsoid(p, (0.0, 13.3, 0.4), (0.95, 1.12, 1.05))
        d_antlers = mesh_sculptor._sd_capsule(p, (-0.6, 14.0, 0.2), (-2.6, 16.5, -0.4), 0.24, 0.08)
        d_antlers = np.minimum(d_antlers, mesh_sculptor._sd_capsule(p, (0.6, 14.0, 0.2), (2.6, 16.5, -0.4), 0.24, 0.08))
        d_antlers = np.minimum(d_antlers, mesh_sculptor._sd_capsule(p, (-1.6, 15.2, -0.1), (-1.2, 16.8, 0.6), 0.16, 0.06))
        d_antlers = np.minimum(d_antlers, mesh_sculptor._sd_capsule(p, (1.6, 15.2, -0.1), (1.2, 16.8, 0.6), 0.16, 0.06))

        # Sweeping Nue lightning wings
        d_wings = mesh_sculptor._sd_capsule(p, (-1.4, 11.4, -0.4), (-6.8, 15.2, -2.2), 0.72, 0.14)
        d_wings = np.minimum(d_wings, mesh_sculptor._sd_capsule(p, (1.4, 11.4, -0.4), (6.8, 15.2, -2.2), 0.72, 0.14))
        d_wings = np.minimum(d_wings, mesh_sculptor._sd_capsule(p, (-2.2, 10.6, -0.5), (-5.8, 11.8, -1.8), 0.56, 0.12))
        d_wings = np.minimum(d_wings, mesh_sculptor._sd_capsule(p, (2.2, 10.6, -0.5), (5.8, 11.8, -1.8), 0.56, 0.12))

        # Coiling Great Serpent tail sweeping out behind
        d_tail = mesh_sculptor._smin(
            mesh_sculptor._sd_capsule(p, (0.0, 6.6, -0.6), (2.8, 4.6, -3.6), 0.68, 0.52),
            mesh_sculptor._sd_capsule(p, (2.8, 4.6, -3.6), (-1.2, 6.2, -5.2), 0.52, 0.28),
            0.40,
        )

        stack = np.stack((d_body, d_head, d_antlers, d_wings, d_tail), axis=1)
        return np.min(stack, axis=1), np.argmin(stack, axis=1)

    pts, normals, pids = mesh_sculptor._extract_sdf_surface(
        agito_sdf, (-7.2, -0.2, -5.8), (7.2, 17.2, 2.8), (52, 66, 34), band=0.21
    )
    # Only read-only rest geometry is reused by live actors.
    for array in (pts, normals, pids):
        array.setflags(write=False)
    return pts, normals, pids


def add_merged_beast_agito(
    builder,
    ground_fn,
    x=world_boss.ARENA_CENTER[0],
    z=world_boss.ARENA_CENTER[1],
    identifier="merged-beast-agito",
):
    """Smooth-SDF Merged Beast Agito (Nue lightning wings + Great Serpent tail + Round Deer antlers)."""
    start, base, parts = len(builder.glyphs), ground_fn(x, z), defaultdict(list)

    pts, normals, pids = _agito_surface()
    part_meta = {
        0: ("agito-body", (52, 56, 78), (115, 225, 255), 0.04),
        1: ("agito-head", (235, 232, 224), (150, 240, 255), 0.12),
        2: ("agito-antlers", (245, 215, 130), (255, 248, 200), 0.24),
        3: ("agito-nue-wings", (95, 220, 255), (200, 250, 255), 0.35),
        4: ("agito-serpent-tail", (70, 145, 118), (140, 255, 205), 0.10),
    }
    chars = " .:-=+*#%@"
    for pid, (pname, rgb, rim, emissive) in part_meta.items():
        mask = pids == pid
        if not np.any(mask):
            continue
        sub_pts, sub_norm = pts[mask], normals[mask]
        colors = mesh_sculptor._sculpt_shade_hex(rgb, sub_norm, rim_rgb=rim, emissive=emissive)
        lit = np.clip(sub_norm @ np.array([0.42, 0.70, 0.58], np.float32), 0.0, 1.0)
        for i in range(len(sub_pts)):
            ch = "^" if pid == 3 else chars[min(9, max(4, int(lit[i] * 6) + 4))]
            world_boss._add_glyph(
                builder, parts,
                (x + float(sub_pts[i, 0]), base + float(sub_pts[i, 1]), z + float(sub_pts[i, 2])),
                (float(sub_norm[i, 0]), float(sub_norm[i, 1]), float(sub_norm[i, 2])),
                ch, colors[i], pname,
            )

    actor = world_boss._make_boss_actor(
        builder, start, base, x, z, AGITO_PRESET, identifier,
        720.0, 260.0, 1.45, 7.2, (1.0, 0.0), 3.0, parts,
    )
    actor.ai_archetype = "merged_beast_agito"
    return actor


# ---------------------------------------------------------------------------
# Rebalanced Canonical Shinjuku 3v1 AI Profiles & Lore Combat Hooks
# ---------------------------------------------------------------------------

GOJO_AI_PROFILE = boss_ai.AIProfile(
    archetype="gojo_satoru",
    preferred_range=18.0,
    burnout_spacing=24.0,
    move_speed=16.8,
    attack_cooldown=3.10,
    telegraph_time=0.82,
    skills=(
        "lapse_blue",
        "reversal_red",
        "melee_strike",
        "unlimited_void",
        "unlimited_purple",
    ),
    knockback_power=24.0,
    vision_range=92.0,
    ranged_skills=("lapse_blue", "reversal_red"),
    has_gap_closer=True,
    dash_cooldown=2.8,
)

SUKUNA_AI_PROFILE = boss_ai.AIProfile(
    archetype="ryomen_sukuna",
    preferred_range=9.5,
    seek_touch=True,
    move_speed=16.0,
    attack_cooldown=2.65,
    telegraph_time=0.78,
    skills=(
        "domain_amplification",
        "dismantle",
        "cleave",
        "melee_strike",
        "malevolent_shrine",
        "summon_mahoraga",
        "summon_agito",
        "fuga_flame",
        "world_cutting_slash",
    ),
    knockback_power=22.0,
    vision_range=70.0,
    snipe_skill="dismantle",
    snipe_range=55.0,
    ranged_skills=("dismantle", "fuga_flame", "world_cutting_slash"),
    has_gap_closer=True,
    dash_cooldown=3.0,
)

AGITO_AI_PROFILE = boss_ai.AIProfile(
    archetype="merged_beast_agito",
    preferred_range=8.5,
    move_speed=10.2,
    attack_cooldown=1.40,
    telegraph_time=0.32,
    skills=(
        "agito_nue_lightning",
        "agito_serpent_lash",
        "agito_deer_rct",
    ),
    knockback_power=14.0,
    ranged_skills=("agito_nue_lightning",),
)

MAHORAGA_AI_PROFILE = boss_ai.AIProfile(
    archetype="mahoraga",
    preferred_range=7.5,
    move_speed=10.2,
    attack_cooldown=1.65,
    telegraph_time=0.40,
    skills=("arcane_impact", "spatial_slash"),
    knockback_power=22.0,
    vision_range=55.0,
    has_gap_closer=True,
    dash_cooldown=2.4,
)

SHINJUKU_SKILLS = {
    "lapse_blue":           (34.0,  "gravity",     "uproot", 7.4,  1.25),
    "reversal_red":         (44.0,  "force",       "blast",  7.0,  1.40),
    "unlimited_void":       (44.0,  "void",        "uproot", 10.5, 1.35),
    "unlimited_purple":     (105.0, "void",        "erase",  14.0, 1.90),
    "domain_amplification": (58.0,  "pierce",      "blast",  5.2,  1.20),
    "dismantle":            (42.0,  "slash",       "shred",  6.4,  1.15),
    "cleave":               (62.0,  "slash",       "shred",  6.0,  1.30),
    "malevolent_shrine":    (76.0,  "slash",       "shred",  12.0, 1.45),
    "summon_mahoraga":      (24.0,  "shadow",      "uproot", 6.0,  1.15),
    "summon_agito":         (24.0,  "shadow",      "uproot", 6.0,  1.15),
    "fuga_flame":           (92.0,  "fire",        "blast",  8.8,  1.60),
    "world_cutting_slash":  (145.0, "world_slash", "erase",  12.0, 1.85),
    "agito_nue_lightning":  (50.0,  "lightning",   "blast",  6.5,  1.20),
    "agito_serpent_lash":   (44.0,  "impact",      "shred",  6.0,  1.15),
    "agito_deer_rct":       (18.0,  "rct",         "uproot", 4.0,  0.80),
}


INNATE_CT_SKILLS = {
    "lapse_blue", "reversal_red", "hollow_purple", "unlimited_purple", "unlimited_void",
    "cleave", "dismantle", "fuga_flame", "malevolent_shrine", "world_cutting_slash",
}


def _skill_ready(actor, skill: str, now: float, interval: float) -> bool:
    last = getattr(actor, "_duel_last_intent", {})
    return now - last.get(skill, -math.inf) >= interval


WORLD_SLASH_REQUIREMENTS = (3, 2)  # completed Dismantle (解), Cleave (捌)


def world_slash_ready(actor, target) -> bool:
    if getattr(actor, "preset", "") != SUKUNA_PRESET:
        return False
    if getattr(target, "preset", "") != GOJO_PRESET:
        return bool(getattr(actor, "_world_slash_unlocked", False))
    target_id, dismantles, cleaves = getattr(actor, "_duel_slash_progress", ("", 0, 0))
    min_dismantles, min_cleaves = WORLD_SLASH_REQUIREMENTS
    return target_id == target.identifier and dismantles >= min_dismantles and cleaves >= min_cleaves


def world_slash_progress(actor, target) -> dict:
    """Expose the same bound-to-opponent charge accounting used by the cast."""
    ready = world_slash_ready(actor, target) and bool(getattr(target, "alive", False))
    if getattr(target, "preset", "") != GOJO_PRESET:
        return {"ready": ready, "mode": "adaptation"}
    tid, dismantles, cleaves = getattr(actor, "_duel_slash_progress", ("", 0, 0))
    need_dismantle, need_cleave = WORLD_SLASH_REQUIREMENTS
    return {
        "ready": ready, "mode": "duel",
        "dismantle": dismantles if tid == target.identifier else 0,
        "cleave": cleaves if tid == target.identifier else 0,
        "dismantle_required": need_dismantle, "cleave_required": need_cleave,
    }


def record_completed_duel_skill(actor, target, skill: str):
    """Charge on each completed slash; spend only once the world slash launches."""
    if actor.preset != SUKUNA_PRESET or getattr(target, "preset", "") != GOJO_PRESET:
        return
    if skill == "world_cutting_slash":
        if world_slash_ready(actor, target):
            actor._duel_slash_progress = (target.identifier, 0, 0)
        return
    if skill not in ("dismantle", "cleave"):
        return
    target_id, dismantles, cleaves = getattr(actor, "_duel_slash_progress", ("", 0, 0))
    if target_id != target.identifier:
        dismantles = cleaves = 0
    min_dismantles, min_cleaves = WORLD_SLASH_REQUIREMENTS
    actor._duel_slash_progress = (
        target.identifier,
        min(min_dismantles, dismantles + (skill == "dismantle")),
        min(min_cleaves, cleaves + (skill == "cleave")),
    )


def blue_evade_destination(gojo_pos, slash_origin, slash_delta, blocked):
    """Find a real collision-free sidestep out of the incoming strike's lane."""
    dx, dz = slash_delta
    norm = math.hypot(dx, dz)
    if norm <= 0.001:
        return None
    dx, dz = dx / norm, dz / norm
    x, z = gojo_pos
    sx, sz = slash_origin
    along = (x - sx) * dx + (z - sz) * dz
    side = -(x - sx) * dz + (z - sz) * dx
    if along < 0.0 or abs(side) > 6.0:
        return None
    first = 1.0 if side >= 0.0 else -1.0
    for sign in (first, -first):
        steps = [(-dz * sign * d, dx * sign * d) for d in (2.0, 4.0, 6.0, 8.0, 10.0)]
        if abs(side + sign * 10.0) <= 7.0:
            continue
        if not any(blocked(x + mx, z + mz) for mx, mz in steps):
            mx, mz = steps[-1]
            return x + mx, z + mz
    return None


def _record_shinjuku_hit(game, attacker, target, skill: str, damage: float):
    """Remember confirmed contact only; a launched projectile that never hits is not a setup."""
    observe_shadow_hit(game, attacker, target, skill, damage)
    if attacker.preset != GOJO_PRESET or damage <= 0.0:
        return
    now = float(getattr(game, "elapsed", 0.0))
    target_id = target.identifier
    if skill == "lapse_blue":
        attacker._duel_blue_hit = (target_id, now)
    if skill == "reversal_red":
        blue_target, blue_at = getattr(attacker, "_duel_blue_hit", ("", -math.inf))
        if blue_target == target_id and 0.0 <= now - blue_at <= 8.0:
            attacker._duel_purple_opening = (target_id, now + 5.0)


@dataclass
class OpeningRead:
    """A single authored exchange; its reward depends on actual motion and contact."""

    gojo: object
    sukuna: object
    origin: tuple
    aim: tuple
    unit: tuple
    exchange_id: str
    stage: str = "probe"
    sidestep_blocked: bool = False
    evaded: bool = False
    projectile: object = None
    deadline: float = 0.0

    def intent(self, actor, kind, skill, **extra):
        actor._duel_intent = {"id": self.exchange_id, "kind": kind, "skill": skill, **extra}

    def event(self, game, kind, actor, target, skill, text, **extra):
        tactical_combat.record_tactical_event(game, text, kind=kind)
        game._tactical_log[-1].update(
            exchange_id=self.exchange_id, actor_id=actor.identifier,
            target_id=target.identifier, skill=skill, **extra,
        )

    def finish(self):
        pending = self.sukuna if self.stage == "probe" else self.gojo if self.stage == "punish" else None
        skill = "dismantle" if pending is self.sukuna else "reversal_red"
        if pending is not None and pending.ai_pending_skill == skill:
            pending.ai_pending_skill = ""
            pending.ai_telegraph = 0.0
        for actor in (self.gojo, self.sukuna):
            actor._duel_intent = None
        self.projectile = None
        self.stage = "done"


def step_opening_read(game, actors, feel, dt) -> bool:
    """Drive the named 1v1 neutral test; resolve every shot in CombatFeel."""
    if getattr(game, "duel_preset", None) != "shinjuku" or feel is None:
        return False
    active = [actor for actor in actors if actor.alive and actor.roster_visible]
    by_preset = {actor.preset: actor for actor in active}
    g, s = by_preset.get(GOJO_PRESET), by_preset.get(SUKUNA_PRESET)
    read = getattr(game, "_opening_read", None)
    if read is not None and read.stage == "done":
        return False
    eligible = (
        len(active) == 2 and g is not None and s is not None
        and boss_ai.are_factions_hostile(g.faction, s.faction)
        and not getattr(getattr(game, "domain_manager", None), "active", ())
        and all(not (
            getattr(actor, "_player_controlled", False) or actor.frozen
            or actor.time_lock_remaining > 0.0 or float(getattr(actor, "domain_burnout", 0.0)) > 0.0
        ) for actor in (g, s))
    )
    if not eligible or (read is not None and (g is not read.gojo or s is not read.sukuna)):
        if read is not None:
            read.finish()
        return False
    if read is None:
        reach = math.dist(g.anchor, s.anchor)
        if int(getattr(game, "battle_phase", 1)) != 1 or not 10.0 <= reach <= 26.0:
            return False
        if any(actor.ai_pending_skill or actor.ai_cooldown > 0.0 for actor in (g, s)):
            return False
        origin, aim = boss_ai._actor_pos(s), boss_ai._actor_pos(g)
        unit = ((aim[0] - origin[0]) / reach, (aim[2] - origin[2]) / reach)
        read = game._opening_read = OpeningRead(g, s, origin, aim, unit, f"opening:{s.identifier}:{g.identifier}")
        g.ai_target_id, s.ai_target_id = s.identifier, g.identifier
        s.ai_pending_skill = "dismantle"
        s.ai_telegraph = SUKUNA_AI_PROFILE.telegraph_time
        read.intent(s, "probe", "dismantle", origin=origin, aim=aim, progress=0.0, released=False)
        read.intent(g, "read", "dismantle")
        read.event(game, "duel_probe", s, g, "dismantle", "宿傩 · 解锁定试探线", origin=origin, aim=aim)
        return True

    # Keep normal knockback/gravity and timers running while these two
    # fighters make a deliberate read instead of selecting unrelated moves.
    now = float(game.elapsed)
    for actor in (g, s):
        boss_ai._step_knockback_and_wall_slam(game, actor, dt)
        boss_ai._step_vertical_physics(game, actor, dt)
        tactical_combat.step_tactical_timers(actor, dt)
        actor.ai_cooldown = max(0.0, actor.ai_cooldown - dt)

    ux, uz = read.unit
    def lane_clearance():
        return abs((g.anchor[0] - read.aim[0]) * -uz + (g.anchor[1] - read.aim[2]) * ux)

    def fire(actor, target, skill, origin, aim, profile):
        base, _, mode, radius, strength = boss_ai.SKILL_DAMAGE_PROFILE[skill]
        shot = feel.spawn_projectile(
            actor.identifier, actor.faction, skill, origin, aim,
            power=base, dest_mode=mode, dest_radius=radius, strength=strength,
        )
        actor.ai_telegraph = 0.0
        actor.ai_pending_skill = ""
        actor.ai_cast_count += 1
        actor.ai_cooldown = profile.attack_cooldown
        import actor_cues
        actor_cues.release(game, actor, skill)
        record_completed_duel_skill(actor, target, skill)
        return shot

    if read.stage == "probe":
        s.ai_telegraph = max(0.0, s.ai_telegraph - dt)
        read.intent(s, "probe", "dismantle", origin=read.origin, aim=read.aim,
                    progress=1.0 - s.ai_telegraph / SUKUNA_AI_PROFILE.telegraph_time, released=False)
        if s.ai_telegraph <= 0.52 and not read.sidestep_blocked and not read.evaded:
            required = 1.5 + 3.2 * g.size + 0.55  # projectile radius + actual actor hit radius + margin
            step = max(0.0, min(required + 0.35 - lane_clearance(), 29.0 * dt))
            before = g.anchor
            read.sidestep_blocked = boss_ai._move_actor(game, g, -uz * step, ux * step)
            if math.dist(before, g.anchor) > 0.05:
                g._dodge_timer = 0.12
            if lane_clearance() >= required:
                read.evaded = True
                read.intent(g, "evade", "dismantle", direction=(-uz, ux))
                read.event(game, "duel_evade", g, s, "dismantle", "五条悟 · 读线侧移",
                           clearance=round(lane_clearance(), 2), direction=(-uz, ux))
        if s.ai_telegraph <= 0.0:
            read.projectile = fire(s, g, "dismantle", read.origin, read.aim, SUKUNA_AI_PROFILE)
            read.stage = "flight"
            read.intent(s, "commit", "dismantle", origin=read.origin, aim=read.aim, released=True, progress=1.0)
        return True

    if read.stage == "flight":
        p = read.projectile
        if not any(item is p for item in feel.projectiles):
            # Contact, obstruction, or expiry is not proof of a miss.
            read.finish()
            return True
        front = (p.position[0] - read.aim[0]) * ux + (p.position[2] - read.aim[2]) * uz
        hit_radius = p.radius + 3.2 * g.size
        if front < hit_radius:
            return True
        if not read.evaded or lane_clearance() <= hit_radius or math.dist(g.anchor, s.anchor) > 28.0:
            read.finish()
            return True
        read.stage = "punish"
        read.deadline = now + 1.45
        s._tactical_recovery_open = max(getattr(s, "_tactical_recovery_open", 0.0), 1.45)
        g.ai_pending_skill = "reversal_red"
        g.ai_telegraph = GOJO_AI_PROFILE.telegraph_time
        read.intent(s, "recovery", "dismantle", progress=0.0)
        read.intent(g, "punish", "reversal_red", progress=0.0, released=False)
        read.event(game, "duel_opening", g, s, "dismantle", "解掠过锁定线 · 破绽成立",
                   projectile_id=p.identifier, clearance=round(lane_clearance(), 2), remaining=1.45)
        return True

    if read.stage == "punish":
        if now >= read.deadline or g.ai_pending_skill != "reversal_red":
            read.finish()
            return True
        g.ai_telegraph = max(0.0, g.ai_telegraph - dt)
        read.intent(s, "recovery", "dismantle", progress=max(0.0, 1.0 - (read.deadline - now) / 1.45))
        read.intent(g, "punish", "reversal_red",
                    progress=1.0 - g.ai_telegraph / GOJO_AI_PROFILE.telegraph_time, released=False)
        if g.ai_telegraph <= 0.0:
            origin, aim = boss_ai._actor_pos(g), boss_ai._actor_pos(s)
            read.projectile = fire(g, s, "reversal_red", origin, aim, GOJO_AI_PROFILE)
            read.stage = "red_flight"
            read.intent(g, "punish", "reversal_red", origin=origin, aim=aim, released=True, progress=1.0)
            read.event(game, "duel_punish", g, s, "reversal_red", "五条悟 · 破绽反打「赫」",
                       projectile_id=read.projectile.identifier, origin=origin, aim=aim)
        return True

    if read.stage == "red_flight":
        if read.projectile.hit_actor_id == s.identifier:
            read.event(game, "duel_punish_hit", g, s, "reversal_red", "「赫」命中",
                       projectile_id=read.projectile.identifier)
            read.stage = "landed"
        if now >= read.deadline:
            read.finish()
        return True

    if now >= read.deadline:
        read.finish()
    return True


def _duel_style_skill(actor, target, *, now: float, phase: int = 2, wounded_ally: bool = False, game=None) -> str | None:
    """Choose a named fighter's next action from shared, authoritative battle state.

    Empty string means keep moving/wait for a legal opening rather than falling
    through to the generic damage ranking. None leaves unrelated presets alone.
    """
    dist = math.dist(boss_ai._actor_pos(actor), boss_ai._actor_pos(target))
    melee = dist <= 11.5
    fist_reach = melee and melee_combos.ai_melee_can_reach(game, actor, target)
    hp_ratio = actor.hp / max(1.0, actor.max_hp)
    burnout = float(getattr(actor, "domain_burnout", 0.0)) > 0.0
    vulnerable = (
        float(getattr(target, "_tactical_recovery_open", 0.0)) > 0.0
        or float(getattr(target, "stagger_remaining", 0.0)) > 0.0
        or float(getattr(target, "time_lock_remaining", 0.0)) > 0.0
    )
    punish = float(getattr(actor, "_tactical_punish_buff", 0.0)) > 0.0
    immune = getattr(target, "adaptation_immune", set())

    if actor.preset == GOJO_PRESET:
        if burnout:
            return "melee_strike" if fist_reach else ""
        if getattr(target, "preset", "") == AGITO_PRESET and "gravity" not in immune:
            return "lapse_blue"
        target_id, until = getattr(actor, "_duel_purple_opening", ("", -math.inf))
        blue_target, blue_at = getattr(actor, "_duel_blue_hit", ("", -math.inf))
        confirmed_setup = target_id == target.identifier and now <= until
        punish_setup = punish and vulnerable and blue_target == target.identifier and 0.0 <= now - blue_at <= 5.0
        if (
            phase >= 2 and 12.0 <= dist <= 42.0 and "void" not in immune
            and (confirmed_setup or punish_setup)
            and _skill_ready(actor, "unlimited_purple", now, 12.0)
        ):
            return "unlimited_purple"
        if fist_reach and (vulnerable or punish) and "impact" not in immune:
            return "melee_strike"
        if (
            (dist <= 16.0 or (blue_target == target.identifier and 0.0 <= now - blue_at <= 8.0 and dist <= 30.0))
            and "force" not in immune and _skill_ready(actor, "reversal_red", now, 3.8)
        ):
            return "reversal_red"
        if "gravity" not in immune:
            return "lapse_blue"
        if "force" not in immune:
            return "reversal_red"
        return "melee_strike" if fist_reach and "impact" not in immune else ""

    if actor.preset == SUKUNA_PRESET:
        if burnout:
            if not melee or not boss_ai.cleave_can_reach(game, actor, target):
                return ""
            if fist_reach and (vulnerable or punish):
                return "melee_strike"
            return "domain_amplification"
        summons = ten_shadows_status(actor, phase, game)
        if summons["mahoraga"]["ready"]:
            return "summon_mahoraga"
        if summons["agito"]["ready"]:
            return "summon_agito"
        if (
            phase >= 2 and world_slash_ready(actor, target)
            and (vulnerable or punish or not melee)
            and "world_slash" not in immune and _skill_ready(actor, "world_cutting_slash", now, 9.0)
        ):
            return "world_cutting_slash"
        if melee:
            in_touch = boss_ai.cleave_can_reach(game, actor, target)
            if fist_reach and punish and "impact" not in immune:
                return "melee_strike"
            # A filter that will still be down when the windup completes
            # is not worth paying the amplification cooldown to bypass.
            boundary = universal_combat_rules.get_universal_profile(target).defense
            filter_on_release = (
                boundary.kind == universal_combat_rules.SPATIAL_SUBDIVISION
                and float(getattr(target, "domain_burnout", 0)) <= SUKUNA_AI_PROFILE.telegraph_time
            )
            if in_touch and filter_on_release and "pierce" not in immune:
                if not vulnerable and _skill_ready(actor, "domain_amplification", now, 7.0):
                    return "domain_amplification"
            if in_touch and "adaptive_cut" not in immune:
                return "cleave"
            if not in_touch:
                # A real projectile, not melee damage through a wall or a gap.
                return "dismantle" if "slash" not in immune else ""
            return "melee_strike" if fist_reach and "impact" not in immune else ""
        if phase >= 2 and "slash" in immune and "fire" not in immune and _skill_ready(actor, "fuga_flame", now, 9.0):
            return "fuga_flame"
        return "dismantle" if "slash" not in immune else ""

    if actor.preset == "mahoraga":
        if not melee:
            return ""
        adapted = bool(getattr(actor, "adaptation_immune", ())) or any(
            turns >= 2 for turns in getattr(actor, "adaptation_stacks", {}).values()
        )
        return "spatial_slash" if adapted or vulnerable or "impact" in immune else "arcane_impact"

    if actor.preset == AGITO_PRESET:
        if (hp_ratio < 0.72 or wounded_ally) and _skill_ready(actor, "agito_deer_rct", now, 4.2):
            return "agito_deer_rct"
        if melee and "impact" not in immune:
            return "agito_serpent_lash"
        return "agito_nue_lightning" if "lightning" not in immune else ""

    return None


def _exchange_intent(game, actor, target, chosen, now):
    """Refine only a neutral 1v1 AI choice, never opening, rescue or player inputs."""
    if (chosen not in ("reversal_red", "lapse_blue", "dismantle")
            or {actor.preset, target.preset} != {GOJO_PRESET, SUKUNA_PRESET}
            or getattr(game, "duel_preset", None) != "shinjuku"
            or any(getattr(a, "_player_controlled", False) for a in (actor, target))
            or sum(a.alive and a.roster_visible for a in game.roster.actors.values()) != 2):
        return chosen
    g, s = (actor, target) if actor.preset == GOJO_PRESET else (target, actor)
    if (any(getattr(a, "domain_burnout", 0.) > 0. or getattr(a, "_tactical_recovery_open", 0.) > 0.
            or getattr(a, "time_lock_remaining", 0.) > 0. or getattr(a, "stagger_remaining", 0.) > 0.
            or getattr(a, "_tactical_punish_buff", 0.) > 0. or getattr(a, "frozen", False)
            for a in (g, s))):
        return chosen
    # Red after a confirmed Blue has a real follow-up; never throw it away.
    blue_id, blue_at = getattr(g, "_duel_blue_hit", ("", -math.inf))
    if blue_id == s.identifier and 0. <= now - blue_at <= 8.:
        return chosen
    start, end = boss_ai._actor_pos(g), boss_ai._actor_pos(s)
    reach = boss_ai._touch_radius(s, g, game=game)
    gap = math.dist(start, end)
    # A closing intent buys at most one short footwork window. No teleport,
    # wall pass, fake melee or infinite waiting when the opponent retreats.
    window = .55
    if (gap > reach + SUKUNA_AI_PROFILE.move_speed * window or abs(start[1]-end[1]) >= reach
            or not scene_skills.clear_segment(game, start, end, reach=gap)):
        return chosen
    # The main loop has already handled any legal response to a visible
    # wind-up. Keep walking if committed, but abandon a fruitless chase.
    if actor is s:
        previous, count, since, old_gap = getattr(s, "_close_read", ("", -1, -math.inf, 0.))
        if (previous, count) == (g.identifier, s.ai_cast_count) and now >= since:
            stalled = now - since >= .16 and old_gap - gap < .25 and g.ai_telegraph <= 0.
            return chosen if stalled or now - since >= window else ""
    filtered = universal_combat_rules.get_universal_profile(g).defense.approach_damage_mult
    amp = _skill_ready(s, "domain_amplification", now, 7.) and "pierce" not in g.adaptation_immune
    contact = "domain_amplification" if amp else "cleave"

    def threat(source, defender, skill):
        # A guard read only discounts exposure. It never executes a counter.
        guard = tactical_combat.plan_tactical_counter(defender, source, skill, gap)
        power = boss_ai.SKILL_DAMAGE_PROFILE[skill][0]
        if skill == "cleave":
            power *= boss_ai.cleave_health_scale(source, defender)
        if skill in ("cleave", "dismantle"):
            power *= filtered
        return power * guard.damage_mult / max(1., defender.hp)

    mix = duel_policy.exchange(
        threat(g, s, "reversal_red"), threat(g, s, "lapse_blue"),
        threat(s, g, contact), threat(s, g, "dismantle"),
        can_repel=gap <= 16. and _skill_ready(g, "reversal_red", now, 3.8) and "force" not in s.adaptation_immune,
        can_pull="gravity" not in s.adaptation_immune,
        can_close=amp or "adaptive_cut" not in g.adaptation_immune,
        can_poke="slash" not in g.adaptation_immune,
    )
    if mix is None:
        return chosen
    if actor is g:
        return "reversal_red" if duel_policy.sample(g, s, mix.repel) else "lapse_blue"
    if duel_policy.sample(s, g, mix.close):
        s._close_read = (g.identifier, s.ai_cast_count, now, gap)
        return ""
    return chosen


def _shinjuku_pick_skill(actor, target, profile: boss_ai.AIProfile, *, game=None) -> str | None:
    now = float(getattr(game, "elapsed", 0.0))
    history = getattr(actor, "_duel_last_intent", {})
    # Web restart replaces actors. A clock rollback on another caller also
    # discards old actions without growing a per-target history.
    if now < float(getattr(actor, "_duel_style_at", now)):
        history = {}
        actor._duel_last_intent = history
        actor._duel_blue_hit = ("", -math.inf)
        actor._duel_purple_opening = ("", -math.inf)
    actor._duel_style_at = now
    wounded_ally = False
    if actor.preset == AGITO_PRESET and game is not None:
        wounded_ally = any(
            other is not actor and other.alive and getattr(other, "roster_visible", True)
            and not boss_ai.are_factions_hostile(actor.faction, other.faction)
            and scene_skills.clear_segment(game,boss_ai._actor_pos(actor),boss_ai._actor_pos(other),reach=32.)
            and other.hp / max(1.0, float(other.max_hp)) < 0.68
            for other in game.roster.actors.values()
        )
    chosen = _duel_style_skill(actor, target, now=now, phase=int(getattr(game, "battle_phase", 2)), wounded_ally=wounded_ally, game=game)
    chosen = _exchange_intent(game, actor, target, chosen, now)
    if chosen:
        history[chosen] = now
        actor._duel_last_intent = history  # bounded by the finite set of named skills
    return chosen


def _shinjuku_on_cast(game, attacker, target, skill_name: str, base_dmg: float) -> tuple[float, str]:
    """Balanced canonical Shinjuku 3v1 combat rules."""
    msg = ""

    # 1) Gojo's Passive Infinity Barrier is now authoritatively resolved by
    #    universal_combat_rules.evaluate_universal_combat_hit (spatial_subdivision vs bypasses)
    #    inside boss_ai._apply_damage_to_actor so it is never double-applied.

    # 2) Canonical Chapter 234: Maximum Output Lapse Blue deals 3.2x burst to Agito!
    if attacker.preset == GOJO_PRESET and target.preset == AGITO_PRESET and skill_name == "lapse_blue":
        base_dmg *= 3.2
        msg = "MAXIMUM OUTPUT: LAPSE BLUE! 五条悟最大输出「苍」直击嵌合兽·颚吐！"

    # 5) A directed empowered Purple may splash nearby hostile shikigami at impact.
    if attacker.preset == GOJO_PRESET and skill_name == "unlimited_purple":
        tx, ty, tz = boss_ai._actor_pos(target)
        # Terrain follows the real directed carrier, not a second blast.
        for other in list(game.roster.actors.values()):
            if (other is not attacker and other is not target and other.alive
                    and getattr(other, "roster_visible", True)
                    and math.dist((tx, ty, tz), boss_ai._actor_pos(other)) <= 8.0):
                if boss_ai.are_factions_hostile(attacker.faction, other.faction):
                    aoe_dmg = 240.0 if other.preset == AGITO_PRESET else 125.0
                    if hasattr(other, "apply_damage"):
                        other.apply_damage(aoe_dmg, poise_damage=130.0)
                    else:
                        other.hp = max(0.0, other.hp - aoe_dmg)
                        if other.hp <= 1e-6:
                            other.dead = True
        msg = "UNLIMITED HOLLOW PURPLE! 无限制虚式「茈」引爆新宿！"

    # Ten Shadows releases via the AI or domain reflex, not a damaging cast hook.

    # 8) Agito's Round Deer RCT: regenerates self (+55 HP) & heals wounded Sukuna/Mahoraga (+45 HP)!
    if attacker.preset == AGITO_PRESET and skill_name == "agito_deer_rct":
        self_heal = min(attacker.max_hp - attacker.hp, 55.0)
        attacker.hp += self_heal
        allies = [
            a for a in game.roster.actors.values()
            if a is not attacker and a.alive and getattr(a, "roster_visible", True)
            and not boss_ai.are_factions_hostile(attacker.faction, a.faction)
            and scene_skills.clear_segment(game, boss_ai._actor_pos(attacker), boss_ai._actor_pos(a), reach=32.)
        ]
        if allies:
            wounded = min(allies, key=lambda a: a.hp / max(1.0, a.max_hp))
            ally_heal = min(wounded.max_hp - wounded.hp, 45.0)
            wounded.hp += ally_heal
            msg = f"ROUND DEER RCT! 颚吐反转术式自愈 +{self_heal:.0f} 并为 {wounded.preset.upper()} 回复 +{ally_heal:.0f} HP！"
        else:
            msg = f"ROUND DEER RCT! 颚吐高速再生 +{self_heal:.0f} HP！"

    # 9) Sukuna's World-Cutting Slash
    if attacker.preset == SUKUNA_PRESET and skill_name == "world_cutting_slash":
        # The traversed cutting plane is the only source of structural cuts.
        msg = "WORLD-CUTTING SLASH! 宿傩拓展术式对象「世界斩」斩断空间！"

    return base_dmg, msg


def register_shinjuku_bosses():
    """Register Gojo Satoru, Ryomen Sukuna & Merged Beast Agito into the universal engine."""
    setattr(world_boss, f"add_{GOJO_PRESET}", add_gojo_satoru)
    setattr(world_boss, f"add_{SUKUNA_PRESET}", add_ryomen_sukuna)
    setattr(world_boss, f"add_{AGITO_PRESET}", add_merged_beast_agito)
    import yuta_combat
    yuta_combat.register()
    import sweep_course
    sweep_course.register()
    world_runtime.register_boss_preset(GOJO_PRESET, 1800.0)
    world_runtime.register_boss_preset(SUKUNA_PRESET, 1850.0)
    world_runtime.register_boss_preset(AGITO_PRESET, 720.0)
    boss_ai.ARCHETYPE_PROFILES["gojo_satoru"] = GOJO_AI_PROFILE
    boss_ai.ARCHETYPE_PROFILES["ryomen_sukuna"] = SUKUNA_AI_PROFILE
    boss_ai.ARCHETYPE_PROFILES["merged_beast_agito"] = AGITO_AI_PROFILE
    boss_ai.ARCHETYPE_PROFILES["mahoraga"] = MAHORAGA_AI_PROFILE
    boss_ai.PRESET_DEFAULT_ARCHETYPE["mahoraga"] = "mahoraga"
    boss_ai.PRESET_DEFAULT_ARCHETYPE[GOJO_PRESET] = "gojo_satoru"
    boss_ai.PRESET_DEFAULT_ARCHETYPE[SUKUNA_PRESET] = "ryomen_sukuna"
    boss_ai.PRESET_DEFAULT_ARCHETYPE[AGITO_PRESET] = "merged_beast_agito"
    boss_ai.SKILL_DAMAGE_PROFILE.update(SHINJUKU_SKILLS)
    for preset in (GOJO_PRESET, SUKUNA_PRESET, AGITO_PRESET, "mahoraga"):
        boss_ai.CONTEXT_SKILL_PICKERS[preset] = _shinjuku_pick_skill
    for preset in (GOJO_PRESET, SUKUNA_PRESET, AGITO_PRESET):
        boss_ai.CUSTOM_CAST_HOOKS[preset] = _shinjuku_on_cast
    boss_ai.CONFIRMED_HIT_OBSERVERS[GOJO_PRESET] = _record_shinjuku_hit
    for preset in (yuta_combat.YUTA, yuta_combat.RIKA):
        boss_ai.CONFIRMED_HIT_OBSERVERS[preset] = observe_shadow_hit
