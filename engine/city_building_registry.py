"""Single authoritative registry for city building identity, tier, and destructibility.

Centralizes the three explicit representation tiers:
  - DISPLAY_ONLY: distant visual shell only (no collision, no entity voxels)
  - COLLISION_PROXY: visual shell + collision proxy (not yet promoted to voxels)
  - DESTRUCTIBLE_ENTITY: visual shell linked to live entity voxel slots [slot_start:slot_stop]

All rendering manifests, collision proxies, skill damage queries, structural support
and cross-tile destruction ledgers reference the same canonical ``bldg_id`` here.
"""
from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from enum import Enum


class BuildingTier(str, Enum):
    DISPLAY_ONLY = "display_only"
    COLLISION_PROXY = "collision_proxy"
    DESTRUCTIBLE_ENTITY = "destructible_entity"


class NonDestructibleReason(str, Enum):
    NONE = "none"
    DISPLAY_ONLY_FAR = "display_only_far"
    SLOT_BUDGET_EXCEEDED = "slot_budget_exceeded"
    MACRO_PROXY_UNPROMOTED = "macro_proxy_unpromoted"
    OUTSIDE_ACTIVE_WINDOW = "outside_active_window"


@dataclass
class BuildingAuthorityRecord:
    bldg_id: str
    scene_id: str
    chunk_key: str
    tier: BuildingTier
    non_destructible_reason: NonDestructibleReason
    cx: float
    cz: float
    half_w: float
    half_d: float
    height: float
    slot_start: int = -1
    slot_stop: int = -1
    required_slots: int = 0
    damaged: bool = False
    damaged_ratio: float = 0.0
    source_key: str = ""

    @property
    def is_destructible(self) -> bool:
        return (
            self.tier is BuildingTier.DESTRUCTIBLE_ENTITY
            and self.non_destructible_reason is NonDestructibleReason.NONE
            and self.slot_stop > self.slot_start >= 0
        )

    @property
    def has_collision(self) -> bool:
        return self.tier in (BuildingTier.COLLISION_PROXY, BuildingTier.DESTRUCTIBLE_ENTITY)

    @property
    def slot_count(self) -> int:
        return max(0, self.slot_stop - self.slot_start) if self.slot_start >= 0 else 0

    def contains_xz(self, x: float, z: float, margin: float = 0.0) -> bool:
        return (
            abs(x - self.cx) <= self.half_w + margin
            and abs(z - self.cz) <= self.half_d + margin
        )

    def to_dict(self) -> dict:
        return {
            "bldg_id": self.bldg_id,
            "scene_id": self.scene_id,
            "chunk_key": self.chunk_key,
            "tier": self.tier.value,
            "non_destructible_reason": self.non_destructible_reason.value,
            "cx": round(self.cx, 2),
            "cz": round(self.cz, 2),
            "half_w": round(self.half_w, 2),
            "half_d": round(self.half_d, 2),
            "height": round(self.height, 2),
            "slot_start": self.slot_start,
            "slot_stop": self.slot_stop,
            "required_slots": self.required_slots,
            "damaged": self.damaged,
            "damaged_ratio": round(self.damaged_ratio, 3),
            "source_key": self.source_key,
        }


class CityBuildingRegistry:
    """Single source of truth for building identity and representation tier."""

    def __init__(self, scene_id: str):
        self.scene_id = str(scene_id)
        self._records: dict[str, BuildingAuthorityRecord] = {}
        self._slot_starts: list[int] = []
        self._slot_spans: list[tuple[int, int, str]] = []
        self._slot_index_dirty: bool = False

    def clear(self) -> None:
        self._records.clear()
        self._slot_starts.clear()
        self._slot_spans.clear()
        self._slot_index_dirty = False

    def clear_tier(self, tier: BuildingTier) -> None:
        drop = [bid for bid, rec in self._records.items() if rec.tier is tier]
        for bid in drop:
            self._records.pop(bid, None)
        if drop and tier is BuildingTier.DESTRUCTIBLE_ENTITY:
            self._slot_index_dirty = True

    def register(self, record: BuildingAuthorityRecord) -> BuildingAuthorityRecord:
        prev = self._records.get(record.bldg_id)
        self._records[record.bldg_id] = record
        if record.is_destructible or (prev is not None and prev.is_destructible):
            self._slot_index_dirty = True
        return record

    def destructible_mask(self, pool_size: int):
        import numpy as np
        mask = np.zeros(int(pool_size), dtype=np.bool_)
        for rec in self._records.values():
            if rec.is_destructible:
                s = max(0, rec.slot_start)
                e = min(int(pool_size), rec.slot_stop)
                if e > s:
                    mask[s:e] = True
        return mask

    def register_destructible(
        self,
        bldg_id: str,
        *,
        chunk_key: str,
        cx: float,
        cz: float,
        half_w: float,
        half_d: float,
        height: float,
        slot_start: int,
        slot_stop: int,
        damaged: bool = False,
        damaged_ratio: float = 0.0,
        source_key: str = "",
    ) -> BuildingAuthorityRecord:
        return self.register(
            BuildingAuthorityRecord(
                bldg_id=bldg_id,
                scene_id=self.scene_id,
                chunk_key=chunk_key,
                tier=BuildingTier.DESTRUCTIBLE_ENTITY,
                non_destructible_reason=NonDestructibleReason.NONE,
                cx=float(cx),
                cz=float(cz),
                half_w=float(half_w),
                half_d=float(half_d),
                height=float(height),
                slot_start=int(slot_start),
                slot_stop=int(slot_stop),
                required_slots=max(0, int(slot_stop) - int(slot_start)),
                damaged=bool(damaged),
                damaged_ratio=float(damaged_ratio),
                source_key=str(source_key or bldg_id),
            )
        )

    def register_collision_proxy(
        self,
        bldg_id: str,
        *,
        chunk_key: str,
        cx: float,
        cz: float,
        half_w: float,
        half_d: float,
        height: float,
        reason: NonDestructibleReason = NonDestructibleReason.MACRO_PROXY_UNPROMOTED,
        required_slots: int = 0,
        source_key: str = "",
    ) -> BuildingAuthorityRecord:
        return self.register(
            BuildingAuthorityRecord(
                bldg_id=bldg_id,
                scene_id=self.scene_id,
                chunk_key=chunk_key,
                tier=BuildingTier.COLLISION_PROXY,
                non_destructible_reason=reason,
                cx=float(cx),
                cz=float(cz),
                half_w=float(half_w),
                half_d=float(half_d),
                height=float(height),
                slot_start=-1,
                slot_stop=-1,
                required_slots=int(required_slots),
                damaged=False,
                damaged_ratio=0.0,
                source_key=str(source_key or bldg_id),
            )
        )

    def register_display_only(
        self,
        bldg_id: str,
        *,
        chunk_key: str,
        cx: float,
        cz: float,
        half_w: float,
        half_d: float,
        height: float,
        reason: NonDestructibleReason = NonDestructibleReason.DISPLAY_ONLY_FAR,
        required_slots: int = 0,
        damaged: bool = False,
        damaged_ratio: float = 0.0,
        source_key: str = "",
    ) -> BuildingAuthorityRecord:
        return self.register(
            BuildingAuthorityRecord(
                bldg_id=bldg_id,
                scene_id=self.scene_id,
                chunk_key=chunk_key,
                tier=BuildingTier.DISPLAY_ONLY,
                non_destructible_reason=reason,
                cx=float(cx),
                cz=float(cz),
                half_w=float(half_w),
                half_d=float(half_d),
                height=float(height),
                slot_start=-1,
                slot_stop=-1,
                required_slots=int(required_slots),
                damaged=bool(damaged),
                damaged_ratio=float(damaged_ratio),
                source_key=str(source_key or bldg_id),
            )
        )

    def mark_damaged(self, bldg_id: str, ratio: float) -> None:
        rec = self._records.get(bldg_id)
        if rec is None:
            return
        rec.damaged = True
        rec.damaged_ratio = max(rec.damaged_ratio, min(1.0, float(ratio)))

    def get(self, bldg_id: str) -> BuildingAuthorityRecord | None:
        return self._records.get(bldg_id)

    def can_take_damage(self, bldg_id: str) -> tuple[bool, NonDestructibleReason]:
        rec = self._records.get(bldg_id)
        if rec is None:
            return False, NonDestructibleReason.OUTSIDE_ACTIVE_WINDOW
        if rec.is_destructible:
            return True, NonDestructibleReason.NONE
        return False, rec.non_destructible_reason

    def _rebuild_slot_index(self) -> None:
        spans = [
            (rec.slot_start, rec.slot_stop, rec.bldg_id)
            for rec in self._records.values()
            if rec.is_destructible
        ]
        spans.sort(key=lambda item: item[0])
        self._slot_spans = spans
        self._slot_starts = [s[0] for s in spans]
        self._slot_index_dirty = False

    def owner_of_slot(self, slot_idx: int) -> BuildingAuthorityRecord | None:
        if self._slot_index_dirty:
            self._rebuild_slot_index()
        pos = bisect_right(self._slot_starts, int(slot_idx)) - 1
        if pos < 0:
            return None
        start, stop, bid = self._slot_spans[pos]
        if start <= slot_idx < stop:
            return self._records.get(bid)
        return None

    def at_point(self, x: float, z: float, margin: float = 0.0) -> list[BuildingAuthorityRecord]:
        return [rec for rec in self._records.values() if rec.contains_xz(x, z, margin=margin)]

    def in_radius(self, x: float, z: float, radius: float) -> list[BuildingAuthorityRecord]:
        r = float(radius)
        out = []
        for rec in self._records.values():
            dx = max(0.0, abs(x - rec.cx) - rec.half_w)
            dz = max(0.0, abs(z - rec.cz) - rec.half_d)
            if dx * dx + dz * dz <= r * r:
                out.append(rec)
        return out

    def counts_by_tier(self) -> dict[str, int]:
        counts = {t.value: 0 for t in BuildingTier}
        for rec in self._records.values():
            counts[rec.tier.value] += 1
        return counts

    def counts_by_reason(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for rec in self._records.values():
            if not rec.is_destructible:
                k = rec.non_destructible_reason.value
                counts[k] = counts.get(k, 0) + 1
        return counts

    def summary(self) -> dict:
        return {
            "scene_id": self.scene_id,
            "total_registered": len(self._records),
            "tiers": self.counts_by_tier(),
            "non_destructible_reasons": self.counts_by_reason(),
        }

    def __len__(self) -> int:
        return len(self._records)
