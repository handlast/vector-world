"""Reproducible simulation -> serialized WebSocket payloads (no network/GPU)."""
from __future__ import annotations

import argparse
import json
import math
import platform
import time
import numpy as np

from sweep_course import DIRECTIONS, SCENE
from web_bridge import ArenaBridge
import vector_surface_relief


def command(bridge, direction):
    return {"type": "player_control", "actor_id":bridge.course.fighter.identifier,
            "skill_key":"1", "active":True, "view":"first_person",
            "yaw":math.atan2(-direction[0],-direction[1]), "pitch":0.}


def sample(bridge, stream, pulses):
    t0=time.perf_counter_ns()
    bridge.advance(1/60)
    t1=time.perf_counter_ns()
    vec=bridge.vector_frame(include_actors=False)
    t2=time.perf_counter_ns()
    state=bridge.public_state(seen_cut_pulses=pulses)
    payload=json.dumps(stream.encode(state),ensure_ascii=False,allow_nan=False,
                       separators=(",",":")).encode("utf-8")
    t3=time.perf_counter_ns()
    return [(t1-t0)*1.e-6,(t2-t1)*1.e-6,(t3-t2)*1.e-6,(t3-t0)*1.e-6],len(vec),len(payload)


def stats(times):
    return {**{f"p{q}":round(float(np.percentile(times,q)),4) for q in (50,95,99)},
            "max":round(float(np.max(times)),4),
            "over_16_67":int(np.count_nonzero(np.array(times)>1000/60))}


def run(which, repeat):
    reports=[]
    all_times=[]
    for _ in range(repeat):
        t0=time.perf_counter()
        bridge=ArenaBridge(SCENE,pilot=True,materials1024=True)
        try:
            stream=vector_surface_relief.SurfaceStream()
            pulses=set()
            launch_ms=round((time.perf_counter()-t0)*1000,3)
            first, initial, _=sample(bridge,stream,pulses)
            cmd=command(bridge,DIRECTIONS[which])
            t0=time.perf_counter()
            ack=bridge.apply_live_command(cmd)
            if not ack.get("ok"):
                raise RuntimeError(ack)
            work=bridge.course
            f0=bridge.game.elapsed
            tx=meta=0
            times=[]
            release_frame=None
            for i in range(600):
                frame,vec,aux=sample(bridge,stream,pulses)
                tx+=vec
                meta+=aux
                times.append(frame)
                if work.seq and release_frame is None:
                    release_frame=i
                if work.done is not None:
                    break
            elapsed=(time.perf_counter()-t0)*1000
            if work.done is None or work.work.covered!=7000 or work.broken!=(146,438)[which]:
                raise RuntimeError(work.status())
            if not np.array_equal(bridge._last_sent_env_active,
                                  bridge.game.rasterizer.active[:bridge._vector_env_count]):
                raise RuntimeError("VEC1 render state diverged")
            reports.append({"launch_ms":launch_ms,"initial_vec1_bytes":initial,
                "first_full_frame_ms":round(first[-1],4),"vectors":bridge._vector_env_count,
                "sim_s":round(bridge.game.elapsed-f0,4),"cpu_wall_ms":round(elapsed,4),
                "release_frame_ms":round(times[release_frame][-1],4),
                "vec1_delta_bytes":tx,"json_bytes":meta,"frames":len(times),
                **{k:v for k,v in work.status().items() if k in
                    ("bands_completed","seconds","columns","damage","tests","tiles","removed","slices")}})
            all_times.extend(times)
        finally:
            bridge.close()
    return {"direction":DIRECTIONS[which],"runs":reports,"ticks":len(all_times),
            "ms":{name:stats(row) for name,row in zip(
                ("advance","vec1","state_json","server_total"),zip(*all_times))}}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeat",type=int,default=3)
    args=parser.parse_args()
    if not 1<=args.repeat<=50:
        parser.error("repeat must be in [1,50]")
    print(json.dumps({"profile":"60 Hz fixed step: ArenaBridge + VEC1 + surface delta JSON; no network, client, GPU or sleep",
        "python":platform.python_version(),"numpy":np.__version__,
        "axes":[run(i,args.repeat) for i in (0,1)]},indent=2))
