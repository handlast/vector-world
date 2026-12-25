"""Offline, fail-closed adapter proof for emitted rectangular facade members only."""
import json, math, sys, hashlib
from itertools import combinations
from collections import Counter
from pathlib import Path
import vw183_extrusion_profile_contract as contract
import vw184_extrusion_sweep_prototype as sweep
import vw185_extrusion_manifold_oracle as oracle
import vw186_profile_edit_lineage as lineage
import vw187_surface_uv_continuity as uv
import vw188_event_cost_budget as budget

BASE='7a505ccd74d3570e982eacd9a4bc7ee198f22bf1'
MAX_BYTES=128*1024
MAX_MEMBERS=32
MAX_STEPS=2
MAX_EVENT_INPUT=8
def require(ok,reason):
    if not ok: raise ValueError(reason)
def bound(p):
    id=p['id']; poly=p['poly']; z=p['z']
    require(isinstance(id,str) and 0<len(id)<=128,'invalid_identity')
    require(len(poly)==4 and all(len(v)==2 for v in poly) and len(z)==2,'unsupported_shape')
    x0,y0=poly[0]; x1,y1=poly[2]; z0,z1=z
    require(all(isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) and abs(v)<=256 for v in (x0,y0,z0,x1,y1,z1)) and x0<x1 and y0<y1 and z0<z1,'invalid_or_out_of_range_box')
    require(poly==[[x0,y0],[x1,y0],[x1,y1],[x0,y1]],'noncanonical_rectangle')
    require(isinstance(p['origin'],list) and len(p['origin'])==2 and all(math.isfinite(v) for v in p['origin']) and math.isfinite(p['yaw']) and abs(p['yaw']/(math.pi/2)-round(p['yaw']/(math.pi/2)))<1e-8,'unsupported_transform')
    return (x0,y0,z0,x1,y1,z1)

def event_preflight(owner,k):
    require(type(k)==int and 1<=k<=MAX_STEPS and 4*k<=MAX_EVENT_INPUT,'event_batch_limit')
    r=budget.run_synthetic_event_probe(budget.BuildingLotSpec(owner,4,k),max_events=32,max_queue_capacity=64,max_rejected_samples=16)
    require(not r['storm_capped'] and not r['rejected_events_count'] and r['remaining_events']==0 and r['peak_queue']<=64 and len(r['rejected_samples'])<=16,'event_preflight_failed')
    return {k:r[k] for k in ('processed_events','peak_queue','rejected_events_count','preallocated_budget_bytes','rejected_log_bytes_budget')}

def mesh(p,state):
    x0,y0,z0,x1,y1,z1=bound(p); w=x1-x0; d=z1-z0; h=y1-y0; id=p['id']
    rows=state.segments
    require(1<=len(rows)<=MAX_STEPS and len({s.segment_id for s in rows})==len(rows) and all(s.alive and s.dh>0 and s.d_offset==0 and s.segment_id not in state.tombstones for s in rows) and abs(sum(s.dh for s in rows)-h)<1e-8,'unsupported_profile')
    fp=((x0,z0),(x1,z0),(x1,z1),(x0,z1))
    eb=event_preflight(id,len(rows))
    segs=tuple(contract.ProfileSegment(s.segment_id,s.dh,s.d_offset) for s in rows)
    c=contract.ExtrusionContract(id,fp,tuple(contract.EdgeProfile(f'e{i}',p0,fp[(i+1)%4],segs) for i,p0 in enumerate(fp)))
    require(contract.validate_contract(c)[0],'183_contract')
    ok,fs,m=sweep.sweep_extrude(fp,[sweep.SweepStep(s.segment_id,s.dh,s.d_offset) for s in segs])
    require(ok,'184_sweep')
    tris=[tuple((a,b+y0,c) for a,b,c in t) for t in sweep.faces_to_triangles(fs)]
    edges=Counter((a,b) for t in tris for a,b in zip(t,t[1:]+t[:1]))
    require(all(a!=b and n==1 and edges[b,a]==1 for (a,b),n in edges.items()),'exact_pairing')
    require(abs(sweep.mesh_signed_volume(tris)-w*d*h)<1e-7,'analytic_volume')
    expected={(x,y,z) for x in (x0,x1) for z in (z0,z1) for y in [y0]+[y0+sum(s.dh for s in rows[:j+1]) for j in range(len(rows))]}
    actual={p for t in tris for p in t}; require(actual==expected,'exact_source_vertices')
    digest=hashlib.sha256(json.dumps(sorted(tris),separators=(',',':')).encode()).hexdigest()
    # Verify every corner is on its authored boundary. Vertices in y may include the inserted seam.
    require(all((x in (x0,x1)) and (z in (z0,z1)) and y0-1e-8<=y<=y1+1e-8 for t in tris for x,y,z in t),'bbox_or_corner_mismatch')
    r=oracle.check_mesh_oracle(tris,member_ids=[id]*len(tris))
    require(r['ok'],'185:'+','.join(r['errors']))
    nodes=[(0.,0.)]
    for s in rows:nodes.append((nodes[-1][0]+s.dh,0.))
    # Actual measured member ring. Fixed 2m is a *diagnostic*, not its approved material mapping.
    P=2*(w+d); N=max(1,math.floor(P/2+.5)); fit=P/N; drift=abs(fit/2-1)
    def charts(t):
        ok,charts=uv.build_patches_continuous(fp,nodes,tile_m=t)
        require(ok,'187_builder')
        z=uv.max_seam_jump(charts,4,len(rows))
        require(z['ok'] and z['wrap_consistent'] and z['max_interior_jump']<=1e-8 and z['max_wrap_jump']<=1e-8,'187_adjacency')
        require(len(charts)==4*len(rows),'187_incomplete')
        return charts,z
    p0,z=charts(2.)
    phase=abs(P/2-round(P/2))
    patches,zfit=charts(fit)
    require(abs(P/fit-round(P/fit))<1e-9,'187_phase')
    # Verify sided mesh corners follow the chart indices before joining; caps remain uncharted.
    bykey={(q.edge_idx,q.seg_idx):q for q in patches}; idx={s.segment_id:i for i,s in enumerate(rows)}
    faceids=set()
    for f in fs:
        fullid=id+'/'+f.face_id
        require(fullid not in faceids,'duplicate_face_id');faceids.add(fullid)
        if f.kind=='wall':
            j=idx[f.step_id];e=f.edge_idx;a,b=fp[e],fp[(e+1)%4];y,t=nodes[j][0],nodes[j+1][0]
            require(f.verts==((a[0],y,a[1]),(a[0],t,a[1]),(b[0],t,b[1]),(b[0],y,b[1])),'187_corner_mapping')
            q=bykey.pop((e,j)); require(all(math.isfinite(v) for pair in (q.bl,q.tl,q.tr,q.br) for v in pair),'187_nonfinite_mapping')
    require(not bykey,'187_unused_chart')
    return {'triangles':len(tris),'triangle_sha256':digest,'volume_m3':round(w*d*h,8),'exact_directed_edge_count':sum(edges.values()),'faceids':sorted(faceids),'uv_walls':len(patches),'uv_cap_unassigned':len(fs)-len(patches),'fixed_2m_phase_gap':phase,'hypothetical_fit_period_m':fit,'hypothetical_fit_drift_pct':100*drift,'hypothetical_fit_phase_gap':abs(P/fit-round(P/fit)), 'uv_status':'FIXED_2M_PHASE_ONLY' if phase<1e-9 else 'WAIT_MATERIAL_POLICY','synthetic_event_preflight':eb}

def audit_member(p):
    box=bound(p); h=box[4]-box[1]
    state=lineage.ProfileLineageState(p['id']+'/profile',[lineage.SegmentNode('authored',h,0.)])
    base=mesh(p,state)
    ok,children=state.insert_kink('authored'); require(ok,'186_split')
    try: split=mesh(p,state)
    except ValueError as e:split={'blocked':str(e)}
    require(state.undo()[0],'186_undo')
    restored=mesh(p,state)
    require(base['triangle_sha256']==restored['triangle_sha256'] and base['volume_m3']==restored['volume_m3'] and base['triangles']==restored['triangles'] and not set(children)&{s.segment_id for s in state.segments},'186_undo_geometry_or_identity')
    require(mesh(p,state)==restored,'nondeterministic_repeat')
    return {'id':p['id'],'role':p['role'],'source_bounds':box,'origin':p['origin'],'yaw':p['yaw'],'base':base,'split':split,'undo':'same_exact_triangle_geometry_not_reused_children'}

def overlap_pairs(parts):
    # Only same-building, same local transform, exact axis-box interval overlap.
    # Never round touching pieces into overlaps. No union or collision interpretation.
    hits=[]
    for p,q in combinations(parts,2):
        require(p['origin']==q['origin'] and p['yaw']==q['yaw'],'mixed_transform')
        b,c=bound(p),bound(q)
        v=math.prod(max(0.,min(b[i+3],c[i+3])-max(b[i],c[i])) for i in range(3))
        if v>1e-8:
            tri=oracle.make_closed_box_tris(*b)+oracle.make_closed_box_tris(*c)
            check=oracle.check_mesh_oracle(tri,member_ids=[p['id']]*12+[q['id']]*12)
            hits.append({'a':p['id'],'b':q['id'],'overlap_m3':round(v,8),'product_gate':'BLOCKED_POSITIVE_BOX_OVERLAP','185_errors':check['errors'],'185_rejected':not check['ok'],'185_overlap_reason':any(s.startswith('overlapping_solids_components') for s in check['errors'])})
    return hits

def run(data):
    require(data['base']==BASE and data['seed']==11 and len(data['buildings'])==3,'wrong_source_scope')
    parts=[p for b in data['buildings'] for p in b['parts']]
    require(0<len(parts)<=MAX_MEMBERS and len({p['id'] for p in parts})==len(parts),'member_batch_limit_or_duplicate')
    out=[]
    for b in data['buildings']:
        results=[]
        for p in b['parts']:
            try: results.append(audit_member(p))
            except ValueError as e: results.append({'id':p['id'],'blocked':str(e)})
        out.append({'building_id':b['id'],'archetype':b['archetype'],'total_source_parts':b['totalParts'],'selected':len(b['parts']),'individual':results,'positive_overlap_pairs':overlap_pairs(b['parts'])})
    return {'status':'OFFLINE_COMPONENT_PREP_ONLY_PRODUCT_BLOCKED','base':BASE,'seed':11,'buildings':out,'limitations':['No full perimeter or assembled building accepted','No actual material atlas scale policy (VW339)','No gameplay/collision/render/eye parity','Synthetic bounded queue only, not production budget','Local axis-box source geometry, not arbitrary mesh or rotated transform proof']}
def main():
    if not __debug__:raise RuntimeError('optimized interpreter disabled')
    p=Path(sys.argv[1]);require(p.stat().st_size<=MAX_BYTES,'source_size_limit')
    data=json.loads(p.read_text()); print(json.dumps(run(data),indent=2,sort_keys=True))
if __name__=='__main__':main()
