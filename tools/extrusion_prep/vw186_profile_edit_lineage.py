"""VW-186: Pure-data profile edit lineage & unambiguous edge/segment identity persistence.

Tracks stable (edge_id, segment_id, lineage_gen) with monotonic ID allocation,
pre-existing retired ID protection, and strictly monotonic revision numbers across
kink insertion (split), edge move, delete/merge, template replacement, and undo.
Never implies production compiler support.
"""

from __future__ import annotations

import copy
import math
from dataclasses import dataclass, field


@dataclass
class SegmentNode:
    segment_id: str
    dh: float
    d_offset: float
    parent_ids: tuple[str, ...] = ()
    geom_rev: int = 1
    alive: bool = True


@dataclass
class ProfileLineageState:
    edge_id: str
    segments: list[SegmentNode]
    tombstones: set[str] = field(default_factory=set)
    next_seq: int = 1
    ever_allocated_ids: set[str] = field(default_factory=set)
    state_rev: int = 1
    max_geom_rev: int = 1
    history: list[dict] = field(default_factory=list)

    def __post_init__(self) -> None:
        # Sync pre-existing retired IDs into ever_allocated_ids and reject live collisions
        for s in self.segments:
            if s.segment_id in self.tombstones:
                raise ValueError(f"initial_segment_tombstoned:{s.segment_id}")
            self.ever_allocated_ids.add(s.segment_id)
        self.ever_allocated_ids.update(self.tombstones)
        if self.segments:
            self.max_geom_rev = max(self.max_geom_rev, *(s.geom_rev for s in self.segments))

    def _snapshot(self) -> dict:
        # Deliberately do NOT snapshot next_seq, tombstones, state_rev, or max_geom_rev
        return {
            "segments": copy.deepcopy(self.segments),
        }

    def _bump_rev(self) -> int:
        self.state_rev += 1
        self.max_geom_rev += 1
        return self.max_geom_rev

    def _alloc_id(self, prefix: str) -> str:
        while True:
            sid = f"{self.edge_id}:{prefix}:{self.next_seq}"
            self.next_seq += 1
            if sid not in self.ever_allocated_ids and sid not in self.tombstones:
                self.ever_allocated_ids.add(sid)
                return sid

    def insert_kink(self, target_segment_id: str, split_ratio: float = 0.5) -> tuple[bool, str | tuple[str, str]]:
        if not (math.isfinite(split_ratio) and 0.05 <= split_ratio <= 0.95):
            return False, "invalid_split_ratio"
        if target_segment_id in self.tombstones:
            return False, "target_tombstoned"
        idx = next((i for i, s in enumerate(self.segments) if s.segment_id == target_segment_id and s.alive), -1)
        if idx < 0:
            return False, "segment_not_found"
        self.history.append(self._snapshot())
        old = self.segments[idx]
        rev = self._bump_rev()
        a_id = self._alloc_id("seg")
        b_id = self._alloc_id("seg")
        seg_a = SegmentNode(a_id, old.dh * split_ratio, old.d_offset * split_ratio, (old.segment_id,), rev, True)
        seg_b = SegmentNode(b_id, old.dh * (1.0 - split_ratio), old.d_offset * (1.0 - split_ratio), (old.segment_id,), rev, True)
        self.tombstones.add(old.segment_id)
        self.segments[idx:idx + 1] = [seg_a, seg_b]
        return True, (a_id, b_id)

    def delete_and_merge(self, target_segment_id: str) -> tuple[bool, str]:
        if len(self.segments) < 2:
            return False, "cannot_delete_last_segment"
        if target_segment_id in self.tombstones:
            return False, "target_tombstoned"
        idx = next((i for i, s in enumerate(self.segments) if s.segment_id == target_segment_id and s.alive), -1)
        if idx < 0:
            return False, "segment_not_found"
        self.history.append(self._snapshot())
        removed = self.segments[idx]
        if not removed.alive:
            return False, "segment_not_found"
        neighbor_idx = 1 if idx == 0 else idx - 1
        neighbor = self.segments[neighbor_idx]
        if not (math.isfinite(neighbor.dh + removed.dh) and neighbor.dh + removed.dh >= 0.0):
            return False, "invalid_merged_height"
        self.segments.pop(idx)
        if idx == 0:
            neighbor_idx = 0
        rev = self._bump_rev()
        merged_id = self._alloc_id("mrg")
        merged = SegmentNode(
            merged_id,
            neighbor.dh + removed.dh,
            neighbor.d_offset,
            (neighbor.segment_id, removed.segment_id),
            rev,
            True,
        )
        self.tombstones.add(removed.segment_id)
        self.tombstones.add(neighbor.segment_id)
        self.segments[neighbor_idx] = merged
        return True, merged_id

    def move_segment_offset(self, target_segment_id: str, new_offset: float) -> tuple[bool, str]:
        if not math.isfinite(new_offset):
            return False, "non_finite_offset"
        if target_segment_id in self.tombstones:
            return False, "target_tombstoned"
        node = next((s for s in self.segments if s.segment_id == target_segment_id and s.alive), None)
        if node is None:
            return False, "segment_not_found"
        self.history.append(self._snapshot())
        node.d_offset = float(new_offset)
        node.geom_rev = self._bump_rev()
        return True, "ok"

    def replace_template(self, specs: list[tuple[float, float]]) -> tuple[bool, list[str] | str]:
        if not specs:
            return False, "empty_template"
        total_dh = 0.0
        for dh, off in specs:
            if not (math.isfinite(dh) and math.isfinite(off)) or dh < 0.0:
                return False, "invalid_template_spec"
            total_dh += float(dh)
        if total_dh <= 1e-9:
            return False, "zero_total_height_template"
        self.history.append(self._snapshot())
        old_parents = tuple(s.segment_id for s in self.segments)
        for s in self.segments:
            self.tombstones.add(s.segment_id)
        rev = self._bump_rev()
        new_nodes = []
        ids = []
        for dh, off in specs:
            sid = self._alloc_id("tpl")
            new_nodes.append(SegmentNode(sid, float(dh), float(off), old_parents, rev, True))
            ids.append(sid)
        self.segments = new_nodes
        return True, ids

    def undo(self) -> tuple[bool, str]:
        """Restore prior geometry with fresh monotonic IDs and strictly increasing revision."""
        if not self.history:
            return False, "empty_history"
        snap = self.history.pop()
        next_rev = self._bump_rev()
        restored: list[SegmentNode] = []
        for s in snap["segments"]:
            if s.segment_id in self.tombstones:
                # Never revive a tombstoned ID; assign a fresh monotonic ID keeping provenance
                fresh_id = self._alloc_id("undo")
                restored.append(
                    SegmentNode(fresh_id, s.dh, s.d_offset, (s.segment_id,) + s.parent_ids, next_rev, True)
                )
            else:
                restored.append(
                    SegmentNode(s.segment_id, s.dh, s.d_offset, s.parent_ids, next_rev, s.alive)
                )
        self.segments = restored
        return True, "ok"
