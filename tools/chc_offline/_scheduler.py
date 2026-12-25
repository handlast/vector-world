"""VW-191: Offline asynchronous occlusion query state machine & simulator.

Inspired by CHC temporal coherence / latency hiding (Bittner et al. 2004,
DOI 10.1111/j.1467-8659.2004.00793.x). Simulated frame delays are NOT real GPU times.
Rejects invalid (<=0 / non-int) frame or scene_version/generation values and stale results.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


VALID_STATES = ("unknown", "pending", "visible", "occluded")


def _is_pos_int(v: object) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and v >= 1


@dataclass
class QueryRecord:
    node_id: str
    state: str = "unknown"
    issued_frame: Optional[int] = None
    scene_version: int = 0
    generation: int = 1
    last_visible_frame: Optional[int] = None
    last_result_frame: Optional[int] = None


@dataclass
class QueryStats:
    issued: int = 0
    completed: int = 0
    dropped_stale: int = 0
    dropped_invalid: int = 0
    dropped_unissued: int = 0
    recheck_scheduled: int = 0
    dropped_out_of_order: int = 0
    timed_out_conservative_draw: int = 0
    queue_cap_conservative_draw: int = 0
    sync_stalls: int = 0
    conservative_draws: int = 0
    candidate_count: int = 0


class AsyncQueryScheduler:
    def __init__(
        self, max_in_flight: int = 64, timeout_frames: int = 4, recheck_interval_frames: int = 8
    ) -> None:
        if (
            not _is_pos_int(max_in_flight)
            or not _is_pos_int(timeout_frames)
            or not _is_pos_int(recheck_interval_frames)
        ):
            raise ValueError("invalid_scheduler_limits")
        self.max_in_flight = max_in_flight
        self.timeout_frames = timeout_frames
        self.recheck_interval_frames = recheck_interval_frames
        self.records: dict[str, QueryRecord] = {}
        self.in_flight: set[str] = set()
        self.stats = QueryStats()

    def _get(self, node_id: str, scene_version: int, generation: int) -> QueryRecord:
        rec = self.records.get(node_id)
        if rec is None:
            rec = QueryRecord(node_id=node_id, scene_version=scene_version, generation=generation)
            self.records[node_id] = rec
        elif rec.scene_version != scene_version or rec.generation != generation:
            rec.state = "unknown"
            rec.issued_frame = None
            rec.scene_version = scene_version
            rec.generation = generation
            self.in_flight.discard(node_id)
        return rec

    def decide_and_schedule(
        self,
        node_id: str,
        frame: int,
        scene_version: int,
        generation: int = 1,
        sync_mode: bool = False,
    ) -> str:
        if not (_is_pos_int(frame) and _is_pos_int(scene_version) and _is_pos_int(generation)):
            self.stats.dropped_invalid += 1
            return "invalid_args_conservative_draw"
        rec = self._get(node_id, scene_version, generation)
        if rec.state == "pending" and rec.issued_frame is not None:
            if frame - rec.issued_frame >= self.timeout_frames:
                self.in_flight.discard(node_id)
                rec.state = "unknown"
                rec.issued_frame = None
                self.stats.timed_out_conservative_draw += 1

        if rec.state == "occluded":
            stale_occ = (
                rec.last_result_frame is None
                or frame - rec.last_result_frame >= self.recheck_interval_frames
            )
            if not stale_occ:
                self.stats.candidate_count += 1
                return "candidate"
            # Periodically re-verify occluded nodes conservatively instead of culling forever
            self.stats.recheck_scheduled += 1
            rec.state = "unknown"
            rec.issued_frame = None

        self.stats.conservative_draws += 1
        if rec.state != "pending":
            if len(self.in_flight) >= self.max_in_flight:
                self.stats.queue_cap_conservative_draw += 1
            else:
                rec.state = "pending"
                rec.issued_frame = frame
                self.in_flight.add(node_id)
                self.stats.issued += 1
                if sync_mode:
                    self.stats.sync_stalls += 1
        return "draw"

    def resolve(
        self,
        node_id: str,
        issued_frame: int,
        result_frame: int,
        scene_version: int,
        visible: bool,
        *,
        generation: int = 1,
        available: bool = True,
    ) -> str:
        if not (
            _is_pos_int(issued_frame)
            and _is_pos_int(result_frame)
            and _is_pos_int(scene_version)
            and _is_pos_int(generation)
            and result_frame >= issued_frame
        ):
            self.stats.dropped_invalid += 1
            return "dropped_invalid"
        rec = self.records.get(node_id)
        if rec is None or rec.scene_version != scene_version or rec.generation != generation:
            self.stats.dropped_stale += 1
            return "dropped_stale"
        if rec.last_result_frame is not None and result_frame < rec.last_result_frame:
            self.stats.dropped_out_of_order += 1
            return "dropped_out_of_order"
        if not available:
            if rec.state != "pending" or node_id not in self.in_flight:
                self.stats.dropped_unissued += 1
                return "dropped_unissued"
            self.in_flight.discard(node_id)
            rec.issued_frame = None
            rec.state = "unknown"
            return "unavailable_conservative_unknown"
        if rec.state != "pending" or rec.issued_frame is None or node_id not in self.in_flight:
            self.stats.dropped_unissued += 1
            return "dropped_unissued"
        if issued_frame != rec.issued_frame:
            self.stats.dropped_stale += 1
            return "dropped_stale"
        self.in_flight.discard(node_id)
        rec.issued_frame = None
        rec.state = "visible" if visible else "occluded"
        rec.last_result_frame = result_frame
        if visible:
            rec.last_visible_frame = result_frame
        self.stats.completed += 1
        return rec.state
