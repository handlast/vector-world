"""Unified Visual Evidence & Vector Translation Core (Engine / Render / Pixel).

Strict three-fact separation (single source of truth for structured data & text):
1. Engine Truth (`engine_truth`): real hit/spawn `event_id`, `epoch`, `cast_id`,
   `target_id`, `sim_t`, and exact phase (`new_hit` / `sustained` / `fade_residue` /
   `flight` / `impact_tail` / `domain_open_no_hit` / `none`).
2. Render Truth (`render_truth`): recorded at the real `renderArenaFrame()` exit:
   `state_seq`, `terrain_version` (only updated after `applyArenaVectors` uploads VEC1),
   `render_frame_id`, `camera_pose`, and `instance_id` -> isolated render node binding.
3. Pixel Truth (`pixel_truth`): on-demand locked-frame 3-pass `ON_1 -> OFF -> RESTORE`
   through the exact player exit (including active post-processing & FPS viewmodel).
   - Never asserts occlusion from zero-diff alone (`ZERO_PIXEL_DIFF`).
   - Never claims outer bloom glow width equals solid target width.
   - Fails closed on any missing/mismatched provenance (`UNVERIFIED_*` / `UNKNOWN_*`).
   - Prunes conclusions whenever their supporting evidence is trimmed by budget.
"""
from __future__ import annotations

import base64
import hashlib
import struct
from typing import Any

if __package__:
    from .visual_sources import GameEffectSources
    from .visual_peaks import describe_peaks, measure_peaks
    from .visual_grid import describe_grid, difference_grids, geometry_grid
else:
    from visual_sources import GameEffectSources
    from visual_peaks import describe_peaks, measure_peaks
    from visual_grid import describe_grid, difference_grids, geometry_grid

TOTAL_DELTA_THRESHOLD = 12
CORE_DELTA_FLOOR = 48


def _classify_hue_zh(r: int, g: int, b: int) -> tuple[str, str]:
    rn, gn, bn = r / 255.0, g / 255.0, b / 255.0
    mx, mn = max(rn, gn, bn), min(rn, gn, bn)
    d = mx - mn
    luma = 0.2126 * rn + 0.7152 * gn + 0.0722 * bn
    sat = (d / mx) if mx > 1e-5 else 0.0
    if luma < 0.08:
        return "black", "深黑"
    if luma > 0.90 and sat < 0.14:
        return "white", "亮白"
    if sat < 0.14:
        return "gray", "中性灰"
    h = 0.0
    if d > 1e-5:
        if abs(mx - rn) < 1e-6:
            h = ((gn - bn) / d + (6.0 if gn < bn else 0.0)) * 60.0
        elif abs(mx - gn) < 1e-6:
            h = ((bn - rn) / d + 2.0) * 60.0
        else:
            h = ((rn - gn) / d + 4.0) * 60.0
    if h < 18.0 or h >= 335.0:
        return "red", "赤红"
    if h < 45.0:
        return "orange", "橙金"
    if h < 72.0:
        return "yellow", "金黄"
    if h < 165.0:
        return "green", "翠绿"
    if h < 205.0:
        return "cyan", "青色"
    if h < 258.0:
        return "blue", "蓝色"
    return "purple", "紫色"


def _zone9(nx: float, ny: float) -> tuple[str, str]:
    col = "L" if nx < -0.33 else ("R" if nx > 0.33 else "C")
    row = "T" if ny > 0.33 else ("B" if ny < -0.33 else "M")
    code = "C" if (row == "M" and col == "C") else f"{row}{col}"
    zh_map = {
        "TL": "画面左上", "TC": "画面上方", "TR": "画面右上",
        "ML": "画面左侧", "C": "画面中央", "MR": "画面右侧",
        "BL": "画面左下", "BC": "画面下方", "BR": "画面右下",
    }
    return code, zh_map[code]


def _decode_rgba(raw: Any, expected_len: int) -> bytes | None:
    if isinstance(raw, (bytes, bytearray, memoryview)):
        b = bytes(raw)
        return b if len(b) == expected_len else None
    if isinstance(raw, str) and raw:
        try:
            b = base64.b64decode(raw)
            return b if len(b) == expected_len else None
        except Exception:
            return None
    return None


def tag_vector_bytes(stamp: dict, vec: bytes) -> bytes:
    """Negotiated WebSocket correlation only. The inner VEC1 bytes are unchanged."""
    return struct.pack("<4sIII", b"VWT1", stamp["epoch"], stamp["state_seq"], stamp["terrain_version"]) + vec


class EngineEvidenceTracker:
    """Tracks correlated engine truth per WebSocket session without touching VEC1 layout."""

    def __init__(self) -> None:
        self.epoch: int = 1
        self.state_seq: int = 0
        self.terrain_version: int = 0
        self.sources = GameEffectSources(self.epoch)
        self._observed: dict | None = None
        self._history: dict[tuple[int, int], dict[str, Any]] = {}

    def on_reset(self) -> None:
        self.epoch += 1
        self.terrain_version = 0
        self.sources = GameEffectSources(self.epoch)
        self._observed = None
        self._history.clear()

    def record_frame(
        self,
        *,
        bridge: Any,
        public_state: dict[str, Any],
        has_vector_bytes: bool,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Record one engine frame and return (wire_evidence_stamp, full_engine_frame)."""
        self.state_seq += 1
        if has_vector_bytes:
            self.terrain_version += 1

        tick = int(getattr(bridge, "tick", 0))
        sim_t = round(float(getattr(bridge.game, "elapsed", 0.0)), 4)
        instances = self.sources.collect(bridge, public_state, sim_t)
        wire_stamp = {
            "epoch": self.epoch,
            "state_seq": self.state_seq,
            "terrain_version": self.terrain_version,
            "expects_vector_frame": bool(has_vector_bytes),
            "scene_id": public_state.get("scene_id"),
            "sources": {iid: obj["event_id"] for iid, obj in instances.items() if obj.get("event_id")},
            "tick": tick,
            "sim_t": sim_t,
        }
        full_frame = {
            **wire_stamp,
            "instances": instances,
        }
        self._history[(self.epoch, self.state_seq)] = full_frame
        if len(self._history) > 32:
            del self._history[next(iter(self._history))]
        return wire_stamp, full_frame

    def lookup(self, epoch: Any, state_seq: Any, *, observe=False) -> dict[str, Any] | None:
        if type(epoch) is not int or type(state_seq) is not int:
            return None
        key = (epoch, state_seq)
        frame = self._history.get(key)
        # GPU readback may outlast the rolling history. Pin one observed frame
        # per socket, never a substitute from a newer tick or another epoch.
        if self._observed and key == (self._observed["epoch"], self._observed["state_seq"]):
            frame = self._observed
        if observe:
            self._observed = frame
        return frame


def analyze_three_pass_diff(
    on1_rgba: bytes,
    off_rgba: bytes,
    on2_rgba: bytes,
    width: int,
    height: int,
    *,
    total_delta_threshold: int = TOTAL_DELTA_THRESHOLD,
    core_delta_floor: int = CORE_DELTA_FLOOR,
) -> dict[str, Any]:
    """Analyze locked-frame ON_1 -> OFF -> RESTORE (ON_2) pixel differential.

    Honesty rules:
    - If RESTORE (ON_2) diverges from ON_1 -> `UNVERIFIED_UNSTABLE_RESTORE`.
    - Zero differential -> `ZERO_PIXEL_DIFF` (never asserts occlusion alone).
    - Without an independent target mask, reports `diff_region` and separates
      `core_peak_region_pct` vs `weak_diff_pct`, explicitly noting bloom bleed.
    """
    n = width * height
    expected = n * 4
    if width <= 0 or height <= 0 or len(on1_rgba) != expected or len(off_rgba) != expected or len(on2_rgba) != expected:
        raise ValueError("on1_rgba, off_rgba, and on2_rgba must have length width * height * 4")

    restore_max_delta = 0
    restore_drifted = 0
    max_rgb_delta = 0
    deltas = [0] * n

    for idx in range(n):
        o = idx * 4
        r1, g1, b1 = on1_rgba[o], on1_rgba[o + 1], on1_rgba[o + 2]
        r2, g2, b2 = on2_rgba[o], on2_rgba[o + 1], on2_rgba[o + 2]
        rd = max(abs(r1 - r2), abs(g1 - g2), abs(b1 - b2), abs(on1_rgba[o + 3] - on2_rgba[o + 3]))
        if rd > restore_max_delta:
            restore_max_delta = rd
        if rd:
            restore_drifted += 1
        d = max(abs(r1 - off_rgba[o]), abs(g1 - off_rgba[o + 1]), abs(b1 - off_rgba[o + 2]))
        deltas[idx] = d
        if d > max_rgb_delta:
            max_rgb_delta = d

    restore_drift_pct = round((restore_drifted / n) * 100.0, 3)
    if restore_max_delta:
        return {
            "status": "UNVERIFIED_UNSTABLE_RESTORE",
            "restore_stable": False,
            "restore_max_delta": restore_max_delta,
            "restore_drift_pct": restore_drift_pct,
        }

    core_thresh = max(int(core_delta_floor), int(round(max_rgb_delta * 0.40)))
    total_px = 0
    core_px = 0
    cx, cy = width // 2, height // 2
    xhair_total_hits = 0
    xhair_core_hits = 0
    c_min_x, c_max_x, c_min_y, c_max_y = width, -1, height, -1
    t_min_x, t_max_x, t_min_y, t_max_y = width, -1, height, -1
    luma_sum = 0.0
    peak_luma = 0.0
    core_colors: dict[tuple[int, int, int], int] = {}
    all_colors: dict[tuple[int, int, int], int] = {}

    for y in range(height):
        for x in range(width):
            idx = y * width + x
            d = deltas[idx]
            if d < total_delta_threshold:
                continue
            total_px += 1
            if x < t_min_x:
                t_min_x = x
            if x > t_max_x:
                t_max_x = x
            if y < t_min_y:
                t_min_y = y
            if y > t_max_y:
                t_max_y = y
            near_xhair = abs(x - cx) <= 1 and abs(y - cy) <= 1
            if near_xhair:
                xhair_total_hits += 1

            o = idx * 4
            r1, g1, b1 = on1_rgba[o], on1_rgba[o + 1], on1_rgba[o + 2]
            qkey = (min(255, (r1 // 32) * 32 + 16), min(255, (g1 // 32) * 32 + 16), min(255, (b1 // 32) * 32 + 16))
            all_colors[qkey] = all_colors.get(qkey, 0) + 1

            if d >= core_thresh:
                core_px += 1
                if near_xhair:
                    xhair_core_hits += 1
                if x < c_min_x:
                    c_min_x = x
                if x > c_max_x:
                    c_max_x = x
                if y < c_min_y:
                    c_min_y = y
                if y > c_max_y:
                    c_max_y = y
                luma = (0.2126 * r1 + 0.7152 * g1 + 0.0722 * b1) / 255.0
                luma_sum += luma
                if luma > peak_luma:
                    peak_luma = luma
                core_colors[qkey] = core_colors.get(qkey, 0) + 1

    grids = difference_grids(deltas, width, height, total_delta_threshold, core_thresh)
    if total_px == 0:
        return {
            "status": "BELOW_DETECTION_THRESHOLD" if max_rgb_delta else "ZERO_PIXEL_DIFF",
            "restore_stable": True,
            "restore_max_delta": restore_max_delta,
            "restore_drift_pct": restore_drift_pct,
            "max_rgb_delta": max_rgb_delta,
            "grids": grids,
            "diff_area_pct": 0.0,
            "core_peak_region_pct": 0.0,
            "weak_diff_pct": 0.0,
        }

    diff_area_pct = round((total_px / n) * 100.0, 2)
    core_pct = round((core_px / n) * 100.0, 2)
    weak_diff_pct = round(max(0.0, diff_area_pct - core_pct), 2)

    use_core = core_px > 0
    bx0, bx1, by0, by1 = (c_min_x, c_max_x, c_min_y, c_max_y) if use_core else (t_min_x, t_max_x, t_min_y, t_max_y)
    bw, bh = bx1 - bx0 + 1, by1 - by0 + 1
    nw, nh = bw / width, bh / height
    if nh >= nw * 2.2:
        orient_en, orient_zh = "slender_vertical", "细长竖形"
    elif nh >= nw * 1.4:
        orient_en, orient_zh = "vertical", "竖形"
    elif nw >= nh * 2.2:
        orient_en, orient_zh = "slender_horizontal", "细长横形"
    elif nw >= nh * 1.4:
        orient_en, orient_zh = "horizontal", "横形"
    else:
        orient_en, orient_zh = "compact", "紧凑形"

    nx0 = round((bx0 / width) * 2.0 - 1.0, 3)
    nx1 = round(((bx1 + 1) / width) * 2.0 - 1.0, 3)
    ny1 = round(1.0 - (by0 / height) * 2.0, 3)
    ny0 = round(1.0 - ((by1 + 1) / height) * 2.0, 3)
    z_code, z_zh = _zone9(*grids["support"]["centroid_ndc"])

    bucket = core_colors if use_core else all_colors
    denom = core_px if use_core else total_px
    top_cols = sorted(bucket.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
    dom_en = []
    dom_zh = []
    for (r, g, b), cnt in top_cols:
        h_en, h_zh = _classify_hue_zh(r, g, b)
        pct = int(round((cnt / denom) * 100.0))
        dom_en.append(f"{h_en}(#{r:02x}{g:02x}{b:02x},{pct}%)")
        dom_zh.append(f"{h_zh}({pct}%)")

    if not use_core:
        for y in range(t_min_y, t_max_y + 1):
            for x in range(t_min_x, t_max_x + 1):
                if deltas[y * width + x] >= total_delta_threshold:
                    o = (y * width + x) * 4
                    luma = (0.2126 * on1_rgba[o] + 0.7152 * on1_rgba[o + 1] + 0.0722 * on1_rgba[o + 2]) / 255.0
                    luma_sum += luma
                    if luma > peak_luma:
                        peak_luma = luma

    if xhair_core_hits >= 2:
        xhair_overlap = "strong_diff"
    elif xhair_total_hits >= 2:
        xhair_overlap = "weak_diff"
    else:
        xhair_overlap = "none"

    return {
        "status": "DIFF_DETECTED",
        "restore_stable": True,
        "restore_max_delta": restore_max_delta,
        "restore_drift_pct": restore_drift_pct,
        "max_rgb_delta": max_rgb_delta,
        "grids": grids,
        "diff_area_pct": diff_area_pct,
        "core_peak_region_pct": core_pct,
        "weak_diff_pct": weak_diff_pct,
        "mask_caveat": "difference_support_includes_postprocessing",
        "screen_zone_9": z_code,
        "screen_zone_zh": z_zh,
        "diff_bbox_ndc": [nx0, ny0, nx1, ny1],
        "core_width_pct": round(nw * 100.0, 1),
        "core_height_pct": round(nh * 100.0, 1),
        "bbox_orientation": orient_en,
        "bbox_orientation_zh": orient_zh,
        "dominant_colors": dom_en,
        "dominant_colors_zh": dom_zh,
        "mean_luma": round(luma_sum / max(1, denom), 3),
        "peak_luma": round(peak_luma, 3),
        "crosshair_overlap": xhair_overlap,
    }


def terrain_provenance(record, engine_frame):
    # Archives and non-negotiated test producers legitimately predate this field.
    if "terrain_provenance" not in record:
        return None
    value = record.get("terrain_provenance")
    if not isinstance(value, dict):
        return {"status": "unknown", "reason": "invalid_receipt"}
    status, reason = value.get("status"), value.get("reason")
    if status != "matched":
        return {"status": "unknown", "reason": str(reason or "invalid_receipt")[:80]}
    sequence = value.get("applied_state_seq")
    def positive(v):
        return type(v) is int and v > 0
    if (value.get("scene_id") != engine_frame.get("scene_id") or not positive(sequence)
            or not positive(record.get("rendered_terrain_version"))
            or (sequence != engine_frame.get("state_seq") and not (
                positive(engine_frame.get("state_seq")) and sequence < engine_frame["state_seq"]
                and engine_frame.get("expects_vector_frame") is False))):
        return {"status": "unknown", "reason": "receipt_engine_mismatch"}
    return {key: value.get(key) for key in ("status", "reason", "scene_id", "applied_state_seq")}


def compile_visual_motion(payload: dict[str, Any]) -> dict[str, Any]:
    """Offline draw-pair compiler. Leave the normal observation path unchanged."""
    if __package__:
        from .visual_motion import compile_visual_motion as compile_pair
    else:
        from visual_motion import compile_visual_motion as compile_pair
    return compile_pair(payload)


def compile_quick_observe(
    *,
    engine_frame: dict[str, Any],
    render_snapshot: dict[str, Any] | None = None,
    anonymous: bool = False,
) -> dict[str, Any]:
    """Entrypoint 1: Fast Observation (object ID, zone, phase, frustum, render state).

    Explicitly marks `in_frustum_is_not_visible: True` so no Agent confuses frustum
    inclusion with player-visible pixels.
    """
    eng_instances = engine_frame.get("instances") or {}
    render_frame = (render_snapshot or {}).get("render_frame_id")
    provenance = terrain_provenance(render_snapshot or {}, engine_frame)
    stamp_keys = (("epoch", "epoch"), ("state_seq", "state_seq"),
                  ("terrain_version", "rendered_terrain_version"))
    ren_items: dict[str, dict[str, Any]] = {}
    duplicates: set[str] = set()
    if render_snapshot is None:
        snapshot_status = "no_render_snapshot"
    elif not (
        (provenance is None or provenance["status"] == "matched")
        and type(render_frame) is int and render_frame > 0
        and all(type(engine_frame.get(e)) is int and type(render_snapshot.get(r)) is int
                and engine_frame.get(e) == render_snapshot.get(r) for e, r in stamp_keys)
    ):
        snapshot_status = "unverified_frame_stamp"
    else:
        snapshot_status = "matched_frame"
        items = render_snapshot.get("instances")
        for it in items if isinstance(items, list) else ():
            iid = it.get("instance_id") if isinstance(it, dict) else None
            if isinstance(iid, str) and iid:
                if iid in ren_items:
                    duplicates.add(iid)
                ren_items[iid] = it
    all_ids = sorted(set(eng_instances.keys()) | set(ren_items.keys()))
    rows: list[dict[str, Any]] = []
    for idx, iid in enumerate(all_ids):
        anon_label = f"对象 {chr(ord('A') + (idx % 26))}"
        eng = eng_instances.get(iid) or {}
        ren = ren_items.get(iid) or {}
        source = eng.get("event_id")
        if iid in duplicates:
            ren = {}
            rstate = "unverified_duplicate_instance"
        elif ren and iid in eng_instances and not (
            isinstance(source, str) and bool(source) and ren.get("source_event_id") == source
        ):
            ren = {}
            rstate = "unverified_source_event"
        elif ren.get("mesh_submitted") is True:
            rstate = "submitted_isolated" if ren.get("isolated_target_only") is True else "submitted_shared_only"
        elif ren.get("mesh_submitted") is False:
            rstate = "not_submitted"
        elif ren:
            rstate = "unverified_submission"
        else:
            rstate = "unverified_frame_stamp" if snapshot_status == "unverified_frame_stamp" else "unobserved_no_render_snapshot"
        in_frustum = ren.get("in_frustum")
        row = {
            "id": anon_label if anonymous else iid,
            "anonymous_label": anon_label,
            "phase": str(eng.get("phase") or "unknown"),
            "screen_zone_9": ren.get("screen_zone_9"),
            "in_frustum": in_frustum if type(in_frustum) is bool else None,
            "in_frustum_is_not_visible": True,
            "render_state": rstate,
        }
        if not anonymous:
            row["skill"] = eng.get("skill")
            row["event_id"] = eng.get("event_id")
            row["source_event_id"] = ren.get("source_event_id")
            row["cast_id"] = eng.get("cast_id")
        rows.append(row)

    return {
        "v": "vw-quick-observe/v1",
        "snapshot_status": snapshot_status,
        "terrain_provenance": provenance,
        "frame_id": {
            "epoch": engine_frame.get("epoch"),
            "state_seq": engine_frame.get("state_seq"),
            "terrain_version": engine_frame.get("terrain_version"),
            "render_frame_id": render_frame if snapshot_status == "matched_frame" else None,
        },
        "objects": rows,
    }


_MEASURED_STATUSES = {"DIFF_DETECTED", "BELOW_DETECTION_THRESHOLD", "ZERO_PIXEL_DIFF"}


def observation_facts(record):
    """Read measurements independently, including v1 archives with an ambiguous verdict."""
    render = record.get("render_truth") or {}
    pixels = record.get("pixel_truth") or {}
    engine = record.get("engine_truth") or {}
    submitted = render.get("mesh_submitted")
    iid = record.get("instance_id")
    if (type(submitted) is not bool or not iid or render.get("instance_id") != iid
            or engine.get("instance_id", iid) != iid
            or record.get("verdict") in {"UNKNOWN_NOT_ISOLATED", "UNVERIFIED_WRONG_INSTANCE", "UNVERIFIED_SOURCE_EVENT",
                "UNVERIFIED_SCENE_MISMATCH", "UNVERIFIED_EPOCH_MISMATCH", "UNVERIFIED_STATE_SEQ_MISMATCH",
                "UNVERIFIED_MISSING_RENDER_FRAME_ID", "UNVERIFIED_TERRAIN_DESYNC",
                "UNVERIFIED_CAMERA_MISSING_OR_MOVED"}):
        submitted = None
    # Anonymous records drop the engine identifiers only after validating the capture.
    source = engine.get("event_id")
    render_source = render.get("source_event_id")
    source_matches = ((isinstance(source, str) and bool(source) and source == render_source)
                      or ("instance_id" not in engine and "event_id" not in engine
                          and "source_event_id" in render and render_source is None))
    drawn = render.get("drawn_instances")
    delta = pixels.get("max_rgb_delta")
    status = pixels.get("status")
    valid = (
        submitted is True and render.get("isolated_target_only") is True
        and type(drawn) is int and drawn > 0
        and source_matches
        and status in _MEASURED_STATUSES and pixels.get("restore_stable") is True
        and type(delta) is int and 0 <= delta <= 255
        and (status != "ZERO_PIXEL_DIFF" or delta == 0)
        and (status != "DIFF_DETECTED" or delta > 0)
    )
    return {"mesh_submitted": submitted, "sample_valid": valid,
            "rgb_diff_nonzero": pixels["max_rgb_delta"] > 0 if valid else None}


def compile_targeted_evidence(
    *,
    require_draw_receipt: bool = False,
    engine_frame: dict[str, Any],
    render_capture: dict[str, Any] | None,
    instance_id: str,
    previous_records: list[dict[str, Any]] | None = None,
    anonymous: bool = False,
    anonymous_label: str = "对象 A",
    max_text_chars: int | None = None,
) -> dict[str, Any]:
    """Entrypoint 2: Targeted Evidence for ONE instance (single source of truth).

    Both structured data and rendered summary text are produced from this exact object.
    If `max_text_chars` drops any supporting evidence field, conclusions depending on
    that field are also omitted.
    """
    eng_scene = engine_frame.get("scene_id")
    eng_epoch = engine_frame.get("epoch")
    eng_seq = engine_frame.get("state_seq")
    eng_tv = engine_frame.get("terrain_version")
    eng_expects_vec = bool(engine_frame.get("expects_vector_frame"))
    eng_inst = (engine_frame.get("instances") or {}).get(instance_id)

    ev_engine = {
        "scene_id": eng_scene,
        "epoch": eng_epoch,
        "state_seq": eng_seq,
        "terrain_version": eng_tv,
        "tick": engine_frame.get("tick"),
        "position": (eng_inst or {}).get("position"),
        "contact_at_s": (eng_inst or {}).get("contact_at_s"),
        "owner_id": (eng_inst or {}).get("owner_id"),
        "kind": (eng_inst or {}).get("kind"),
        "target_kind": (eng_inst or {}).get("target_kind"),
        "sim_t": engine_frame.get("sim_t"),
        "instance_id": instance_id,
        "event_id": eng_inst.get("event_id") if isinstance(eng_inst, dict) else None,
        "cast_id": eng_inst.get("cast_id") if isinstance(eng_inst, dict) else None,
        "target_id": eng_inst.get("target_id") if isinstance(eng_inst, dict) else None,
        "phase": str(eng_inst.get("phase")) if isinstance(eng_inst, dict) else "none",
        "triggered_this_frame": bool(eng_inst.get("triggered_this_frame")) if isinstance(eng_inst, dict) else False,
        "effect_active": bool(eng_inst.get("effect_active")) if isinstance(eng_inst, dict) else False,
    }

    def _is_int(v: Any) -> bool:
        return isinstance(v, int) and not isinstance(v, bool)

    def _is_pos_int(v: Any) -> bool:
        return isinstance(v, int) and not isinstance(v, bool) and v > 0

    producer = None
    geometry = None

    def _finalize(
        verdict: str,
        ren_truth: dict[str, Any] | None,
        px_truth: dict[str, Any],
        temporal: dict[str, Any] | None = None,
        temporal_rejected_reason: str | None = None,
    ) -> dict[str, Any]:
        rec = {
            "v": "vw-targeted-evidence/v1",
            "instance_id": anonymous_label if anonymous else instance_id,
            "verdict": verdict,
            "frame_id": {
                "scene_id": eng_scene,
                "epoch": eng_epoch,
                "state_seq": eng_seq,
                "terrain_version": eng_tv,
                "sim_t": engine_frame.get("sim_t"),
                "render_frame_id": (ren_truth or {}).get("render_frame_id"),
                "rendered_terrain_version": (ren_truth or {}).get("rendered_terrain_version"),
                "camera_hash": (ren_truth or {}).get("camera_hash"),
            },
            "engine_truth": ev_engine if not anonymous else {
                "epoch": eng_epoch, "state_seq": eng_seq, "phase": ev_engine["phase"],
                "triggered_this_frame": ev_engine["triggered_this_frame"], "effect_active": ev_engine["effect_active"],
            },
            "render_truth": ren_truth,
            "pixel_truth": px_truth,
            "temporal_series": temporal,
            **({"temporal_rejected_reason": temporal_rejected_reason} if temporal_rejected_reason else {}),
        }
        if producer is not None:
            rec["draw_receipt"] = {"verified": True} if anonymous else {"verified": True, **producer}
        rec["facts"] = observation_facts(rec)
        rec["geometry_truth"] = geometry if rec["facts"]["sample_valid"] else None
        rec["summary_text"] = format_targeted_evidence(rec, anonymous=anonymous, anonymous_label=anonymous_label, max_chars=max_text_chars)
        return rec

    if not isinstance(render_capture, dict):
        if not ev_engine["effect_active"] and not ev_engine["triggered_this_frame"]:
            return _finalize("NOT_TRIGGERED", None, {"status": "NOT_SAMPLED_INACTIVE", "source": "engine_truth"})
        return _finalize("UNVERIFIED_NO_RENDER_CAPTURE", None, {"status": "UNVERIFIED_NO_RENDER_CAPTURE", "reason": "no render capture supplied", "source": "provenance_gate"})

    cap_scene = render_capture.get("scene_id")
    cap_epoch = render_capture.get("epoch")
    cap_seq = render_capture.get("state_seq")
    raw_parts = render_capture.get("part_ids")
    cap_parts = [str(p).strip() for p in raw_parts if isinstance(p, str) and p.strip()] if isinstance(raw_parts, list) else []
    cap_tv = render_capture.get("rendered_terrain_version")
    cap_rf = render_capture.get("render_frame_id")
    cap_iid = str(render_capture.get("instance_id") or "").strip()
    isolated = render_capture.get("isolated_target_only") is True
    cam_before = render_capture.get("camera_hash_before")
    cam_after = render_capture.get("camera_hash_after")
    cam_valid = (
        isinstance(cam_before, str) and bool(cam_before.strip()) and cam_before != "no_camera"
        and isinstance(cam_after, str) and bool(cam_after.strip()) and cam_after != "no_camera"
        and cam_before == cam_after
    )
    # Terrain version rule: if terrain did not change, reusing known version == eng_tv is valid;
    # if terrain update was expected (or cap_tv < eng_tv), fail closed -> UNVERIFIED_TERRAIN_DESYNC.
    terrain_synced = (
        eng_tv is None
        or int(eng_tv) <= 0
        or (isinstance(cap_tv, int) and cap_tv == int(eng_tv))
    )
    provenance = terrain_provenance(render_capture, engine_frame)
    if provenance is not None and provenance["status"] != "matched":
        terrain_synced = False
    if eng_expects_vec and (not isinstance(cap_tv, int) or cap_tv != int(eng_tv or 0)):
        terrain_synced = False

    # An absent, non-integer, or negative count is not an observed zero.
    drawn = render_capture.get("drawn_instances")
    drawn_count = drawn if _is_int(drawn) and drawn >= 0 else None
    ren_truth = {
        "scene_id": cap_scene,
        "epoch": cap_epoch,
        "state_seq": cap_seq,
        "render_frame_id": cap_rf,
        "rendered_terrain_version": cap_tv,
        "terrain_synced": terrain_synced,
        "terrain_provenance": provenance,
        "instance_id": anonymous_label if anonymous else (cap_iid or None),
        "source_event_id": None if anonymous else render_capture.get("source_event_id"),
        "part_ids": [] if anonymous else cap_parts,
        "isolated_target_only": isolated,
        "mesh_submitted": render_capture.get("mesh_submitted") if type(render_capture.get("mesh_submitted")) is bool else None,
        "drawn_instances": drawn_count,
        "postprocessing_active": bool(render_capture.get("postprocessing_active")),
        "fps_viewmodel_included": bool(render_capture.get("fps_viewmodel_included", True)),
        "camera_locked": cam_valid,
        "camera_hash": cam_before if cam_valid else None,
        "readback_mode": str(render_capture.get("readback_mode") or "none"),
        "capture_ms": render_capture.get("capture_ms"),
    }

    # --- Fail-Closed Provenance Gates ---
    if cap_iid != instance_id:
        return _finalize("UNVERIFIED_WRONG_INSTANCE", ren_truth, {
            "status": "UNVERIFIED_WRONG_INSTANCE",
            "reason": "requested instance_id != captured instance_id",
            "source": "provenance_gate",
        })
    if not isolated:
        return _finalize("UNKNOWN_NOT_ISOLATED", ren_truth, {
            "status": "UNKNOWN_NOT_ISOLATED",
            "reason": "target mesh is not isolated from shared FX group",
            "source": "provenance_gate",
        })
    if not cam_valid:
        return _finalize("UNVERIFIED_CAMERA_MISSING_OR_MOVED", ren_truth, {
            "status": "UNVERIFIED_CAMERA_MISSING_OR_MOVED",
            "reason": "camera pose missing or changed during 3-pass capture",
            "source": "provenance_gate",
        })
    if isinstance(eng_scene, str) and eng_scene.strip() and cap_scene is not None and cap_scene != eng_scene:
        return _finalize("UNVERIFIED_SCENE_MISMATCH", ren_truth, {
            "status": "UNVERIFIED_SCENE_MISMATCH",
            "reason": f"engine_scene_id={eng_scene!r} != capture_scene_id={cap_scene!r}",
            "source": "provenance_gate",
        })
    if not _is_int(eng_epoch) or not _is_int(cap_epoch) or cap_epoch != eng_epoch:
        return _finalize("UNVERIFIED_EPOCH_MISMATCH", ren_truth, {
            "status": "UNVERIFIED_EPOCH_MISMATCH",
            "reason": f"engine_epoch={eng_epoch} != capture_epoch={cap_epoch}",
            "source": "provenance_gate",
        })
    if not _is_int(eng_seq) or not _is_int(cap_seq) or cap_seq != eng_seq:
        return _finalize("UNVERIFIED_STATE_SEQ_MISMATCH", ren_truth, {
            "status": "UNVERIFIED_STATE_SEQ_MISMATCH",
            "reason": f"engine_state_seq={eng_seq} != capture_state_seq={cap_seq}",
            "source": "provenance_gate",
        })
    if not _is_pos_int(cap_rf):
        return _finalize("UNVERIFIED_MISSING_RENDER_FRAME_ID", ren_truth, {
            "status": "UNVERIFIED_MISSING_RENDER_FRAME_ID",
            "reason": f"render_frame_id must be a positive integer, got {cap_rf!r}",
            "source": "provenance_gate",
        })
    if not terrain_synced:
        return _finalize("UNVERIFIED_TERRAIN_DESYNC", ren_truth, {
            "status": "UNVERIFIED_TERRAIN_DESYNC",
            "reason": f"required_terrain_version={eng_tv} != rendered_terrain_version={cap_tv}",
            "source": "provenance_gate",
        })

    if ev_engine["event_id"] and render_capture.get("source_event_id") != ev_engine["event_id"]:
        return _finalize("UNVERIFIED_SOURCE_EVENT", ren_truth, {
            "status": "UNVERIFIED_SOURCE_EVENT", "source": "provenance_gate",
        })
    if ren_truth["mesh_submitted"] is None:
        return _finalize("UNVERIFIED_SUBMISSION", ren_truth, {
            "status": "UNVERIFIED_SUBMISSION", "source": "provenance_gate",
            "reason": "No player-frame draw receipt matching this target",
        })

    if (not ev_engine["effect_active"] and not ev_engine["triggered_this_frame"]
            and not ren_truth["mesh_submitted"] and render_capture.get("pixels") is None):
        return _finalize("NOT_TRIGGERED", ren_truth, {"status": "NOT_SAMPLED_INACTIVE", "source": "engine_and_render_truth"})

    if ren_truth["mesh_submitted"] and (drawn_count is None or drawn_count == 0):
        return _finalize("UNVERIFIED_DRAW_COUNT", ren_truth, {
            "status": "UNVERIFIED_DRAW_COUNT", "source": "provenance_gate",
        })
    if not ren_truth["mesh_submitted"]:
        return _finalize("UNVERIFIED_TARGET_NOT_SUBMITTED", ren_truth, {
            "status": "UNVERIFIED_TARGET_NOT_SUBMITTED",
            "reason": f"render_truth reports target was not submitted (mesh_submitted={ren_truth['mesh_submitted']}, drawn_instances={ren_truth['drawn_instances']})",
            "source": "provenance_gate",
        })

    if not ev_engine["event_id"]:
        return _finalize("UNVERIFIED_SOURCE_EVENT", ren_truth, {
            "status": "UNVERIFIED_SOURCE_EVENT", "source": "provenance_gate",
            "reason": "missing or mismatched source event",
        })

    px_pkg = render_capture.get("pixels") if isinstance(render_capture.get("pixels"), dict) else None
    if px_pkg is None:
        return _finalize("UNVERIFIED_NO_PIXELS", ren_truth, {"status": "UNVERIFIED_NO_PIXELS", "reason": "no 3-pass pixels captured", "source": "provenance_gate"})

    w = int(px_pkg.get("width") or 0)
    h = int(px_pkg.get("height") or 0)
    expected = w * h * 4
    on1 = _decode_rgba(px_pkg.get("on1_rgba") or px_pkg.get("on1_b64"), expected)
    off = _decode_rgba(px_pkg.get("off_rgba") or px_pkg.get("off_b64"), expected)
    on2 = _decode_rgba(px_pkg.get("on2_rgba") or px_pkg.get("on2_b64"), expected)
    if require_draw_receipt and on1 and off and on2:
        identity = {"scene_id": cap_scene, "epoch": eng_epoch, "state_seq": eng_seq,
                    "render_frame_id": cap_rf, "rendered_terrain_version": cap_tv, "camera_hash": cam_before,
                    "instance_id": instance_id, "source_event_id": ev_engine["event_id"], "part_ids": cap_parts,
                    "cast_id": ev_engine["cast_id"], "target_id": ev_engine["target_id"]}
        manifest = render_capture.get("draw_receipt")
        def reject(reason):
            return _finalize("UNVERIFIED_DRAW_RECEIPT", ren_truth,
                             {"status":"UNVERIFIED_DRAW_RECEIPT", "reason":reason, "source":"provenance_gate"})
        if not cap_scene or cap_scene != eng_scene or not cap_parts or not ev_engine["event_id"] or not cam_valid:
            return reject("missing draw identity")
        if not isinstance(provenance, dict) or provenance.get("status") != "matched" or (render_capture.get("terrain_provenance") or {}).get("scene_id") != cap_scene:
            return reject("no matched terrain/scene receipt")
        if not isinstance(manifest, dict) or manifest.get("identity") != identity:
            return reject("producer identity mismatch")
        if any(k not in render_capture or render_capture[k] != identity[k] for k in ("cast_id","target_id")):
            return reject("callback source ownership mismatch")
        if (manifest.get("width"),manifest.get("height")) != (w,h) or manifest.get("hashes") != [_sha256_hex(v) for v in (on1,off,on2)]:
            return reject("exported pixels differ from producer manifest")
        passes = manifest.get("read_passes")
        if not isinstance(passes,list) or len(passes) != 3 or not all(isinstance(x,dict) and
                _is_pos_int(x.get("width")) and _is_pos_int(x.get("height")) and
                x.get("mode") in ("readRenderTargetPixelsAsync","readRenderTargetPixelsSync","canvas_sync") for x in passes):
            return reject("missing actual per-pass read details")
        mask = render_capture.get("geometry_mask")
        expected_mask = {"width":mask["width"],"height":mask["height"],"mode":"geometry_sync"} if isinstance(mask,dict) and _is_pos_int(mask.get("width")) and _is_pos_int(mask.get("height")) else None
        if ("mask_read" not in manifest or (mask is not None and expected_mask is None)
                or manifest["mask_read"] != expected_mask):
            return reject("missing mask read details")
        if on1 != on2:
            return _finalize("UNVERIFIED_UNSTABLE_RESTORE", ren_truth,
                             {"status":"UNVERIFIED_UNSTABLE_RESTORE","source":"provenance_gate"})
        producer = manifest

    if not (on1 and off and on2 and w > 0 and h > 0):
        return _finalize("UNVERIFIED_INVALID_PIXELS", ren_truth, {"status": "UNVERIFIED_INVALID_PIXELS", "reason": "invalid 3-pass RGBA dimensions", "source": "provenance_gate"})

    px = analyze_three_pass_diff(on1, off, on2, w, h)
    px["source"] = "pixel_3pass_diff"
    mask = render_capture.get("geometry_mask")
    if (isinstance(mask, dict) and mask.get("kind") == "isolated_projection"
            and mask.get("width") == w and mask.get("height") == h
            and render_capture.get("part_ids") and all(
                mask.get(k) == render_capture.get(k) for k in (
                    "instance_id", "source_event_id", "part_ids", "camera_hash_before",
                    "epoch", "state_seq", "render_frame_id", "rendered_terrain_version"))):
        raw = _decode_rgba(mask.get("mask_b64"), w * h)
        if raw is not None:
            geometry = geometry_grid(raw, w, h)
            if (geometry and px["status"] == "DIFF_DETECTED"
                    and render_capture.get("readback_mode") == "canvas_srgb_rgba8"):
                px["presented_peaks"] = measure_peaks(on1, off, raw, w, h)

    if px["status"] == "UNVERIFIED_UNSTABLE_RESTORE":
        verdict = "UNVERIFIED_UNSTABLE_RESTORE"
    elif px["status"] == "DIFF_DETECTED":
        verdict = "CONFIRMED_DIFF_DETECTED" if (ev_engine["effect_active"] or ev_engine["triggered_this_frame"]) else "RESIDUE_DIFF_WITHOUT_ENGINE_ACTIVE"
    else:
        verdict = px["status"]

    # Temporal series ONLY when valid prior records exist in same epoch AND are strictly forward-monotonic
    temporal = None
    temporal_rejected_reason = None
    if isinstance(previous_records, list) and previous_records and px["status"] == "DIFF_DETECTED":
        cur_sim_t = engine_frame.get("sim_t")
        expected_inst = anonymous_label if anonymous else instance_id
        chain_valid = True
        valid_chain: list[dict[str, Any]] = []
        last_seq: int | None = None
        last_rf: int | None = None
        last_sim_t: float | None = None
        for r in previous_records:
            if not isinstance(r, dict):
                chain_valid = False
                break
            rfid = r.get("frame_id") or {}
            rpx = r.get("pixel_truth") or {}
            r_ep = rfid.get("epoch")
            r_seq = rfid.get("state_seq")
            r_rf = rfid.get("render_frame_id")
            r_sim_t = rfid.get("sim_t")
            r_inst = r.get("instance_id")
            if (
                r_ep != eng_epoch
                or not observation_facts(r)["sample_valid"]
                or rpx.get("status") != "DIFF_DETECTED"
                or not rpx.get("grids", {}).get("support", {}).get("centroid_ndc")
                or not _is_int(r_seq)
                or not _is_pos_int(r_rf)
                or (r_inst not in (instance_id, expected_inst))
            ):
                chain_valid = False
                break
            if last_seq is not None and (r_seq <= last_seq or r_rf <= last_rf):
                chain_valid = False
                break
            if last_sim_t is not None and isinstance(r_sim_t, (int, float)) and float(r_sim_t) < last_sim_t:
                chain_valid = False
                break
            last_seq = r_seq
            last_rf = r_rf
            last_sim_t = float(r_sim_t) if isinstance(r_sim_t, (int, float)) else last_sim_t
            valid_chain.append(r)

        if (
            not chain_valid
            or not valid_chain
            or last_seq is None
            or last_rf is None
            or eng_seq <= last_seq
            or cap_rf <= last_rf
            or (last_sim_t is not None and isinstance(cur_sim_t, (int, float)) and float(cur_sim_t) < last_sim_t)
        ):
            temporal = None
            temporal_rejected_reason = "non_monotonic_or_reversed_frames"
        else:
            prev_px = valid_chain[-1]["pixel_truth"]
            pb = prev_px["grids"]["support"]["centroid_ndc"]
            cb = px["grids"]["support"]["centroid_ndc"]
            dx, dy = round(cb[0] - pb[0], 3), round(cb[1] - pb[1], 3)
            prev_cams = [
                (r.get("frame_id") or {}).get("camera_hash") or (r.get("render_truth") or {}).get("camera_hash")
                for r in valid_chain
            ]
            camera_consistent = bool(cam_before) and all(pc == cam_before for pc in prev_cams)
            if abs(dx) < 0.02 and abs(dy) < 0.02:
                sdir = "差分分布质心基本不变"
            elif abs(dx) >= abs(dy):
                sdir = "差分分布质心右偏" if dx > 0 else "差分分布质心左偏"
            else:
                sdir = "差分分布质心上偏" if dy > 0 else "差分分布质心下偏"
            temporal = {
                "sample_count": len(valid_chain) + 1,
                "camera_consistent": camera_consistent,
                "dx_ndc": dx,
                "dy_ndc": dy,
                "screen_shift_direction": sdir,
                "motion_direction": None,
                "area_pct_delta": round(float(px["diff_area_pct"]) - float(prev_px.get("diff_area_pct", 0.0)), 2),
                "core_width_pct_delta": round(float(px["core_width_pct"]) - float(prev_px.get("core_width_pct", 0.0)), 1),
            }

    return _finalize(verdict, ren_truth, px, temporal, temporal_rejected_reason)


def format_targeted_evidence(
    record: dict[str, Any],
    *,
    anonymous: bool = False,
    anonymous_label: str = "对象 A",
    max_chars: int | None = None,
) -> str:
    """Single-source-of-truth summary generator with budget-aware conclusion pruning."""
    fid = record.get("frame_id") or {}
    px = record.get("pixel_truth") or {}
    td = record.get("temporal_series")
    verdict = record.get("verdict")
    subj = anonymous_label if anonymous else str(record.get("instance_id") or anonymous_label)
    frame_tag = f"epoch={fid.get('epoch')}/seq={fid.get('state_seq')}/rf={fid.get('render_frame_id')}/tv={fid.get('rendered_terrain_version')}"

    # Archived records may contain stale cached facts from a different target.
    facts = observation_facts(record)
    submission = {True: "已提交渲染", False: "未提交渲染", None: "渲染提交情况未知"}[facts["mesh_submitted"]]
    if not facts["sample_valid"]:
        if px.get("status") in _MEASURED_STATUSES:
            verdict = "UNVERIFIED_ATTRIBUTION"
        txt = f"{subj}：{submission}。采样无效，像素差异未知（{verdict}）。"
    elif not facts["rgb_diff_nonzero"]:
        txt = f"{subj}：{submission}，但开关该特效未测得像素差异。采样有效。"
    elif px["status"] == "BELOW_DETECTION_THRESHOLD":
        txt = f"{subj}：{submission}，采样有效。有像素差异，但低于检测阈值。"
    elif not px.get("grids"):
        txt = f"{subj}：{submission}，采样有效，有像素差异。缺少差分网格。"
    else:
        txt = ""
    geometry = record.get("geometry_truth")
    panels = []
    if facts["sample_valid"] and px.get("grids") and (facts["rgb_diff_nonzero"] or geometry):
        grids = px["grids"]
        support = grids["support"]
        w, h = support["sample_size"]
        panels.append(f"\n{w}×{h}采样，先按八邻域标记，再缩为网格。每图独立编号，字母或数字为区域，.为空，+为多区，?为编号溢出。")
        panels.append(describe_grid(f"屏幕差分（RGB最大通道差≥{grids['threshold']}，含后处理）", support))
        if geometry is not None:
            panels.append(describe_grid("独立几何投影边界（无泛光，不计场景遮挡，连通数按填充投影）", geometry))
        elif facts["rgb_diff_nonzero"]:
            panels.append("未取得独立几何轮廓。")
            if grids["strong"]["pixels"] and grids["strong"]["pixels"] != support["pixels"]:
                panels.append(describe_grid(f"强差分（≥{grids['strong_threshold']}，仅像素响应）", grids["strong"]))
    grid_text = "\n".join(panels)
    if txt:
        txt += f"来源：{px.get('source')} @ {frame_tag}。"
        if max_chars and max_chars > 0 and len(txt + grid_text) > max_chars:
            record["budget_pruned"] = True
            return txt[:max_chars]
        return txt + grid_text

    # Build modular clauses; if budget trims a clause, its dependent conclusion is omitted cleanly
    cols = "、".join(px.get("dominant_colors_zh") or [])
    c1 = f"{subj}：{submission}，采样有效，有像素差异。差分质心在{px['screen_zone_zh']}，取样主色{cols}。"
    c2 = f"达阈值的差分占屏{px['diff_area_pct']}%，强差分占屏{px['core_peak_region_pct']}%。"
    if support["pixels"] >= 3:
        c2 += f"{'强' if px['core_peak_region_pct'] else ''}差分包围框呈{px['bbox_orientation_zh']}。"
    c3 = "差分与准星邻域重叠。" if px["crosshair_overlap"] != "none" else "未测得准星邻域重叠。"
    if isinstance(td, dict):
        view = "同机位" if td["camera_consistent"] else "机位已变化"
        c4 = f"时序变化（{td['sample_count']}帧，{view}，与上一采样相比）：{td['screen_shift_direction']}。"
    else:
        c4 = "无可比较的前帧。"
    photometry = px.get("presented_peaks")
    brightness = describe_peaks(photometry) if photometry else ""
    c5 = f"来源：{px.get('source')} @ {frame_tag}。"

    clauses = [c1, brightness, c2, c3, c4, c5, grid_text]
    if max_chars is not None and max_chars > 0:
        # Prune optional evidence clauses from least essential (temporal -> crosshair -> area) while keeping source tag
        kept = [c1, c5]
        pruned = False
        for opt in (brightness, c2, c3, c4):
            cand = "".join(kept[:-1] + [opt, kept[-1]])
            if len(cand) <= max_chars:
                kept.insert(-1, opt)
            else:
                pruned = True
                if opt is c4:
                    record["temporal_series"] = None
        if len("".join(kept)) + len(grid_text) <= max_chars:
            kept.append(grid_text)
        else:
            pruned = True
        if pruned:
            record["budget_pruned"] = True
        return "".join(kept)[:max_chars]
    return "".join(clauses)


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def bind_single_draw_evidence_receipt(
    *,
    engine_frame: dict[str, Any],
    render_capture: dict[str, Any] | None,
    instance_id: str,
    image_frame_stamps: dict[str, dict[str, Any]] | None = None,
    previous_records: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Validate one single-callback evidence receipt and bind identity + raw images.

    Reuses `compile_targeted_evidence` as the single source of truth. Fails closed
    on wrong frame, wrong object, missing scene/part/camera/terrain/source binding,
    missing or unstable images, or zero measured pixel diff (never asserting occlusion
    or non-draw from zero diff alone).
    """
    report = compile_targeted_evidence(
        engine_frame=engine_frame,
        render_capture=render_capture,
        instance_id=instance_id,
        previous_records=previous_records,
    )
    verdict = report["verdict"]
    ren = report.get("render_truth") or {}
    eng = report.get("engine_truth") or {}
    facts = report.get("facts") or {}

    cap = render_capture if isinstance(render_capture, dict) else {}
    px_pkg = cap.get("pixels") if isinstance(cap.get("pixels"), dict) else {}
    w = px_pkg.get("width") if isinstance(px_pkg.get("width"), int) and not isinstance(px_pkg.get("width"), bool) else 0
    h = px_pkg.get("height") if isinstance(px_pkg.get("height"), int) and not isinstance(px_pkg.get("height"), bool) else 0
    expected_len = w * h * 4 if (w > 0 and h > 0) else 0
    on1 = _decode_rgba(px_pkg.get("on1_rgba") or px_pkg.get("on1_b64"), expected_len) if expected_len else None
    off = _decode_rgba(px_pkg.get("off_rgba") or px_pkg.get("off_b64"), expected_len) if expected_len else None
    on2 = _decode_rgba(px_pkg.get("on2_rgba") or px_pkg.get("on2_b64"), expected_len) if expected_len else None
    images_present = bool(on1 and off and on2 and w > 0 and h > 0)
    on1_sha = _sha256_hex(on1) if on1 else None
    off_sha = _sha256_hex(off) if off else None
    on2_sha = _sha256_hex(on2) if on2 else None
    restore_exact = bool(images_present and on1_sha == on2_sha)

    binding = {
        "scene_id": ren.get("scene_id") if ren.get("scene_id") is not None else eng.get("scene_id"),
        "epoch": ren.get("epoch"),
        "state_seq": ren.get("state_seq"),
        "render_frame_id": ren.get("render_frame_id"),
        "rendered_terrain_version": ren.get("rendered_terrain_version"),
        "terrain_provenance": ren.get("terrain_provenance"),
        "camera_hash": ren.get("camera_hash"),
        "instance_id": ren.get("instance_id"),
        "part_ids": list(ren.get("part_ids") or []),
        "source_event_id": ren.get("source_event_id"),
    }
    images = {
        "width": w if images_present else None,
        "height": h if images_present else None,
        "on1_sha256": on1_sha,
        "off_sha256": off_sha,
        "on2_sha256": on2_sha,
        "restore_exact": restore_exact,
    }

    def _fail(reason: str, override_verdict: str | None = None) -> dict[str, Any]:
        return {
            "v": "vw-single-draw-receipt/v1",
            "status": "FAIL",
            "verdict": override_verdict or verdict,
            "reason": reason,
            "binding": binding,
            "images": images,
            "report": report,
        }

    # Optional per-image provenance check (catches swapped adjacent-frame images)
    if isinstance(image_frame_stamps, dict):
        expected_identity = {
            "scene_id": eng.get("scene_id"),
            "epoch": eng.get("epoch"),
            "state_seq": eng.get("state_seq"),
            "render_frame_id": ren.get("render_frame_id"),
            "instance_id": instance_id,
        }
        for slot in ("on1", "off", "on2"):
            stamp = image_frame_stamps.get(slot)
            if not isinstance(stamp, dict):
                return _fail(f"missing image frame stamp for {slot}", "UNVERIFIED_IMAGE_STAMP")
            for k, exp_v in expected_identity.items():
                if exp_v is not None and stamp.get(k) != exp_v:
                    return _fail(
                        f"image {slot} {k} mismatch: expected {exp_v!r}, got {stamp.get(k)!r}",
                        "UNVERIFIED_IMAGE_FRAME_MISMATCH",
                    )

    if verdict == "ZERO_PIXEL_DIFF":
        return _fail(
            "target was submitted but measured zero pixel diff; does not assert occluded or undrawn",
            "ZERO_PIXEL_DIFF",
        )
    if verdict != "CONFIRMED_DIFF_DETECTED":
        return _fail(f"verdict={verdict}")
    if not facts.get("sample_valid") or not facts.get("rgb_diff_nonzero"):
        return _fail("sample_valid or rgb_diff_nonzero is not true")
    if not binding["scene_id"]:
        return _fail("missing scene_id in single-callback receipt", "UNVERIFIED_MISSING_SCENE_ID")
    if not binding["part_ids"]:
        return _fail("missing part_ids in single-callback receipt", "UNVERIFIED_MISSING_PART_IDS")
    if not images_present:
        return _fail("missing or invalid on1/off/on2 raw images", "UNVERIFIED_INVALID_PIXELS")
    if not restore_exact:
        return _fail("restore image on2 does not match on1 byte-for-byte", "UNVERIFIED_UNSTABLE_RESTORE")

    verified = compile_targeted_evidence(engine_frame=engine_frame, render_capture=render_capture,
                                        instance_id=instance_id, require_draw_receipt=True)
    if not (verified.get("draw_receipt") or {}).get("verified"):
        return _fail("producer did not bind this image triplet", verified["verdict"])
    report = verified
    return {
        "v": "vw-single-draw-receipt/v1",
        "status": "PASS",
        "verdict": verdict,
        "reason": "single-callback identity, part binding, raw images, and exact restore verified with measured pixel diff",
        "binding": binding,
        "images": images,
        "report": report,
    }
