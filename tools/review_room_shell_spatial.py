"""Independent VW-090 CPU/byte-level checks. Separate Python process per run (Linux RSS). No FPS."""
import json,sys,time,statistics,struct,hashlib,resource
from pathlib import Path
# This tool imports only the adjacent engine checkout.
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"engine"))
import numpy as np
import shibuya_ward_battle as w
import ward_interiors as wi
from test_room_shell_spatial_lifecycle import _populate_real_id_shells
from web_bridge import ArenaBridge
def rss_kib():
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1])
    return None

def stat(vals):return {'median':statistics.median(vals),'max':max(vals)}
def measured(fn):
    t=time.perf_counter_ns();c=time.process_time_ns();out=fn()
    return out,(time.perf_counter_ns()-t)/1e6,(time.process_time_ns()-c)/1e6
def bench(n,on):
    p=w.ShibuyaWardPack(w.DEFAULT_PACK_DIR,shell_spatial_index=on)
    r=wi.InteriorRoomRegistry()
    for bid in (wi.QFRONT_ID,wi.MAGNET_ID,wi.KOEN_DORI_ARCADE_ID):r.register_profile(wi.default_registry().get(bid).profile)
    rss0=rss_kib()
    a,setup,cpu=measured(lambda:_populate_real_id_shells(p,r,n,min_dist_from_origin=600))
    if len(a)!=n:raise AssertionError("not enough real building IDs")
    s=w.ShibuyaWardStreamer(p,interior_registry=r)
    pos=(24.,-27.);occ=((-10,-24),(33.6,-26))
    def build():
        (cx,cz),ks=s.compute_desired_battle_keys(*pos,occupied_points=occ)
        s.update_visual_window(cx,cz)
        return s.build_active_arrays(ks,*pos,occupied_points=occ)
    arr,cold,cold_cpu=measured(build)
    arrays={k:hashlib.sha256(np.ascontiguousarray(arr[k]).tobytes()).hexdigest() for k in ('pos','active','solid','mat','offsets','damage')}
    assert len(s.active_room_ids)==2 and len(s.active_furniture_ids)==7
    calls=dict(transition=lambda:s.interior_transition_needed(*pos,occupied_points=occ),occupied=lambda:p.occupied_interiors(occ),build=build)
    times={}
    for k,fn in calls.items():
        result,elapsed,c=measured(fn)
        samples=[measured(fn)[1:] for _ in range(8 if k=='build' else 30)]
        times[k]={'first':elapsed,'first_cpu':c,'wall':stat([x[0]for x in samples]),'cpu':stat([x[1]for x in samples])}
    # actual map shell arrays copied; compare same owners + geometrical bytes
    return dict(n=n,on=on,setup_ms=setup,setup_cpu=cpu,cold_ms=cold,cold_cpu=cold_cpu,
      timings=times,rooms=sorted(s.active_room_ids),furniture=sorted(s.active_furniture_ids),used=s.used_voxels,
      array_hashes=arrays,heavy=len(p._closed_interior_shells),indexed=len(p._interior_shell_index),
      raw_arrays=sum(a.nbytes for row in p._closed_interior_shells.values()for a in row[1:]),
      rss_kib=[rss0,rss_kib()],peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
      evictions=p.closed_shell_evictions,reloads=p.closed_shell_reloads,
      occupied=p.occupied_interiors(occ),transition=s.interior_transition_needed(*pos,occupied_points=occ),
      candidates=[s.last_transition_candidates,p.last_occupied_candidates])

def wire(on):
    t=w.WARD_SHELL_SPATIAL_INDEX.set(on)
    try:b=ArenaBridge('shibuya_ward_2025',materials1024=True)
    finally:w.WARD_SHELL_SPATIAL_INDEX.reset(t)
    try:
        st=b._ward_streamer; assert st.pack.shell_spatial_index_enabled()==on
        a=[]
        for name in ['full','static','single','swap','return']:
            if name=='single':b.game.rasterizer.offsets[0,0]+=1.
            if name in ('swap','return'):
                pos=(20,-270) if name=='swap' else (24,-27)
                (cx,cz),keys=st.compute_desired_battle_keys(*pos)
                st.update_visual_window(cx,cz);b._apply_ward_arrays(st.build_active_arrays(keys,*pos),rebuild_world=True)
            data=b.vector_frame(force_full=name=='full',include_actors=False)
            a.append(dict(label=name,bytes=len(data),header=struct.unpack_from('<6I',data)if data else None,
                 hash=hashlib.sha256(data).hexdigest(),rooms=sorted(st.active_room_ids),furniture=sorted(st.active_furniture_ids)))
        return dict(on=on,frames=a)
    finally:b.close()

if __name__=='__main__':
    method=sys.argv[1]
    on=bool(int(sys.argv[2]))
    print(json.dumps(bench(int(sys.argv[3]),on)if method=='bench' else wire(on)))
