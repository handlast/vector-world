"""Regression tests for freeze diagnostics ring buffer, /playtest hub keepalive,
pinned_needs_swap anti-thrash, and 7km Dismantle crosshair tracking.
"""
from __future__ import annotations

import json
import math
import unittest

import numpy as np
from fastapi.testclient import TestClient

import shibuya_ward_battle as swb
import sweep_course
import web_bridge
from bench_sweep_course import command as sweep_command


def _recv_json(ws, max_frames: int = 32) -> dict:
    for _ in range(max_frames):
        msg = ws.receive()
        text = msg.get("text")
        if text:
            return json.loads(text)
    raise AssertionError("No JSON websocket frame received within budget")


class FreezeDiagAndCrosshairTest(unittest.TestCase):
    def test_01_diag_ring_toggle_input_seq_and_session_dump(self):
        client = TestClient(web_bridge.app)
        with client.websocket_connect("/ws?vector=1&materials=1024&diag=1&scene=shibuya_scramble") as ws:
            ws.send_json({"type": "diag_toggle", "enabled": True, "clear": True})
            ack = _recv_json(ws)
            while ack.get("type") != "ack":
                ack = _recv_json(ws)
            self.assertTrue(ack["ok"])
            self.assertTrue(ack["enabled"])

            ws.send_json({"type": "player_control", "active": True, "input_seq": 77})
            ack2 = _recv_json(ws)
            while ack2.get("type") != "ack" or ack2.get("input_seq") != 77:
                ack2 = _recv_json(ws)
            self.assertEqual(ack2["input_seq"], 77)
            self.assertIn("tick", ack2)

            ws.send_json({"type":"diag_dump"})
            body = _recv_json(ws)
            while body.get("command") != "diag_dump":
                body = _recv_json(ws)
            self.assertTrue(body["ok"])
            self.assertTrue(body["diag"]["enabled"])
            self.assertTrue(any(a.get("input_seq") == 77 for a in body["diag"]["acks"]))

    def test_accepted_walk_tags_only_its_integrated_tick_and_reject_has_no_step(self):
        client = TestClient(web_bridge.app)
        with client.websocket_connect("/ws?diag=1&scene=rift_7000&pilot=1") as ws:
            state = _recv_json(ws)
            runner = next(a["id"] for a in state["actors"] if a["preset"] == "rift_runner")
            def send(seq, **extra):
                ws.send_json({"type":"player_control","actor_id":runner,"active":True,
                              "forward":1,"continuous_walk":True,"input_seq":seq, **extra})
                ack = _recv_json(ws)
                while ack.get("type") != "ack" or ack.get("input_seq") != seq:
                    ack = _recv_json(ws)
                return ack, _recv_json(ws)
            ack, state = send(21)
            self.assertTrue(ack["ok"])
            step = state["diag_walk"]
            self.assertEqual((step["input_seq"],step["actor"],step["round"]),
                             (21,runner,ack["diag_round"]))
            self.assertGreater(step["displacement_m"],0)
            self.assertGreater(state["tick"],ack["tick"])
            self.assertNotIn("diag_walk", _recv_json(ws))
            rejected, state = send(22,skill_key="8")
            self.assertFalse(rejected["ok"])
            self.assertNotIn("diag_walk", state)

    def test_02_playtest_hub_ws_keeps_server_alive_across_mode_switches(self):
        client = TestClient(web_bridge.app)
        prev_clients = web_bridge._active_ws_clients
        with client.websocket_connect("/ws/hub"):
            self.assertEqual(web_bridge._active_ws_clients, prev_clients + 1)
            r = client.get("/playtest")
            self.assertEqual(r.status_code, 200)
            self.assertIn("/ws/hub", r.text)
        self.assertEqual(web_bridge._active_ws_clients, prev_clients)

    def test_03_pinned_needs_swap_ignores_velocity_lookahead_edges(self):
        b = web_bridge.ArenaBridge(swb.SCENE, materials1024=True, diag=True)
        self.addCleanup(b.close)
        gojo = b._duelist("gojo_satoru")
        gojo._player_controlled = True
        gojo.anchor = (0.0, -15.0)
        b._sync_ward_streamer()

        class _FakeWave:
            center = (0.0, 0.0, -15.0)

        b.game.domain_manager._furnace_waves.append(_FakeWave())
        gojo.anchor = (240.0, -15.0)
        b._sync_ward_streamer()
        swaps_after_dom = b._ward_streamer.swap_count

        for step in range(90):
            vx = 35.0 if (step // 10) % 2 == 0 else -35.0
            gojo.anchor = (gojo.anchor[0] + vx * (1.0 / 60.0), gojo.anchor[1])
            b._sync_ward_streamer()
            b.game.elapsed += 1.0 / 60.0
            b.tick += 1

        self.assertEqual(
            b._ward_streamer.swap_count,
            swaps_after_dom,
            "Active domain + sprinting across lookahead edges must not trigger spurious pinned_needs_swap rebuilds",
        )

    def test_04_7km_dismantle_follows_crosshair_yaw_during_windup_and_3d_pitch(self):
        b = web_bridge.ArenaBridge(sweep_course.SCENE, pilot=True, materials1024=True)
        self.addCleanup(b.close)
        c = b.course
        res = b.apply_live_command({
            "type": "player_control",
            "actor_id": c.fighter.identifier,
            "skill_key": "1",
            "active": True,
            "view": "first_person",
            "yaw": -math.pi / 2,
            "pitch": 0.25,
        })
        self.assertTrue(res["ok"])
        # Turn crosshair during the 0.28s windup -> release must follow latest yaw & pitch
        for _ in range(8):
            b.apply_live_command({
                "type": "player_control",
                "actor_id": c.fighter.identifier,
                "active": True,
                "view": "first_person",
                "yaw": -math.pi / 2 + 0.12,
                "pitch": 0.25,
            })
            b.advance(1.0 / 60.0)
        for _ in range(25):
            b.advance(1.0 / 60.0)
        st = c.status()
        self.assertGreater(st["seq"], 0)
        self.assertAlmostEqual(st["direction"][0], math.cos(0.12), places=2)
        self.assertAlmostEqual(st["direction"][1], -math.sin(0.12), places=2)
        self.assertAlmostEqual(st["slope"], math.tan(0.25), places=3)

    def test_05_7km_dismantle_preserves_flat_lane_parity(self):
        for lane, breaks, removed, damage in ((0, 146, 1166, 136), (1, 438, 3501, 0)):
            b = web_bridge.ArenaBridge(sweep_course.SCENE, pilot=True, materials1024=True)
            try:
                c = b.course
                aim = sweep_course.DIRECTIONS[lane]
                self.assertTrue(b.apply_live_command(sweep_command(b, aim))["ok"])
                for _ in range(160):
                    b.advance(1.0 / 60.0)
                    b.vector_frame(include_actors=False)
                    if c.done is not None:
                        break
                self.assertEqual((c.broken, c.removed, c.damage), (breaks, removed, damage))
                self.assertEqual(c.slope, 0.0)
                self.assertTrue(np.array_equal(b._last_sent_env_active, b.game.rasterizer.active[:b._vector_env_count]))
            finally:
                b.close()


if __name__ == "__main__":
    unittest.main()
