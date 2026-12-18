"""Fast movement and proxy residency use independent spatial scales."""
import json
import math
import os
import random
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from fastapi.testclient import TestClient

import web_bridge
from scene_blueprint import MacroDistrictStreamer
from web_movement import PlayerSweep
from world_game import BoxCollider, CircleCollider, WorldCollision


def manifest(rows):
    return dict(extent=5000, seed=0, landmarks=[], parks=[], corridors=[], buildings=rows)


def fixture(rows, start, *, base=(), extra=(), survey=False):
    data = manifest(rows)
    if survey:
        data.update(survey={}, survey_skyline_count=0)
    stream = MacroDistrictStreamer(data)
    _, boxes = stream.initial_payload(*start, BoxCollider, extra_points=extra)
    col = WorldCollision(base, flat_ground=True, playable_radius=5000)
    col.set_streamed_colliders(boxes, district=stream)
    game = SimpleNamespace(collision=col, rasterizer=None, slash_system=None)
    actor = SimpleNamespace(size=1., base_y=0., center_height=1.)
    sweep = PlayerSweep(game, actor, np.empty(0, bool), np.empty(0), .55)
    return stream, col, sweep


class DistrictCollisionTest(unittest.TestCase):
    def test_twenty_metre_axis_diagonal_and_overhanging_facade(self):
        # Standard 3x3 already covers a 20 m dash crossing a seam.
        start = (502., 502.)
        s, c, sweep = fixture([[515, 100, 12, 10, 15, 0, 0]], start)
        for end in ((522., 502.), (502. + math.sqrt(200),) * 2):
            landed, blocked = sweep.resolve(start, end)
            self.assertFalse(blocked)
            self.assertAlmostEqual(math.dist(start, landed), 20.)
        self.assertEqual(len(c.colliders), 1)
        self.assertEqual(s.col_chunks, {(1, 0)})
        landed, blocked = sweep.resolve((502., 100.), (522., 100.))
        self.assertTrue(blocked)
        self.assertAlmostEqual(landed[0], 509. - .55 - .025, places=2)
        self.assertFalse(s._warm_colliders)

    def test_out_of_window_path_probe_preserves_actor_windows_and_publication(self):
        s, c, sweep = fixture([[1100, 64, 10, 10, 60, 0, 0],
                               [-2400, 50, 10, 10, 15, 0, 0]],
                              (500, 64), extra=[(-2400, 50)])
        s.consume_visual()
        mounted = c.colliders
        self.assertFalse(c.blocked_3d(1100, 0, 64))
        landed, blocked = sweep.resolve((500, 64), (2100, 64))
        self.assertTrue(blocked)
        self.assertAlmostEqual(landed[0], 1095 - .55 - .025, places=2)
        self.assertIs(c.colliders, mounted)
        self.assertTrue(c.blocked_3d(-2400, 0, 50))
        self.assertFalse(c.blocked_3d(1100, 0, 64))  # not mounted for skills
        self.assertEqual(s.consume_visual(), {})
        sweep.feet = 62.
        self.assertFalse(sweep.resolve((500, 64), (2100, 64))[1])

    def test_no_survey_collision_even_outside_window(self):
        s, c, sweep = fixture([[1100, 64, 10, 10, 60, 0, 0]], (500, 64), survey=True)
        self.assertEqual(sweep.resolve((500, 64), (2100, 64)), ((2100., 64.), False))
        self.assertFalse(c.colliders)
        self.assertFalse(s._warm_colliders)

    def test_stationary_fast_path_and_bounded_cold_groups(self):
        rows = [[x*512+100, z*512+100, 20, 20, 15, 0, 0]
                for x in range(-8, 9) for z in range(-8, 9)]
        base = BoxCollider(30, 0, 10, 10, 'house')
        s, c, _ = fixture(rows, (511, 511), base=[base])
        with patch.object(s, '_point_chunk', wraps=s._point_chunk) as key:
            self.assertEqual(s.update_focus(511, 511, BoxCollider), (None, None))
            key.assert_not_called()
        retired = s._active_colliders[-1, -1][0]
        shared = s._active_colliders[0, 0][0]
        for box in (base, shared, retired):
            c.breach_colliders_near(box.x, box.z, 1)
        with patch.object(s, '_build_group', wraps=s._build_group) as build:
            for x in (513, 511) * 12:
                _, boxes = s.update_focus(x, x, BoxCollider)
                c.set_streamed_colliders(boxes, district=s)
                self.assertEqual(len(boxes), 9)
                self.assertEqual(len(s._warm_colliders), 5)
                self.assertFalse(s.col_chunks.intersection(s._warm_colliders))
                self.assertEqual(c.breached_colliders, {id(base), id(shared)})
            self.assertEqual(build.call_count, 5)
        self.assertTrue(c.blocked_3d(retired.x, 0, retired.z))
        for x in range(-8, 9):
            c.blocked_3d(x*512+100, 0, 100, swept_move=True)
            self.assertLessEqual(len(s._warm_colliders), 5)
        s.initial_payload(10, 10, BoxCollider)
        self.assertFalse(s._warm_colliders)

    def test_index_matches_full_scan_for_mounted_and_swept_queries(self):
        rng = random.Random(230)
        rows = [[rng.randrange(-1900, 1900), rng.randrange(-150, 150),
                 rng.randrange(10, 150), 35, 17, 0, 0] for _ in range(160)]
        base = [CircleCollider(-64, 1, 5, 'tree'), BoxCollider(63, -16, 3, 4, 'house')]
        s, c, _ = fixture(rows, (0, 0), base=base)
        plain = WorldCollision(c.colliders, flat_ground=True, playable_radius=5000)
        all_boxes = [BoxCollider(x, z, w/2, d/2, 'macro-building', h)
                     for x, z, w, d, h, _, _ in rows]
        full = WorldCollision(base + all_boxes, flat_ground=True, playable_radius=5000)
        samples = [(rng.randrange(-2000, 2000), rng.choice([0, 20]), rng.randrange(-170, 170))
                   for _ in range(1200)]
        samples += [(x, 0, z) for x in (-512., -64., 0., 64., 512.) for z in (0, -16, 64)]
        for xyz in samples:
            self.assertEqual(c.blocked_3d(*xyz), plain.blocked_3d(*xyz), xyz)
            self.assertEqual(c.blocked_3d(*xyz, swept_move=True), full.blocked_3d(*xyz), xyz)


class DistrictWebSocketTest(unittest.TestCase):
    def test_first_shift_after_unsynced_anchor_change_probes_new_location(self):
        # Inject only the remote pose and a known proxy; no extra state sync
        # between relocation and the real Shift release handler.
        probes = []

        class RelocatedBridge(web_bridge.ArenaBridge):
            def apply_command(self, command):
                if command.get("phase") == "up":
                    actor = self._duelist("gojo_satoru")
                    actor.anchor, actor.base_y = (1531., -2048.), 0.
                    probes.append(self.game.collision.blocked_3d(1539., 0., -2048.))
                return super().apply_command(command)

        # The first 16 entries are also mounted as permanent landmarks.
        landmarks = [[-3500. + i * 10, -2048., 4., 10., 40., 0, 0] for i in range(16)]
        data = manifest(landmarks + [[1539., -2048., 4., 10., 15., 0, 0]])
        with patch.dict(os.environ, VECTOR_TOKYO_SURVEY=""), \
                patch.object(web_bridge.scene_blueprint, 'build_macro_metropolis_manifest', return_value=data), \
                patch.object(web_bridge, 'ArenaBridge', RelocatedBridge), \
                TestClient(web_bridge.app).websocket_connect('/ws?scene=tokyo_10km&vector=1') as ws:
            seen_vector = False
            for phase in ("down", "up"):
                ws.send_json(dict(type='player_shift', phase=phase, forward=1., yaw=-math.pi/2))
                for _ in range(20):
                    message = ws.receive()
                    if message.get('bytes'):
                        seen_vector |= message['bytes'][:4] == b'VEC1'
                    else:
                        payload = json.loads(message['text'])
                        if payload.get('type') == 'ack':
                            self.assertTrue(payload['ok'], payload)
                            break
                else:
                    self.fail('Missing Shift ACK')
            self.assertTrue(seen_vector)
            self.assertEqual(probes, [False])
            self.assertEqual(payload['triggered'], 'ground_dash')
            self.assertTrue(payload['blocked'])
            self.assertAlmostEqual(payload['pos'][0], 1537. - .55 - .025, places=2)
