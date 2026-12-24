"""Independent, vectorized all-pairs oracle and paired cold/warm benchmark on raw generator rows."""
import argparse, json, math, pathlib, subprocess, sys, time, copy, unittest
import numpy as np
import vw142_exact_support as m
ROOT=pathlib.Path(__file__).resolve().parents[1]
def source():
    return json.loads(subprocess.check_output(['node',str(ROOT/'tools/vw142_exact_city_boxes.mjs')]))
def edges(lo,hi):
    a,b=np.triu_indices(len(lo),1)
    o=np.minimum(hi[a],hi[b])-np.maximum(lo[a],lo[b])
    good=(np.min(o,axis=1)>=-.085) & ((o>.015).sum(axis=1)>=2)
    return set(zip(a[good].tolist(),b[good].tolist()))
def reached(rows,e,g,cuts):
    # Fixed-point edge propagation independent from queue traversal.
    if e:
        a,b=np.array(sorted(e)).T
    else: a,b=np.array([],int),np.array([],int)
    live=np.array([r[0] not in cuts for r in rows])
    carry=np.array([r[1] in m.BEARING for r in rows])
    mask=g & carry & live; route=live[a]&live[b]&carry[a]&carry[b]
    while True:
        nxt=mask.copy();nxt[b[route&mask[a]]]=True;nxt[a[route&mask[b]]]=True
        if np.array_equal(nxt,mask):break
        mask=nxt
    out=mask|(g&live&~carry)
    out[b[mask[a]&live[b]]]=True;out[a[mask[b]&live[a]]]=True
    return frozenset(r[0] for r,yes in zip(rows,out) if yes)
def contact_set(t):return {(i,j) for i,ns in enumerate(t.neighbors) for j in ns if i<j}
def row_check(src):
    j=m.Journal();j.open_scene('city',1);b=m.Binding('city',1,src['owner']);p=src['pose'];ground=p[1]
    live=j.mount(b,1,src,p,ground);t=live.template
    rr=sorted(src['rows']);lo=np.array([r[3:6] for r in rr]);hi=np.array([r[6:9] for r in rr])
    actual=contact_set(t);oracle=edges(lo,hi);assert oracle==actual
    g=(lo[:,1]+p[1]<=ground+.12)&(hi[:,1]+p[1]>=ground-.12)
    assert reached(rr,oracle,g,set())==live.supported
    cuts=[r[0] for r,ok in zip(rr,g) if ok and r[1] in m.BEARING][:3]
    damaged=j.damage(live,cuts);cl=j.mount(m.Binding('city',1,'clone'),1,src,p,ground)
    assert not cl.damage and cl.supported==live.supported
    assert damaged.supported==reached(rr,oracle,g,cuts)
    led=j.unmount(damaged);rem=j.mount(b,2,src,[p[0]+100,p[1],p[2]-17,p[3]+math.pi/4],ground,led)
    assert rem.template is t and rem.damage==damaged.damage and rem.supported==damaged.supported
    raised=j.mount(m.Binding('city',1,'float'),1,src,[p[0],p[1]+5,p[2],p[3]],ground)
    assert not raised.supported
    buried=j.mount(m.Binding('city',1,'buried'),1,src,[p[0],-1000,p[2],p[3]],ground)
    assert not buried.supported
    # Construct exact cardinal WORLD bounds by axis permutation/sign, not unchanged radii.
    c=(hi+lo)/2;h=(hi-lo)/2
    q=round(p[3]/(math.pi/2))%4
    rot=np.array([((1,0),(0,1)),((0,1),(-1,0)),((-1,0),(0,-1)),((0,-1),(1,0))])[q]
    wc=c.copy(); wh=h.copy()
    wc[:,[0,2]]=c[:,[0,2]]@rot.T+p[::2][:2];wc[:,1]+=p[1]
    wh[:,[0,2]]=h[:,[0,2]]@np.abs(rot).T
    assert edges(wc-wh,wc+wh)==oracle
    # At 45 degrees project all transformed 8 corners back onto common physical box basis.
    Y=p[3]+math.pi/4;s,c0=math.sin(Y),math.cos(Y);R=np.array([[c0,0,s],[0,1,0],[-s,0,c0]])
    corners=np.stack([np.where(bits,hi,lo) for bits in np.ndindex(2,2,2)],axis=1)
    wcorn=corners@R.T+p[:3]; projected=(wcorn-p[:3])@R
    local45=edges(projected.min(1),projected.max(1)); waabb=edges(wcorn.min(1),wcorn.max(1))
    assert local45==oracle
    return dict(owner=src['owner'],n=len(rr),edges=len(oracle),ground=int(g.sum()),
                supported=len(live.supported),cuts=len(cuts),dirty_supported=len(damaged.supported),
                cardinal_delta=0,yaw45_oriented_delta=0,yaw45_world_aabb_delta=len(waabb^oracle))
def controls(src):
    results=[]
    def reject(label,f):
        try:f()
        except (ValueError,KeyError,TypeError,AttributeError,IndexError):results.append(label)
        else:raise AssertionError(label+' accepted')
    j=m.Journal();j.open_scene('A',1);b=m.Binding('A',1,'building');p=src['pose'];floor=p[1]
    a=j.mount(b,1,src,p,floor);k=a.template.key;name=a.template.rows[0][0]
    def check_key(component,edit):
        x=copy.deepcopy(src);edit(x);assert j.cache.get(x)[0].key!=k;results.append(component)
    check_key('renamed member',lambda x:x['rows'][0].__setitem__(0,'replacement'))
    check_key('same-role different material',lambda x:x['rows'][0].__setitem__(2,x['rows'][0][2]^1))
    check_key('new dimensions below old rounding',lambda x:x['size'].__setitem__(0,x['size'][0]+1e-9))
    check_key('new geometry',lambda x:x['rows'][0].__setitem__(6,x['rows'][0][6]+.1))
    check_key('different seed',lambda x:x['seed'].__setitem__(1,x['seed'][1]^1))
    shuffled=copy.deepcopy(src);shuffled['rows'].reverse();assert j.cache.get(shuffled)==(a.template,True)
    results.append('source row order stability')
    bad=copy.deepcopy(src);bad['rows'][0][0]=bad['rows'][1][0]
    reject('unrecognized source transform',lambda:j.cache.get(dict(src,scale=2)))
    reject('duplicate id',lambda:j.cache.get(bad))
    reject('caller key forbidden',lambda:j.cache.get(src,k))
    reject('immutable adjacency',lambda:a.template.neighbors[0].__setitem__(0,500))
    reject('immutable geometry',lambda:a.template.rows[0].__setitem__(4,54))
    reject('ordinal -1',lambda:j.damage(a,[-1]))
    reject('mixed valid/foreign atomic',lambda:j.damage(a,[name,'wrong-id']))
    reject('noncardinal AABB route',lambda:j.mount(m.Binding('A',1,'c'),1,src,[0,0,0,math.pi/4],0,route='world-aabb-cardinal'))
    reject('pitch scale forbidden',lambda:j.mount(m.Binding('A',1,'c'),1,src,[0,0,0,0,2],0))
    reject('nonfinite pose',lambda:j.mount(m.Binding('A',1,'c'),1,src,[0,math.nan,0,0],0))
    reject('unknown solver',lambda:j.mount(m.Binding('A',1,'c'),1,src,p,0,route='ward'))
    reject('independent solver schema unknown',lambda:j.cache.get(dict(src,schema='poly')))
    a2=j.damage(a,[name]);assert a2.damage=={name} and j.damage(a2,[name]) is a2
    reject('stale handle write',lambda:j.damage(a,[name]))
    l=j.unmount(a2)
    reject('foreign owner ledger',lambda:j.mount(m.Binding('A',1,'foreign'),2,src,p,floor,l))
    reject('unauthorised generation',lambda:j.mount(b,1,src,p,floor,l))
    reject('changed damage ids',lambda:j.mount(b,2,src,p,floor,l._replace(cuts=(name,'unknown'))))
    reject('bool revision',lambda:j.mount(b,2,src,p,floor,l._replace(revision=True)))
    reject('old revision',lambda:j.mount(b,2,src,p,floor,l._replace(revision=0)))
    reject('new geometry same graph',lambda:j.mount(b,2,dict(src,seed=[7,9]),p,floor,l))
    reject('missing dirty ledger',lambda:j.mount(b,2,src,p,floor))
    a3=j.mount(b,2,src,p,floor,l);assert a3.damage=={name}
    l2=j.unmount(a3)
    reject('stale earlier mount snapshot',lambda:j.mount(b,3,src,p,floor,l))
    j.open_scene('A',2)
    reject('retired epoch',lambda:j.mount(b,3,src,p,floor,l2))
    reject('same owner new scene ledger',lambda:j.mount(m.Binding('A',2,'building'),3,src,p,floor,l2))
    fresh=j.mount(m.Binding('A',2,'building'),1,src,p,floor);assert not fresh.damage
    j.close_scene('A',2)
    reject('cannot reopen retired epoch',lambda:j.open_scene('A',2))
    # Original query key is not durable authority. Evicting immediate entries cannot remove a live journal.
    c=m.Cache(capacity=1);a,_=c.get(src);_,hit=c.get(dict(src,seed=[17,18]));assert not hit
    a2,hit=c.get(src);assert a2==a and not hit;results.append('bounded eviction rebuild')
    return results
def bench(rows,n):
    # Starts at already-resident parsed raw source rows, includes validation/sort/key, lookup/build, instance,
    # placement and support. Dirty round includes LAST ledger validation and fresh BFS, no motion/renderer.
    cached=m.Cache(); [cached.get(s) for s in rows]
    out={x:[] for x in ('cold_clean','warm_clean','cold_dirty','warm_dirty','key_only','clone_clean')}
    def timed(key,f):
        a=time.perf_counter_ns();v=f();out[key].append((time.perf_counter_ns()-a)/1e6);return v
    for i in range(n):
        s=rows[i%len(rows)];p=s['pose'];b=m.Binding('city',1,s['owner']);f=p[1]
        cuts=[s['rows'][0][0],s['rows'][3][0]]
        timed('key_only',lambda:m.canonical(s))
        for dirty in (False,True):
            values=[]
            for cold in ((False,True) if i%2 else (True,False)):
                cache=m.Cache() if cold else cached;j=m.Journal(cache);j.open_scene('city',1)
                if dirty:
                    old=j.mount(b,1,s,p,f);led=j.unmount(j.damage(old,cuts))
                    # Evicted cold vs resident warm; both use identical preexisting owner journal.
                    if cold:j.cache=m.Cache()
                else:led=None
                key=('cold_' if cold else 'warm_')+('dirty' if dirty else 'clean')
                a=timed(key,lambda:j.mount(b,2 if dirty else 1,s,p,f,led))
                values.append((a.template.key,a.supported,a.damage))
                if not dirty and not cold:
                    cl=timed('clone_clean',lambda:j.mount(m.Binding('city',1,'another'),1,s,p,f))
                    assert cl.template is a.template and cl.supported==a.supported
            assert values[0]==values[1]
    return {k:{'raw_ms':v,'p50':round(float(np.percentile(v,50)),4),'p95':round(float(np.percentile(v,95)),4),
               'max':round(max(v),4)} for k,v in out.items()}
def main():
    p=argparse.ArgumentParser();p.add_argument('--out',required=True);p.add_argument('--samples',type=int,default=35);a=p.parse_args()
    if a.samples<30:p.error('at least 30 interleaved samples')
    ss=source();assert len(ss)==30 and sum(len(s['rows']) for s in ss)==12641
    rows=[row_check(s) for s in ss];ctr=controls(ss[0]);b=bench(ss,a.samples)
    report=dict(verdict='OFFLINE_BOX_REFERENCE_ONLY',windows_gpu='UNTESTED',city_game='WAIT_INPUT',
                noncardinal_world_aabb='REJECTED',scope='single owner common-upright boxes; flat ground and role policy',
                totals={k:sum(x[k] for x in rows) for k in ('n','edges','ground','supported','cuts','dirty_supported')},
                source_rows=rows,negative_and_invariance_controls=ctr,bench=b)
    pathlib.Path(a.out).write_text(json.dumps(report,indent=2)+'\n');print(report['totals']);print(len(ctr))
    for k,v in b.items():print(k,*[v[x] for x in ('p50','p95','max')])
if __name__=='__main__':main()
