import json, math, sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools/extrusion_prep'))
import compose

def box(id='test',x=0):
    return {'id':id,'role':'test','origin':[0.,0.],'yaw':0.,'poly':[[x,0.],[x+4.,0.],[x+4.,4.],[x,4.]],'z':[0.,4.]}

class OfflineExtrusion(unittest.TestCase):
    def test_supported_single_rectangle(self):
        r=compose.audit_member(box())
        self.assertEqual(r['base']['triangles'],12)
        self.assertEqual(r['split']['triangles'],20)
        self.assertEqual(r['base']['volume_m3'],64)
        self.assertEqual(r['base']['uv_status'],'FIXED_2M_PHASE_ONLY')
        self.assertEqual(r['undo'],'same_exact_triangle_geometry_not_reused_children')
    def test_invalid_inputs(self):
        p=box();p['poly'][3]=[1.,4.]
        with self.assertRaisesRegex(ValueError,'noncanonical_rectangle'):compose.audit_member(p)
        p=box();p['yaw']=float('nan')
        with self.assertRaisesRegex(ValueError,'unsupported_transform'):compose.audit_member(p)
        with self.assertRaisesRegex(ValueError,'event_batch_limit'):compose.event_preflight('test',3)
    def test_real_overlap_gate_policy(self):
        r=compose.overlap_pairs([box('a'),box('b',3.2)])
        self.assertAlmostEqual(r[0]['overlap_m3'],12.8)
        self.assertEqual(r[0]['product_gate'],'BLOCKED_POSITIVE_BOX_OVERLAP')
        self.assertTrue(r[0]['185_rejected'])
        self.assertEqual(compose.overlap_pairs([box('c'),box('d',4.)]),[])

if __name__=='__main__':unittest.main()
