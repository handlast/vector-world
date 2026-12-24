"""VW-139 independent QA: old arena ASGI WebSocket, not TW runtime or browser."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import re
import subprocess
import time
import unittest
from unittest.mock import patch

BASE_TREE = "c48919d077fb105c1a66d04117cf2bf931b6e321"
ROOT = Path(__file__).resolve().parents[1]
QA = (
    "engine/test_vw139_city_live_skill_contact.py",
    "engine/test_vw139_ws_authority.py",
    "docs/VW-139-evidence.json",
    "docs/VW-139-report.md",
    "docs/VW-139-independent-WS.md",
)
SCENE = "shibuya_crossing"
GOJO, SUKUNA = "gojo_satoru", "ryomen_sukuna"
INPUT_SEQ = 139
DT = .08


def verify_source(root: Path) -> bool:
    def git(*args):
        return subprocess.run(
            ("git", *args), cwd=root, capture_output=True, check=False, timeout=30,
        )

    if git("cat-file", "-e", f"{BASE_TREE}^{{tree}}").returncode:
        return False
    exclusions = tuple(f":(exclude,top){p}" for p in QA)
    pathspec = (".", *exclusions)
    if git("diff", "--no-ext-diff", "--no-textconv", "--quiet", BASE_TREE, "--", *pathspec).returncode:
        return False
    if git("diff", "--cached", "--no-ext-diff", "--no-textconv", "--quiet", BASE_TREE, "--", *pathspec).returncode:
        return False
    extras = git("ls-files", "--others", "--exclude-standard", "-z")
    return extras.returncode == 0 and all(
        not p or p.decode("utf-8", errors="replace") in QA for p in extras.stdout.split(b"\0")
    )


def valid_receipt(e):
    """Deliberately scoped to Red and Furnace receipts, not all event kinds."""
    if not isinstance(e, dict) or type(e.get("seq")) is not int or e["seq"] <= 0:
        return False
    if not isinstance(e.get("id"), str) or not re.fullmatch(r"proj-[1-9]\d*", e["id"]):
        return False
    owner = e.get("owner_id")
    if not isinstance(owner, str) or not owner.strip():
        return False
    kind, target = e.get("kind"), e.get("target_kind")
    if not isinstance(kind, str) or not isinstance(target, str):
        return False
    allowed = {
        ("reversal_red", "red_impact"): ("actor", "terrain"),
        ("reversal_red", "red_pierce"): ("terrain",),
        ("reversal_red", "red_expire"): ("lifetime",),
        ("fuga_flame", "fuga_impact"): ("actor", "terrain"),
    }
    skill = e.get("skill")
    if not isinstance(skill, str) or target not in allowed.get((skill, kind), ()):
        return False
    if target == "actor":
        actor = e.get("target_id")
        if not isinstance(actor, str) or not actor.strip() or actor == owner:
            return False
    elif "target_id" in e:
        return False
    point = e.get("point")
    return isinstance(point, (tuple, list)) and len(point) == 3 and all(
        type(v) in (int, float) and abs(v) <= 1e7 and math.isfinite(v) for v in point
    )


def result_code(report):
    # Only verified live city + all required evidence may return PASS. This
    # baseline intentionally cannot provide a candidate or browser proof.
    if not report.get("source_verified") or report.get("failures"):
        return 1
    if report.get("city_runtime") != "PASS" or report.get("browser") != "PASS":
        return 2
    return 0


def _require(condition, message):
    if not condition:
        raise AssertionError(message)


def capture_case(case):
    from fastapi.testclient import TestClient
    import web_bridge

    start = time.perf_counter()
    bridge_cls = web_bridge.ArenaBridge
    caster_preset, slot, skill, x, tx, z, pitch = case
    witness = {}

    class ClockedFixture(bridge_cls):
        def advance(self, dt):
            # player_control grants only one human slot. Suppress the target's
            # autonomous chase/counter as a QA fixture, not via projectile state.
            a = self.fixture_target
            a._player_controlled = True
            a._last_player_input_at = self.game.elapsed
            return super().advance(DT)

    def initial_fixture(*args, **kwargs):
        b = ClockedFixture(*args, **kwargs)
        _require(b.scene_id == SCENE, "unexpected scene")
        g = b._duelist(GOJO)
        s = b._duelist(SUKUNA)
        caster, target = (g, s) if caster_preset == GOJO else (s, g)
        collision = b.game.collision
        for a, ax in ((caster, x), (target, tx)):
            a.anchor = (ax, z)
            a.base_y = float(collision.ground_height(ax, z))
            a.ai_cooldown = 900.0
            a._player_controlled = True
            a._last_player_input_at = b.game.elapsed
            a._vector_loadout = None  # native, not player-custom loadout
        b.fixture_target = target
        body_checks = {
            a.preset: all(not collision.blocked_3d(ax + dx, a.base_y + y, z + dz)
                          for dx, dz in ((0., 0.), (.30, 0.), (-.30, 0.), (0., .30), (0., -.30))
                          for y in (.35, .85, 1.35, 1.75))
            for a, ax in ((caster, x), (target, tx))
        }
        samples = [x + (tx - x) * i / 256. for i in range(1, 256)]
        blocked_samples = [sample for sample in samples if collision.blocked_3d(sample, 2.25, z)]
        witness.update(
            clear_stance_samples=body_checks,
            line_sample_height=2.25,
            solid_line_x_start=min(blocked_samples, default=None),
            solid_line_x_end=max(blocked_samples, default=None),
        )
        return b

    # TestClient drives the actual ASGI /ws handler (no network or browser).
    # Static/HTTP 200 is recorded separately and never promotes live-city status.
    with patch.object(web_bridge, "ArenaBridge", side_effect=initial_fixture), TestClient(web_bridge.app) as client:
        with client.websocket_connect(f"/ws?vector=1&scene={SCENE}&combatReadout=1") as ws:
            vec_packets = 0

            def receive():
                nonlocal vec_packets
                for _ in range(12):
                    msg = ws.receive()
                    if msg.get("bytes") is not None:
                        _require(msg["bytes"][:4] == b"VEC1", "unexpected binary transport format")
                        vec_packets += 1
                        continue
                    if msg.get("text"):
                        return json.loads(msg["text"])
                raise AssertionError("no bounded JSON state/ACK")

            first = receive()
            by_preset = {a["preset"]: a for a in first["actors"]}
            caster, target = by_preset[caster_preset], by_preset[SUKUNA if caster_preset == GOJO else GOJO]
            owner, target_id = caster["id"], target["id"]
            ws.send_json({
                "type": "player_control", "active": True, "actor_id": owner,
                "skill_key": slot, "view": "first_person", "yaw": -math.pi / 2,
                "pitch": pitch, "input_seq": INPUT_SEQ,
            })
            ack = None
            shots = {}
            receipts = {}
            hp_path = []
            target_xz_path = []
            saw_terminal = False
            for _ in range(110):
                frame = receive()
                _require(frame.get("type") != "error", "command returned a transport error")
                if frame.get("type") == "ack":
                    _require(ack is None and frame.get("input_seq") == INPUT_SEQ
                             and frame.get("actor") == owner and frame.get("skill") == skill
                             and frame.get("ok") is True, f"incompatible ACK: {frame}")
                    ack = frame
                    continue
                if ack is None:
                    continue
                tick = frame["tick"]
                sim = frame["world_time"]
                _require(frame["scene_id"] == SCENE and tick > ack["tick"] and sim > first["world_time"],
                         "stale or wrong-scene post-ACK snapshot")
                if hp_path:
                    _require(tick > hp_path[-1][0] and sim > hp_path[-1][1],
                             "post-ACK tick did not advance")
                after = next(row for row in frame["actors"] if row["id"] == target_id)
                hp_path.append([tick, sim, after["hp"]])
                target_xz_path.append((tick, after["pos"][::2]))
                current = [p for p in frame["projectiles"] if p["owner_id"] == owner and p["skill"] == skill]
                for p in current:
                    shots.setdefault(p["id"], []).append([tick, sim, p["pos"], p["velocity"]])
                for e in frame["projectile_events"]:
                    if e.get("owner_id") != owner or e.get("skill") != skill:
                        continue
                    _require(valid_receipt(e), "invalid projectile event")
                    if e["seq"] not in receipts:
                        receipts[e["seq"]] = [tick, sim, e]
                    else:
                        _require(e == receipts[e["seq"]][2], "one sequence refers to two receipts")
                saw_terminal = any(e[2]["kind"] in ("red_impact", "red_expire", "fuga_impact")
                                   for e in receipts.values())
                if shots and not current and saw_terminal:
                    # Observe extra packets after termination to catch replay.
                    if tick >= max(e[0] for e in receipts.values()) + 4:
                        break
            _require(ack is not None and len(shots) == 1 and vec_packets > 0 and saw_terminal,
                     "missing ACK, launch, actual VEC1 packet, or terminal; no silent PASS")
            shot_id, trace = next(iter(shots.items()))
            _require(all(row[2]["id"] == shot_id and row[0] > trace[0][0] for row in receipts.values()),
                     "receipt not causally tied to the observed projectile")
            hit_tick = min((row[0] for row in receipts.values() if row[2]["target_kind"] == "actor"), default=999999)
            pre_contact_drift = max((math.dist(target["pos"][::2], pos)
                                     for tick, pos in target_xz_path if tick < hit_tick), default=0.)
            _require(pre_contact_drift < .02, "opponent moved before first actor impact in controlled fixture")
            return {
                "scope": "old_scene_ASGI_WebSocket_fixed_step_stationary_target",
                "ack": ack,
                "initial": {"caster": caster, "target": target},
                "witness": witness,
                "accepted_distinct_receipts": list(receipts.values()),
                "observed_projectile_history": trace,
                "target_hp_history": hp_path,
                "target_pre_contact_xz_drift_m": pre_contact_drift,
                "target_hp_delta": target["hp"] - hp_path[-1][2],
                "vec1_packet_count": vec_packets,
                "elapsed_ms": round((time.perf_counter() - start) * 1000, 3),
                "timing_unit": "ms",
                "scripted_dt_s": DT,
            }


CASE = {
    "red_actor": (GOJO, "2", "reversal_red", -7., 7., -4., math.atan2(-.32, 14.)),
    "red_sky": (GOJO, "2", "reversal_red", -7., 7., -4., .55),
    "red_breach": (GOJO, "2", "reversal_red", 32.5, 46.4, 24., 0.),
    "fuga_shield": (SUKUNA, "3", "fuga_flame", 32.5, 46.4, 24., 0.),
}


def check_case(name, evidence):
    ticks = evidence["accepted_distinct_receipts"]
    events = [row[2] for row in ticks]
    hp_loss = evidence["target_hp_delta"]
    target = evidence["initial"]["target"]
    witness = evidence["witness"]
    _require(all(witness["clear_stance_samples"].values()), "fixture initially places a body in a solid")
    actor = [e for e in events if e["target_kind"] == "actor"]
    _require(len(actor) <= 1 and all(e["target_id"] == target["id"] for e in actor),
             "duplicate or different-target actor receipt")
    _require((hp_loss > 0) == bool(actor), "HP and actor receipt disagree")
    points = [target["hp"], *(r[2] for r in evidence["target_hp_history"])]
    _require(sum(b < a for a, b in zip(points, points[1:])) == len(actor),
             "HP dropped on multiple ticks for one contact")
    if name == "red_actor":
        _require(len(events) == 1 and len(actor) == 1 and hp_loss > 0
                 and abs(actor[0]["point"][0] - target["pos"][0]) < 2.5,
                 "unblocked actor impact is missing, duplicated, or remote")
    elif name == "red_sky":
        _require(hp_loss == 0 and len(events) == 1 and events[0]["kind"] == "red_expire"
                 and events[0]["point"][1] > 20.0, "sky shot didn't expire harmlessly")
    else:
        wall_x = witness["solid_line_x_start"]
        _require(wall_x is not None and CASE[name][3] < wall_x < target["pos"][0],
                 "no original wall between clear stances")
        _require(events and events[0]["target_kind"] == "terrain"
                 and abs(events[0]["point"][0] - wall_x) < .6, "missing independently located wall contact")
        if name == "red_breach":
            _require(events[0]["kind"] == "red_pierce"
                     and events[0].get("breach", {}).get("total", 0) > 0
                     and any(p[2][0] > wall_x + 1.0 for p in evidence["observed_projectile_history"]),
                     "ordinary Red breached fixture cannot be called wall-stopped")
        else:
            _require(len(events) == 1 and events[0]["kind"] == "fuga_impact" and hp_loss == 0,
                     "Furnace victim behind pre-cast cover was not shielded")


def run():
    verified = verify_source(ROOT)
    report = {"baseline_tree_expected": BASE_TREE, "source_verified": verified,
              "city_runtime": "WAIT_INPUT", "browser": "UNTESTED", "release_pass": False,
              "cases": {}, "failures": [], "timing_unit": "ms"}
    if not verified:
        report["failures"].append("source_tree_mismatch_or_extra_files")
        return report
    from fastapi.testclient import TestClient
    import web_bridge

    with TestClient(web_bridge.app) as client:
        hub, lab, city = (client.get(p) for p in ("/playtest", "/playtest/lab", "/tw-buildings/city/"))
    report["http"] = {"hub": hub.status_code, "lab": lab.status_code, "city_preview": city.status_code}
    if tuple(report["http"].values()) != (200, 200, 200) or 'id="match"' not in hub.text:
        report["failures"].append("known_preview_or_playtest_HTTP_missing")
    for name, case in CASE.items():
        try:
            evidence = capture_case(case)
            report["cases"][name] = evidence
            check_case(name, evidence)
            evidence["status"] = "PASS_OLD_SCENE_ONLY"
        except Exception as exc:
            report["failures"].append(f"{name}: {exc}")
    return report


class IndependentOracleTests(unittest.TestCase):
    def test_receipt_forgeries_rejected(self):
        good = dict(id="proj-1", seq=1, owner_id="gojo", skill="reversal_red",
                    kind="red_impact", point=[5., 2., 0.], target_kind="actor", target_id="sukuna")
        self.assertTrue(valid_receipt(good))
        mutations = {
            "missing_or_forged_owner": {"owner_id": {"owner": "gojo"}},
            "numeric_kind": {"kind": 5},
            "arbitrary_kind": {"kind": "unverified_playable"},
            "null_actor": {"target_id": None},
            "own_actor": {"target_id": "gojo"},
            "bool_coordinate": {"point": [True, 2., 0.]},
            "infinite_coordinate": {"point": [float("inf"), 2., 0.]},
            "huge_integer_coordinate": {"point": [10**500, 2., 0.]},
            "false_sequence": {"seq": True},
            "unknown_ship_id": {"id": "synthetic"},
            "wrong_skill": {"skill": "dismantle"},
            "target_kind_mismatch": {"target_kind": "terrain"},
        }
        for name, mutation in mutations.items():
            with self.subTest(name=name):
                self.assertFalse(valid_receipt({**good, **mutation}))

    def test_gate_rejects_unverified_false_pass(self):
        good = dict(source_verified=True, failures=[], city_runtime="WAIT_INPUT", browser="UNTESTED")
        self.assertEqual(result_code(good), 2)
        self.assertEqual(result_code({**good, "source_verified": False}), 1)
        self.assertEqual(result_code({**good, "failures": ["mismatch"]}), 1)
        self.assertEqual(result_code({**good, "city_runtime": "PASS"}), 2)
        self.assertEqual(result_code({**good, "browser": "PASS"}), 2)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--emit-json", type=Path)
    args = p.parse_args()
    report = run()
    s = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False)
    if args.emit_json:
        args.emit_json.write_text(s + "\n", encoding="utf-8")
    print(s)
    return result_code(report)


if __name__ == "__main__":
    raise SystemExit(main())
