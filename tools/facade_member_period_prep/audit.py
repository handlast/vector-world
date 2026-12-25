"""Strict offline per-member rectangular bottom-edge and material-cell diagnostics.
No continuous facade grouping, material authorization, texture/geometry writes, or runtime import.
"""
import json,math,sys
from pathlib import Path
from itertools import permutations
from collections import Counter

BASE='149ce7a9807f399219a0905b68eff081053c9367'
MAX_RECORDS=16000
MAX_BYTES=16*1024*1024
MAX_COORD=10000.
MATCH_TOL_M=1e-4
ROLE_PERIODS={
 'concrete':('CONCRETE',2.4,1.2),'precast':('CONCRETE',2.4,1.2),'parapet':('CONCRETE',2.4,1.2),
 'cladding':('CLADDING',.48,.22),'stone':('CLADDING',.48,.22),'tile':('CLADDING',.48,.22)
}
def require(ok, reason):
    if not ok:raise ValueError(reason)
def scalar(v):
    require(type(v) in (int,float) and math.isfinite(v) and abs(v)<=MAX_COORD,'invalid_numeric')
    return float(v)
def seq(v,n):
    require(isinstance(v,(tuple,list)) and len(v)==n,'invalid_sequence')
    return tuple(scalar(x) for x in v)
def identity(v):
    require(isinstance(v,str) and 0<len(v)<=200 and v==v.strip(),'invalid_identity')
    return v
def source_loop(p):
    """Accept the generator's exact canonical local XY rectangle. Do NOT infer a box from extrema."""
    require(isinstance(p,dict),'invalid_member')
    seed=p.get('seed');require(type(seed) is int and 0<=seed<=2**32-1,'invalid_seed')
    owner=identity(p.get('building'));id=identity(p.get('id'))
    require(id.startswith(owner+'/'),'owner_member_scope_mismatch')
    role=identity(p.get('role'));require(role in ROLE_PERIODS,'unsupported_role')
    family,u,v=ROLE_PERIODS[role]
    require(p.get('family')==family,'role_family_mismatch')
    poly=p.get('poly');require(isinstance(poly,(tuple,list)) and len(poly)==4,'nonrectangular_source')
    a,b,c,d=(seq(q,2) for q in poly)
    x0,y0=a;x1,y1=c
    require(x0<x1 and y0<y1 and b==(x1,y0) and d==(x0,y1),'noncanonical_rectangle')
    z0,z1=seq(p.get('z'),2);require(z0<z1,'nonpositive_depth')
    ox,oz=seq(p.get('origin'),2);yaw=scalar(p.get('yaw'))
    co,si=math.cos(yaw),math.sin(yaw)
    def transform(x,z):
        return (ox+co*x+si*z,y0,oz-si*x+co*z)
    loop=(transform(x0,z0),transform(x1,z0),transform(x1,z1),transform(x0,z1))
    require(len(set(loop))==4,'collapsed_rectangle')
    per=2*((x1-x0)+(z1-z0))
    require(math.isfinite(per) and per>0.,'invalid_perimeter')
    return (seed,owner,id),loop,per,(family,u,v)
def min_repeat(L,P):
    """Numerical feasibility only; no threshold authorization and never generate adjusted UVs."""
    require(type(L) in (float,int) and type(P) in (float,int) and math.isfinite(L) and math.isfinite(P) and 0<L<=8*MAX_COORD and .01<=P<=MAX_COORD,'out_of_range_period_input')
    ratio=L/P
    ns={max(1,math.floor(ratio)),max(1,math.ceil(ratio))}
    N=min(ns,key=lambda n:(abs(L/n/P-1.),n))
    return N,abs(L/N/P-1.)
def compare_bake(loop,p):
    raw=p.get('wallEdges')
    require(isinstance(raw,(list,tuple)) and len(raw)==4,'invalid_baked_wall_count')
    fs=[]
    for f in raw:
        require(isinstance(f,(list,tuple)) and len(f)==2,'invalid_baked_edge')
        a,b=seq(f[0],5),seq(f[1],5)
        require(a[:3]!=b[:3],'degenerate_baked_edge')
        fs.append((a,b))
    incidence=Counter(v[:3] for side in fs for v in side)
    require(len(incidence)==4 and all(n==2 for n in incidence.values()),'incomplete_baked_edge_cycle')
    require(len({frozenset((a[:3],b[:3])) for a,b in fs})==4,'duplicate_baked_edge')
    edges=list(zip(loop,loop[1:]+loop[:1]))
    def dist(e,f):
        a,b=e;c,d=(p[:3] for p in f)
        return min(max(math.dist(a,c),math.dist(b,d)),max(math.dist(a,d),math.dist(b,c)))
    max_error=min(max(dist(e,f) for e,f in zip(edges,order))for order in permutations(fs))
    require(max_error<=MATCH_TOL_M,'bake_source_endpoint_mismatch')
    pl=sum(math.dist(a[:3],b[:3])for a,b in fs)
    return pl,max_error
def audit_one(p):
    key,loop,L,mat=source_loop(p)
    baked_L,endpoint_error=compare_bake(loop,p)
    require(abs(L-baked_L)<=8*MATCH_TOL_M,'bake_source_perimeter_mismatch')
    family,U,V=mat
    N,err=min_repeat(L,U)
    bn,berr=min_repeat(baked_L,U)
    # UV data measured from existing bake only; cell phase is not visual periodicity.
    bycorner={}
    for edge in p['wallEdges']:
        for v in edge:bycorner.setdefault(tuple(v[:3]),[]).append(v[3])
    phase_gap=max(abs((a-b)/U-round((a-b)/U)) for a,b in bycorner.values())
    return {'seed':key[0],'building':key[1],'id':key[2],'family':family,'natural_period_u_m':U,'natural_period_v_m':V,
            'source_perimeter_m':L,'actual_baked_perimeter_m':baked_L,'max_endpoint_error_m':endpoint_error,
            'integer_n_hypothesis':N,'relative_period_error_hypothesis':err,
            'baked_n_hypothesis':bn,'baked_relative_period_error_hypothesis':berr,
            'actual_u_corner_cell_phase_gap_cycles':phase_gap,
            'status':'DIAGNOSTIC_ONLY_NO_SCALING'}
def audit(data):
    require(isinstance(data,dict) and data.get('base')==BASE and data.get('schema')=='offline-facade-member-capture-v1','wrong_capture')
    seed=data.get('seed');require(type(seed) is int and seed==11,'unsupported_capture_seed')
    owners=data.get('buildings');require(isinstance(owners,list) and len(owners)==30,'unsupported_building_count')
    owner_set={identity(v) for v in owners};require(len(owner_set)==30,'duplicate_building_id')
    rs=data.get('records');require(isinstance(rs,list) and 0<len(rs)<=MAX_RECORDS,'invalid_record_batch')
    excluded=data.get('excluded');require(isinstance(excluded,dict) and all(isinstance(k,str) and k not in ROLE_PERIODS and type(v)is int and v>=0 for k,v in excluded.items()),'invalid_excluded_counts')
    total=data.get('totalSourceParts');require(type(total)is int and total==len(rs)+sum(excluded.values()),'source_count_mismatch')
    seen=set();results=[]
    for p in rs:
        r=audit_one(p);key=(r['seed'],r['building'],r['id'])
        require(key not in seen and key[0]==seed and key[1]in owner_set,'duplicate_or_out_of_scope_identity')
        seen.add(key);results.append(r)
    return {'status':'OFFLINE_RECTANGULAR_MEMBER_DIAGNOSTIC_ONLY','base':BASE,'building_identity_scope_count':len(owner_set),
            'total_source_parts':total,'known_actual_baked_members':len(results),'unsupported_role_part_count':sum(excluded.values()),'unsupported_role_counts':excluded,
            'known_role_counts':dict(Counter(p['role']for p in rs)),
            'max_endpoint_error_m':max(r['max_endpoint_error_m']for r in results),
            'max_perimeter_error_m':max(abs(r['source_perimeter_m']-r['actual_baked_perimeter_m'])for r in results),
            'synthetic_2pct_threshold_count':sum(r['relative_period_error_hypothesis']<=.02 for r in results),
            'baked_2pct_threshold_count':sum(r['baked_relative_period_error_hypothesis']<=.02 for r in results),
            'max_mathematical_period_error':max(r['relative_period_error_hypothesis']for r in results),
            'existing_u_corner_phase_gap_gt_point01_count':sum(r['actual_u_corner_cell_phase_gap_cycles']>.01 for r in results),
            'members':results,'whole_facade':'NOT_IMPLEMENTED','uv_changes':'NONE','render_or_gameplay_claim':'NONE'}
def main():
    p=Path(sys.argv[1]);require(p.stat().st_size<=MAX_BYTES,'input_byte_limit')
    data=json.loads(p.read_text()); print(json.dumps(audit(data),indent=2,sort_keys=True,allow_nan=False))
if __name__=='__main__':main()
