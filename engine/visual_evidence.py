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
   - Never asserts occlusion from zero-diff alone (`BELOW_DETECTION_THRESHOLD`).
   - Never claims outer bloom glow width equals solid target width.
   - Fails closed on any missing/mismatched provenance (`UNVERIFIED_*` / `UNKNOWN_*`).
   - Prunes conclusions whenever their supporting evidence is trimmed by budget.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass, field
from typing import Any

TOTAL_DELTA_THRESHOLD = 12
CORE_DELTA_FLOOR = 48
RESTORE_MAX_DELTA_TOL = 2
RESTORE_DRIFT_PCT_TOL = 0.1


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


class EngineEvidenceTracker:
    """Tracks correlated engine truth per WebSocket session without touching VEC1 layout.

    Distinguishes:
    - Domain open (`domain_open_no_hit`) vs brand-new ladder hit (`new_hit`) vs
      continuing hit (`sustained`) vs dissipating tail (`fade_residue`).
    - Reversal Red flight (`red_flight:{proj_id}`) vs impact burst (`red_impact:{seq}:{proj_id}`),
      keeping adjacent casts strictly separated by unique `instance_id` and `event_id`.
    """

    def __init__(self) -> None:
        self.epoch: int = 1
        self.state_seq: int = 0
        self.terrain_version: int = 0
        self._event_counter: int = 0
        self._prev_ladder_contacts: dict[tuple[str, str], float] = {}
        self._active_ladder_events: dict[tuple[str, str], str] = {}
        self._seen_red_impact_seqs: dict[int, str] = {}
        self._history: dict[tuple[int, int], dict[str, Any]] = {}

    def on_reset(self) -> None:
        self.epoch += 1
        self.terrain_version = 0
        self._prev_ladder_contacts.clear()
        self._active_ladder_events.clear()
        self._seen_red_impact_seqs.clear()
        self._history.clear()

    def _next_event_id(self, skill: str, cast_id: str, target_id: str) -> str:
        self._event_counter += 1
        return f"ev:{self.epoch}:{self._event_counter}:{skill}:{cast_id}:{target_id}"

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
        instances: dict[str, dict[str, Any]] = {}

        # 1. Jacob's Ladder: actual hit-point event tracking (domain open != hit; recent window != new hit)
        dm = getattr(bridge.game, "domain_manager", None)
        active_doms = getattr(dm, "active", {}) or {}
        yuta_inst = next(
            (inst for inst in active_doms.values() if str(inst.spec.domain_id) == "authentic_mutual_love"),
            None,
        )
        if yuta_inst is not None:
            opened_at = round(float(getattr(yuta_inst, "opened_at", 0.0) or 0.0), 4)
            cast_id = f"{yuta_inst.owner_id}:authentic_mutual_love:{opened_at}"
            clashing = bool(getattr(yuta_inst, "clashing", False))
            dom_sim_t = float(getattr(dm, "_sim_time", sim_t))
            last_contacts = getattr(yuta_inst, "last_contact_at", None) or {}
            any_target_entry = False
            for tid, contact_t_raw in last_contacts.items():
                tid_s = str(tid)
                contact_t = float(contact_t_raw)
                age = dom_sim_t - contact_t
                key = (cast_id, tid_s)
                prev_t = self._prev_ladder_contacts.get(key)
                if not clashing and age < 0.16:
                    if prev_t is None or (contact_t - prev_t) >= 0.16:
                        phase = "new_hit"
                        ev_id = self._next_event_id("jacobs_ladder", cast_id, tid_s)
                        self._active_ladder_events[key] = ev_id
                    else:
                        phase = "sustained"
                        ev_id = self._active_ladder_events.get(key) or self._next_event_id("jacobs_ladder", cast_id, tid_s)
                    self._prev_ladder_contacts[key] = contact_t
                    any_target_entry = True
                    inst_id = f"jacobs_ladder:{tid_s}"
                    instances[inst_id] = {
                        "instance_id": inst_id,
                        "skill": "jacobs_ladder",
                        "event_id": ev_id,
                        "cast_id": cast_id,
                        "target_id": tid_s,
                        "phase": phase,
                        "triggered_this_frame": (phase == "new_hit"),
                        "effect_active": True,
                        "contact_at_s": round(contact_t, 4),
                        "sim_t": sim_t,
                    }
                elif 0.16 <= age < 0.45:
                    any_target_entry = True
                    ev_id = self._active_ladder_events.get(key) or self._next_event_id("jacobs_ladder", cast_id, tid_s)
                    inst_id = f"jacobs_ladder:{tid_s}"
                    instances[inst_id] = {
                        "instance_id": inst_id,
                        "skill": "jacobs_ladder",
                        "event_id": ev_id,
                        "cast_id": cast_id,
                        "target_id": tid_s,
                        "phase": "fade_residue",
                        "triggered_this_frame": False,
                        "effect_active": False,
                        "contact_at_s": round(contact_t, 4),
                        "sim_t": sim_t,
                    }
            if not any_target_entry:
                # Domain is open, but Jacob's Ladder has NOT hit anyone!
                instances["jacobs_ladder:none"] = {
                    "instance_id": "jacobs_ladder:none",
                    "skill": "jacobs_ladder",
                    "event_id": None,
                    "cast_id": cast_id,
                    "target_id": None,
                    "phase": "suppressed_by_clash" if clashing else "domain_open_no_hit",
                    "triggered_this_frame": False,
                    "effect_active": False,
                    "sim_t": sim_t,
                }

        # 2. Reversal Red (赫): zero Red-specific evidence logic — same instance table!
        for proj in (public_state.get("projectiles") or ()):
            if not isinstance(proj, dict) or proj.get("skill") != "reversal_red":
                continue
            pid = str(proj.get("id"))
            inst_id = f"red_flight:{pid}"
            instances[inst_id] = {
                "instance_id": inst_id,
                "skill": "reversal_red",
                "event_id": f"ev:{self.epoch}:flight:reversal_red:{pid}",
                "cast_id": pid,
                "target_id": None,
                "phase": "flight",
                "triggered_this_frame": False,
                "effect_active": True,
                "position": proj.get("position"),
                "sim_t": sim_t,
            }
        for ev in (public_state.get("projectile_events") or ()):
            if not isinstance(ev, dict) or ev.get("skill") != "reversal_red":
                continue
            ev_seq = ev.get("seq")
            if not isinstance(ev_seq, int):
                continue
            pid = str(ev.get("id") or ev_seq)
            if ev_seq not in self._seen_red_impact_seqs:
                self._seen_red_impact_seqs[ev_seq] = self._next_event_id("reversal_red", pid, str(ev.get("kind") or "impact"))
                is_new = True
            else:
                is_new = False
            inst_id = f"red_impact:{ev_seq}:{pid}"
            instances[inst_id] = {
                "instance_id": inst_id,
                "skill": "reversal_red",
                "event_id": self._seen_red_impact_seqs[ev_seq],
                "cast_id": pid,
                "target_id": str(ev.get("kind") or "red_impact"),
                "phase": "impact_tail",
                "triggered_this_frame": is_new,
                "effect_active": True,
                "position": ev.get("point"),
                "sim_t": sim_t,
            }

        wire_stamp = {
            "epoch": self.epoch,
            "state_seq": self.state_seq,
            "terrain_version": self.terrain_version,
            "expects_vector_frame": bool(has_vector_bytes),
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

    def lookup(self, epoch: Any, state_seq: Any) -> dict[str, Any] | None:
        if not isinstance(epoch, int) or not isinstance(state_seq, int):
            return None
        return self._history.get((epoch, state_seq))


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
    - Zero differential -> `BELOW_DETECTION_THRESHOLD` (never asserts occlusion alone).
    - Without an independent target mask, reports `diff_region` and separates
      `core_peak_region_pct` vs `outer_glow_pct`, explicitly noting bloom bleed.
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
        rd = max(abs(r1 - r2), abs(g1 - g2), abs(b1 - b2))
        if rd > restore_max_delta:
            restore_max_delta = rd
        if rd > RESTORE_MAX_DELTA_TOL:
            restore_drifted += 1
        d = max(abs(r1 - off_rgba[o]), abs(g1 - off_rgba[o + 1]), abs(b1 - off_rgba[o + 2]))
        deltas[idx] = d
        if d > max_rgb_delta:
            max_rgb_delta = d

    restore_drift_pct = round((restore_drifted / n) * 100.0, 3)
    restore_stable = (restore_max_delta <= RESTORE_MAX_DELTA_TOL) or (restore_drift_pct <= RESTORE_DRIFT_PCT_TOL and restore_max_delta <= 8)
    if not restore_stable:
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

    if total_px == 0:
        return {
            "status": "BELOW_DETECTION_THRESHOLD",
            "restore_stable": True,
            "restore_max_delta": restore_max_delta,
            "restore_drift_pct": restore_drift_pct,
            "max_rgb_delta": max_rgb_delta,
            "diff_area_pct": 0.0,
            "core_peak_region_pct": 0.0,
            "outer_glow_pct": 0.0,
            "note": "zero_diff_means_below_threshold_cannot_assert_occlusion_alone",
        }

    diff_area_pct = round((total_px / n) * 100.0, 2)
    core_pct = round((core_px / n) * 100.0, 2)
    outer_glow_pct = round(max(0.0, diff_area_pct - core_pct), 2)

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
    z_code, z_zh = _zone9(0.5 * (nx0 + nx1), 0.5 * (ny0 + ny1))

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
        xhair_overlap = "core_and_glow"
    elif xhair_total_hits >= 2:
        xhair_overlap = "outer_glow_only"
    else:
        xhair_overlap = "none"

    return {
        "status": "DIFF_DETECTED",
        "restore_stable": True,
        "restore_max_delta": restore_max_delta,
        "restore_drift_pct": restore_drift_pct,
        "max_rgb_delta": max_rgb_delta,
        "diff_area_pct": diff_area_pct,
        "core_peak_region_pct": core_pct,
        "outer_glow_pct": outer_glow_pct,
        "mask_caveat": "no_independent_target_mask_outer_glow_may_include_bloom_not_solid_width",
        "screen_zone_9": z_code,
        "screen_zone_zh": z_zh,
        "diff_bbox_ndc": [nx0, ny0, nx1, ny1],
        "core_width_pct": round(nw * 100.0, 1),
        "core_height_pct": round(nh * 100.0, 1),
        "contour_orientation": orient_en,
        "contour_orientation_zh": orient_zh,
        "dominant_colors": dom_en,
        "dominant_colors_zh": dom_zh,
        "mean_luma": round(luma_sum / max(1, denom), 3),
        "peak_luma": round(peak_luma, 3),
        "crosshair_overlap": xhair_overlap,
    }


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
    ren_items = {
        str(it.get("instance_id")): it
        for it in ((render_snapshot or {}).get("instances") or ())
        if isinstance(it, dict) and it.get("instance_id")
    }
    all_ids = sorted(set(eng_instances.keys()) | set(ren_items.keys()))
    rows: list[dict[str, Any]] = []
    for idx, iid in enumerate(all_ids):
        anon_label = f"对象 {chr(ord('A') + (idx % 26))}"
        eng = eng_instances.get(iid) or {}
        ren = ren_items.get(iid) or {}
        in_frustum = bool(ren.get("in_frustum")) if ren else None
        if ren.get("mesh_submitted"):
            rstate = "submitted_isolated" if ren.get("isolated_target_only") else "submitted_shared_only"
        elif ren:
            rstate = "not_submitted"
        else:
            rstate = "unobserved_no_render_snapshot"
        row = {
            "id": anon_label if anonymous else iid,
            "anonymous_label": anon_label,
            "phase": str(eng.get("phase") or "unknown"),
            "screen_zone_9": ren.get("screen_zone_9"),
            "in_frustum": in_frustum,
            "in_frustum_is_not_visible": True,
            "render_state": rstate,
        }
        if not anonymous:
            row["skill"] = eng.get("skill") or ren.get("skill")
            row["event_id"] = eng.get("event_id")
        rows.append(row)

    return {
        "v": "vw-quick-observe/v1",
        "frame_id": {
            "epoch": engine_frame.get("epoch"),
            "state_seq": engine_frame.get("state_seq"),
            "terrain_version": engine_frame.get("terrain_version"),
            "render_frame_id": (render_snapshot or {}).get("render_frame_id"),
        },
        "objects": rows,
    }


def compile_targeted_evidence(
    *,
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
    eng_epoch = engine_frame.get("epoch")
    eng_seq = engine_frame.get("state_seq")
    eng_tv = engine_frame.get("terrain_version")
    eng_expects_vec = bool(engine_frame.get("expects_vector_frame"))
    eng_inst = (engine_frame.get("instances") or {}).get(instance_id)

    ev_engine = {
        "epoch": eng_epoch,
        "state_seq": eng_seq,
        "terrain_version": eng_tv,
        "tick": engine_frame.get("tick"),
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
        rec["summary_text"] = format_targeted_evidence(rec, anonymous=anonymous, anonymous_label=anonymous_label, max_chars=max_text_chars)
        return rec

    if not isinstance(render_capture, dict):
        if not ev_engine["effect_active"] and not ev_engine["triggered_this_frame"]:
            return _finalize("NOT_TRIGGERED", None, {"status": "NOT_SAMPLED_INACTIVE", "source": "engine_truth"})
        return _finalize("UNVERIFIED_NO_RENDER_CAPTURE", None, {"status": "UNVERIFIED_NO_RENDER_CAPTURE", "reason": "no render capture supplied", "source": "provenance_gate"})

    cap_epoch = render_capture.get("epoch")
    cap_seq = render_capture.get("state_seq")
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
    if eng_expects_vec and (not isinstance(cap_tv, int) or cap_tv != int(eng_tv or 0)):
        terrain_synced = False

    ren_truth = {
        "epoch": cap_epoch,
        "state_seq": cap_seq,
        "render_frame_id": cap_rf,
        "rendered_terrain_version": cap_tv,
        "terrain_synced": terrain_synced,
        "instance_id": anonymous_label if anonymous else (cap_iid or None),
        "isolated_target_only": isolated,
        "mesh_submitted": bool(render_capture.get("mesh_submitted")),
        "drawn_instances": int(render_capture.get("drawn_instances") or 0),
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
            "reason": f"requested instance_id != captured instance_id",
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

    if not ev_engine["effect_active"] and not ev_engine["triggered_this_frame"] and not ren_truth["mesh_submitted"]:
        return _finalize("NOT_TRIGGERED", ren_truth, {"status": "NOT_SAMPLED_INACTIVE", "source": "engine_and_render_truth"})

    if not ren_truth["mesh_submitted"] or ren_truth["drawn_instances"] <= 0:
        return _finalize("UNVERIFIED_TARGET_NOT_SUBMITTED", ren_truth, {
            "status": "UNVERIFIED_TARGET_NOT_SUBMITTED",
            "reason": f"render_truth reports target was not submitted (mesh_submitted={ren_truth['mesh_submitted']}, drawn_instances={ren_truth['drawn_instances']})",
            "source": "provenance_gate",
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
    if not (on1 and off and on2 and w > 0 and h > 0):
        return _finalize("UNVERIFIED_INVALID_PIXELS", ren_truth, {"status": "UNVERIFIED_INVALID_PIXELS", "reason": "invalid 3-pass RGBA dimensions", "source": "provenance_gate"})

    px = analyze_three_pass_diff(on1, off, on2, w, h)
    px["source"] = "pixel_3pass_diff"

    if px["status"] == "UNVERIFIED_UNSTABLE_RESTORE":
        verdict = "UNVERIFIED_UNSTABLE_RESTORE"
    elif px["status"] == "DIFF_DETECTED":
        verdict = "CONFIRMED_DIFF_DETECTED" if (ev_engine["effect_active"] or ev_engine["triggered_this_frame"]) else "RESIDUE_DIFF_WITHOUT_ENGINE_ACTIVE"
    else:
        verdict = "BELOW_DETECTION_THRESHOLD" if (ev_engine["effect_active"] or ev_engine["triggered_this_frame"]) else "NOT_TRIGGERED"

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
                or rpx.get("status") != "DIFF_DETECTED"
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
            pb = prev_px.get("diff_bbox_ndc") or [0, 0, 0, 0]
            cb = px.get("diff_bbox_ndc") or [0, 0, 0, 0]
            dx = round(0.5 * (cb[0] + cb[2]) - 0.5 * (pb[0] + pb[2]), 3)
            dy = round(0.5 * (cb[1] + cb[3]) - 0.5 * (pb[1] + pb[3]), 3)
            # Cross-camera check: if camera pose changed across frames, we can ONLY report
            # screen-position shift ("画面位置变化"), NEVER claim the effect itself moved!
            prev_cams = [
                (r.get("frame_id") or {}).get("camera_hash") or (r.get("render_truth") or {}).get("camera_hash")
                for r in valid_chain
            ]
            camera_consistent = bool(cam_before) and all(pc == cam_before for pc in prev_cams)
            if abs(dx) < 0.02 and abs(dy) < 0.02:
                mdir = "基本静止"
                sdir = "画面位置基本不变"
            elif abs(dx) >= abs(dy):
                mdir = "向右移动" if dx > 0 else "向左移动"
                sdir = "画面位置右移" if dx > 0 else "画面位置左移"
            else:
                mdir = "向上移动" if dy > 0 else "向下移动"
                sdir = "画面位置上移" if dy > 0 else "画面位置下移"
            temporal = {
                "sample_count": len(valid_chain) + 1,
                "camera_consistent": camera_consistent,
                "dx_ndc": dx,
                "dy_ndc": dy,
                "screen_shift_direction": sdir,
                "motion_direction": mdir if camera_consistent else None,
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

    if px.get("status") != "DIFF_DETECTED":
        reason = f"（{px.get('reason')}）" if px.get("reason") else ""
        if verdict == "BELOW_DETECTION_THRESHOLD":
            txt = f"{subj}：三遍差分结果低于检测条件（零差分，不能单凭零差分断言被遮挡）。来源：{px.get('source')} @ {frame_tag}。"
        elif verdict == "NOT_TRIGGERED":
            txt = f"{subj}：本帧未触发且未提交渲染。来源：{px.get('source')} @ {frame_tag}。"
        else:
            txt = f"{subj}：未验证（{verdict}{reason}），拒绝下可见性结论。来源：{px.get('source')} @ {frame_tag}。"
        return txt[:max_chars] if (max_chars and len(txt) > max_chars) else txt

    # Build modular clauses; if budget trims a clause, its dependent conclusion is omitted cleanly
    cols = "、".join(px.get("dominant_colors_zh") or [])
    c1 = f"{subj}位于{px.get('screen_zone_zh')}，主色{cols}，轮廓呈{px.get('contour_orientation_zh')}。"
    c2 = (
        f"差分区域屏占{px.get('diff_area_pct')}%（高亮核心区{px.get('core_peak_region_pct')}%、宽{px.get('core_width_pct')}%，外围亮区{px.get('outer_glow_pct')}%，无独立遮罩不把泛光当本体宽度）。"
    )
    xh = px.get("crosshair_overlap")
    if xh == "core_and_glow":
        c3 = "核心区与外围亮区覆盖了准星。"
    elif xh == "outer_glow_only":
        c3 = "外围亮区覆盖了准星。"
    else:
        c3 = "未覆盖准星。"
    if isinstance(td, dict):
        if td.get("camera_consistent") is True and td.get("motion_direction"):
            c4 = f"时序变化（{td['sample_count']}帧，同机位）：{td['motion_direction']}，核心宽变化{td['core_width_pct_delta']:+.1f}%。"
        else:
            c4 = f"时序变化（{td['sample_count']}帧，跨机位）：{td.get('screen_shift_direction', '画面位置变化')}（机位已变化，不能判断特效自身运动方向），核心宽变化{td['core_width_pct_delta']:+.1f}%。"
    elif record.get("temporal_rejected_reason") == "non_monotonic_or_reversed_frames":
        c4 = "运动方向：未测（帧序非严格递增或存在倒序，拒绝推断运动方向）。"
    else:
        c4 = "运动方向：未测（无时间序列）。"
    c5 = f"来源：{px.get('source')} @ {frame_tag}。"

    clauses = [c1, c2, c3, c4, c5]
    if max_chars is not None and max_chars > 0:
        # Prune optional evidence clauses from least essential (temporal -> crosshair -> area) while keeping source tag
        kept = [c1, c5]
        pruned = False
        for opt in (c2, c3, c4):
            cand = "".join(kept[:-1] + [opt, kept[-1]])
            if len(cand) <= max_chars:
                kept.insert(-1, opt)
            else:
                pruned = True
                if opt is c4:
                    record["temporal_series"] = None
        if pruned:
            record["budget_pruned"] = True
        return "".join(kept)
    return "".join(clauses)
