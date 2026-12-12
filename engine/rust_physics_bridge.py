"""Optional Rapier world for explicitly registered bodies, separate from Python debris."""
from __future__ import annotations

import math
import numpy as np

try:
    import vector_rust_physics as _native  # type: ignore[import-not-found]
    RUST_PHYSICS_AVAILABLE = True
    RUST_PHYSICS_VERSION = str(_native.engine_version())
except Exception:
    _native = None
    RUST_PHYSICS_AVAILABLE = False
    RUST_PHYSICS_VERSION = "unavailable (python fallback)"

DEFAULT_PYTHON_MAX_ACTIVE_BLOCKS = 112
RUST_MAX_ACTIVE_BLOCKS = 1024


def effective_max_active_blocks(default: int = DEFAULT_PYTHON_MAX_ACTIVE_BLOCKS) -> int:
    """Return the active rigid-block budget for the currently loaded backend."""
    return max(default, RUST_MAX_ACTIVE_BLOCKS) if RUST_PHYSICS_AVAILABLE else default


def _quat_rotate_points(local_pts: np.ndarray, q: tuple[float, float, float, float]) -> np.ndarray:
    """Rotate (N, 3) local points by quaternion (qx, qy, qz, qw)."""
    qx, qy, qz, qw = q
    xx, yy, zz = qx * qx, qy * qy, qz * qz
    xy, xz, yz = qx * qy, qx * qz, qy * qz
    wx, wy, wz = qw * qx, qw * qy, qw * qz
    rot = np.array(
        (
            (1.0 - 2.0 * (yy + zz), 2.0 * (xy - wz), 2.0 * (xz + wy)),
            (2.0 * (xy + wz), 1.0 - 2.0 * (xx + zz), 2.0 * (yz - wx)),
            (2.0 * (xz - wy), 2.0 * (yz + wx), 1.0 - 2.0 * (xx + yy)),
        ),
        dtype=np.float32,
    )
    return local_pts @ rot.T


class RustPhysicsBridge:
    """Thin, zero-overhead bridge attaching a Rapier3D RustRigidWorld to a game instance."""

    def __init__(self, *, gravity_y: float = -24.0, ground_y: float = 0.0, backend=None):
        self._backend = backend if backend is not None else _native
        self.enabled = self._backend is not None
        self.world = (
            self._backend.RustRigidWorld(float(gravity_y), float(ground_y))
            if self.enabled
            else None
        )
        self._block_map: dict[int, tuple[object, np.ndarray]] = {}
        self._static_map: dict[object, int] = {}
        self._crush_queue: list[tuple[float, float, float, float]] = []

    def register_static_box(
        self,
        key: object,
        center: tuple[float, float, float],
        half_extents: tuple[float, float, float],
        *,
        friction: float = 0.82,
        restitution: float = 0.05,
    ) -> int | None:
        if not self.enabled or self.world is None:
            return None
        if key in self._static_map:
            return self._static_map[key]
        sid = int(
            self.world.add_static_box(
                (float(center[0]), float(center[1]), float(center[2])),
                (float(half_extents[0]), float(half_extents[1]), float(half_extents[2])),
                float(friction),
                float(restitution),
            )
        )
        self._static_map[key] = sid
        return sid

    def remove_static_box(self, key: object, *, wake_margin: float = 0.75) -> int:
        if not self.enabled or self.world is None:
            return 0
        sid = self._static_map.pop(key, None)
        if sid is None:
            return 0
        return int(self.world.remove_static_box(sid, float(wake_margin)))

    def spawn_rigid_block(self, block: object, *, density: float = 2.4) -> int | None:
        """Mirror a Python RigidBlock into Rapier3D with tight AABB/compound geometry."""
        if not self.enabled or self.world is None:
            return None
        current = getattr(block, "_rust_body_id", None)
        if current is not None:
            return current if self._block_map.get(current, (None,))[0] is block else None
        if len(self._block_map) >= RUST_MAX_ACTIVE_BLOCKS:
            return None
        local_pts = np.asarray(getattr(block, "local_pts", np.zeros((1, 3))), dtype=np.float32)
        centroid = np.asarray(getattr(block, "centroid", np.zeros(3)), dtype=np.float32)
        vel = np.asarray(getattr(block, "velocity", np.zeros(3)), dtype=np.float32)
        omega = np.asarray(getattr(block, "omega", np.zeros(3)), dtype=np.float32)

        if len(local_pts) > 0:
            mins = local_pts.min(axis=0)
            maxs = local_pts.max(axis=0)
            half_ext = np.maximum((maxs - mins) * 0.5 + 0.35, 0.35)
        else:
            half_ext = np.array([0.45, 0.45, 0.45], dtype=np.float32)

        bid = int(
            self.world.spawn_block(
                (float(centroid[0]), float(centroid[1]), float(centroid[2])),
                (float(half_ext[0]), float(half_ext[1]), float(half_ext[2])),
                (float(vel[0]), float(vel[1]), float(vel[2])),
                (float(omega[0]), float(omega[1]), float(omega[2])),
                float(density),
            )
        )
        self._block_map[bid] = (block, local_pts.copy())
        setattr(block, "_rust_body_id", bid)
        return bid

    def remove_rigid_block(self, block: object) -> bool:
        bid = getattr(block, "_rust_body_id", None)
        if bid is None or not self.enabled or self.world is None:
            return False
        if self._block_map.get(bid, (None,))[0] is not block:
            return False
        del self._block_map[bid]
        setattr(block, "_rust_body_id", None)
        return bool(self.world.remove_block(int(bid)))

    def apply_radial_impulse(
        self, center: tuple[float, float, float], radius: float, strength: float, *, lift: float = 0.35
    ) -> int:
        if not self.enabled or self.world is None:
            return 0
        return int(
            self.world.apply_radial_impulse(
                (float(center[0]), float(center[1]), float(center[2])),
                float(radius),
                float(strength),
                float(lift),
            )
        )

    def step(self, dt: float, rasterizer=None, *, crush_impulse_threshold: float = 18.0) -> int:
        """Advance Rapier3D and sync dynamic block transforms back to Python + rasterizer."""
        if not self.enabled or self.world is None or not self._block_map or not math.isfinite(dt) or dt <= 0:
            return 0
        states, crushes = self.world.step(float(dt), float(crush_impulse_threshold), 24)
        if crushes:
            self._crush_queue.extend(
                (float(x), float(y), float(z), float(imp)) for (x, y, z, imp) in crushes
            )
            if len(self._crush_queue) > 96:
                self._crush_queue = self._crush_queue[-96:]

        updated = 0
        offsets = getattr(rasterizer, "offsets", None) if rasterizer is not None else None
        base_pos = getattr(rasterizer, "positions", None) if rasterizer is not None else None

        for bid, pos, quat, linvel, sleeping in states:
            entry = self._block_map.get(int(bid))
            if entry is None:
                continue
            blk, rest_local = entry
            c = np.asarray(pos, dtype=np.float32)
            v = np.asarray(linvel, dtype=np.float32)
            rot_local = _quat_rotate_points(rest_local, quat)
            blk.centroid = c
            blk.velocity = v
            blk.local_pts = rot_local
            blk.settled = bool(sleeping and float(np.dot(v, v)) < 0.04)
            if offsets is not None and base_pos is not None:
                idx = getattr(blk, "indices", None)
                if idx is not None and len(idx):
                    idx = np.asarray(idx, dtype=np.intp)
                    if len(idx) == len(rot_local):
                        valid = (idx >= 0) & (idx < min(len(offsets), len(base_pos)))
                        offsets[idx[valid]] = c + rot_local[valid] - base_pos[idx[valid]]
            updated += 1
        return updated

    def drain_crush_contacts(self, limit: int = 24) -> list[tuple[float, float, float, float]]:
        """Consume recent high-impulse structural crush contacts for micro-voxel bursts."""
        if not self._crush_queue:
            return []
        out = self._crush_queue[:limit]
        del self._crush_queue[:limit]
        return out

    def reset(self) -> None:
        for block, _ in self._block_map.values():
            block._rust_body_id = None
        self._block_map.clear()
        self._static_map.clear()
        self._crush_queue.clear()
        if self.enabled and self.world is not None:
            self.world.reset()


def ensure_rust_bridge(game) -> RustPhysicsBridge:
    """Attach (or return) a RustPhysicsBridge on `game`."""
    bridge = getattr(game, "rust_physics", None)
    if bridge is None:
        bridge = RustPhysicsBridge()
        game.rust_physics = bridge
    return bridge
