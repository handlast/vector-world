import asyncio
import math
import struct
import unittest
from collections import deque

import numpy as np
from fastapi import WebSocketDisconnect

import skill_ab
import web_bridge


class SkillABTest(unittest.TestCase):
    def bridge(self, scene_id="shibuya_crossing"):
        bridge = web_bridge.ArenaBridge(scene_id)
        self.addCleanup(bridge.close)
        return bridge

    @staticmethod
    def finish(bridge):
        for _ in range(16):
            bridge.advance(0.08)
        return bridge.public_state()

    def test_same_stage_shared_curve_live_damage_and_vector_deltas(self):
        bridge = self.bridge()
        starts = {}
        for variant in ("basic", "spread"):
            with self.subTest(variant=variant):
                ack = bridge.apply_command({"type": "skill_ab_setup", "variant": variant})
                self.assertEqual(ack["scene_id"], skill_ab.SCENE_ID)
                stage = bridge.public_state()
                ab = stage["skill_ab"]
                starts[variant] = (
                    [(actor["preset"], actor["pos"], actor["yaw"], actor["hp"]) for actor in stage["actors"]],
                    ab["props"], ab["view"],
                    next(lane for lane in ab["lanes"] if lane["id"] == "center"),
                )
                self.assertEqual(ab["phase"], "ready")
                self.assertTrue(all(prop["state"] == "intact" for prop in ab["props"]))
                self.assertIsNone(ab["result"])
                full = struct.unpack_from("<6I", bridge.vector_frame(include_actors=False))
                self.assertEqual(full[0], web_bridge.VEC1_MAGIC)
                self.assertEqual(full[2], full[3])
                self.assertGreater(full[2], 2000)
                base_hp = bridge.skill_ab.target.hp
                ack = bridge.apply_command({"type": "skill_ab_cast"})
                self.assertTrue(ack["ok"])
                bridge.advance(0.08)
                winding = bridge.public_state()["skill_ab"]
                self.assertEqual(winding["phase"], "windup")
                self.assertEqual(winding["cast_id"], ack["cast_id"])
                self.assertEqual(winding["lanes"], ab["lanes"])
                self.assertTrue(0 < winding["progress"] < 1)
                self.assertEqual(bridge.skill_ab.target.hp, base_hp)
                final = self.finish(bridge)
                resolved = final["skill_ab"]
                self.assertEqual(resolved["cast_id"], ack["cast_id"])
                self.assertEqual(resolved["phase"], "resolved")
                self.assertEqual(resolved["lanes"], ab["lanes"])
                outcome = resolved["result"]
                if variant == "basic":
                    self.assertEqual([lane["id"] for lane in resolved["lanes"]], ["center"])
                    self.assertEqual(outcome["target"], "miss")
                    self.assertEqual(outcome["damage"], 0.0)
                    self.assertEqual(outcome["damaged_props"], [])
                    self.assertEqual(bridge.skill_ab.target.hp, base_hp)
                    self.assertFalse(final["rigid_blocks"])
                    self.assertEqual(bridge.vector_frame(include_actors=False), b"")
                    continue

                self.assertEqual([lane["id"] for lane in resolved["lanes"]], ["left", "center", "right"])
                for lane, yaw in zip(bridge.skill_ab.lanes, (-0.28, 0.0, 0.28)):
                    origin, tip = lane.curve.points[0], lane.curve.points[-1]
                    self.assertAlmostEqual(math.atan2(tip[0] - origin[0], origin[2] - tip[2]), yaw)
                self.assertEqual(outcome["target"], "hit")
                self.assertEqual(outcome["hit_lanes"], ["right"])
                self.assertEqual(outcome["damage"], base_hp - bridge.skill_ab.target.hp)
                self.assertGreater(outcome["damage"], 0.0)
                self.assertEqual(outcome["damaged_props"], ["building-0", "building-1"])
                for side, prop in (("left", "building-0"), ("right", "building-1")):
                    lane = outcome["lane_outcomes"][side]
                    self.assertEqual(lane["damaged_props"], [prop])
                    self.assertGreater(lane["cut_vectors"], 0)
                for _, indexes in bridge._building_geometry:
                    self.assertTrue(bridge.game._destruction_claimed[indexes].any())
                self.assertTrue(final["rigid_blocks"])
                delta = struct.unpack_from("<6I", bridge.vector_frame(include_actors=False))
                self.assertGreater(delta[3], 0)
                self.assertLess(delta[3], delta[2])
        self.assertEqual(starts["basic"], starts["spread"])

    def test_overlapping_lanes_hit_one_packet(self):
        bridge = self.bridge()
        hits = {}
        for variant in ("basic", "spread"):
            bridge.apply_command({"type": "skill_ab_setup", "variant": variant})
            target = bridge.skill_ab.target
            # Move the target's anchor *and* actual vector body to the narrow
            # overlap near cast origin; this is not the public fixture.
            x, z = target.anchor
            indices = np.asarray(target.glyph_indexes, dtype=np.intp)
            bridge.game.rasterizer.positions[indices, 0] -= x
            bridge.game.rasterizer.positions[indices, 2] += 5.0 - z
            target.anchor = (0.0, 5.0)
            bridge.apply_command({"type": "skill_ab_cast"})
            hits[variant] = self.finish(bridge)["skill_ab"]["result"]
        self.assertEqual(hits["spread"]["hit_lanes"], ["left", "center", "right"])
        self.assertGreater(hits["basic"]["damage"], 0)
        self.assertEqual(hits["basic"]["damage"], hits["spread"]["damage"])

    def test_commands_are_isolated_and_exit_restarts_previous_arena(self):
        bridge = self.bridge("shinjuku_ruins")
        self.assertIsNone(bridge.public_state()["skill_ab"])
        self.assertFalse(bridge.apply_command({"type": "skill_ab_cast"})["ok"])
        self.assertFalse(bridge.apply_command({"type": "skill_ab_setup", "variant": ["bad"]})["ok"])
        self.assertEqual(bridge.scene_id, "shinjuku_ruins")
        with self.assertRaises(ValueError):
            bridge.apply_command({"type": "switch_scene", "scene_id": skill_ab.SCENE_ID})
        bridge.apply_command({"type": "skill_ab_setup", "variant": "spread"})
        result = bridge.apply_command({"type": "player_control", "skill_key": "4", "forward": 1.0})
        self.assertEqual(result["reason"], "range_uses_locked_cast")
        self.assertTrue(bridge.apply_command({"type": "skill_ab_cast"})["ok"])
        self.assertFalse(bridge.apply_command({"type": "skill_ab_cast"})["ok"])
        self.finish(bridge)
        self.assertFalse(bridge.apply_command({"type": "skill_ab_cast"})["ok"])
        self.assertTrue(bridge.apply_command({"type": "skill_ab_setup", "variant": "basic"})["ok"])
        self.assertEqual(bridge.apply_command({"type": "skill_ab_exit"})["scene_id"], "shinjuku_ruins")
        self.assertIsNone(bridge.public_state()["skill_ab"])
        self.assertTrue(bridge.apply_command({"type": "player_control", "active": False})["ok"])

    def test_websocket_delivers_command_specific_success_and_failure_acknowledgments(self):
        class Socket:
            query_params = {}

            def __init__(self):
                self.incoming = deque([
                    {"type": "skill_ab_setup", "variant": "unknown"},
                    {"type": "skill_ab_cast"},
                    {"type": "skill_ab_setup", "variant": "basic"},
                    {"type": "skill_ab_cast"},
                    {"type": "skill_ab_cast"},
                    {"type": "skill_ab_exit"},
                ])
                self.sent = []

            async def accept(self):
                pass

            async def receive_json(self):
                if not self.incoming:
                    raise WebSocketDisconnect()
                return self.incoming.popleft()

            async def send_json(self, payload):
                self.sent.append(payload)

        websocket = Socket()
        asyncio.run(web_bridge.websocket_endpoint(websocket))
        acks = [message for message in websocket.sent if message.get("type") == "ack"]
        self.assertEqual([ack["ok"] for ack in acks], [False, False, True, True, False, True])
        self.assertEqual(acks[0]["reason"], "invalid_variant")
        self.assertEqual(acks[1]["reason"], "range_inactive")
        self.assertEqual(acks[2]["scene_id"], skill_ab.SCENE_ID)
        self.assertEqual(acks[3]["command"], "skill_ab_cast")
        self.assertEqual(acks[4]["reason"], "trial_not_ready")
        self.assertEqual(acks[5]["scene_id"], "shibuya_crossing")


if __name__ == "__main__":
    unittest.main()
