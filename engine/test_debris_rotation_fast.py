import math
import unittest

import numpy as np

from scene_destruction import _rotate_local_pts


class DebrisRotationParity(unittest.TestCase):
    def test_closed_form_matches_previous_rotation(self):
        rng=np.random.default_rng(45)
        for count in (1, 2, 12, 64):
            for _ in range(30):
                pts=rng.normal(size=(count,3)).astype(np.float32)
                omega=rng.normal(size=3).astype(np.float32)*8
                dt=float(rng.uniform(.002,.08))
                speed=float(np.linalg.norm(omega))
                x,y,z=omega/speed
                k=np.array(((0,-z,y),(z,0,-x),(-y,x,0)),np.float32)
                expected=pts @ (np.eye(3,dtype=np.float32)+math.sin(speed*dt)*k
                                 +(1-math.cos(speed*dt))*(k@k)).T
                np.testing.assert_allclose(_rotate_local_pts(pts,omega,dt),expected,rtol=1e-5,atol=8e-7)

    def test_zero_offset_single_voxel_skips_rotation(self):
        p=np.zeros((1,3),np.float32)
        self.assertIs(_rotate_local_pts(p,np.array([2,8,12],np.float32),.1),p)
