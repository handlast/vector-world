"""Regenerate the real CPU snapshot. Check it a third way with analytic slabs."""
import itertools
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools/vw_depth_light"
sys.path.insert(0, str(TOOL))
try:
    import importlib.util
    spec = importlib.util.spec_from_file_location("vw_depth_light", TOOL/"compose.py")
    c = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(c)
finally:
    sys.path.pop(0)


class DisplayTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.path = Path(tmp.name)/"display.json"
        cls.raw = subprocess.check_output(["node", TOOL/"capture.mjs"], cwd=ROOT)
        cls.path.write_bytes(cls.raw)
        cls.data = c.load(cls.path)
        cls.frame = c.raster(cls.data["positions"], cls.data["triangles"])
        cls.levels, cls.outputs = c.combine(*cls.frame[:2], cls.data["triangles"])

    def test_every_ray_and_full_scene_subset(self):
        report = c.verify(self.data, self.frame, self.levels, self.outputs)
        self.assertEqual((report["hitMembers"], report["shadedMembers"]), (121, 31))
        self.assertEqual(report["counts"]["minCellsIncludingBase"], 5723)
        self.assertEqual(report["counts"]["sameObserverHit"], 31)
        self.assertEqual(report["fullSceneOnly"][0][:2], [56, 48])
        self.assertIn("treeCanopies", report["fullSceneOnly"][0][2])
        self.assertEqual(sum(self.data["bytes"].values()), 613008)

    def test_closed_box_slab_reference(self):
        # Verify the exact corner product before using a box formula on this batch.
        # No triangle interpolation, Three ray intersection, or R2 code in the reference.
        points = [set() for _ in self.data["ids"]]
        pos, tris = self.data["positions"], self.data["triangles"]
        for member, indices, _ in tris:
            for j in indices:
                points[member].add(tuple(pos[3*j:3*j+3]))
        boxes = []
        for v in points:
            axes = [sorted(set(a)) for a in zip(*v)]
            self.assertEqual([len(a) for a in axes], [2, 2, 2])
            self.assertEqual(set(itertools.product(*axes)), v)
            boxes.append(axes)
        self.assertEqual(len(boxes), 387)
        shaded = 0
        for k, face in enumerate(self.frame[0]):
            y, x = divmod(k, 65)
            # Camera X through screen. Ray direction (-3,0,-4)/5.
            u = (x-32)*32/65
            ox, oy, oz = 5+4*u/5, 14+(32-y)*32/65, 15-3*u/5
            hits = []
            for i, ((a, b), (lo, hi), (d, e)) in enumerate(boxes):
                if not lo <= oy <= hi:
                    continue
                tx, tz = (ox-b)*5/3, (oz-e)*5/4
                t = max(tx, tz)
                if 1 <= t <= min(80, (ox-a)*5/3, (oz-d)*5/4):
                    hits.append((t, i, (.8, 0, .6) if tx > tz else (-.6, 0, .8)))
            if not hits:
                self.assertEqual(face, -1)
                continue
            t, _, n = min(hits)
            self.assertAlmostEqual(t, self.frame[2][k], delta=1e-9)
            members = {i for dist, i, _ in hits if abs(dist-t) <= 1e-9}
            self.assertEqual(members, {tris[f][0] for f in self.frame[3].get(k, [face])})
            out = self.outputs[k]
            if out[1] is not None:
                self.assertEqual(len(members), 1)
                self.assertLess(math.dist(n, out[1]), 4e-6)
                shaded += 1
        self.assertEqual(shaded, 436)

    def test_ambiguous_depth_without_shading(self):
        self.assertEqual(len(self.frame[3]), 115)
        for k, candidates in self.frame[3].items():
            self.assertEqual(len(candidates), 2)
            self.assertEqual(self.frame[0][k], -2)
            self.assertIsNone(self.outputs[k][1])
            self.assertTrue(self.outputs[k][0][2] < 0)

    def test_pinned_input_fails_closed(self):
        path = self.path.with_name("bad.json")
        with self.assertRaisesRegex(ValueError, "WAIT_INPUT"):
            c.load(path)
        for before, after in [(b'ortho', b'persp'), (b'"near":1', b'"near":0'),
                              (b'"far":80', b'"far":1e999'), (b'Y-up', b'Z-up'),
                              (b'normalized01', b'metres'), (b'false', b'true'),
                              (b'center', b'corner'), (b'nw_01', b'nw_02'),
                              (b'"oracle"', b'"absent"'), (b'"clear":1', b'"clear":0'),
                              (b'"width":65', b'"width":1'), (b'"eye"', b'"NaN"')]:
            with self.subTest(key=before):
                self.assertIn(before, self.raw)
                path.write_bytes(self.raw.replace(before, after, 1))
                with self.assertRaisesRegex(ValueError, "WAIT_INPUT"):
                    c.load(path)
        for raw in (b'', b'{}', self.raw[:-1], self.raw+b' '):
            path.write_bytes(raw)
            with self.assertRaises(ValueError):
                c.load(path)

    def test_pixel_code_and_identity(self):
        self.assertIsNone(c.unproject(0, 0, c.MAX_CODE, -1))
        self.assertEqual(c.unproject(32, 32, 0, 0), (0, 0, -1))
        for args in [(math.nan, 0, 1, 0), (0, 65, 1, 0), (True, 0, 0, 0),
                     (0, -1, 1, 0), (0, 0, 1, -1), (0, 0, c.MAX_CODE, 0),
                     (0, 0, math.inf, 0), (0, 0, -1, 0), (0, 0, 1, 4644),
                     (0, 0, 1, -3), (0, 0, c.MAX_CODE+1, 0)]:
            with self.assertRaises(ValueError):
                c.unproject(*args)

    def test_metric_min_only(self):
        grid = [[-1.]*65 for _ in range(65)]
        grid[64][64] = 7.
        grid[0][0] = 9.
        self.assertEqual(c.pyramid(grid)[-1], [[7.]])
        for bad in ([], [[1]], grid[:-1], grid[:-1]+[[2]], [None]*65):
            with self.assertRaises(ValueError):
                c.pyramid(bad)
        for v in (None, True, -2, 0, 80, math.nan, math.inf):
            grid[0][0] = v
            with self.assertRaises(ValueError):
                c.pyramid(grid)

    def test_linear_controls(self):
        rgb, n = [1., .5, 0.], [.6, 0, .8]
        self.assertLess(math.dist(c.shade(rgb, n, 0, False), (.71, .37, .03)), 1e-14)
        self.assertLess(math.dist(c.shade(rgb, n, 0, True), (.91, .47, .03)), 1e-14)
        for v in (-1, True, 1.1, math.nan, math.inf):
            with self.assertRaises(ValueError):
                c.shade(rgb, n, v, False)
            with self.assertRaises(ValueError):
                c.shade([0, v, 0], n, 0, False)
        for bad in ([0, 0, -1], [0, 0, 0], [0, math.nan, 1], [1]):
            with self.assertRaises(ValueError):
                c.shade(rgb, bad, 0, True)
        with self.assertRaises(ValueError):
            c.shade(rgb, n, 1, 1)

    def test_deliberate_faults_detected(self):
        k = next(i for i, s in enumerate(self.outputs) if s and s[1])
        for j in (0, 1, 2, 3, 4):
            out = self.outputs.copy()
            out[k] = out[k].copy()
            out[k][j] = (0., 0., 0.)
            with self.assertRaises(ValueError):
                c.verify(self.data, self.frame, self.levels, out)
        for j in (0, 1):
            frame = list(self.frame)
            frame[j] = frame[j].copy()
            frame[j][k] += 1
            with self.assertRaises(ValueError):
                c.verify(self.data, frame, self.levels, self.outputs)
        with self.assertRaises(ValueError):
            c.verify(self.data, self.frame, self.levels[:-1]+[[[-1.]]], self.outputs)
        with patch.object(c.normals, "reconstruct_normal_at",
                          return_value={"valid": True, "normal": (math.nan, 0., 1.)}):
            with self.assertRaises(ValueError):
                c.combine(*self.frame[:2], self.data["triangles"])


if __name__ == "__main__":
    unittest.main()
