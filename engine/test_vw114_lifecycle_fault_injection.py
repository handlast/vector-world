"""VW-114 single-variable fault-injection & lifecycle diagnostic tests.

IMPORTANT EVIDENCE BOUNDARY:
- These tests substitute only the ASGI WebSocket transport layer; ArenaBridge,
  tick loop, VEC1 serialization, and command handling run the real production
  entry point (`web_bridge.websocket_endpoint`).
- Every injected anomaly below is a controlled mechanism fault-injection test,
  NOT a reproduction of the player's real Windows browser freeze.
"""
from __future__ import annotations

import asyncio
from collections import deque
import struct
import time
import unittest
from unittest import mock

from starlette.websockets import WebSocketDisconnect

import web_bridge


class _ScriptedSocket:
    def __init__(self, scene: str, commands: list[dict | None], *, diag: bool = True, disconnect_after: bool = True):
        self.query_params = {
            "scene": scene,
            "vector": "1",
            "materials": "1024",
            "surfaceDelta": "1",
            "diag": "1" if diag else "0",
        }
        self.inputs = deque(commands)
        self.sent: list[dict | bytes] = []
        self._disconnect_after = disconnect_after

    async def accept(self):
        pass

    async def receive_json(self):
        if not self.inputs:
            raise WebSocketDisconnect(code=1006)
        return self.inputs.popleft()

    async def send_json(self, message):
        self.sent.append(message)

    async def send_bytes(self, message):
        self.sent.append(message)


def _find_acks(sent: list[dict | bytes], cmd: str) -> list[dict]:
    return [m for m in sent if isinstance(m, dict) and m.get("type") == "ack" and m.get("command") == cmd]


def _find_states(sent: list[dict | bytes]) -> list[dict]:
    return [m for m in sent if isinstance(m, dict) and "actors" in m]


class VW114LifecycleFaultInjectionTest(unittest.TestCase):
    def test_01_diag_capacity_and_single_variable_tick_stall_keeps_round(self):
        """Inject a single 65ms advance delay; round stays 1, tick advances, stall & events are captured."""
        ws = _ScriptedSocket(
            "shibuya_ward_2025",
            [None, None, None, {"type": "diag_dump", "input_seq": 10}, None],
        )
        orig_advance = web_bridge.ArenaBridge.advance
        injected = {"done": False}

        def delayed_advance(self_bridge, dt):
            if not injected["done"] and self_bridge.tick >= 1:
                injected["done"] = True
                time.sleep(0.065)
            return orig_advance(self_bridge, dt)

        with mock.patch.object(web_bridge.ArenaBridge, "advance", delayed_advance):
            asyncio.run(web_bridge.websocket_endpoint(ws))

        self.assertTrue(injected["done"])
        dumps = _find_acks(ws.sent, "diag_dump")
        self.assertEqual(len(dumps), 1)
        diag = dumps[0]["diag"]
        self.assertEqual(diag["meta"]["tick_capacity"], 1800)
        self.assertEqual(diag["meta"]["event_capacity"], 240)
        self.assertEqual(diag["meta"]["scene_id"], "shibuya_ward_2025")
        self.assertEqual(diag["meta"]["round"], 1)
        self.assertGreaterEqual(diag["total_stalls"], 1)
        event_kinds = [e["kind"] for e in diag["events"]]
        self.assertIn("ws_open", event_kinds)
        self.assertNotIn("round_change", event_kinds)
        ticks = [t["tick"] for t in diag["ticks"]]
        self.assertEqual(ticks, sorted(ticks))
        self.assertTrue(all(t["round"] == 1 for t in diag["ticks"]))

    def test_02_resync_vectors_preserves_bridge_round_and_tick_on_two_scenes(self):
        """Auto resync_vectors must never recreate ArenaBridge or reset round/tick."""
        for scene in ("shibuya_ward_2025", "shibuya_scramble"):
            with self.subTest(scene=scene):
                created = []
                orig_init = web_bridge.ArenaBridge.__init__

                def track_init(self_bridge, *args, **kwargs):
                    created.append(self_bridge)
                    return orig_init(self_bridge, *args, **kwargs)

                ws = _ScriptedSocket(
                    scene,
                    [None, None, {"type": "resync_vectors", "input_seq": 51}, None, {"type": "diag_dump"}],
                )
                with mock.patch.object(web_bridge.ArenaBridge, "__init__", track_init):
                    asyncio.run(web_bridge.websocket_endpoint(ws))

                self.assertEqual(len(created), 1, "resync_vectors must never reconstruct ArenaBridge")
                resync_acks = _find_acks(ws.sent, "resync_vectors")
                self.assertEqual(len(resync_acks), 1)
                self.assertTrue(resync_acks[0]["ok"])
                self.assertEqual(resync_acks[0]["diag_round"], 1)
                self.assertNotIn("scene_id", resync_acks[0])
                states = _find_states(ws.sent)
                ticks = [s["tick"] for s in states]
                self.assertEqual(ticks, sorted(ticks))
                full_packets = [
                    m for m in ws.sent
                    if isinstance(m, bytes) and (struct.unpack_from("<6I", m)[1] & 1)
                ]
                self.assertGreaterEqual(len(full_packets), 2)
                diag = _find_acks(ws.sent, "diag_dump")[0]["diag"]
                kinds = [e["kind"] for e in diag["events"]]
                self.assertIn("resync_vectors", kinds)
                self.assertNotIn("round_change", kinds)

    def test_03_single_ws_disconnect_increments_conn_id_and_manual_reset_counterexample(self):
        """Counterexample: real reset DOES increment round and reset tick; new WS gets strictly higher conn_id."""
        ws1 = _ScriptedSocket(
            "shibuya_scramble",
            [None, None, {"type": "reset", "input_seq": 90}, None, {"type": "diag_dump"}],
        )
        asyncio.run(web_bridge.websocket_endpoint(ws1))
        diag1 = _find_acks(ws1.sent, "diag_dump")[0]["diag"]
        conn1 = diag1["meta"]["conn_id"]
        round_events = [e for e in diag1["events"] if e["kind"] == "round_change"]
        self.assertEqual(len(round_events), 1)
        self.assertEqual(round_events[0]["detail"]["command"], "reset")
        self.assertEqual(round_events[0]["detail"]["prev_round"], 1)
        self.assertEqual(round_events[0]["detail"]["new_round"], 2)
        self.assertEqual(diag1["meta"]["round"], 2)

        ws2 = _ScriptedSocket("shibuya_scramble", [None, {"type": "diag_dump"}])
        asyncio.run(web_bridge.websocket_endpoint(ws2))
        diag2 = _find_acks(ws2.sent, "diag_dump")[0]["diag"]
        self.assertGreater(diag2["meta"]["conn_id"], conn1)
        self.assertEqual(diag2["meta"]["round"], 1)

    def test_04_skill_ab_setup_and_exit_both_increment_diag_round(self):
        """Verify fix: skill_ab_exit (which calls self.reset) also increments diag_round & logs round_change."""
        ws = _ScriptedSocket(
            "shibuya_scramble",
            [
                None,
                {"type": "skill_ab_setup", "variant": "basic", "input_seq": 101},
                None,
                {"type": "skill_ab_exit", "input_seq": 102},
                None,
                {"type": "diag_dump"},
            ],
        )
        asyncio.run(web_bridge.websocket_endpoint(ws))
        setup_ack = _find_acks(ws.sent, "skill_ab_setup")[0]
        exit_ack = _find_acks(ws.sent, "skill_ab_exit")[0]
        self.assertTrue(setup_ack["ok"])
        self.assertTrue(exit_ack["ok"])
        self.assertEqual(setup_ack["diag_round"], 2)
        self.assertEqual(exit_ack["diag_round"], 3)
        diag = _find_acks(ws.sent, "diag_dump")[0]["diag"]
        cmds = [e["detail"]["command"] for e in diag["events"] if e["kind"] == "round_change"]
        self.assertEqual(cmds, ["skill_ab_setup", "skill_ab_exit"])

    def test_05_unexpected_loop_exception_is_recorded_and_not_swallowed(self):
        """Redline: unexpected exceptions must still propagate (never swallowed) and be logged as ws_close error."""
        ws = _ScriptedSocket("shibuya_scramble", [None, None])
        recorded_events: list[tuple[str, dict]] = []
        orig_record_event = web_bridge.BackendFreezeDiag.record_event

        def spy_event(self_diag, kind, *args, **kwargs):
            recorded_events.append((kind, kwargs.get("detail") or {}))
            return orig_record_event(self_diag, kind, *args, **kwargs)

        def boom(self_bridge, dt):
            raise ZeroDivisionError("injected_fault")

        with (
            mock.patch.object(web_bridge.ArenaBridge, "advance", boom),
            mock.patch.object(web_bridge.BackendFreezeDiag, "record_event", spy_event),
        ):
            with self.assertRaises(ZeroDivisionError):
                asyncio.run(web_bridge.websocket_endpoint(ws))

        close_events = [d for k, d in recorded_events if k == "ws_close"]
        self.assertEqual(len(close_events), 1)
        self.assertEqual(close_events[0]["reason"], "error:ZeroDivisionError")


    def test_06_actual_breach_retains_same_destroyed_members_after_resync_and_slow_send(self):
        # Drive a genuine Red through a pristine wall. Never manufacture a hit or
        # write claimed flags. Freeze only opponent decisions as in the route.
        import random
        import numpy as np
        from tools.qfront_pursuit import route
        from unittest.mock import patch
        bridge_seen, anchors, actor_ids = [], [], []
        class Hit(Exception):
            pass
        def stop_on_damage(b, sample):
            if sample["claimed"] > 0:
                raise Hit
        orig_init = web_bridge.ArenaBridge.__init__
        def init(b, *args, **kwargs):
            orig_init(b, *args, **kwargs)
            bridge_seen.append(b)
            with self.assertRaises(Hit):
                route._drive(b, "breach", stop_on_damage)
        class Socket(_ScriptedSocket):
            async def send_json(sock, msg):
                if "actors" in msg:
                    b = bridge_seen[0]
                    q = next(p for p in web_bridge.scramble.ownership(b.game.world,b.game.scene_blueprint)["parts"] if p["part_id"] == route.PART)
                    # index is local to the persistent building owner, not a pool slot
                    anchors.append((q["part_id"],frozenset(np.flatnonzero(b.game._destruction_claimed[q["start"]:q["stop"]]).tolist())))
                    actor_ids.append(tuple(a["id"] for a in msg["actors"]))
                    if len(anchors) == 1:
                        await asyncio.sleep(.07)
                await super().send_json(msg)
        ws = Socket(route.SCENE, [None, {"type":"resync_vectors"}, None, None])
        before_rng = random.getstate(), np.random.get_state()
        try:
            random.seed(324); np.random.seed(324)
            with patch.object(web_bridge.ArenaBridge, "__init__", init), patch.object(route.boss_ai, "step_all", lambda g,dt:g.combat_feel.step_projectiles(g,dt)):
                asyncio.run(web_bridge.websocket_endpoint(ws))
        finally:
            random.setstate(before_rng[0]); np.random.set_state(before_rng[1])
        states = _find_states(ws.sent)
        self.assertEqual(len(bridge_seen),1); self.assertGreaterEqual(len(anchors),3)
        first_owner, first_claimed = anchors[0]
        self.assertGreater(len(first_claimed),0)
        for owner, claimed in anchors[1:]:
            self.assertEqual(owner,first_owner); self.assertTrue(first_claimed <= claimed)
        self.assertTrue(all(ids==actor_ids[0] for ids in actor_ids))
        self.assertEqual(len({tuple(s["diag_session"].items()) for s in states}),1)
        ticks = [s["tick"] for s in states]; self.assertTrue(all(a<b for a,b in zip(ticks,ticks[1:])))
        self.assertTrue(_find_acks(ws.sent,"resync_vectors")[0]["ok"])


if __name__ == "__main__":
    unittest.main()
