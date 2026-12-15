"""Universal 6-Joint 3D Articulated Skeleton Rig & Dodge Afterimage System.

Automatically rigs ANY MonsterActor (Smooth-SDF, procedural, or imported .obj/.glb)
from its existing `part_glyphs` without adding a single extra voxel:
- Full-body Yaw rotation so fighters genuinely FACE their opponent
- True hip-pivot alternating leg swing & shoulder-pivot arm swing while running
- True torso forward lean during sprint, overhead arm wind-up, and downward slash arc
- Side-lean dodge tilt & vertical jump arc physics
- Zero-drift vectorized matrix transform from immutable base local coordinates
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np


def _rot_y(angle: float) -> np.ndarray:
    c, s = math.cos(angle), math.sin(angle)
    return np.array([[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]], dtype=np.float32)


def _rot_x(angle: float) -> np.ndarray:
    c, s = math.cos(angle), math.sin(angle)
    return np.array([[1.0, 0.0, 0.0], [0.0, c, -s], [0.0, s, c]], dtype=np.float32)


def _rot_z(angle: float) -> np.ndarray:
    c, s = math.cos(angle), math.sin(angle)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]], dtype=np.float32)


def _classify_joint(part_name: str) -> str:
    low = str(part_name or "").lower()
    if any(k in low for k in ("wheel", "halo", "aura", "orb", "ring")):
        return "aura"
    if any(k in low for k in ("wing", "feather")):
        return "wing"
    if any(k in low for k in ("arm", "hand", "blade", "sword", "claw", "staff", "weapon")):
        if "left" in low or "_l" in low or "-l" in low:
            return "arm_l"
        return "arm_r"
    if any(k in low for k in ("head", "hair", "crown", "antler", "horn", "face")):
        return "head"
    if any(k in low for k in ("leg", "shin", "foot", "pants", "hakama", "tail")):
        if "left" in low or "_l" in low or "-l" in low:
            return "leg_l"
        return "leg_r"
    return "torso"


@dataclass
class RigPartCache:
    part_name: str
    joint: str
    indices: np.ndarray        # (M,) intp
    base_world: np.ndarray     # (M, 3) float32 authored world positions
    local_root: np.ndarray     # (M, 3) float32 relative to actor root (ax0, base_y, az0)
    pivot_local: np.ndarray    # (3,) float32 joint pivot in actor-local space


@dataclass
class ActorRig:
    root_origin: np.ndarray    # (3,) float32 authored (ax0, base_y, az0)
    parts: list[RigPartCache]
    height: float


def _build_actor_rig(rasterizer, actor) -> ActorRig | None:
    if not actor.part_glyphs or rasterizer is None:
        return None
    n_pos = len(rasterizer.positions)
    ax0, az0 = actor.anchor
    by0 = float(getattr(actor, "base_y", 0.0))
    root = np.array([float(ax0), by0, float(az0)], dtype=np.float32)

    all_y = []
    parts_cache: list[RigPartCache] = []
    for pname, idxs in actor.part_glyphs.items():
        if not idxs:
            continue
        arr = np.asarray(idxs, dtype=np.intp)
        arr = arr[arr < n_pos]
        if not len(arr):
            continue
        bw = rasterizer.positions[arr].astype(np.float32)
        loc = bw - root[None, :]
        all_y.append(loc[:, 1])
        joint = _classify_joint(pname)

        # Infer realistic anatomical joint pivot from part bounding box
        ymin, ymax = float(loc[:, 1].min()), float(loc[:, 1].max())
        cx, cz = float(loc[:, 0].mean()), float(loc[:, 2].mean())
        if joint in ("arm_l", "arm_r", "leg_l", "leg_r"):
            # Shoulder / hip pivot near top of limb!
            pivot = np.array([cx * 0.65, ymax - (ymax - ymin) * 0.14, cz * 0.5], dtype=np.float32)
        elif joint == "head":
            pivot = np.array([0.0, ymin, 0.0], dtype=np.float32)
        elif joint == "aura":
            pivot = np.array([cx, (ymin + ymax) * 0.5, cz], dtype=np.float32)
        else:
            # Waist / torso pivot near lower-middle
            pivot = np.array([0.0, ymin + (ymax - ymin) * 0.35, 0.0], dtype=np.float32)

        parts_cache.append(
            RigPartCache(
                part_name=pname,
                joint=joint,
                indices=arr,
                base_world=bw,
                local_root=loc,
                pivot_local=pivot,
            )
        )
    if not parts_cache:
        return None
    h = float(max(arr.max() for arr in all_y)) if all_y else 12.0
    return ActorRig(root_origin=root, parts=parts_cache, height=max(4.0, h))


def step_articulated_rig(game, dt: float, elapsed: float):
    """Update true 6-joint 3D articulated poses (facing, run stride, arm slash, dodge lean, jump arc)."""
    rasterizer = getattr(game, "rasterizer", None)
    roster = getattr(game, "roster", None)
    if rasterizer is None or roster is None or dt <= 0.0:
        return

    n_off = len(rasterizer.offsets)
    actors = list(roster.actors.values())
    by_id = {a.identifier: a for a in actors}

    for actor in actors:
        if not actor.alive or not getattr(actor, "roster_visible", True):
            continue
        rig: ActorRig | None = getattr(actor, "_skeleton_rig", None)
        if rig is None:
            rig = _build_actor_rig(rasterizer, actor)
            actor._skeleton_rig = rig
        if rig is None:
            continue

        # 1) Decay combat pose & jump/dodge timers
        actor._strike_timer = max(0.0, float(getattr(actor, "_strike_timer", 0.0)) - dt)
        actor._recoil_timer = max(0.0, float(getattr(actor, "_recoil_timer", 0.0)) - dt)
        actor._dodge_timer = max(0.0, float(getattr(actor, "_dodge_timer", 0.0)) - dt)

        # Vertical jump arc physics (real gravity jump / aerial evade!)
        jy = float(getattr(actor, "_jump_y", 0.0))
        jvy = float(getattr(actor, "_jump_vy", 0.0))
        # Parkour already integrates velocity and sweeps both head and feet in
        # boss_ai. Do not charge a second gravity term in the pose renderer.
        parkour_air = getattr(actor, "_parkour_airborne", False)
        if parkour_air:
            actor._jump_y = jy = 0.
        elif jy > 0.0 or jvy > 0.0:
            jvy -= 26.0 * dt
            jy += jvy * dt
            if jy <= 0.0:
                jy = 0.0
                jvy = 0.0
            actor._jump_y = jy
            actor._jump_vy = jvy

        # 2) Compute movement speed & facing yaw toward opponent
        ax, az = float(actor.anchor[0]), float(actor.anchor[1])
        prev_ax, prev_az = getattr(actor, "_prev_rig_anchor", (ax, az))
        move_speed = math.hypot(ax - prev_ax, az - prev_az) / max(1e-3, dt)
        actor._prev_rig_anchor = (ax, az)
        is_running = move_speed > 1.2

        yaw = float(getattr(actor, "_facing_yaw", 0.0))
        tid = getattr(actor, "ai_target_id", "")
        if tid and tid in by_id:
            tx, tz = by_id[tid].anchor
            dx, dz = tx - ax, tz - az
            if math.hypot(dx, dz) > 0.25:
                # Authored models face +Z -> yaw = atan2(dx, dz)
                target_yaw = math.atan2(dx, dz)
                # Smooth shortest-angle turn
                diff = (target_yaw - yaw + math.pi) % math.tau - math.pi
                yaw += diff * min(1.0, dt * 10.0)
        actor._facing_yaw = yaw

        # 3) Compute joint angles (radians) for current combat state!
        tele = float(getattr(actor, "ai_telegraph", 0.0))
        strike = float(getattr(actor, "_strike_timer", 0.0))
        recoil = float(getattr(actor, "_recoil_timer", 0.0))
        dodge = float(getattr(actor, "_dodge_timer", 0.0))
        dodge_dir = float(getattr(actor, "_dodge_side", 1.0))

        run_phase = elapsed * 13.5 + (hash(actor.identifier) % 11) * 0.5
        idle_phase = elapsed * 3.4 + (hash(actor.identifier) % 7) * 0.7

        # Running leg & arm swing angles (real hip & shoulder articulation!)
        run_amp = min(1.0, move_speed / 9.0) if is_running else 0.0
        leg_swing = math.sin(run_phase) * 0.68 * run_amp          # ±39 deg hip swing!
        arm_run_swing = -math.sin(run_phase) * 0.52 * run_amp     # Opposite shoulder swing!
        torso_lean_x = 0.28 * run_amp + math.sin(idle_phase) * 0.04
        body_bob_y = abs(math.sin(run_phase)) * 0.55 * run_amp + math.sin(idle_phase) * 0.28

        # Combat state overrides
        arm_r_pitch = arm_run_swing
        arm_l_pitch = -arm_run_swing
        torso_twist_y = 0.0
        body_roll_z = 0.0

        if tele > 0.0:
            w = min(1.0, tele / 0.35)
            arm_r_pitch = -1.25 * w          # Raise right arm / weapon high overhead!
            arm_l_pitch = -0.55 * w
            torso_lean_x -= 0.22 * w
            torso_twist_y -= 0.35 * w
        elif strike > 0.0:
            s = min(1.0, strike / 0.28)
            combo = int(getattr(actor, "_combo_step", 0)) % 3
            if combo == 0:
                # Hit 1: Heavy right-arm overhead slash
                arm_r_pitch = 1.48 * s
                arm_l_pitch = -0.45 * s
                torso_lean_x += 0.34 * s
                torso_twist_y += 0.52 * s
            elif combo == 1:
                # Hit 2: Left-arm cross-hook / counter sweep
                arm_l_pitch = 1.48 * s
                arm_r_pitch = -0.45 * s
                torso_lean_x += 0.30 * s
                torso_twist_y -= 0.56 * s
            else:
                # Hit 3: Twin-arm finisher / power slam!
                arm_r_pitch = 1.32 * s
                arm_l_pitch = 1.32 * s
                torso_lean_x += 0.44 * s
                torso_twist_y += 0.15 * s
        elif recoil > 0.0:
            r = min(1.0, recoil / 0.22)
            torso_lean_x -= 0.38 * r         # Snap upper body backward on hit!
            arm_r_pitch -= 0.45 * r
            arm_l_pitch -= 0.45 * r

        if dodge > 0.0:
            d = min(1.0, dodge / 0.30)
            body_roll_z = dodge_dir * 0.48 * d   # Dramatic 28-deg anime side-step lean!
            torso_lean_x += 0.18 * d

        # Aerial mid-air tuck pose when leaping over beams or fighting airborne!
        if jy > 0.75:
            air_f = min(1.0, jy / 5.5)
            leg_swing = 0.62 * air_f
            torso_lean_x += 0.20 * air_f
            if tele <= 0.0 and strike <= 0.0:
                arm_r_pitch -= 0.38 * air_f
                arm_l_pitch += 0.38 * air_f

        # Stand cleanly on top of collapsed rubble piles or terrain craters!
        collision = getattr(game, "collision", None)
        floor_y = float(collision.ground_height(ax, az)) if (collision is not None and hasattr(collision, "ground_height")) else float(getattr(actor, "base_y", 0.0))
        if parkour_air:
            floor_y = float(actor.base_y)
        cur_root = np.array([ax, floor_y + jy + body_bob_y, az], dtype=np.float32)
        rot_root = _rot_y(yaw) @ _rot_z(body_roll_z) @ _rot_x(torso_lean_x)

        # Apply articulated joint rotation per part in 1 clean vectorized matmul
        severed = getattr(actor, "severed_parts", ())
        for part in rig.parts:
            if part.part_name in severed:
                continue
            j = part.joint
            loc = part.local_root
            piv = part.pivot_local

            if j == "arm_r":
                j_rot = _rot_y(torso_twist_y) @ _rot_x(arm_r_pitch)
                posed = (loc - piv[None, :]) @ j_rot.T + piv[None, :]
            elif j == "arm_l":
                j_rot = _rot_y(torso_twist_y) @ _rot_x(arm_l_pitch)
                posed = (loc - piv[None, :]) @ j_rot.T + piv[None, :]
            elif j == "leg_l":
                j_rot = _rot_x(leg_swing)
                posed = (loc - piv[None, :]) @ j_rot.T + piv[None, :]
            elif j == "leg_r":
                j_rot = _rot_x(-leg_swing)
                posed = (loc - piv[None, :]) @ j_rot.T + piv[None, :]
            elif j == "aura":
                # Spin Mahoraga's wheel / Sukuna's halo / Gojo's Infinity orb continuously!
                wheel_ang = float(getattr(actor, "adaptation_wheel_angle", 0.0)) + elapsed * 1.6
                j_rot = _rot_z(wheel_ang)
                posed = (loc - piv[None, :]) @ j_rot.T + piv[None, :]
            elif j == "wing":
                flap = math.sin(elapsed * 7.5) * 0.38
                j_rot = _rot_z(flap if piv[0] >= 0.0 else -flap)
                posed = (loc - piv[None, :]) @ j_rot.T + piv[None, :]
            elif j == "head":
                j_rot = _rot_y(torso_twist_y * 0.5)
                posed = (loc - piv[None, :]) @ j_rot.T + piv[None, :]
            else:
                j_rot = _rot_y(torso_twist_y * 0.65)
                posed = (loc - piv[None, :]) @ j_rot.T + piv[None, :]

            world_posed = posed @ rot_root.T + cur_root[None, :]
            valid_mask = part.indices < n_off
            if np.all(valid_mask):
                rasterizer.offsets[part.indices] = world_posed - part.base_world
            else:
                idx = part.indices[valid_mask]
                rasterizer.offsets[idx] = world_posed[valid_mask] - part.base_world[valid_mask]
