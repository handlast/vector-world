import math
import random
import unittest

from long_sweep import Box, Grid, Ribbon, Traversal


class LongSweepTest(unittest.TestCase):
    def test_seams_dense_hotspot_caps_and_backward(self):
        rng = random.Random(22)
        boxes = [Box(rng.uniform(-7800,7800),rng.uniform(-7800,7800),24,18) for _ in range(17000)]
        boxes += [Box(128,0,10,4)]*117 + [Box(i*128,0,8,8) for i in range(-58,59)]
        boxes += [Box(3500,0,310,35),Box(7000,0,0,0),Box(7000.001,0,0,0)]
        grid = Grid(boxes)
        for dx, dz in ((1,0),(-1,0),(0,1),(.6,-.8),(-.7,-.3)):
            cast = Traversal(grid, Ribbon(0.,0.,dx,dz,7000.,.45))
            actual = []
            while not cast.exhausted:
                before = cast.visits, cast.hits
                cast.advance(actual.append,max_hits=7,max_visits=19)
                self.assertLessEqual(cast.visits-before[0],19)
                self.assertLessEqual(cast.hits-before[1],7)
            self.assertEqual(cast.covered,7000.)
            self.assertEqual(len(actual),len(set(actual)))
            self.assertEqual(sorted(actual),[i for i,b in enumerate(boxes) if cast.ribbon.intersects(b)])
            self.assertLess(cast.tests,len(boxes)//10)
            if dx==1:
                self.assertIn(len(boxes)-2, actual)
                self.assertNotIn(len(boxes)-1, actual)

    def test_invalid_and_strict_caps(self):
        for x in (math.inf, math.nan, 0.):
            with self.assertRaises(ValueError):
                Ribbon(0,0,x,0,7000,2)
        with self.assertRaises(ValueError):
            Traversal(Grid([]), Ribbon(0,0,1,0,7000,33))
        with self.assertRaises(ValueError):
            Grid([Box(0,0,385,2)])
        r = Ribbon(0,0,.6,.8,7000,2)
        self.assertTrue(r.intersects(Box(4200,5600,0,0)))
        self.assertFalse(r.intersects(Box(4200.6,5600.8,0,0)))
        self.assertFalse(r.intersects(Box(-.61,-.81,1.,.01)))
