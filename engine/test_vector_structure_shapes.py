import unittest

from vector_structure_shapes import KINDS, NORMALS, LatticeShape, compile_shape, shape_cells


class ConstructionShapes(unittest.TestCase):
    def test_beam_unchanged_sample_ids_and_panel(self):
        for z in [-1, 0, 1]:
            self.assertEqual(shape_cells("beam", (5, 1, 1), origin=(-2, 5, z)),
                             tuple((x, 5, z) for x in range(-2, 3)))
        self.assertEqual(len(shape_cells("panel", (7, 4, 1))), 28)

    def test_angle_is_not_its_bounding_box(self):
        angle = compile_shape("angle", (4, 5, 2), wall=2)
        self.assertEqual(angle.cell_bounds, ((0, 0, 0), (4, 5, 2)))
        self.assertEqual(len(angle.cells), 2*(4*5 - (4-2)*(5-2)))
        self.assertIn((1, 4, 1), angle.cells)
        self.assertNotIn((2, 2, 1), angle.cells)

    def test_brace_has_face_bonds_from_end_to_end_even_on_rectangle(self):
        for w, h in [(2, 8), (5, 5), (10, 4), (3, 2)]:
            cells = set(shape_cells("brace", (w, h, 2)))
            self.assertEqual(len(cells), 2*(w+h-1))
            self.assertIn((0, 0, 0), cells)
            self.assertIn((w-1, h-1, 1), cells)
            reached, stack = set(), [(0, 0, 0)]
            while stack:
                p = stack.pop()
                if p not in reached and p in cells:
                    reached.add(p)
                    stack.extend(tuple(a+b for a,b in zip(p,n)) for n in NORMALS)
            self.assertEqual(reached, cells)

    def test_wedge_is_a_solid_staircase_not_its_envelope(self):
        cells = set(shape_cells("wedge", (5, 3, 2)))
        self.assertEqual([sum((x, y, 0) in cells for y in range(3)) for x in range(5)],
                         [1, 1, 2, 2, 3])
        self.assertEqual(len(cells), 18)
        self.assertNotIn((0, 2, 1), cells)

    def test_mirror_and_turn_preserve_transformed_aperture_and_voxel_count(self):
        start = (6, -4, 8)
        for kind in KINDS:
            orig = shape_cells(kind, (5, 4, 2))
            turn = shape_cells(kind, (5, 4, 2), origin=start, turns=(1, 1, -1),
                               mirror=(True, False, False))
            # Reflect X and rotate X+,Y+,Z- yields (-z, -y, x).
            expect = {(6+1-z, -4+3-y, 8+x) for x,y,z in orig}
            self.assertEqual(set(turn), expect, kind)
            self.assertEqual(len(set(turn)), len(turn))
            self.assertEqual(turn, tuple(sorted(turn)))
        door = compile_shape("frame", (6, 8, 2), door=True, turns=(0, 1, 0))
        self.assertEqual(door.cell_bounds, ((0, 0, 0), (2, 8, 6)))
        for x in range(2):
            self.assertNotIn((x, 0, 3), door.cells)
            self.assertIn((x, 7, 3), door.cells)

    def test_door_footprint_and_explicit_human_scale(self):
        # Fixture calibration, not a claim about the running bridge's units.
        c = 0.30  # metres per cell; nominal adult 1.80m high.
        w, h, d = 6, 8, 2
        door = compile_shape("frame", (w,h,d), door=True)
        window = compile_shape("frame", (w,h,d))
        player_height, player_width = 1.80, .70
        self.assertGreater((h-1)*c, player_height)
        self.assertGreater((w-2)*c, player_width)
        for x in range(1,w-1):
            for z in range(d):
                self.assertIn((x,0,z), window.cells)
                self.assertIn((x,h-1,z), door.cells)
                for y in range(h-1):
                    self.assertNotIn((x,y,z), door.cells)
        low, high = door.physical_bounds(c, zero_center=(c/2,c/2,c/2))
        self.assertEqual(low, (0.,0.,0.))
        for measured, expected in zip(high,(1.8,2.4,.6)):
            self.assertAlmostEqual(measured, expected)

    def test_window_has_real_inward_facing_surfaces(self):
        frame = compile_shape("frame", (5, 5, 2))
        self.assertEqual(len(frame.cells), 32)
        faces = set(frame.boundary_faces)
        self.assertIn(((0,2,1),(1,0,0)), faces)
        self.assertNotIn(((0,2,0),(0,0,1)), faces)
        self.assertEqual(len(faces), 2*(25-9) + 2*(5*4+3*4))

    def test_face_interfaces_match_and_overlapping_shapes_rejected(self):
        wall = compile_shape("frame", (5, 5, 1), door=True)
        beam = compile_shape("beam", (5, 1, 1), origin=(0,5,0))
        self.assertEqual(len(beam.contact_faces(wall)), 5)
        self.assertTrue(all(n == (0,1,0) for _,n in wall.contact_faces(beam)))
        self.assertFalse(wall.contact_faces(compile_shape("panel", (3,2,1), origin=(1,1,1))))
        self.assertFalse(beam.contact_faces(compile_shape("beam", (3,1,1), origin=(5,6,0))))
        with self.assertRaisesRegex(ValueError, "overlapping"):
            wall.contact_faces(wall)

    def test_validation(self):
        for args in [("stairs",(3,1,2),{}), ("beam",(1,1,1),{}), ("beam",(1,0,1),{}),
                     ("panel",(1,1.5,2),{}), ("brace",(1,4,1),{}), ("angle",(2,3,1),{"wall":2}),
                     ("frame",(4,4,1),{"wall":2}), ("beam",(3,1,1),{"door":True}),
                     ("wedge",(1000,100,100),{}), ("frame",(3,3,1),{"wall":False}),
                     ("wedge",(3,3,1),{"turns":(0,1,.5)}),
                     ("frame",(3,3,1),{"mirror":(0,0,0)}), ("angle",(2,3,1),{"origin":(0,1)})]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                shape_cells(args[0],args[1],**args[2])
        with self.assertRaises(ValueError):
            LatticeShape(((0,0,0),(0,0,0)))
        for value in (None, False, 0, -1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                compile_shape("wedge",(3,3,1)).physical_bounds(value)

if __name__ == "__main__":
    unittest.main()
