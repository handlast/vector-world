import copy,math,random,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools/facade_member_period_prep'))
import audit

def fixture():
    p={'seed':11,'building':'house','id':'house/wall','role':'concrete','family':'CONCRETE',
       'origin':[2.,-4.],'yaw':.27,'poly':[[0.,0.],[4.,0.],[4.,6.],[0.,6.]],'z':[0.,3.]}
    _,loop,_,_=audit.source_loop(p)
    p['wallEdges']=[[list(a)+[0.,0.],list(b)+[1.,0.]] for a,b in zip(loop,loop[1:]+loop[:1])]
    return p
class MemberPrep(unittest.TestCase):
    def test_true_width_depth_not_height(self):
        p=fixture();r=audit.audit_one(p)
        self.assertAlmostEqual(r['source_perimeter_m'],14.)
        self.assertAlmostEqual(r['actual_baked_perimeter_m'],14.)
        self.assertEqual(r['status'],'DIAGNOSTIC_ONLY_NO_SCALING')
        self.assertNotIn('adapted_period_m',r)
        self.assertEqual(len(audit.ROLE_PERIODS),6)
    def test_seed_identity_scope(self):
        p=fixture();d={'schema':'offline-facade-member-capture-v1','base':audit.BASE,'seed':11,'buildings':['house']+[str(i)for i in range(29)],'excluded':{},'totalSourceParts':2,'records':[p,p]}
        with self.assertRaisesRegex(ValueError,'duplicate_or_out_of_scope_identity'):audit.audit(d)
        for key in ('building','id','seed'):
            q=copy.deepcopy(p);del q[key]
            with self.subTest(key=key),self.assertRaises(ValueError):audit.audit_one(q)
        q=copy.deepcopy(p);q['id']='another/wall'
        with self.assertRaisesRegex(ValueError,'owner_member_scope'):audit.audit_one(q)
    def test_malformed_source_rejects_without_bounding_box_laundering(self):
        for coords in ([[0,0],[0,2],[4,2],[4,0]],[[0,0],[4,4],[0,4],[3,0]],[[0,0],[4,3],[2,4]],[[0,0],[4,0],[4,4],[0,0]],[[False,False],[True,False],[True,True],[False,True]],[[0,0],[4,0],[math.nan,4],[0,4]],[[0,0],[4,0],[4,4],[1,4]]):
            p=fixture();p['poly']=coords
            with self.subTest(coords=repr(coords)),self.assertRaises(ValueError):audit.audit_one(p)
        for key,val in [('z',[4.,0.]),('yaw',False),('origin',[2.,math.inf]),('family','CLADDING'),('role','glass')]:
            p=fixture();p[key]=val
            with self.subTest(key=key),self.assertRaises(ValueError):audit.audit_one(p)
        p=fixture();del p['origin']
        with self.assertRaises(ValueError):audit.audit_one(p)
    def test_invalid_baked_wall_proof(self):
        for mutate in (lambda e:e.pop(),lambda e:e.__setitem__(1,e[0]),lambda e:e[0][0].__setitem__(4,math.inf)):
            p=fixture();mutate(p['wallEdges'])
            with self.assertRaises(ValueError):audit.audit_one(p)
        p=fixture()
        for edge in p['wallEdges']:
            for v in edge:v[0]+=1
        with self.assertRaisesRegex(ValueError,'bake_source_endpoint_mismatch'):audit.audit_one(p)
    def test_N_selection_against_bounded_exhaustive_oracle(self):
        self.assertEqual(audit.min_repeat(4.64,3.2)[0],2)
        g=random.Random(339)
        for _ in range(5000):
            P=g.choice([.48,2.4]);L=(g.random()*200+.05)*P
            n,e=audit.min_repeat(L,P)
            truth=min(range(1,402),key=lambda k:abs(L/k/P-1.))
            self.assertEqual(n,truth);self.assertAlmostEqual(e,abs(L/truth/P-1.))
        for L,P in ((1.,0.),(float('inf'),1.),(True,1.),(1.,.00001)):
            with self.assertRaises(ValueError):audit.min_repeat(L,P)
if __name__=='__main__':unittest.main()
