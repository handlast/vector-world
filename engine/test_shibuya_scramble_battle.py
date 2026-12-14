"""Survey → VEC1 → sweep/roof → destruction, no alternative preview physics."""
import json
import math
import struct
import unittest

import numpy as np

import scene_destruction
import shibuya_scramble_battle as survey
from web_bridge import ArenaBridge, VEC1_MAGIC


class ScrambleBattleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = ArenaBridge(survey.SCENE, materials1024=True)
        cls.addClassCleanup(cls.bridge.close)
        cls.layout = json.loads((survey.SURVEY / 'scramble_source_layout.json').read_text(encoding='utf-8'))

    def test_identity_and_vanilla_1024_route(self):
        b = self.bridge
        self.assertEqual(b.scene_id, survey.SCENE)
        self.assertIsNone(b._macro_streamer)
        full = b.vector_frame(force_full=True, include_actors=False)
        magic, flags, n, entries, _, _ = struct.unpack_from('<6I', full)
        self.assertEqual((magic, flags, entries), (VEC1_MAGIC, 53, n))
        payload = b.public_state()
        self.assertEqual(payload['unit_system'], 'metre')
        self.assertNotIn('survey_battle', b.public_state())
        desc = payload['survey_battle']
        self.assertEqual(len(desc['parts']), 23)
        self.assertEqual(len({p['part_id'] for p in desc['parts']}), 23)
        raw = {survey.part_id(row): row for row in self.layout['buildings']}
        slots = np.frombuffer(full, '<u4', n, offset=24+n*12) >> 24
        self.assertTrue(np.all(slots[:desc['floor_count']] == 85))
        start = desc['floor_count']
        for row in desc['parts']:
            original = raw[row['part_id']]
            self.assertEqual(original['source_key'], row['source_key'])
            reversed_part = dict(original, rings=[ring[1:]+ring[:1] for ring in original['rings']])
            self.assertEqual(survey.part_id(reversed_part), row['part_id'])
            self.assertEqual(start, row['start'])
            self.assertGreater(row['stop'], start)
            self.assertTrue(np.all(slots[start:row['stop']] == 51))
            start = row['stop']

    def test_paths_flat_and_bounds_have_support(self):
        c = self.bridge.game.collision
        self.assertEqual(c.playable_radius, 71)
        for a in np.linspace(0, math.tau, 200):
            x, z = math.cos(a), math.sin(a)
            self.assertAlmostEqual(c.vector_buildings.floor_height(71*x, 71*z), 0, places=5)
            self.assertTrue(c.blocked_3d(72*x, 150, 72*z))
        for mark in self.layout['marks']:
            a, b, d, e = np.array(mark['points'])
            for x, z in np.linspace((a+b)*.5, (d+e)*.5, 60):
                self.assertFalse(c.blocked_3d(x, 0, z), (mark['name'], x, z))
                self.assertAlmostEqual(c.support_height(x,0,z), 0, places=5)

    def test_qfront_wall_breach_drops_collision_not_remote_roof(self):
        b, g = self.bridge, self.bridge.game
        c = g.collision
        point = (-12.6, .6, -29.4)
        self.assertTrue(c.blocked_3d(*point))
        self.assertFalse(c.blocked_3d(-12.6, 0, -25))
        self.assertAlmostEqual(c.rooftop_height(-12.6, -29.4, 46), 45.9, places=4)
        b.vector_frame(force_full=True, include_actors=False)
        data = b.public_state()['survey_battle']
        q = next(p for p in data['parts'] if p['part_id'].endswith(':557eda346632'))
        try:
            removed = scene_destruction.destroy(g, 'erase', point, 4, strength=2, deform_ground=False)
            self.assertGreater(removed, 10)
            self.assertFalse(c.blocked_3d(*point))
            self.assertAlmostEqual(c.rooftop_height(-12.6,-29.4,46), 45.9, places=4)
            delta = b.vector_frame(include_actors=False)
            _, flags, _, entries, _, _ = struct.unpack_from('<6I', delta)
            self.assertFalse(flags & 1)
            ids = np.frombuffer(delta, '<u4', entries, offset=24)
            self.assertTrue(np.all((ids >= q['start']) & (ids < q['stop'])))
        finally:
            b.reset()
        self.assertTrue(b.game.collision.blocked_3d(*point))
