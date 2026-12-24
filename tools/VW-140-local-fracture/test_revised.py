"""Independent source + GEOS regression of the revised stand-alone model."""
import copy, dataclasses, json, math, random, unittest
from independent_geometry_qa import Geometry, geometry_audit, make_center, impact_shape, source_shape, SAMPLES
from fracture_oracle import HitEvent
import fracture_revised as f

SAMPLES_LIST=json.loads(SAMPLES.read_text())['samples']
WALL=SAMPLES_LIST[0]
def evt(e,name,x,y,w,h,seed,kind='local',angle=32):
    _,(a,b,A,B),_=source_shape(e)
    return HitEvent(name,a+x*(A-a),b+y*(B-b),w*(A-a),h*(B-b),seed,kind,angle)
def checks(e,s,events):
    with Geometry() as g:
        audit=geometry_audit(g,e,s,events)
        face,_,_=source_shape(e); remain=g.poly(face)
        expected={}
        for h in events:
            evt0=f.Event.from_input(h)
            if h.hit_id in expected:
                if expected[h.hit_id][0]!=evt0: raise AssertionError('conflicting external witness')
                continue
            region=impact_shape(g,e,h)
            area=g.area(g.op('Intersection',remain,region))
            expected[h.hit_id]=(evt0,area)
            remain=g.op('Difference',remain,region)
        if len(expected)!=len(s.journal): raise AssertionError('journal length mismatch')
        for rec,(ev,area) in zip(s.journal,expected.values()):
            if rec.event!=ev or abs(rec.removed-area)>1e-8:
                raise AssertionError('event witness/area mismatch')
    for k,v in audit['checks'].items():
        if k!='pixel_collision_dust_geometry' and v is not True:
            raise AssertionError((k,audit))
    if abs(audit['volume_if_debris_uses_declared_polygon_and_full_thickness_over_ledger_m3'])>1e-8:
        raise AssertionError('debris ledger/geometry mismatch')
    if not f.replay_matches(e,s): raise AssertionError('journal replay mismatch')
    return audit

class Tests(unittest.TestCase):
    def test_five_source_exact_prisms(self):
        for e in SAMPLES_LIST:
            h=make_center(e); s,status=f.apply(f.init(e),h)
            self.assertEqual(status,'fractured'); checks(e,s,[h])
            self.assertIs(f.apply(s,h)[0],s)

    def test_oblique_then_empty_corner(self):
        a=evt(WALL,'a',.72,.72,0,0,303,'oblique'); b=evt(WALL,'b',.86,.89,.035,.025,443)
        s,_=f.apply(f.init(WALL),a); t,result=f.apply(s,b)
        self.assertEqual(result,'miss'); self.assertIs(t.intact_pieces,s.intact_pieces)
        self.assertIs(t.shards,s.shards); self.assertEqual(t.journal[-1].removed,0)
        checks(WALL,t,[a,b])

    def test_holes_overlap_disjoint_repeat(self):
        for x in (.25,.5,.75):
            a=evt(WALL,'a',.25,.5,.16,.16,42); b=evt(WALL,'b',x,.5,.16,.16,43)
            s,_=f.apply(f.init(WALL),a); s,bstatus=f.apply(s,b)
            self.assertEqual(bstatus,'miss' if x==.25 else 'fractured'); checks(WALL,s,[a,b])

    def test_source_poly_not_bounds(self):
        e=copy.deepcopy(WALL); e['plane_axes']=['x','y']; e['member']['poly']=[[-2,0],[3,0],[2,3],[-1,4]]
        self.assertEqual(len(f.init(e).original.poly),4)
        a=make_center(e);s,_=f.apply(f.init(e),a);checks(e,s,[a])
        e['plane_axes']=['z','y']; self.assertRaises(ValueError,f.init,e)

    def test_changed_payload_even_for_misses_and_conflicts_atomic(self):
        for x in (.5,10):
            a=evt(WALL,'x',x,.5,.17,.17,37); s,_=f.apply(f.init(WALL),a)
            self.assertEqual(f.apply(s,a),(s,'idempotent_noop'))
            b=dataclasses.replace(a,seed=99); self.assertEqual(f.apply(s,b),(s,'id_conflict'))

    def test_reject_nonfinite_invalid_budget(self):
        a=make_center(WALL);s=f.init(WALL)
        for change in [dict(cu=math.nan),dict(radius_v=-1),dict(kind='other'),dict(hit_id=''),dict(shard_count=1000)]:
            self.assertRaises(ValueError,f.apply,s,dataclasses.replace(a,**change))
        from unittest.mock import patch
        with patch.object(f,'MAX_PIECES',1):
            self.assertEqual(f.apply(s,a),(s,'budget_exceeded'))
        with patch.object(f,'MAX_EVENTS',0):
            self.assertEqual(f.apply(s,a),(s,'budget_exceeded'))

    def test_geom_mutation_wrong_owner_and_wrong_depth_cannot_pass(self):
        a=make_center(WALL);s,_=f.apply(f.init(WALL),a); x,y,*rem=s.shards
        for field,val in [('poly',x.poly),('hit_id','ghost'),('parent_id','ghost'),('depth1',y.depth1+.2)]:
            t=dataclasses.replace(s,shards=(x,dataclasses.replace(y,**{field:val}),*rem))
            self.assertFalse(f.replay_matches(WALL,t)); self.assertRaises(AssertionError,checks,WALL,t,[a])
        t=dataclasses.replace(s,journal=(dataclasses.replace(s.journal[0],removed=-1),))
        self.assertFalse(f.replay_matches(WALL,t))

    def test_empty_footprint_dust_and_complete_cut(self):
        a=evt(WALL,'tiny',.6,.4,0,.05,12); s,status=f.apply(f.init(WALL),a);self.assertEqual(status,'miss')
        b=evt(WALL,'all',.5,.5,1,1,55); s,status=f.apply(s,b);self.assertEqual(status,'fractured')
        self.assertFalse(s.intact_pieces); checks(WALL,s,[a,b])

    def test_seeded_mixed_sequences_against_geos(self):
        # Exact event list externally supplied to GEOS, never read result areas from generator.
        for k,e in enumerate(SAMPLES_LIST):
            rng=random.Random(290+k);s=f.init(e);events=[]
            for i in range(12):
                kind='oblique' if i in (3,9) else 'local'; x=rng.uniform(.10,.9);y=rng.uniform(.10,.9)
                ev=evt(e,str(i),x,y,.08,.15,rng.randrange(20000),kind,rng.uniform(-180,180))
                s,_=f.apply(s,ev);events.append(ev)
                checks(e,s,events)

if __name__=='__main__': unittest.main(verbosity=2)
