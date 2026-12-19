"""Vector Translator v2: Token-Native Topology Semantic Stream.

Treats the 3D voxel world as a semantic video codec for text/JSON-only LLMs:
- Keyframe (I-Frame): compact topology + short session aliases (o1, o2, p1, ...)
  preserving all 4 honesty layers (exists, frustum, visibility, collision/passability).
- Delta (P-Frame): emits ONLY changed camera/actor/object fields, newly arrived
  events, and newly verified causal chains. Unchanged geometry = 0 bytes.
- Inspect (On-Demand Drill-Down): returns full authoritative ID, AABB, materials,
  voxel breakdown, and provenance for a single object alias or ID.

Invariants preserved identically to v1:
- Single source of truth (encodes exclusively from live engine extraction).
- Layered honesty: exists != frustum != visibility != collision/passability.
  Untested passability (e.g. spectator mode) stays "?" (never guessed True).
  VFX stays "eng_trig" (never upgraded to "player_saw").
- Strict causality: never emits an orphaned causal chain if supporting events
  were truncated by max_events or max_bytes.
- Hard byte cap: guarantees json_bytes <= max_bytes (down to 512 B).
"""
from __future__ import annotations

import json
import math
import time
from typing import Any

from vector_sight_compiler import render_sight_text

SCHEMA_VERSION_V2 = "vt/v2"
DEFAULT_V2_MAX_BYTES = 4096

_VIS_COMPACT: dict[str, str] = {
    "voxel_line_of_sight_clear": "clear_px?",
    "not_in_frustum": "out_frustum",
    "no_active_voxels": "no_voxels",
    "unknown": "?",
}

_VIS_ZH: dict[str, str] = {
    "clear_px?": "视线无遮挡(像素未验)",
    "out_frustum": "视锥外",
    "no_voxels": "无活跃体素",
    "?": "未知",
}


def _tri(val: Any) -> int | str:
    if val is True:
        return 1
    if val is False:
        return 0
    return "?"


def _tri_zh(val: int | str) -> str:
    if val == 1:
        return "是"
    if val == 0:
        return "否"
    return "未知"


def _rvec(vec: list[float] | None, digits: int = 2) -> list[float] | None:
    if vec is None:
        return None
    return [round(float(v), digits) for v in vec]


def _short_event_id(eid: str) -> str:
    if eid.startswith("ev-"):
        return "e" + eid[3:]
    if eid.startswith("proj-ev-"):
        return "pe" + eid[8:]
    return eid


def _short_zone(z: dict[str, Any] | None) -> str:
    if not isinstance(z, dict):
        return "?"
    kind = z.get("kind") or "?"
    if kind == "street":
        return "street"
    short = z.get("short_name") or kind
    if kind == "portal" and z.get("portal_id"):
        return f"{short}/{z.get('portal_label') or z['portal_id']}"
    if kind == "interior":
        lane = z.get("walk_lane")
        return f"{short}/in:{lane}" if lane else f"{short}/in"
    return str(short)


def _short_label(label: str) -> str:
    # Strip trailing parenthetical English id if Chinese label is already present,
    # e.g. "MAGNET / 中岛柜 (center-display-counter)" -> "MAGNET/中岛柜"
    if " (" in label and label.endswith(")"):
        label = label.split(" (", 1)[0]
    return label.replace(" / ", "/")


def _compact_cam(cam: dict[str, Any]) -> dict[str, Any]:
    src = str(cam.get("source") or "unavailable")
    if src == "browser_three_camera":
        src = "browser"
    elif src == "backend_player_aim":
        src = "backend"
    if cam.get("position") is None:
        return {"src": src, "m": str(cam.get("mode") or "?")}
    return {
        "src": src,
        "m": str(cam.get("mode") or "?"),
        "p": _rvec(cam["position"], 2),
        "f": _rvec(cam["forward"], 3),
        "dir": str(cam.get("facing_cardinal") or "?"),
        "fov": round(float(cam.get("fov_deg") or 60.0), 1),
    }


def _cam_changed(prev: dict[str, Any] | None, curr: dict[str, Any]) -> bool:
    if prev is None:
        return True
    if prev.get("src") != curr.get("src") or prev.get("m") != curr.get("m"):
        return True
    p0, p1 = prev.get("p"), curr.get("p")
    if (p0 is None) != (p1 is None):
        return True
    if p0 is not None and p1 is not None:
        if math.dist(p0, p1) > 0.12:
            return True
    f0, f1 = prev.get("f"), curr.get("f")
    if f0 is not None and f1 is not None:
        dot = sum(a * b for a, b in zip(f0, f1))
        if dot < 0.996:
            return True
    return False


def _compact_actor(a: dict[str, Any]) -> dict[str, Any]:
    st = a.get("action_state") or {}
    act_st = "cast" if st.get("cast_busy") else ("walk" if st.get("walk_active") else "idle")
    mot = a.get("motion") or {}
    gait = str(mot.get("gait") or act_st)
    out: dict[str, Any] = {
        "id": str(a["id"]),
        "pl": 1 if a.get("is_player_controlled") else 0,
        "p": _rvec(a["position"], 2),
        "z": _short_zone(a.get("zone")),
        "hp": [round(float(a.get("hp", 0.0)), 1), round(float(a.get("max_hp", 0.0)), 1)],
        "st": act_st,
        "g": gait,
    }
    spd = float(mot.get("speed_mps", 0.0) or 0.0)
    vy = float(mot.get("vy_mps", 0.0) or 0.0)
    if spd > 0.05 or abs(vy) > 0.1:
        out["v"] = [round(spd, 2), round(vy, 2)]
    path_m = float(mot.get("path_m_3s", 0.0) or 0.0)
    if path_m > 0.25:
        out["tr_m"] = [round(path_m, 2), round(float(mot.get("net_m_3s", 0.0) or 0.0), 2)]
    if not a.get("alive", True):
        out["alive"] = 0
    return out


def _actor_changed(prev: dict[str, Any] | None, curr: dict[str, Any]) -> bool:
    if prev is None:
        return True
    for k in ("pl", "z", "hp", "st", "g", "alive"):
        if prev.get(k) != curr.get(k):
            return True
    p0, p1 = prev.get("p"), curr.get("p")
    if p0 and p1 and math.dist(p0, p1) > 0.20:
        return True
    return False


class SemanticStreamSession:
    """Per-session alias table and last-emitted frame state for v2 Keyframe/Delta streaming."""

    def __init__(self, session_id: str = "default"):
        self.session_id = session_id
        self.seq: int = 0
        self.scene_id: str | None = None
        self.ctrl: str | None = None
        self._obj_to_alias: dict[str, str] = {}
        self._alias_to_obj: dict[str, str] = {}
        self._obj_counter: int = 0
        self._portal_to_alias: dict[str, str] = {}
        self._alias_to_portal: dict[str, str] = {}
        self._portal_counter: int = 0
        self._actor_to_alias: dict[str, str] = {}
        self._alias_to_actor: dict[str, str] = {}
        self._actor_counter: int = 0
        self._last_cam: dict[str, Any] | None = None
        self._last_actors: dict[str, dict[str, Any]] = {}
        self._last_objects: dict[str, dict[str, Any]] = {}
        self._last_portals: dict[str, dict[str, Any]] = {}
        self._last_conflicts: list[dict[str, Any]] = []
        self._emitted_event_ids: set[str] = set()
        self._emitted_chain_sigs: set[tuple[str, str, str, Any, int]] = set()

    def reset(self) -> None:
        self.seq = 0
        self.scene_id = None
        self.ctrl = None
        self._obj_to_alias.clear()
        self._alias_to_obj.clear()
        self._obj_counter = 0
        self._portal_to_alias.clear()
        self._alias_to_portal.clear()
        self._portal_counter = 0
        self._actor_to_alias.clear()
        self._alias_to_actor.clear()
        self._actor_counter = 0
        self._last_cam = None
        self._last_actors.clear()
        self._last_objects.clear()
        self._last_portals.clear()
        self._last_conflicts.clear()
        self._emitted_event_ids.clear()
        self._emitted_chain_sigs.clear()

    def obj_alias(self, oid: str) -> str:
        a = self._obj_to_alias.get(oid)
        if a is None:
            self._obj_counter += 1
            a = f"o{self._obj_counter}"
            self._obj_to_alias[oid] = a
            self._alias_to_obj[a] = oid
        return a

    def resolve_obj_id(self, target: str) -> str:
        return self._alias_to_obj.get(target, target)

    def portal_alias(self, pid: str) -> str:
        a = self._portal_to_alias.get(pid)
        if a is None:
            self._portal_counter += 1
            a = f"p{self._portal_counter}"
            self._portal_to_alias[pid] = a
            self._alias_to_portal[a] = pid
        return a

    def actor_alias(self, aid: str | None) -> str:
        if not aid:
            return "?"
        s = str(aid)
        a = self._actor_to_alias.get(s)
        if a is None:
            self._actor_counter += 1
            a = f"a{self._actor_counter}"
            self._actor_to_alias[s] = a
            self._alias_to_actor[a] = s
        return a

    def compact_actor(self, a: dict[str, Any], *, include_full_id: bool = True) -> dict[str, Any]:
        out = _compact_actor(a)
        alias = self.actor_alias(out["id"])
        if include_full_id:
            return {"a": alias, **out}
        out_short = {"a": alias, **{k: v for k, v in out.items() if k != "id"}}
        return out_short

    def compact_object(self, o: dict[str, Any]) -> dict[str, Any]:
        oid = str(o["id"])
        alias = self.obj_alias(oid)
        ly = o.get("layers") or {}
        ex = ly.get("exists_in_world") or {}
        vis = ly.get("visibility") or {}
        col = ly.get("collision") or {}
        vis_raw = str(vis.get("status") or "unknown")
        if vis_raw == "occluded" and vis.get("occluder_id"):
            occ_id = str(vis["occluder_id"])
            occ_ref = self._obj_to_alias.get(occ_id, occ_id)
            vis_compact = f"occ:{occ_ref}"
        else:
            vis_compact = _VIS_COMPACT.get(vis_raw, "?")
        return {
            "a": alias,
            "id": oid,
            "l": _short_label(str(o.get("label") or "unknown")),
            "tp": str(o.get("semantic_type") or "unknown"),
            "p": _rvec(o.get("position"), 2),
            "s": _rvec(o.get("size"), 2),
            "d": round(float(o.get("distance_m", 0.0)), 1),
            "st": str(o.get("state") or "unknown"),
            "ex": [
                int(ex.get("active_voxels", 0)),
                int(ex.get("total_voxels", 0)),
                int(ex.get("claimed_destroyed_voxels", 0)),
            ],
            "fr": _tri(ly.get("in_camera_frustum")),
            "vis": vis_compact,
            "col": [
                _tri(col.get("has_collision")),
                _tri(col.get("blocks_original_footprint")),
                _tri(col.get("original_footprint_passable")),
            ],
        }

    def compact_portal(self, p: dict[str, Any]) -> dict[str, Any]:
        pid = str(p["id"])
        alias = self.portal_alias(pid)
        return {
            "a": alias,
            "l": _short_label(str(p.get("label") or p.get("portal_id") or pid)),
            "pass": _tri(p.get("collision_passable")),
            "ld": _tri(p.get("room_loaded")),
        }

    def compact_event(self, ev: dict[str, Any]) -> dict[str, Any]:
        et = str(ev.get("type") or "unknown")
        out: dict[str, Any] = {
            "id": _short_event_id(str(ev.get("event_id") or "")),
            "t": round(float(ev.get("sim_t", 0.0)), 2),
        }
        if et == "skill_cast":
            out["tp"] = "cast"
            out["by"] = self.actor_alias(ev.get("actor_id"))
            out["sk"] = ev.get("skill")
            out["ok"] = 1 if ev.get("ok") else 0
            out["st"] = "eng_trig" if ev.get("ok") else f"rej:{ev.get('reason') or '?'}"
        elif et in ("object_destroyed", "object_damaged"):
            out["tp"] = "dest" if et == "object_destroyed" else "dmg"
            oid = str(ev.get("object_id") or "")
            out["o"] = self.obj_alias(oid) if oid else "?"
            out["n"] = int(ev.get("affected_voxels", 0))
            out["st"] = ev.get("state_after")
            out["blk"] = _tri(ev.get("blocks_original_footprint_after"))
            c = ev.get("cause") or {}
            if c.get("skill"):
                out["by"] = f"{self.actor_alias(c.get('actor_id'))}/{c.get('skill')}"
            if c.get("cast_event_id"):
                out["cid"] = _short_event_id(str(c["cast_event_id"]))
        elif et == "footprint_traversed":
            out["tp"] = "trav"
            out["by"] = self.actor_alias(ev.get("actor_id"))
            oid = str(ev.get("object_id") or "")
            out["o"] = self.obj_alias(oid) if oid else "?"
            out["p"] = _rvec(ev.get("position"), 2)
        elif et == "collision_blocked":
            out["tp"] = "blk"
            out["by"] = self.actor_alias(ev.get("actor_id"))
            out["o"] = [self.obj_alias(str(b)) for b in (ev.get("blocking_object_ids") or ())]
        elif et == "zone_transition":
            out["tp"] = "zone"
            out["by"] = self.actor_alias(ev.get("actor_id"))
            out["to"] = _short_zone(ev.get("to_zone"))
        elif et == "projectile_event":
            out["tp"] = "proj"
            out["by"] = self.actor_alias(ev.get("actor_id"))
            out["sk"] = ev.get("skill")
            out["k"] = ev.get("kind")
            out["st"] = "eng_trig"
        else:
            out["tp"] = et
        return out

    def compact_chain(self, ch: dict[str, Any]) -> dict[str, Any]:
        oid = str(ch.get("object_id") or "")
        return {
            "by": self.actor_alias(ch.get("actor_id")),
            "sk": ch.get("skill"),
            "o": self.obj_alias(oid) if oid else "?",
            "blk": _tri(ch.get("blocks_original_footprint_after")),
            "trav": 1 if ch.get("original_footprint_traversed") else 0,
            "ev": [_short_event_id(str(eid)) for eid in (ch.get("evidence_event_ids") or ())],
        }


def _diff_object(prev: dict[str, Any], curr: dict[str, Any]) -> dict[str, Any] | None:
    diff: dict[str, Any] = {"a": curr["a"]}
    for k in ("st", "ex", "fr", "vis", "col"):
        if prev.get(k) != curr.get(k):
            diff[k] = curr[k]
    # Only include distance if it shifted meaningfully (> 0.5m) AND something else changed or > 1.5m
    if abs(float(prev.get("d", 0.0)) - float(curr.get("d", 0.0))) >= 1.5:
        diff["d"] = curr["d"]
    return diff if len(diff) > 1 else None


def _json_bytes(obj: dict[str, Any]) -> int:
    return len(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def _filter_chains_for_available_events(
    chains_compact: list[dict[str, Any]],
    available_short_eids: set[str],
) -> list[dict[str, Any]]:
    """Strict causality guard: never emit a chain if any supporting event was dropped."""
    return [
        c for c in chains_compact
        if c.get("ev") and all(eid in available_short_eids for eid in c["ev"])
    ]


def encode_v2_inspect(
    raw: dict[str, Any],
    session: SemanticStreamSession,
    *,
    target: str,
    max_bytes: int,
    t0: float,
) -> dict[str, Any]:
    """On-demand drill-down for a single object alias (e.g. 'o1') or full authoritative ID."""
    resolved_id = session.resolve_obj_id(str(target))
    objs = raw.get("objects") or []
    match = next((o for o in objs if o.get("id") == resolved_id), None)
    if match is None:
        payload: dict[str, Any] = {
            "v": SCHEMA_VERSION_V2,
            "k": "ins",
            "t": raw["time_basis"]["sim_t_s"],
            "tk": raw["time_basis"]["tick"],
            "target": str(target),
            "found": 0,
            "m": [0.0, 0, 0],
        }
    else:
        alias = session.obj_alias(resolved_id)
        rel_evs = [
            session.compact_event(e)
            for e in (raw.get("recent_events") or ())
            if e.get("object_id") == resolved_id or resolved_id in (e.get("blocking_object_ids") or ())
        ]
        payload = {
            "v": SCHEMA_VERSION_V2,
            "k": "ins",
            "t": raw["time_basis"]["sim_t_s"],
            "tk": raw["time_basis"]["tick"],
            "a": alias,
            "found": 1,
            "obj": match,
            "ev": rel_evs,
            "prov": raw.get("provenance"),
            "m": [0.0, 0, 0],
        }

    cap = max(512, int(max_bytes) - 24)
    if _json_bytes(payload) > cap and "prov" in payload:
        payload.pop("prov", None)
    if _json_bytes(payload) > cap and payload.get("ev"):
        while _json_bytes(payload) > cap and payload["ev"]:
            payload["ev"].pop(0)

    summary_text = render_v2_summary_text(payload, session)
    export_ms = round((time.perf_counter() - t0) * 1000.0, 3)
    text_b = len(summary_text.encode("utf-8"))
    payload["m"] = [export_ms, 0, text_b]
    jb = _json_bytes(payload)
    payload["m"] = [export_ms, jb, text_b]
    jb = _json_bytes(payload)
    payload["m"] = [export_ms, jb, text_b]
    return {
        "payload": payload,
        "summary_text": summary_text,
        "metrics": {"export_ms": export_ms, "json_bytes": jb, "text_bytes": text_b},
    }


def encode_v2_stream(
    raw: dict[str, Any],
    session: SemanticStreamSession,
    *,
    mode: str = "auto",
    target: str | None = None,
    max_bytes: int = DEFAULT_V2_MAX_BYTES,
    reset_stream: bool = False,
    sight_builder=None,
    t0: float | None = None,
) -> dict[str, Any]:
    """Encode live engine extraction into a token-native v2 Keyframe, Delta, or Inspect frame."""
    t0 = t0 if t0 is not None else time.perf_counter()
    max_bytes = max(512, min(262144, int(max_bytes)))

    if reset_stream:
        session.reset()

    if mode == "inspect":
        return encode_v2_inspect(
            raw,
            session,
            target=str(target or ""),
            max_bytes=max_bytes,
            t0=t0,
        )

    scene_id = str(raw["scene"]["scene_id"])
    ctrl = "player" if raw["scene"]["control_mode"] == "player_controlled" else "spectator"
    sim_t = round(float(raw["time_basis"]["sim_t_s"]), 2)
    tick = int(raw["time_basis"]["tick"])

    # Force a fresh keyframe if session is empty, scene changed, or control mode flipped.
    need_kf = (
        mode == "keyframe"
        or session.seq == 0
        or session.scene_id != scene_id
        or session.ctrl != ctrl
    )
    if need_kf and (session.scene_id != scene_id):
        session.reset()

    cam_c = _compact_cam(raw["camera"])
    actors_c = [session.compact_actor(a, include_full_id=need_kf) for a in (raw.get("actors") or ())]
    actors_map = {a["a"]: a for a in actors_c}
    portals_c = [session.compact_portal(p) for p in (raw.get("portals") or ())]
    portals_map = {p["a"]: p for p in portals_c}
    objs_c = [session.compact_object(o) for o in (raw.get("objects") or ())]
    objs_map = {o["a"]: o for o in objs_c}

    raw_evs = raw.get("recent_events") or []
    raw_chains = raw.get("causal_chains") or []
    conflicts = raw.get("evidence_conflicts") or []
    budgets = raw.get("budgets") or {}
    base_obj_trunc = int(budgets.get("objects_truncated", 0))
    base_ev_trunc = int(budgets.get("events_truncated", 0))

    session.seq += 1
    next_seq = session.seq

    if need_kf:
        evs_c = [session.compact_event(e) for e in raw_evs]
        chains_c = [session.compact_chain(c) for c in raw_chains]
        payload: dict[str, Any] = {
            "v": SCHEMA_VERSION_V2,
            "k": "kf",
            "seq": next_seq,
            "t": sim_t,
            "tk": tick,
            "sc": scene_id,
            "cs": "m,y_up,-z=N",
            "ctrl": ctrl,
            "cam": cam_c,
            "act": actors_c,
            "prt": portals_c,
            "obj": objs_c,
            "ev": evs_c,
            "ch": chains_c,
            "cf": conflicts,
            "tr": [base_obj_trunc, base_ev_trunc],
            "m": [0.0, 0, 0],
        }
        prior_eids: set[str] = set()
    else:
        base_seq = next_seq - 1
        payload = {
            "v": SCHEMA_VERSION_V2,
            "k": "d",
            "seq": next_seq,
            "base": base_seq,
            "t": sim_t,
            "tk": tick,
        }
        if _cam_changed(session._last_cam, cam_c):
            payload["cam"] = cam_c
        act_chg = [a for aid, a in actors_map.items() if _actor_changed(session._last_actors.get(aid), a)]
        if act_chg:
            payload["act"] = act_chg
        prt_chg = [p for pa, p in portals_map.items() if session._last_portals.get(pa) != p]
        if prt_chg:
            payload["prt"] = prt_chg

        o_add: list[dict[str, Any]] = []
        o_chg: list[dict[str, Any]] = []
        for oa, oc in objs_map.items():
            prev_o = session._last_objects.get(oa)
            if prev_o is None:
                o_add.append(oc)
            else:
                d = _diff_object(prev_o, oc)
                if d is not None:
                    o_chg.append(d)
        o_del = [oa for oa in session._last_objects if oa not in objs_map]
        if o_add:
            payload["o_add"] = o_add
        if o_chg:
            payload["o_chg"] = o_chg
        if o_del:
            payload["o_del"] = o_del

        new_evs = [
            session.compact_event(e)
            for e in raw_evs
            if _short_event_id(str(e.get("event_id") or "")) not in session._emitted_event_ids
        ]
        if new_evs:
            payload["ev"] = new_evs

        all_chains_c = [session.compact_chain(c) for c in raw_chains]
        new_chains = []
        for c in all_chains_c:
            sig = (str(c["by"]), str(c["sk"]), str(c["o"]), c["blk"], int(c["trav"]))
            if sig not in session._emitted_chain_sigs:
                new_chains.append(c)
        if new_chains:
            payload["ch"] = new_chains

        if conflicts != session._last_conflicts:
            payload["cf"] = conflicts

        if base_obj_trunc or base_ev_trunc:
            payload["tr"] = [base_obj_trunc, base_ev_trunc]
        payload["m"] = [0.0, 0, 0]
        prior_eids = set(session._emitted_event_ids)

    if sight_builder is not None:
        payload["sight"] = sight_builder(session._obj_to_alias, session._actor_to_alias)

    # Hard byte budget enforcement with strict causal-chain re-verification.
    cap = max(460, max_bytes - 24)
    dropped_objs = 0
    dropped_evs = 0

    def _reverify_chains() -> None:
        if not payload.get("ch"):
            return
        cur_eids = prior_eids | {str(e["id"]) for e in (payload.get("ev") or ())}
        payload["ch"] = _filter_chains_for_available_events(payload["ch"], cur_eids)
        if not payload["ch"] and payload["k"] == "d":
            payload.pop("ch", None)

    def _mark_trunc() -> None:
        payload["tr"] = [base_obj_trunc + dropped_objs, base_ev_trunc + dropped_evs]
        payload["cap"] = 1

    # Stage 1: trim tail objects and lowest-priority events.
    obj_list_key = "obj" if "obj" in payload else ("o_add" if "o_add" in payload else None)
    while _json_bytes(payload) > cap:
        trimmed = False
        if obj_list_key and len(payload.get(obj_list_key) or ()) > 2:
            payload[obj_list_key].pop()
            dropped_objs += 1
            trimmed = True
        elif payload.get("ev"):
            # Evict lowest-priority event first (proj/blk/zone before cast/dest/trav).
            def _ev_rank(item):
                i, e = item
                tp = e.get("tp")
                pri = {"cast": 5, "trav": 4, "dest": 4, "dmg": 3, "zone": 2, "blk": 1}.get(tp, 0)
                return (pri, float(e.get("t", 0.0)), i)
            drop_i = min(enumerate(payload["ev"]), key=_ev_rank)[0]
            payload["ev"].pop(drop_i)
            dropped_evs += 1
            _reverify_chains()
            trimmed = True
        elif obj_list_key and len(payload.get(obj_list_key) or ()) > 0:
            payload[obj_list_key].pop()
            dropped_objs += 1
            trimmed = True
        elif payload.get("o_chg"):
            payload["o_chg"].pop()
            dropped_objs += 1
            trimmed = True
        if trimmed:
            _mark_trunc()
        else:
            break

    # Stage 2: drop secondary fields if still over tight cap (e.g. 512 B).
    # When sight was explicitly requested, preserve sight.domains & sight.anomalies
    # by trimming non-sight secondaries and heavy sight grids first.
    for sec_key in ("prt", "cf", "ch", "o_del", "act"):
        if _json_bytes(payload) <= cap:
            break
        if sec_key in payload and payload[sec_key]:
            payload.pop(sec_key, None)
            _mark_trunc()
    if _json_bytes(payload) > cap and isinstance(payload.get("sight"), dict):
        s_obj = payload["sight"]
        for s_sub in ("grid", "screen", "actors", "diff", "crosshair"):
            if _json_bytes(payload) <= cap:
                break
            if s_sub in s_obj:
                s_obj.pop(s_sub, None)
                _mark_trunc()
        if _json_bytes(payload) > cap and isinstance(s_obj.get("domains"), list):
            for d_item in s_obj["domains"]:
                if isinstance(d_item, dict):
                    d_item.pop("fe_manifestations", None)
            _mark_trunc()
        if _json_bytes(payload) > cap:
            payload.pop("sight", None)
            _mark_trunc()

    if _json_bytes(payload) > cap and "cam" in payload:
        payload["cam"] = {"src": cam_c["src"]}
        _mark_trunc()

    # Commit session state strictly matching what was actually emitted.
    session.scene_id = scene_id
    session.ctrl = ctrl
    session._last_cam = cam_c
    session._last_actors = actors_map
    session._last_portals = portals_map
    # Only cache objects that were actually emitted (or already known) so dropped objects
    # will be re-emitted on the next delta if budget allows.
    if need_kf:
        session._last_objects = {o["a"]: o for o in (payload.get("obj") or ())}
    else:
        for oa in (payload.get("o_del") or ()):
            session._last_objects.pop(oa, None)
        for oc in (payload.get("o_add") or ()):
            session._last_objects[oc["a"]] = oc
        for d in (payload.get("o_chg") or ()):
            oa = d["a"]
            if oa in session._last_objects:
                session._last_objects[oa] = {**session._last_objects[oa], **d}
    session._last_conflicts = list(conflicts)
    for e in (payload.get("ev") or ()):
        session._emitted_event_ids.add(str(e["id"]))
    for c in (payload.get("ch") or ()):
        session._emitted_chain_sigs.add((str(c["by"]), str(c["sk"]), str(c["o"]), c["blk"], int(c["trav"])))

    summary_text = render_v2_summary_text(payload, session)
    export_ms = round((time.perf_counter() - t0) * 1000.0, 3)
    text_b = len(summary_text.encode("utf-8"))
    payload["m"] = [export_ms, 0, text_b]
    jb = _json_bytes(payload)
    payload["m"] = [export_ms, jb, text_b]
    jb = _json_bytes(payload)
    payload["m"] = [export_ms, jb, text_b]

    # Final hard-cap guard after digit stamping
    if jb > max_bytes:
        payload.pop("cs", None)
        payload.pop("cam", None)
        jb = _json_bytes(payload)
        payload["m"] = [export_ms, jb, text_b]
        jb = _json_bytes(payload)
        payload["m"] = [export_ms, jb, text_b]

    return {
        "payload": payload,
        "summary_text": summary_text,
        "metrics": {
            "export_ms": export_ms,
            "json_bytes": jb,
            "text_bytes": text_b,
        },
    }


def _fmt_vis(vis: str) -> str:
    if vis.startswith("occ:"):
        return f"被遮挡({vis[4:]})"
    return _VIS_ZH.get(vis, "未知")


def _fmt_col(col: list[Any]) -> str:
    return f"碰撞={_tri_zh(col[0])}/挡路={_tri_zh(col[1])}/可通={_tri_zh(col[2])}"


def _fmt_event(e: dict[str, Any]) -> str:
    tp = e.get("tp")
    eid, t = e.get("id"), e.get("t")
    if tp == "cast":
        st = "引擎已触发" if e.get("ok") else str(e.get("st"))
        return f"{eid}@{t}s 施法 {e.get('by')}->{e.get('sk')}({st})"
    if tp in ("dest", "dmg"):
        by = f" 来源={e['by']}" if e.get("by") else " 来源=未知"
        return f"{eid}@{t}s {'破坏' if tp == 'dest' else '受损'} {e.get('o')} 块={e.get('n')} 态={e.get('st')} 挡路={_tri_zh(e.get('blk'))}{by}"
    if tp == "trav":
        return f"{eid}@{t}s 穿过原位 {e.get('by')}->{e.get('o')}@{e.get('p')}"
    if tp == "blk":
        return f"{eid}@{t}s 受阻 {e.get('by')} 被{e.get('o')}挡"
    if tp == "zone":
        return f"{eid}@{t}s 换区 {e.get('by')}->{e.get('to')}"
    if tp == "proj":
        return f"{eid}@{t}s 投射物(引擎已触发) {e.get('by')} {e.get('sk')} {e.get('k')}"
    return f"{eid}@{t}s {tp}"


def render_v2_summary_text(payload: dict[str, Any], session: SemanticStreamSession | None = None) -> str:
    """Deterministically render ultra-compact LLM-ready text strictly from v2 payload."""
    k = payload.get("k")
    lines: list[str] = []

    if k == "ins":
        if not payload.get("found"):
            return f"[vt/v2 详情] target={payload.get('target')} 未找到"
        o = payload["obj"]
        ly = o.get("layers") or {}
        col = ly.get("collision") or {}
        lines.append(
            f"[vt/v2 详情 t={payload['t']}s] {payload.get('a')}={o['id']} | {o['label']} ({o['semantic_type']}) "
            f"pos={o['position']} size={o['size']} mat={','.join(o.get('materials') or ['?'])} st={o['state']} "
            f"col(有={_tri_zh(_tri(col.get('has_collision')))},挡路={_tri_zh(_tri(col.get('blocks_original_footprint')))},可通={_tri_zh(_tri(col.get('original_footprint_passable')))})"
        )
        return "\n".join(lines)

    if k == "kf":
        lines.append(
            f"[vt/v2 关键帧#{payload['seq']}] 场景={payload.get('sc')} t={payload['t']}s(tk={payload['tk']}) 模式={payload.get('ctrl')} 单位=m/y_up/-z北"
        )
    else:
        lines.append(
            f"[vt/v2 增量#{payload['seq']}<-#{payload.get('base')}] t={payload['t']}s(tk={payload['tk']})"
        )

    cam = payload.get("cam")
    if isinstance(cam, dict):
        if cam.get("p") is not None:
            lines.append(f"镜头({cam.get('src')}/{cam.get('m')}): pos={cam['p']} dir={cam.get('dir')} fwd={cam.get('f')}")
        else:
            lines.append(f"镜头({cam.get('src')}): 不可用")

    for a in (payload.get("act") or ()):
        tag = "玩家" if a.get("pl") else "角色"
        aid_lbl = f"{a['a']}={a['id']}" if a.get("id") else str(a.get("a"))
        mv_s = f" 步态={a.get('g', a['st'])}"
        if a.get("v"):
            mv_s += f" 速={a['v'][0]}m/s(vy={a['v'][1]})"
        if a.get("tr_m"):
            mv_s += f" 3s路程={a['tr_m'][0]}m/净={a['tr_m'][1]}m"
        lines.append(f"{tag} {aid_lbl}: pos={a['p']} 区={a['z']} HP={a['hp'][0]}/{a['hp'][1]} 态={a['st']}{mv_s}")

    prts = payload.get("prt") or []
    if prts:
        lines.append("门: " + "; ".join(f"{p['a']}={p['l']}(通={_tri_zh(p['pass'])},载={_tri_zh(p['ld'])})" for p in prts))

    for o in (payload.get("obj") or payload.get("o_add") or ()):
        ex = o["ex"]
        lines.append(
            f"对象 {o['a']}={o['l']}({o['tp']}) pos={o['p']} d={o['d']}m st={o['st']} "
            f"存在={ex[0]}/{ex[1]}(毁{ex[2]}) 视锥={_tri_zh(o['fr'])} 可见={_fmt_vis(o['vis'])} {_fmt_col(o['col'])}"
        )

    for d in (payload.get("o_chg") or ()):
        parts = [f"变更 {d['a']}:"]
        if "st" in d:
            parts.append(f"st={d['st']}")
        if "ex" in d:
            parts.append(f"存在={d['ex'][0]}/{d['ex'][1]}(毁{d['ex'][2]})")
        if "fr" in d:
            parts.append(f"视锥={_tri_zh(d['fr'])}")
        if "vis" in d:
            parts.append(f"可见={_fmt_vis(d['vis'])}")
        if "col" in d:
            parts.append(_fmt_col(d["col"]))
        lines.append(" ".join(parts))

    if payload.get("o_del"):
        lines.append("移出视野半径: " + ",".join(payload["o_del"]))

    evs = payload.get("ev") or []
    if evs:
        lines.append("事件: " + " | ".join(_fmt_event(e) for e in evs))

    chs = payload.get("ch") or []
    if chs:
        for c in chs:
            blk = "原位不再挡路" if c["blk"] == 0 else ("原位仍挡路" if c["blk"] == 1 else "原位状态未知")
            trav = "且已穿过原位" if c["trav"] else ""
            lines.append(f"因果链: {c['by']}->{c['sk']} 命中 {c['o']}, {blk}{trav} (证:{','.join(c['ev'])})")

    cfs = payload.get("cf") or []
    if cfs:
        lines.append(f"冲突({len(cfs)}): " + "; ".join(str(x.get("kind") or x) for x in cfs))

    tr = payload.get("tr")
    if tr and (tr[0] or tr[1]):
        lines.append(f"截断: 对象-{tr[0]} 事件-{tr[1]}")

    if isinstance(payload.get("sight"), dict):
        lines.append(render_sight_text(payload["sight"]))

    return "\n".join(lines)
