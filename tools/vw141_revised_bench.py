"""Microbenchmark VW-141's standalone state model on a 112+64 resident batch."""
import argparse
import json
import math
from pathlib import Path
import statistics
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
from vw141_rigid_residency_contract import FragmentSnapshot, LogicalOwner, RigidResidencyPool

def run(samples):
    p=RigidResidencyPool(ordinary_capacity=112,reserve_capacity=64)
    for i in range(176):
        p.admit_live(FragmentSnapshot(LogicalOwner("bench","0,0","test",str(i)),"g","fall",
                  (0,9,0),(.4,6,0),(2.1,-1.4,0),(0,0,.4),((0,.1,0),),.5,
                  remaining_lifetime_s=4.2))
    result={k:[] for k in ("unload","restore","encode_json","decode_json")}
    for rep in range(samples+2):
        t=time.perf_counter_ns()
        p.unload_chunk("0,0")
        t1=time.perf_counter_ns()
        routes=p.restore_active_chunks({"0,0"})
        t2=time.perf_counter_ns()
        record=json.dumps(p.to_dict(),separators=(",",":"),allow_nan=False).encode()
        t3=time.perf_counter_ns()
        p=RigidResidencyPool.from_dict(json.loads(record))
        t4=time.perf_counter_ns()
        assert len(routes["restored_ordinary"])==112 and len(routes["restored_reserve"])==64
        if rep>=2:
            for k,x in zip(result,(t1-t,t2-t1,t3-t2,t4-t3)):
                result[k].append(x/1e6)
    return dict(scope="offline full batch in shared CPU, not frame time",samples=samples,
                checkpoint_bytes_last=len(record),raw_ms=result,summary_ms={
                  k:dict(p50=statistics.median(v),p95=sorted(v)[math.ceil(.95*len(v))-1],max=max(v))
                  for k,v in result.items()})

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--samples",type=int,default=35)
    args=p.parse_args()
    if not 1<=args.samples<=1000:
        p.error("samples must be in [1,1000]")
    print(json.dumps(run(args.samples),indent=2))
