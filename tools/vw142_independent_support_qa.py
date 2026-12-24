"""Independent city support-cache audit. A NO_GO finding is not a runtime pass."""
from __future__ import annotations
import argparse
from copy import deepcopy
from functools import partial
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import platform
import subprocess
import sys
import time

import numpy as np
import scipy

ROOT = Path(__file__).resolve().parents[1]
p = ROOT / 'tools' / 'VW-142-support-template-cache.py'
spec = importlib.util.spec_from_file_location('vw142_original', p)
M = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = M
spec.loader.exec_module(M)

def source():
    raw = subprocess.check_output(
        ['node', str(ROOT/'tools/VW-142-export-city-parts.mjs'),
         '--seed','11','--count','30'], cwd=ROOT)
    data = json.loads(raw)
    assert data['building_count'] == len(data['buildings']) == 30
    assert sum(len(b['parts']) for b in data['buildings']) == data['total_parts'] == 12641
    assert len({b['archetype'] for b in data['buildings']}) == 5
    for b in data['buildings']:
        assert len({p['id'] for p in b['parts']}) == b['part_count'] == len(b['parts'])
    return data, hashlib.sha256(raw).hexdigest()

def independent_edges(c, h, gap=-.065, touch=.018, *, exact_intersection=False):
    """Brute upper-triangle pair enumeration; no KDTree or original oracle calls."""
    i, j = np.triu_indices(len(c), k=1)
    if exact_intersection:
        # Physical intersection length, unlike summed radii overlap when one box contains another.
        ov = np.minimum(c[i]+h[i], c[j]+h[j])-np.maximum(c[i]-h[i], c[j]-h[j])
    else:
        ov = h[i]+h[j]-np.abs(c[i]-c[j])
    sel = (np.min(ov, axis=1) >= gap) & (np.count_nonzero(ov > touch, axis=1) >= 2)
    return set(zip(i[sel].tolist(), j[sel].tolist()))

def edge_set(neighbors):
    return {(i, j) for i, ns in enumerate(neighbors) for j in ns if i < j}

def independent_supported(edges, grounded, bearing, live):
    # Fixed-point load closure; no target adjacency representation/BFS reused.
    a, b = (np.asarray(x, dtype=int) for x in zip(*sorted(edges))) if edges else (np.empty(0,dtype=int),)*2
    reach = grounded & bearing & live
    carries = bearing[a] & bearing[b] & live[a] & live[b]
    while True:
        out = reach.copy()
        out[b[carries & reach[a]]] = True
        out[a[carries & reach[b]]] = True
        if np.array_equal(out, reach):
            break
        reach = out
    out = reach | (grounded & ~bearing & live)
    out[b[reach[a] & ~bearing[b] & live[b]]] = True
    out[a[reach[b] & ~bearing[a] & live[a]]] = True
    return out

def world(c, h, b, *, move=(0.,0.,0.), yaw=None):
    """Source grammar Y already contains base_y; only add placement's Y delta."""
    q = b['yaw'] if yaw is None else yaw
    cs, sn = math.cos(q), math.sin(q)
    matrix = np.array([[cs,0.,sn], [0.,1.,0.], [-sn,0.,cs]])
    center = c @ matrix.T + np.asarray((b['origin_xz'][0],0.,b['origin_xz'][1])) + move
    return center, h @ np.abs(matrix).T

def params(b):
    c,h,r,bm = M.compute_local_arrays(b)
    key = M.make_cache_key(c,h,r,bm,b['seed'],b['dimensions'])
    return c,h,r,bm,key

def inspect_geometry(data):
    out = []
    for b in data['buildings']:
        c,h,r,bm,key = params(b)
        assert np.isfinite(c).all() and np.isfinite(h).all() and (h>0).all()
        t = M.build_immutable_template(key,c,h,r,bm)
        local = independent_edges(c,h)
        proposed = edge_set(t.neighbors)
        wp,wh = world(c,h,b)
        source_box = independent_edges(wp,wh)
        assert source_box == local == proposed
        ward_correct = edge_set(M.ward_face_contacts(wp.tobytes(),wh.tobytes())[1])
        ward_input = M._make_ward_inputs(b, tuple(b['origin_xz']), b['base_y'], b['yaw'])
        ward_received = edge_set(M.ward_face_contacts(*ward_input)[1])
        rotated, rot_half = world(c,h,b,move=(80.,0.,-45.),yaw=b['yaw']+math.pi/2)
        assert independent_edges(rotated,rot_half) == local
        diagonal, diag_half = world(c,h,b,yaw=b['yaw']+math.pi/4)
        diag_aabb = independent_edges(diagonal,diag_half)
        neon_rule_only = independent_edges(wp,wh,gap=-.085,touch=.015,exact_intersection=True)
        base = b['base_y']
        original = M.ImmutableSupportTemplateCache().spawn_instance(
            t, owner_id=b['lot_id'], instance_id='original', origin_xz=tuple(b['origin_xz']),
            base_y=base, yaw=b['yaw'])
        expected_grounded = wp[:,1]-wh[:,1] <= base+.12
        independent_full = independent_supported(local,expected_grounded,bm,np.ones(len(c),dtype=bool))
        removed = tuple(np.flatnonzero(expected_grounded & bm)[:3].tolist())
        live = np.ones(len(c),dtype=bool)
        live[list(removed)] = False
        expected_dirty = independent_supported(local,expected_grounded,bm,live)
        # This source has y already baked in, so request base-relative center delta=0, floor=source base.
        corrected = M.ImmutableSupportTemplateCache().spawn_instance(
            t,owner_id=b['lot_id'],instance_id='control',origin_xz=tuple(b['origin_xz']),
            base_y=0.,yaw=b['yaw'],floor_y=base)
        assert np.array_equal(corrected.compute_supported_mask(), independent_full)
        corrected.apply_damage(removed)
        assert np.array_equal(corrected.compute_supported_mask(), expected_dirty)
        out.append(dict(lot=b['lot_id'],arch=b['archetype'],nodes=len(c),edges=len(local),
                        ward_correct_delta=len(ward_correct ^ local),
                        ward_orig_input_delta=len(ward_received ^ local),
                        yaw45_world_aabb_delta=len(diag_aabb ^ local),
                        neon_rule_on_city_delta=len(neon_rule_only ^ local),
                        original_world_y_error_m=float(np.max(np.abs(np.frombuffer(
                            ward_input[0],dtype=np.float64).reshape(-1,3)[:,1]-wp[:,1]))),
                        expected_grounded=int(expected_grounded.sum()), raw_grounded=int(original.grounded_mask.sum()),
                        expected_supported=int(independent_full.sum()),raw_supported=int(original.compute_supported_mask().sum()),
                        dirty_supported=int(expected_dirty.sum())))
    return out

def adversarial(data):
    b = data['buildings'][0]
    c,h,r,bm,k = params(b)
    cache = M.ImmutableSupportTemplateCache()
    t,_ = cache.get_or_build(k,c,h,r,bm)
    kwargs = dict(instance_id='new-mount',origin_xz=(2.,3.),base_y=0.,yaw=0.)
    clone = cache.spawn_instance(t,owner_id='a',**kwargs)
    clone.apply_damage([0]); clone.velocity[0] = 9.; clone.diagnostics['dirty'] = True
    fresh = cache.clone_instance(clone,new_owner_id='b',new_instance_id='fresh',
                                 new_origin_xz=(1.,2.),new_base_y=0.,new_yaw=1.)
    clean_clone = not (fresh.live_mask is clone.live_mask or fresh.damage_mask.any()
                       or fresh.velocity.any() or 'dirty' in fresh.diagnostics)
    recolor = deepcopy(b)
    recolor['parts'][0]['color'] ^= 0xffffff
    new_id = deepcopy(b)
    new_id['parts'][0]['id'] += ':replacement'
    same_role_color_key = params(recolor)[-1] == k
    same_geometry_new_id_key = params(new_id)[-1] == k
    shifted = c.copy()
    shifted[:,0] += 256.
    ret, stale_hit = cache.get_or_build(k,shifted,h,r,bm)
    stale_coordinates = stale_hit and not np.array_equal(ret.local_centers,shifted)
    shifted_key = M.make_cache_key(shifted,h,r,bm,b['seed']+1,b['dimensions'])
    t2,_ = cache.get_or_build(shifted_key,shifted,h,r,bm)
    ledger = M.DamageLedger('old-mount',t.topology_hash,(0,))
    unsafe_cross_layout = cache.restore_from_ledger(t2,ledger,**kwargs)
    unsafe_negative = cache.restore_from_ledger(t,M.DamageLedger('a',t.topology_hash,(-1,)),**kwargs)
    enabled_again = False
    try:
        t.local_centers.flags.writeable = True
        t.local_centers[0,0] += 10.
        enabled_again = True
    finally:
        t.local_centers.flags.writeable = False
    neighbor_before = len(t.neighbors[0])
    t.adj_csr.data = t.adj_csr.data.copy()
    t.adj_csr.data[:] = False
    csr_changed_separately = bool(not t.adj_csr.data.any() and neighbor_before and len(t.neighbors[0]) == neighbor_before)
    too_small = deepcopy(b)
    too_small['parts'][0]['id'] = too_small['parts'][1]['id']
    forged_duplicate_member_accepted = params(too_small)[-1] == k
    return dict(clean_clone=clean_clone,same_role_color_key=same_role_color_key,
                same_geometry_new_id_key=same_geometry_new_id_key,
                forged_duplicate_member_accepted=forged_duplicate_member_accepted,
                stale_lookup_key_returns_wrong_geometry=bool(stale_coordinates),
                wrong_geometry_seed_same_topology_restore=bool(unsafe_cross_layout.damage_mask[0]),
                negative_ordinal_deletes_last_member=bool(unsafe_negative.damage_mask[-1]),
                reversible_numpy_write_guard=enabled_again,mutable_csr_disagrees_with_neighbors=csr_changed_separately)

def compare_bench(data, n):
    """Compare identical role/ground/damage semantics (cached vs freshly built same model)."""
    rows = [(b,params(b)) for b in data['buildings']]
    cache = M.ImmutableSupportTemplateCache()
    for b,(c,h,r,bm,k) in rows:
        cache.get_or_build(k,c,h,r,bm)
    stages = {label: [] for label in
              ('uncached_full_with_key','warm_full_with_key','warm_full_prekey',
               'key_only','warm_restore_full_with_key','uncached_restore_full_with_key')}
    def measured(label,fn):
        start = time.perf_counter_ns()
        got = fn()
        stages[label].append((time.perf_counter_ns()-start)/1e6)
        return got
    for s in range(n):
        b,(c,h,r,bm,k) = rows[s % len(rows)]
        fresh_key = partial(M.make_cache_key,c,h,r,bm,b['seed'],b['dimensions'])
        k2 = measured('key_only',fresh_key)
        assert k2 == k
        pose = dict(instance_id=f'mount-{s}',origin_xz=(b['origin_xz'][0]+80.,b['origin_xz'][1]-45.),
                    base_y=0.,yaw=b['yaw']+math.pi/2,floor_y=b['base_y'])
        def trial(use_cache, use_prekey=False, restore=False):
            key = k if use_prekey else fresh_key()
            if use_cache:
                t,hit = cache.get_or_build(key,c,h,r,bm)
                assert hit
            else:
                t = M.build_immutable_template(key,c,h,r,bm)
            if restore:
                # Include identical verification, allocation, sparse writes and support solve.
                led = M.DamageLedger(b['lot_id'],t.topology_hash,tuple(range(0,min(5,len(c)))))
                inst = cache.restore_from_ledger(t,led,**pose)
            else:
                inst = cache.spawn_instance(t,owner_id=b['lot_id'],**pose)
            return t.topology_hash, inst.live_mask, inst.compute_supported_mask()
        pairs = [('uncached_full_with_key','warm_full_with_key',False),
                 ('uncached_restore_full_with_key','warm_restore_full_with_key',True)]
        for u,v,restore in pairs:
            runs = [(u,False),(v,True)]
            if s % 2: runs.reverse()
            results = [measured(name,partial(trial,enabled,restore=restore)) for name,enabled in runs]
            assert results[0][0]==results[1][0]
            assert all(np.array_equal(a,b) for a,b in zip(results[0][1:],results[1][1:]))
        measured('warm_full_prekey',partial(trial,True,True))
    return {k:dict(p50=float(np.percentile(v,50)),p95=float(np.percentile(v,95)),
                   max=max(v),samples=v) for k,v in stages.items()}

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path)
    p.add_argument('--samples',type=int,default=35)
    a=p.parse_args()
    if a.samples<30: p.error('use >=30 interleaved samples')
    data,sha=source()
    cases=inspect_geometry(data)
    adversarial_checks=adversarial(data)
    out=dict(scope='preview source boxes + CPU reference only, no city runtime',
             verdict='NO_GO',source_data_sha256=sha,n_samples=a.samples,time_unit='ms',
             environment=dict(python=platform.python_version(),numpy=np.__version__,scipy=scipy.__version__,
                              node=subprocess.check_output(['node','--version'],text=True).strip()),
             source_cases=cases,counterexamples=adversarial_checks,benchmark=compare_bench(data,a.samples))
    if a.out:
        a.out.write_text(json.dumps(out,indent=2,allow_nan=False)+'\n')
    report=dict(out,benchmark={k:{j:x for j,x in v.items() if j!='samples'} for k,v in out['benchmark'].items()})
    report.pop('source_cases')
    report['counts']={k:sum(bool(row[k]) for row in cases)
                      for k in ('ward_correct_delta','ward_orig_input_delta','yaw45_world_aabb_delta','neon_rule_on_city_delta')}
    report['supported_totals']={k:sum(row[k] for row in cases) for k in
                                ('expected_grounded','raw_grounded','expected_supported','raw_supported','dirty_supported')}
    print(json.dumps(report,indent=2,allow_nan=False))

if __name__=='__main__':
    main()
