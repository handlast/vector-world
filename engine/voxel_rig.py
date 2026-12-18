"""Voxel Rigging (绑骨), Bone-Guided Cloth Splitting (布料拆算), and FK Animator.

Provides a clean, zero-bloat humanoid skeleton for voxelized .glb/.vrm/.obj/.vox
characters:
  1. Uses real glTF skinning (`JOINTS_0` / `WEIGHTS_0` + joint names) when present.
  2. Falls back to geometry-based procedural humanoid auto-rigging for static
     sculptures/figurines/.vox models.
  3. Binds unskinned cloth & hair voxel to its nearest rigid parent bone (sleeves ->
     arms, coat hem -> hips/spine, hair -> head) so PBD cloth physics follows live
     skeletal motion cleanly.
  4. Exports `part_voxel_indices` (`head`, `torso`, `left_arm`, `right_arm`,
     `left_leg`, `right_leg`) directly compatible with `world_game.py` voxel
     dismemberment (向量肢解).
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np


CANONICAL_BONES: Tuple[str, ...] = (
    "hips",       # 0 (root)
    "spine",      # 1 (parent: hips)
    "head",       # 2 (parent: spine)
    "left_arm",   # 3 (parent: spine)
    "right_arm",  # 4 (parent: spine)
    "left_leg",   # 5 (parent: hips)
    "right_leg",  # 6 (parent: hips)
)

CANONICAL_PARENTS: Tuple[int, ...] = (-1, 0, 1, 1, 1, 0, 0)

BONE_TO_DISMEMBER_PART: Dict[int, str] = {
    0: "torso",
    1: "torso",
    2: "head",
    3: "left_arm",
    4: "right_arm",
    5: "left_leg",
    6: "right_leg",
}


def map_joint_name_to_canonical(name: str) -> int:
    """Map standard Mixamo / VRM / Blender / Unity bone names onto CANONICAL_BONES (0..6)."""
    s = str(name or "").lower().replace("-", "_").replace(" ", "_")
    is_left = any(k in s for k in ("left", "_l_", ".l", "_l", "l_arm", "l_leg", "l_hand", "l_foot", "l_shoulder"))
    is_right = any(k in s for k in ("right", "_r_", ".r", "_r", "r_arm", "r_leg", "r_hand", "r_foot", "r_shoulder"))

    if any(k in s for k in ("arm", "shoulder", "clavicle", "elbow", "wrist", "hand", "finger", "thumb", "sleeve")):
        if is_left and not is_right:
            return 3  # left_arm
        if is_right and not is_left:
            return 4  # right_arm
        return 3
    if any(k in s for k in ("leg", "thigh", "upleg", "knee", "calf", "shin", "ankle", "foot", "toe")):
        if is_left and not is_right:
            return 5  # left_leg
        if is_right and not is_left:
            return 6  # right_leg
        return 5
    if any(k in s for k in ("head", "neck", "jaw", "eye", "hair", "face", "_ear", "ear_")):
        return 2  # head
    if any(k in s for k in ("spine", "chest", "torso", "rib", "upperbody", "bust", "coat", "cape")):
        return 1  # spine
    return 0  # hips (root fallback)


@dataclass
class VoxelRig:
    """Per-voxel skeletal binding + bone-grouped cloth split metadata."""

    bone_names: Tuple[str, ...]
    bone_parents: np.ndarray               # (B,) int32
    bone_rest_positions: np.ndarray        # (B, 3) float32 pivot in actor-local space
    voxel_bone_ids: np.ndarray             # (N,) int16 canonical bone index (0..6)
    part_voxel_indices: Dict[str, Tuple[int, ...]] = field(default_factory=dict)
    cloth_subgroups: Dict[str, Tuple[int, ...]] = field(default_factory=dict)
    rig_source: str = "auto_humanoid"      # "gltf_skin" or "auto_humanoid"

    def summary(self) -> Dict[str, object]:
        counts = {
            name: int((self.voxel_bone_ids == i).sum())
            for i, name in enumerate(self.bone_names)
        }
        return {
            "rig_source": self.rig_source,
            "bone_voxel_counts": counts,
            "cloth_subgroups": {k: len(v) for k, v in self.cloth_subgroups.items()},
        }


def _compute_canonical_pivots(
    positions: np.ndarray,
    bone_ids: np.ndarray,
    rigid_mask: np.ndarray,
) -> np.ndarray:
    """Compute realistic joint pivot positions for the 7 canonical bones."""
    n = len(positions)
    pivots = np.zeros((len(CANONICAL_BONES), 3), dtype=np.float32)
    if n == 0:
        return pivots

    y_min = float(positions[:, 1].min())
    y_max = float(positions[:, 1].max())
    h = max(1e-4, y_max - y_min)
    cx = float(0.5 * (positions[:, 0].min() + positions[:, 0].max()))
    cz = float(0.5 * (positions[:, 2].min() + positions[:, 2].max()))

    # Sensible humanoid defaults
    pivots[0] = [cx, y_min + 0.50 * h, cz]            # hips
    pivots[1] = [cx, y_min + 0.56 * h, cz]            # spine base
    pivots[2] = [cx, y_min + 0.80 * h, cz]            # neck / head pivot
    pivots[3] = [cx - 0.14 * h, y_min + 0.76 * h, cz] # left shoulder
    pivots[4] = [cx + 0.14 * h, y_min + 0.76 * h, cz] # right shoulder
    pivots[5] = [cx - 0.07 * h, y_min + 0.48 * h, cz] # left hip
    pivots[6] = [cx + 0.07 * h, y_min + 0.48 * h, cz] # right hip

    def _ref(bid: int) -> np.ndarray:
        m = rigid_mask & (bone_ids == bid)
        if not np.any(m):
            m = bone_ids == bid
        return positions[m]

    # Refine each pivot to sit at the anatomical joint (top of leg/arm, bottom of head/spine)
    p_hips = _ref(0)
    if len(p_hips):
        pivots[0] = p_hips.mean(axis=0)
    p_spine = _ref(1)
    if len(p_spine):
        pivots[1] = [float(p_spine[:, 0].mean()), float(np.percentile(p_spine[:, 1], 15)), float(p_spine[:, 2].mean())]
    p_head = _ref(2)
    if len(p_head):
        pivots[2] = [float(p_head[:, 0].mean()), float(np.percentile(p_head[:, 1], 8)), float(p_head[:, 2].mean())]
    p_larm = _ref(3)
    if len(p_larm):
        # Shoulder pivot = inner-top edge of left arm
        pivots[3] = [float(np.percentile(p_larm[:, 0], 85)), float(np.percentile(p_larm[:, 1], 85)), float(p_larm[:, 2].mean())]
    p_rarm = _ref(4)
    if len(p_rarm):
        pivots[4] = [float(np.percentile(p_rarm[:, 0], 15)), float(np.percentile(p_rarm[:, 1], 85)), float(p_rarm[:, 2].mean())]
    p_lleg = _ref(5)
    if len(p_lleg):
        pivots[5] = [float(p_lleg[:, 0].mean()), float(np.percentile(p_lleg[:, 1], 92)), float(p_lleg[:, 2].mean())]
    p_rleg = _ref(6)
    if len(p_rleg):
        pivots[6] = [float(p_rleg[:, 0].mean()), float(np.percentile(p_rleg[:, 1], 92)), float(p_rleg[:, 2].mean())]

    return pivots


def _auto_head_mask(x: np.ndarray, y_norm: np.ndarray, height: float) -> np.ndarray:
    """Find where the neck broadens into shoulders on upright, unskinned models.

    Using a fixed height alone binds high collars and shoulder caps to the skull.
    Walk down from a crown-width reference; ignore isolated outliers (hair tips,
    fingers) and sparse rows. Keep the legacy split for tiny or ambiguous inputs.
    This is evaluated at bind time only, never inside FK.
    """
    fallback = y_norm >= 0.79
    # Float32 normalization can land a voxel one ULP below an exact row.
    rows = np.floor(y_norm * 100 + 1e-5).astype(np.int16)
    crown = x[(rows >= 90) & (rows < 96)]
    if len(crown) < 16:
        return fallback
    width = float(np.ptp(np.percentile(crown, (5, 95), method="nearest")))
    if not 0.05 * height <= width <= 0.20 * height:
        return fallback

    for row in range(87, 78, -1):
        band = x[rows == row]
        if len(band) >= 8 and np.ptp(np.percentile(band, (5, 95), method="nearest")) > 1.30 * width:
            return rows > row
    return fallback


def build_voxel_rig(
    positions: np.ndarray,
    soft_class: Optional[np.ndarray] = None,
    raw_bone_ids: Optional[np.ndarray] = None,
    raw_joint_names: Optional[Sequence[str]] = None,
) -> VoxelRig:
    """Build a canonical 7-bone humanoid VoxelRig + bone-grouped cloth splits.

    - If `raw_bone_ids` and `raw_joint_names` come from a skinned .glb/.vrm,
      maps each voxel's dominant glTF joint onto CANONICAL_BONES.
    - Otherwise auto-rigs purely from voxel geometry.
    - Binds unskinned cloth voxel to its nearest rigid parent bone (sleeves -> arms,
      coat hem -> hips/spine) and every hair voxel to `head`.
    """
    pos = np.asarray(positions, dtype=np.float32)
    n = len(pos)
    if n == 0:
        return VoxelRig(
            bone_names=CANONICAL_BONES,
            bone_parents=np.array(CANONICAL_PARENTS, dtype=np.int32),
            bone_rest_positions=np.zeros((len(CANONICAL_BONES), 3), dtype=np.float32),
            voxel_bone_ids=np.zeros(0, dtype=np.int16),
        )

    sc = np.asarray(soft_class, dtype=np.uint8) if soft_class is not None else np.zeros(n, dtype=np.uint8)
    cloth_m = sc == 1
    hair_m = sc == 2
    rigid_m = ~(cloth_m | hair_m)
    if not np.any(rigid_m):
        rigid_m = np.ones(n, dtype=bool)

    bone_ids = np.zeros(n, dtype=np.int16)
    rig_source = "auto_humanoid"

    use_gltf_skin = (
        raw_bone_ids is not None
        and raw_joint_names is not None
        and len(raw_bone_ids) == n
        and len(raw_joint_names) > 0
        and np.any(np.asarray(raw_bone_ids) >= 0)
    )
    if use_gltf_skin:
        rig_source = "gltf_skin"
        lut = np.array([map_joint_name_to_canonical(jn) for jn in raw_joint_names], dtype=np.int16)
        rb = np.asarray(raw_bone_ids, dtype=np.int32)
        valid = (rb >= 0) & (rb < len(lut))
        bone_ids[valid] = lut[rb[valid]]
        # Fallback for any unskinned vertices inside a partially skinned glTF
        if not np.all(valid):
            use_gltf_skin = False
    else:
        valid = np.zeros(n, dtype=bool)

    if not use_gltf_skin:
        # Procedural humanoid auto-rig for all unassigned voxels
        unassigned = ~valid
        y_min = float(pos[:, 1].min())
        y_max = float(pos[:, 1].max())
        h = max(1e-4, y_max - y_min)
        y_norm = (pos[:, 1] - y_min) / h

        # Estimate humanoid centerline from head/crown (immune to asymmetric capes/weapons/arms)
        head_band = y_norm >= 0.80
        if np.any(head_band):
            cx = float(np.median(pos[head_band, 0]))
        else:
            cx = float(np.median(pos[:, 0]))
        x_rel = pos[:, 0] - cx
        mid_band = (y_norm >= 0.52) & (y_norm <= 0.74)
        if np.any(mid_band):
            band_half = float(np.percentile(np.abs(x_rel[mid_band]), 90))
            shoulder_x = max(0.085 * h, min(0.145 * h, band_half * 0.54))
        else:
            shoulder_x = 0.11 * h

        auto_b = np.ones(n, dtype=np.int16)  # default: spine (1)
        auto_b[_auto_head_mask(pos[:, 0], y_norm, h)] = 2
        # Hips: 0.44 <= y_norm < 0.56 and near center
        auto_b[(y_norm >= 0.44) & (y_norm < 0.56) & (np.abs(x_rel) <= shoulder_x * 1.15)] = 0
        # Legs: y_norm < 0.48
        auto_b[(y_norm < 0.48) & (x_rel < 0.0)] = 5
        auto_b[(y_norm < 0.48) & (x_rel >= 0.0)] = 6
        # Arms: 0.40 <= y_norm < 0.80 and outside shoulder_x
        arm_band = (y_norm >= 0.40) & (y_norm < 0.80)
        auto_b[arm_band & (x_rel < -shoulder_x)] = 3
        auto_b[arm_band & (x_rel > shoulder_x)] = 4

        # A tagged face can extend below the inferred neck (tilted chin).
        auto_b[sc == 3] = 2
        bone_ids[unassigned] = auto_b[unassigned]

    # Hair always binds to Head (2)
    bone_ids[hair_m] = 2

    # Bone-guided cloth splitting: bind each cloth voxel to its nearest rigid parent bone
    # (so sleeves follow left_arm/right_arm, coat hem follows hips/spine, cape follows spine)
    # Proximity must never override an authored sleeve/collar joint.
    unbound_cloth = cloth_m & ~valid
    if np.any(unbound_cloth) and np.any(rigid_m):
        rigid_idx = np.flatnonzero(rigid_m)
        cloth_idx = np.flatnonzero(unbound_cloth)
        # Subsample rigid reference points if large (>1200) for fast O(N) nearest-bone lookup
        if len(rigid_idx) > 1200:
            step = max(1, len(rigid_idx) // 1200)
            ref_idx = rigid_idx[::step]
        else:
            ref_idx = rigid_idx
        ref_pos = pos[ref_idx]
        ref_bones = bone_ids[ref_idx]
        # Chunked distance calculation to keep memory tiny
        chunk = 512
        for start in range(0, len(cloth_idx), chunk):
            c_slice = cloth_idx[start:start + chunk]
            cp = pos[c_slice]
            d2 = np.sum((cp[:, None, :] - ref_pos[None, :, :]) ** 2, axis=2)
            nearest = np.argmin(d2, axis=1)
            bone_ids[c_slice] = ref_bones[nearest]

    pivots = _compute_canonical_pivots(pos, bone_ids, rigid_m)

    # Build dismemberment part_voxel_indices (compatible with world_game.py actor.part_glyphs)
    part_map: Dict[str, List[int]] = {
        "head": [], "torso": [], "left_arm": [], "right_arm": [], "left_leg": [], "right_leg": [],
    }
    for idx in range(n):
        pname = BONE_TO_DISMEMBER_PART.get(int(bone_ids[idx]), "torso")
        part_map[pname].append(idx)
    part_voxel_indices = {k: tuple(v) for k, v in part_map.items() if v}

    # Build cloth_subgroups (布料分部位拆算)
    cloth_groups: Dict[str, List[int]] = {}
    for idx in np.flatnonzero(cloth_m):
        bname = CANONICAL_BONES[int(bone_ids[idx])]
        key = f"cloth_{bname}"
        cloth_groups.setdefault(key, []).append(int(idx))
    if np.any(hair_m):
        cloth_groups["hair_head"] = [int(i) for i in np.flatnonzero(hair_m)]
    cloth_subgroups = {k: tuple(v) for k, v in cloth_groups.items()}

    return VoxelRig(
        bone_names=CANONICAL_BONES,
        bone_parents=np.array(CANONICAL_PARENTS, dtype=np.int32),
        bone_rest_positions=pivots,
        voxel_bone_ids=bone_ids,
        part_voxel_indices=part_voxel_indices,
        cloth_subgroups=cloth_subgroups,
        rig_source=rig_source,
    )


def _euler_xyz_to_mat3(rx: float, ry: float, rz: float) -> np.ndarray:
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    Rx = np.array([[1.0, 0.0, 0.0], [0.0, cx, -sx], [0.0, sx, cx]], dtype=np.float32)
    Ry = np.array([[cy, 0.0, sy], [0.0, 1.0, 0.0], [-sy, 0.0, cy]], dtype=np.float32)
    Rz = np.array([[cz, -sz, 0.0], [sz, cz, 0.0], [0.0, 0.0, 1.0]], dtype=np.float32)
    return (Rz @ Ry @ Rx).astype(np.float32)


def procedural_humanoid_pose(
    t: float,
    speed: float = 0.0,
    action_mode: str = "idle",
) -> Dict[str, Tuple[float, float, float]]:
    """Lightweight procedural bone rotations (rx, ry, rz in radians) for voxel actors."""
    mode = str(action_mode or "idle").lower()
    pose: Dict[str, Tuple[float, float, float]] = {}

    if mode == "dash":
        pose["spine"] = (0.28, 0.0, 0.0)
        pose["head"] = (-0.18, 0.0, 0.0)
        pose["left_arm"] = (-0.55, 0.0, -0.18)
        pose["right_arm"] = (-0.55, 0.0, 0.18)
        sw = math.sin(t * 14.0) * 0.45
        pose["left_leg"] = (sw, 0.0, 0.0)
        pose["right_leg"] = (-sw, 0.0, 0.0)
    elif mode == "cast":
        pose["spine"] = (0.06, -0.18, 0.0)
        pose["head"] = (-0.05, 0.12, 0.0)
        pose["right_arm"] = (-1.15, -0.25, 0.10)
        pose["left_arm"] = (-0.35, 0.15, -0.10)
    elif mode == "slash":
        sw = math.sin(t * 16.0)
        pose["spine"] = (0.14, 0.35 * sw, 0.0)
        pose["right_arm"] = (-0.95 + 0.65 * sw, 0.45 * sw, 0.20)
        pose["left_arm"] = (-0.30, -0.20 * sw, -0.15)
    elif speed > 0.25 or mode == "run":
        amp = min(0.70, 0.25 + speed * 0.12)
        sw = math.sin(t * (7.5 + min(5.0, speed))) * amp
        pose["spine"] = (0.12, 0.06 * math.sin(t * 7.5), 0.0)
        pose["left_arm"] = (-sw * 0.85, 0.0, -0.08)
        pose["right_arm"] = (sw * 0.85, 0.0, 0.08)
        pose["left_leg"] = (sw, 0.0, 0.0)
        pose["right_leg"] = (-sw, 0.0, 0.0)
    else:
        breath = math.sin(t * 2.2) * 0.03
        pose["spine"] = (breath, 0.0, 0.0)
        pose["head"] = (-breath * 0.5, math.sin(t * 0.9) * 0.08, 0.0)
        pose["left_arm"] = (0.0, 0.0, -0.05 - breath * 0.5)
        pose["right_arm"] = (0.0, 0.0, 0.05 + breath * 0.5)

    return pose


class VoxelRigAnimator:
    """Real-time Forward Kinematics rigid-bone voxel skinning + cloth anchor driver."""

    def __init__(self, rest_positions: np.ndarray, rig: VoxelRig) -> None:
        self.rest_positions = np.asarray(rest_positions, dtype=np.float32).copy()
        self.rig = rig
        self.n_voxels = len(self.rest_positions)
        self.n_bones = len(rig.bone_names)
        self.name_to_idx = {name: i for i, name in enumerate(rig.bone_names)}

    def compute_world_bone_transforms(
        self,
        bone_euler: Optional[Dict[str, Tuple[float, float, float]]] = None,
    ) -> Tuple[np.ndarray, np.ndarray]:
        """Return (world_rot (B, 3, 3), world_pivot (B, 3)) via Forward Kinematics."""
        rots = np.repeat(np.eye(3, dtype=np.float32)[None, :, :], self.n_bones, axis=0)
        pivots = self.rig.bone_rest_positions.copy()
        eulers = bone_euler or {}

        for b in range(self.n_bones):
            name = self.rig.bone_names[b]
            rx, ry, rz = eulers.get(name, (0.0, 0.0, 0.0))
            local_r = _euler_xyz_to_mat3(rx, ry, rz)
            parent = int(self.rig.bone_parents[b])
            if parent < 0:
                rots[b] = local_r
                pivots[b] = self.rig.bone_rest_positions[b]
            else:
                rots[b] = rots[parent] @ local_r
                rel = self.rig.bone_rest_positions[b] - self.rig.bone_rest_positions[parent]
                pivots[b] = pivots[parent] + (rots[parent] @ rel)
        return rots, pivots

    def evaluate_offsets(
        self,
        bone_euler: Optional[Dict[str, Tuple[float, float, float]]] = None,
        mask: Optional[np.ndarray] = None,
    ) -> np.ndarray:
        """Compute (N, 3) per-voxel local offsets from rest pose for the given bone rotations."""
        offsets = np.zeros((self.n_voxels, 3), dtype=np.float32)
        if self.n_voxels == 0 or not bone_euler:
            return offsets
        rots, pivots = self.compute_world_bone_transforms(bone_euler)
        bids = self.rig.voxel_bone_ids
        for b in range(self.n_bones):
            m = bids == b
            if mask is not None:
                m = m & mask
            if not np.any(m):
                continue
            rel = self.rest_positions[m] - self.rig.bone_rest_positions[b][None, :]
            posed = pivots[b][None, :] + (rel @ rots[b].T)
            offsets[m] = posed - self.rest_positions[m]
        return offsets
