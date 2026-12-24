"""Standalone; uses actual generator output, not fixtures pretending to be the running game."""
import copy,math,sys,unittest
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import vw142_exact_check as audit
import vw142_exact_support as m

class Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=audit.source()
    def test_source(self):
        self.assertEqual(len(self.data),30)
        self.assertEqual(sum(len(b['rows']) for b in self.data),12641)
        self.assertEqual(len({b['kind'] for b in self.data}),5)
    def test_against_independent_world_and_local_geometry(self):
        summary=[audit.row_check(b) for b in self.data]
        self.assertEqual(sum(x['ground'] for x in summary),771)
        self.assertEqual(sum(x['supported'] for x in summary),9411)
        self.assertEqual(sum(x['dirty_supported'] for x in summary),9307)
        self.assertEqual(sum(bool(x['yaw45_world_aabb_delta']) for x in summary),30)
    def test_identifiers_revisions_atomic_and_rollback(self):
        checks=audit.controls(self.data[0])
        self.assertGreaterEqual(len(checks),30)
    def test_exact_intersection_not_radius_sum(self):
        # Thin contained 1 cm element: two genuine face spans are required.
        a=np.array([[0.,0.,0.],[.10,.10,1.],[.2,.2,.2]])
        b=np.array([[1.,1.,1.],[.11,.11,2.],[.8,.8,1.+.085]])
        self.assertEqual(m.adjacency(a,b),((2,),(),(0,)))
    def test_role_does_not_bridge_unsupported_side(self):
        b=copy.deepcopy(self.data[0]);b['rows']=[
          ['bottom','concrete',0,0,0,0,1,1,1],['middle','glass',0,0,1,0,1,2,1],
          ['top','concrete',0,0,2,0,1,3,1]]
        j=m.Journal();j.open_scene('city',1)
        a=j.mount(m.Binding('city',1,'a'),1,b,(0,0,0,0),0)
        self.assertEqual(a.supported,{'bottom','middle'})
        self.assertFalse(j.damage(a,['bottom']).supported)
    def test_new_geometry_same_adjacency_cannot_replay_old_ledger(self):
        old=self.data[0];j=m.Journal();j.open_scene('x',4);b=m.Binding('x',4,'z')
        a=j.mount(b,1,old,old['pose'],old['pose'][1]);l=j.unmount(a)
        new=copy.deepcopy(old);new['rows'][0][2]^=1
        with self.assertRaises(ValueError):j.mount(b,3,new,new['pose'],new['pose'][1],l)
        self.assertEqual(j.mount(b,2,old,old['pose'],old['pose'][1],l).supported,a.supported)

if __name__=='__main__':unittest.main()
