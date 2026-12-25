"""Independent integer determinants, parametric segments and immutable source checks."""

import math
import random
import struct
import sys
import tempfile
import unittest
from collections import Counter
from itertools import combinations, permutations
from pathlib import Path

from tools.numeric_truth import decode, polygon, query
from tools.numeric_truth.__main__ import ROOT, LAYOUT, analyze, digest, encode, naive2, read_sources

TINY = math.ulp(0.0)
MAX = sys.float_info.max


def scaled(rows):
    # No bit decoder, Fraction, translated formulas or interval arithmetic.
    ratios = [[x.as_integer_ratio() for x in row] for row in rows]
    scale = max(d for row in ratios for _, d in row)
    return [[m * (scale // d) for m, d in row] for row in ratios]


def determinant(rows):
    total = 0
    for perm in permutations(range(len(rows))):
        inversions = sum(a > b for a, b in combinations(perm, 2))
        total += (-1)**inversions * math.prod(row[col] for row, col in zip(rows, perm))
    return (total > 0) - (total < 0)


def orientation(pts):
    return determinant([row + [1] for row in scaled(pts)])


def circle(pts):
    lifted = [[x, y, x*x + y*y, 1] for x, y in scaled(pts)]
    return determinant(lifted) * orientation(pts[:3])


def parametric(pts):
    (x, y), (u, v), (a, b), (c, d) = scaled(pts)
    dx, dy, ex, ey = u-x, v-y, c-a, d-b
    den = dx*ey - dy*ex
    t = (a-x)*ey - (b-y)*ex
    s = (a-x)*dy - (b-y)*dx
    if den:
        if den < 0:
            den, t, s = -den, -t, -s
        if not (0 <= t <= den and 0 <= s <= den):
            return "DISJOINT"
        return "PROPER_CROSS" if 0 < t < den and 0 < s < den else "BOUNDARY_TOUCH"
    if s:
        return "DISJOINT"
    p, q = sorted(((a-x)*dx + (b-y)*dy, (c-x)*dx + (d-y)*dy))
    overlap = min(q, dx*dx + dy*dy) - max(0, p)
    if overlap < 0:
        return "DISJOINT"
    return "COLLINEAR_OVERLAP" if overlap else "BOUNDARY_TOUCH"


def finite(rng):
    while True:
        x, = struct.unpack(">d", rng.getrandbits(64).to_bytes(8, "big"))
        if math.isfinite(x):
            return x


class Truth(unittest.TestCase):
    def test_decode(self):
        rng = random.Random(308)
        for x in [0., -0., TINY, -TINY, MAX, -MAX, sys.float_info.min] + [finite(rng) for _ in range(3000)]:
            row = decode(x)
            num, den = x.as_integer_ratio()
            self.assertEqual((row["numerator"], row["denominator"]), (num, den))
            e = row["e"]
            self.assertEqual(row["m"] * den << max(e, 0), num << max(-e, 0))

    def test_full_exponents(self):
        rng = random.Random(314)
        stages = Counter()
        for op, n, w, count, oracle in [
            ("det2", 2, 2, 1000, lambda p: determinant(scaled(p))),
            ("det3", 3, 3, 120, lambda p: determinant(scaled(p))),
            ("orient2d", 3, 2, 300, orientation),
            ("orient3d", 4, 3, 220, orientation),
            ("incircle", 4, 2, 160, circle),
        ]:
            for _ in range(count):
                pts = [[finite(rng) for _ in range(w)] for _ in range(n)]
                expected = oracle(pts)
                result = query(op, pts)
                self.assertEqual(result["stage"], "EXACT")
                self.assertEqual(result["sign"], expected)
                if op == "det2":
                    result = query("interval_det2", pts)
                    stages[result["stage"]] += 1
                    self.assertEqual(result["sign"], expected)
        self.assertEqual(set(stages), {"INTERVAL", "EXACT_FALLBACK"})

    def test_interval_fallback(self):
        for p in ([[MAX, MAX], [MAX, MAX]], [[TINY, 0], [0, TINY]],
                  [[1, 1], [1, math.nextafter(1., 2.)]], [[MAX, 0], [0, MAX]]):
            r = query("interval_det2", p)
            self.assertEqual(r["stage"], "EXACT_FALLBACK")
            self.assertEqual(r["sign"], determinant(scaled(p)))
        self.assertEqual(query("interval_det2", [[1, 3], [3, 2]])["stage"], "INTERVAL")

    def test_underflow_regressions(self):
        # New 310/311 witness, not an assertion about the missing original R1 bits.
        a, b, c = [tuple(map(float.fromhex, s.split())) for s in (
            "0x1.5bbf1694a7154p-518 0x1.73016adb6432ep-517",
            "-0x1.d6aa0b059149ap-517 0x1.d8deda1fa93c0p-520",
            "0x1.65e473be35303p-515 0x1.e9ceacf2d60ccp-516")]
        p = [a, b, c]
        self.assertEqual(naive2(p), -1)
        self.assertEqual(orientation(p), 1)
        self.assertEqual(query("orient2d", p)["sign"], 1)
        q = [a+(0,), b+(0,), c+(-1,), c+(0,)]
        self.assertEqual(orientation(q), -1)
        self.assertEqual(query("orient3d", q)["sign"], -1)
        r = float.fromhex("0x1.c6ae31086b9b4p-269")
        d = (-float.fromhex("0x1.23bc93dbef160p-270"), -float.fromhex("0x1.aea599c39aa4fp-269"))
        for abc in permutations([(r, 0), (0, r), (-r, 0)]):
            pts = abc + (d,)
            self.assertEqual(circle(pts), -1)
            self.assertEqual(query("incircle", pts), dict(status="OUTSIDE", sign=-1, stage="EXACT"))

    def test_limits(self):
        far = 2.**52
        for p in ([(far, far), (far+1, far), (far, far+1)],
                  [(-MAX, 0), (MAX, 0), (0, TINY)], [(0, 0), (TINY, 0), (0, TINY)]):
            self.assertEqual(query("orient2d", p)["sign"], 1)
            self.assertEqual(query("orient2d", p[::-1])["sign"], -1)
        self.assertEqual(polygon([[(0, 0), (MAX, 0), (MAX, TINY), (0, TINY)]])["status"], "VALID")
        self.assertEqual(query("orient2d", [(far, 1), (far+0.25, 1), (0, 1)])["reason"], "REPEATED_POINT")

    def test_reject(self):
        for v in (None, "3", True, math.nan, math.inf, -math.inf, 2**53+1, 2**1024-1, 10**5000):
            for result in (decode(v), query("interval_det2", [[0, 1], [2, v]]),
                           query("orient3d", [(0, 0, 1)]*3 + [(v, 2, 3)]),
                           polygon([[(0, 1), (0, 2), (v, 0)]])):
                self.assertEqual(result["status"], "UNKNOWN")
                self.assertIsNone(result["sign"])
        for result in (query("unknown", []), query([], []), query("orient2d", [(0, 1, 2)]*3),
                       query("incircle", [(), ()]), polygon([]), polygon([None]),
                       polygon([[(0, 1)]*513]), polygon([[(0, 0), (0, 1), (1, 0)]], None)):
            self.assertEqual(result["status"], "UNKNOWN")

    def test_zero_and_circle(self):
        self.assertEqual(query("orient2d", [(1, 1), (2, 2), (3, 3)])["sign"], 0)
        self.assertEqual(query("orient3d", [(1, 1, 2)]*4)["sign"], 0)
        abc = [(0, 0), (2, 0), (0, 2)]
        for d, s in [((1, 1), 1), ((2, 2), 0), ((3, 3), -1)]:
            self.assertEqual(query("incircle", abc+[d])["sign"], s)
        for p in (abc+[abc[2]], [(0, 0), (1, 1), (2, 2), (0, 3)]):
            self.assertIsNone(query("incircle", p)["sign"])
            self.assertEqual(query("incircle", p)["status"], "DEGENERATE")

    def test_segments(self):
        line = [(0, 0), (2, 0)]
        for end, relation in [
            ([(1, 0), (3, 0)], "COLLINEAR_OVERLAP"), ([(1, -1), (1, 1)], "PROPER_CROSS"),
            ([(1, 0), (1, 1)], "BOUNDARY_TOUCH"), ([(2, 0), (4, 0)], "BOUNDARY_TOUCH"),
            ([(math.nextafter(2., 3.), 0), (4, 0)], "DISJOINT"), ([(0, 0), (-0., 0)], "DEGENERATE"),
        ]:
            for p in (line+end, end+line, line[::-1]+end[::-1]):
                self.assertEqual(query("segments", p)["status"], relation)

    def test_invalid_rings(self):
        for ring in ([], [(0, 0)]*3, [(0, 0), (1, 0), (2, 0)],
                     [(0, 0), (2, 0), (1, 0), (1, 2)], [(0, 0), (0, 1), (1, 1), (0, 0)],
                     [(0, 0), (4, 0), (2, 1), (4, 4), (2, 1)],
                     [(0, 0), (2, 2), (0, 2), (3, 0)], [(0, 0), (4, 0), (2, 2), (2, 0), (0, 1)]):
            self.assertEqual(polygon([ring])["status"], "DEGENERATE")

    def test_holes(self):
        outer = [(0, 0), (10, 0), (10, 10), (0, 10)]
        hole = [(2, 2), (6, 2), (6, 6), (2, 6)]
        for p, status in [((3, 3), "IN_HOLE"), ((2, 3), "HOLE_BOUNDARY"), ((3, 2), "HOLE_BOUNDARY"),
                          ((10, 5), "BOUNDARY"), ((8, 2), "INSIDE"), ((11, 2), "OUTSIDE")]:
            self.assertEqual(polygon([outer[::-1], hole], p)["status"], status)
        for bad in ([(3, 3), (4, 3), (4, 4)], [(5, 5), (8, 5), (7, 7)],
                    [(6, 6), (8, 7), (7, 8)], [(0, 1), (1, 1), (1, 2)],
                    [(11, 0), (12, 0), (12, 1)], [(0, 0)]*3):
            # Validate even with a query obviously outside the outer ring.
            self.assertEqual(polygon([outer, hole, bad], (30, 30))["status"], "DEGENERATE")

    def test_real_sources(self):
        sources = read_sources(ROOT)
        facts, planar, spatial = analyze(sources)
        self.assertEqual(digest(encode(facts)), "e1e57de5a248096931ae704cb2ce9f5aede0bc67eba88e178ee33dda9241b2e8")
        self.assertEqual(facts["polygons"]["roads/0"]["hole_vertex_checks"], ["HOLE_BOUNDARY"]*2)
        self.assertEqual(facts["polygons"]["buildings/1"]["reason"], "REPEATED_VERTEX")
        for op, batch in (("orient2d", planar), ("orient3d", spatial)):
            for pts in batch:
                self.assertEqual(query(op, pts)["sign"], orientation(pts))
        for group in ("buildings", "roads"):
            rings = {}
            for i, part in enumerate(sources[1][group]):
                key = f"{group}/{i}"
                if key != "buildings/1":
                    rings[key] = (part["rings"] if group == "buildings" else part)[0]
            counts, contacts = Counter(), []
            for (left, a), (right, b) in combinations(rings.items(), 2):
                for i, (p, q) in enumerate(zip(a, a[1:] + a[:1])):
                    for j, (r, s) in enumerate(zip(b, b[1:] + b[:1])):
                        relation = parametric([p, q, r, s])
                        counts[relation] += 1
                        if relation != "DISJOINT":
                            contacts.append([left, i, right, j, relation])
            self.assertEqual(facts["outer_edge_pairs"][group], dict(counts=counts, contacts=contacts))

    def test_input_drift(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / LAYOUT
            target.parent.mkdir(parents=True)
            target.write_bytes((ROOT / LAYOUT).read_bytes() + b" ")
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                read_sources(Path(temp))
