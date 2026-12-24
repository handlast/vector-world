"""Reproducible offline benchmark: matched fixtures, warm processes, alternating versions."""
from time import perf_counter_ns
import json, math, platform, random, statistics, sys
from independent_geometry_qa import make_center, source_shape, SAMPLES
from fracture_oracle import HitEvent, apply_hit, init_fracture_state
from fracture_revised import init, apply

def summary(values):
    a=sorted(values)
    return {'n':len(a),'p50_ms':a[math.ceil(.50*len(a))-1],'p95_ms':a[math.ceil(.95*len(a))-1],'max_ms':a[-1]}

def run(rounds=50):
    fixtures=json.loads(SAMPLES.read_text())['samples']; rows={k:[] for k in ('legacy_center','new_center','legacy_sequence','new_sequence')}
    for i in range(rounds+3):
        rng=random.Random(805+i)
        for entry in fixtures:
            h=make_center(entry,'center',rng.randrange(50000));_,(a,b,A,B),_=source_shape(entry)
            seq=[HitEvent(str(k),a+(A-a)*rng.uniform(.15,.85),b+(B-b)*rng.uniform(.15,.85),
                          (A-a)*.06,(B-b)*.09,rng.randrange(50000)) for k in range(8)]
            for events,key in (([h],'center'),(seq,'sequence')):
                for old in ([True,False] if i%2==0 else [False,True]):
                    t=perf_counter_ns()
                    if old:
                        s=init_fracture_state(entry)
                        for ev in events: apply_hit(s,ev)
                    else:
                        s=init(entry)
                        for ev in events: s,_=apply(s,ev)
                    if i>=3:rows[('legacy_' if old else 'new_')+key].append((perf_counter_ns()-t)/1e6)
    return {'unit':'host CPU wall ms from state initialization through final event; no replay/GEOS/renderer/GPU/physics',
            'note':'Legacy public apply computes a SHA digest; revised public apply does not. Not a like-for-like kernel speedup, and not a frame budget.',
            'python':platform.python_version(),'platform':platform.machine(),'warmup_rounds':3,
            'measured_rounds':rounds,'sequence_events_per_sample':8,'distributions':{k:summary(v) for k,v in rows.items()},'raw_ms':rows}
if __name__=='__main__':print(json.dumps(run(),indent=2,allow_nan=False))
