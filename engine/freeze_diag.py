"""Toggleable bounded (~30 s at 60 Hz) ring-buffer diagnostics for freeze/stall and
unexpected round-restart triage.

Zero per-frame stdout spam; records tick timings, sim clock, time_scale, collision
hits, ward-swap phase breakdowns (interior load / spatial index / encode / send),
input_seq-aligned command ACKs, and a bounded lifecycle event chain (ws_open/close,
resync_vectors, reset/switch_scene/skill_ab_*, player HP & destroyed-count anchors,
and exception class names without swallowing errors).
"""
from __future__ import annotations

import math
import os
import time
from collections import deque
from typing import Any


def _pct(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(math.ceil(p * len(s))) - 1))
    return round(float(s[idx]), 3)


def _summary(values: list[float]) -> dict[str, Any]:
    if not values:
        return {"n": 0, "p95": 0.0, "p99": 0.0, "max": 0.0}
    return {
        "n": len(values),
        "p95": _pct(values, 0.95),
        "p99": _pct(values, 0.99),
        "max": round(float(max(values)), 3),
    }


_DIAG_MODULE_START_MS = round(time.perf_counter() * 1000.0, 2)


class BackendFreezeDiag:
    """Bounded >=30 s (1800-tick @ 60 Hz) ring buffer aligned by world tick, round, and input_seq."""

    def __init__(self, *, enabled: bool | None = None, tick_capacity: int = 1800, event_capacity: int = 240):
        if enabled is None:
            enabled = str(os.environ.get("VW_DIAG", "")).lower() in ("1", "true", "yes")
        self.enabled: bool = bool(enabled)
        self.pid: int = os.getpid()
        self.conn_id: int | None = None
        self.scene_id: str | None = None
        self.round_id: int = 1
        self.ticks: deque[dict[str, Any]] = deque(maxlen=tick_capacity)
        self.acks: deque[dict[str, Any]] = deque(maxlen=240)
        self.swaps: deque[dict[str, Any]] = deque(maxlen=64)
        self.stalls: deque[dict[str, Any]] = deque(maxlen=32)
        self.events: deque[dict[str, Any]] = deque(maxlen=event_capacity)
        self._pending_swap: dict[str, Any] | None = None
        self._last_hit: dict[str, Any] | None = None
        self._stall_threshold_ms: float = 50.0
        self._total_ticks: int = 0
        self._total_swaps: int = 0
        self._total_stalls: int = 0
        self._total_events: int = 0
        self._max_tick_ms: float = 0.0

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = bool(enabled)

    def set_session(self, *, conn_id: int | None = None, scene_id: str | None = None, round_id: int | None = None) -> None:
        if conn_id is not None:
            self.conn_id = int(conn_id)
        if scene_id is not None:
            self.scene_id = str(scene_id)
        if round_id is not None:
            self.round_id = int(round_id)

    def clear(self) -> None:
        self.ticks.clear()
        self.acks.clear()
        self.swaps.clear()
        self.stalls.clear()
        self.events.clear()
        self._pending_swap = None
        self._last_hit = None
        self._total_ticks = 0
        self._total_swaps = 0
        self._total_stalls = 0
        self._total_events = 0
        self._max_tick_ms = 0.0

    def record_event(
        self,
        kind: str,
        *,
        tick: int | None = None,
        sim_t: float | None = None,
        scene_id: str | None = None,
        round_id: int | None = None,
        conn_id: int | None = None,
        detail: dict[str, Any] | None = None,
    ) -> None:
        if not self.enabled:
            return
        self._total_events += 1
        rec: dict[str, Any] = {
            "t": round(time.perf_counter() * 1000.0, 2),
            "kind": str(kind),
            "conn_id": self.conn_id if conn_id is None else int(conn_id),
            "round": self.round_id if round_id is None else int(round_id),
            "scene_id": self.scene_id if scene_id is None else str(scene_id),
        }
        if tick is not None:
            rec["tick"] = int(tick)
        if sim_t is not None:
            rec["sim_t"] = round(float(sim_t), 4)
        if detail:
            rec["detail"] = dict(detail)
        self.events.append(rec)

    def note_collision_hit(self, *, actor_id: str, collider: str | None, blocked: bool, pos: tuple[float, float, float]) -> None:
        if not self.enabled:
            return
        self._last_hit = {
            "actor": actor_id,
            "collider": collider,
            "blocked": bool(blocked),
            "pos": [round(float(v), 3) for v in pos],
        }

    def record_ack(
        self,
        *,
        input_seq: int | None,
        tick: int,
        sim_t: float,
        cmd_type: str,
        ok: bool,
        reason: str | None = None,
        blocked: bool | None = None,
        collider: str | None = None,
        player_pos: list[float] | None = None,
        handle_ms: float = 0.0,
    ) -> None:
        if not self.enabled:
            return
        self.acks.append({
            "t": round(time.perf_counter() * 1000.0, 2),
            "conn_id": self.conn_id,
            "round": self.round_id,
            "scene_id": self.scene_id,
            "input_seq": input_seq,
            "tick": int(tick),
            "sim_t": round(float(sim_t), 4),
            "cmd": cmd_type,
            "ok": bool(ok),
            "reason": reason,
            "blocked": blocked,
            "collider": collider,
            "pos": player_pos,
            "handle_ms": round(float(handle_ms), 3),
        })

    def record_swap(
        self,
        *,
        tick: int,
        sim_t: float,
        swap_count: int,
        reasons: list[str],
        snapshot_ms: float,
        build_arrays_ms: float,
        interior_load_ms: float,
        spatial_index_ms: float,
        apply_ms: float,
        active_rooms: list[str],
        occupied_pts: list[list[float]],
        focus_pos: list[float],
    ) -> None:
        if not self.enabled:
            return
        self._total_swaps += 1
        rec = {
            "t": round(time.perf_counter() * 1000.0, 2),
            "conn_id": self.conn_id,
            "round": self.round_id,
            "scene_id": self.scene_id,
            "tick": int(tick),
            "sim_t": round(float(sim_t), 4),
            "swap_count": int(swap_count),
            "reasons": list(reasons),
            "snapshot_ms": round(float(snapshot_ms), 3),
            "build_arrays_ms": round(float(build_arrays_ms), 3),
            "interior_load_ms": round(float(interior_load_ms), 3),
            "spatial_index_ms": round(float(spatial_index_ms), 3),
            "apply_ms": round(float(apply_ms), 3),
            "active_rooms": list(active_rooms),
            "occupied_pts": occupied_pts,
            "focus_pos": focus_pos,
        }
        self.swaps.append(rec)
        self._pending_swap = rec

    def record_tick(
        self,
        *,
        tick: int,
        sim_t: float,
        frame_dt_ms: float,
        advance_ms: float,
        vec_encode_ms: float,
        vec_bytes: int,
        state_encode_ms: float,
        ws_send_ms: float,
        time_scale: float,
        player_pos: list[float] | None,
        player_controlled: bool | None,
        walk_active: bool,
        cast_busy: bool = False,
        scene_id: str | None = None,
        round_id: int | None = None,
        player_hp: float | None = None,
        env_destroyed: int | None = None,
        vec_kind: str | None = None,
    ) -> None:
        if not self.enabled:
            return
        if scene_id is not None:
            self.scene_id = str(scene_id)
        if round_id is not None:
            self.round_id = int(round_id)
        total_ms = advance_ms + vec_encode_ms + state_encode_ms + ws_send_ms
        self._total_ticks += 1
        if total_ms > self._max_tick_ms:
            self._max_tick_ms = total_ms
        swap_rec = self._pending_swap
        self._pending_swap = None
        hit_rec = self._last_hit
        self._last_hit = None
        entry = {
            "t": round(time.perf_counter() * 1000.0, 2),
            "conn_id": self.conn_id,
            "round": self.round_id,
            "scene_id": self.scene_id,
            "tick": int(tick),
            "sim_t": round(float(sim_t), 4),
            "frame_dt_ms": round(float(frame_dt_ms), 3),
            "tick_ms": round(float(total_ms), 3),
            "advance_ms": round(float(advance_ms), 3),
            "vec_encode_ms": round(float(vec_encode_ms), 3),
            "vec_bytes": int(vec_bytes),
            "vec_kind": vec_kind,
            "state_encode_ms": round(float(state_encode_ms), 3),
            "ws_send_ms": round(float(ws_send_ms), 3),
            "time_scale": round(float(time_scale), 3),
            "pos": player_pos,
            "hp": round(float(player_hp), 1) if player_hp is not None else None,
            "env_destroyed": int(env_destroyed) if env_destroyed is not None else None,
            "player_controlled": player_controlled,
            "walk_active": bool(walk_active),
            "cast_busy": bool(cast_busy),
            "hit": hit_rec,
            "swap": (
                {
                    "swap_count": swap_rec["swap_count"],
                    "reasons": swap_rec["reasons"],
                    "interior_load_ms": swap_rec["interior_load_ms"],
                    "spatial_index_ms": swap_rec["spatial_index_ms"],
                    "apply_ms": swap_rec["apply_ms"],
                }
                if swap_rec is not None
                else None
            ),
        }
        self.ticks.append(entry)
        if total_ms >= self._stall_threshold_ms:
            self._total_stalls += 1
            self.stalls.append({
                "t": entry["t"],
                "conn_id": entry["conn_id"],
                "round": entry["round"],
                "scene_id": entry["scene_id"],
                "tick": entry["tick"],
                "sim_t": entry["sim_t"],
                "tick_ms": entry["tick_ms"],
                "advance_ms": entry["advance_ms"],
                "vec_encode_ms": entry["vec_encode_ms"],
                "state_encode_ms": entry["state_encode_ms"],
                "ws_send_ms": entry["ws_send_ms"],
                "env_destroyed": entry["env_destroyed"],
                "swap": entry["swap"],
                "hit": entry["hit"],
            })

    def dump(self) -> dict[str, Any]:
        tick_list = list(self.ticks)
        return {
            "enabled": self.enabled,
            "meta": {
                "pid": self.pid,
                "diag_module_start_ms": _DIAG_MODULE_START_MS,
                "conn_id": self.conn_id,
                "scene_id": self.scene_id,
                "round": self.round_id,
                "tick_capacity": self.ticks.maxlen,
                "event_capacity": self.events.maxlen,
            },
            "total_ticks": self._total_ticks,
            "total_swaps": self._total_swaps,
            "total_stalls": self._total_stalls,
            "total_events": self._total_events,
            "max_tick_ms": round(self._max_tick_ms, 3),
            "summary": {
                "tick_ms": _summary([x["tick_ms"] for x in tick_list]),
                "advance_ms": _summary([x["advance_ms"] for x in tick_list]),
                "vec_encode_ms": _summary([x["vec_encode_ms"] for x in tick_list]),
                "state_encode_ms": _summary([x["state_encode_ms"] for x in tick_list]),
                "ws_send_ms": _summary([x["ws_send_ms"] for x in tick_list]),
            },
            "events": list(self.events),
            "ticks": tick_list,
            "acks": list(self.acks),
            "swaps": list(self.swaps),
            "stalls": list(self.stalls),
        }
