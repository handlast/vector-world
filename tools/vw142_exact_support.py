"""Standalone CPU reference. Not used by playtest. Boxes on a common upright frame only."""
from __future__ import annotations
from collections import deque, OrderedDict
from hashlib import sha256
import json, math
from typing import NamedTuple
import numpy as np

BEARING=frozenset('stone concrete precast frame spandrel roof parapet tile cladding'.split())
NONBEARING=frozenset('glass sign awning lamp mullion railing hvac wood metal storefront'.split())
# Narrow phase matches geometric intersection lengths of the cited Neon BOX rule;
# labels are a city preview policy, NOT Neon's structural_role or Ward's solver.
RULE=('city-common-box/support-v2',.085,.015,.12,tuple(sorted(BEARING)),tuple(sorted(NONBEARING)))
def require(v,s):
    if not v: raise ValueError(s)
def finite(v):
    return type(v) in (int,float) and math.isfinite(v)
def txt(v):
    return isinstance(v,str) and bool(v)
def canonical(b):
    require(type(b) is dict and set(b)=={"schema","kind","seed","size","owner","pose","rows"},"unrecognized geometry or transform field")
    require(b['schema']=='city-common-box-v2' and txt(b['kind']),'unsupported geometry schema')
    seed=tuple(b['seed']); size=tuple(b['size'])
    require(len(seed)==2 and all(type(q) is int and 0<=q<=0xffffffff for q in seed),'seed')
    require(len(size)==4 and all(finite(q) and q>0 for q in size) and type(size[-1]) is int,'dimensions')
    rr=[]
    for r in b['rows']:
        require(len(r)==9,'box row schema')
        name, role, color,*v=r
        require(txt(name) and role in BEARING|NONBEARING,'unknown role or invalid member')
        require(type(color) is int and 0<=color<=0xffffff,'material color')
        require(all(map(finite,v)) and all(v[d+3]>v[d] for d in range(3)),'invalid box')
        rr.append((name,role,color,*map(float,v)))
    rr.sort(key=lambda r:r[0]); rows=tuple(rr)
    require(rows and len({r[0] for r in rows})==len(rows),'empty or duplicate ID')
    # No caller-supplied key. JSON frames strings structurally (':' and other chars unambiguous).
    payload=json.dumps([RULE,b['schema'],b['kind'],seed,size,rows],ensure_ascii=False,
                       separators=(',',':'),allow_nan=False).encode()
    return sha256(payload).hexdigest(),rows
def adjacency(lo,hi):
    """Broad phase swept X starts; exact signed INTERSECTION spans in all three axes.
    Bounded temporary arrays O(n) per row, not a broad-distance proxy."""
    n=len(lo); order=np.argsort(lo[:,0],kind='stable'); starts=lo[order,0]
    adj=[[] for _ in range(n)]
    for k,i in enumerate(order):
        # The broad upper bound is widened by one ULP; strict signs are decided below.
        top=np.nextafter(hi[i,0]+RULE[1],np.inf)
        end=starts.searchsorted(top,side='right'); js=order[k+1:end]
        if len(js):
            ov=np.minimum(hi[i],hi[js])-np.maximum(lo[i],lo[js])
            js=js[(ov>=-RULE[1]).all(axis=1)&((ov>RULE[2]).sum(axis=1)>=2)]
            ii=int(i); adj[ii].extend(js.tolist())
            for j in js: adj[j].append(ii)
    return tuple(tuple(sorted(ns)) for ns in adj)

class Template(NamedTuple):
    key:str; rows:tuple; neighbors:tuple; carries:tuple
def build(key,rows):
    lo=np.asarray([r[3:6] for r in rows]);hi=np.asarray([r[6:9] for r in rows])
    return Template(key,rows,adjacency(lo,hi),tuple(r[1] in BEARING for r in rows))
class Cache:
    def __init__(self,capacity=32):
        require(type(capacity) is int and 0<capacity<=256,'capacity')
        self._rows=OrderedDict(); self.cap=capacity
    def get(self,b):
        k,rows=canonical(b)
        t=self._rows.get(k)
        if t is not None:
            self._rows.move_to_end(k)
            return t,True
        t=build(k,rows);self._rows[k]=t
        if len(self._rows)>self.cap:self._rows.popitem(last=False)
        return t,False

class Binding(NamedTuple):
    scene:str; epoch:int; owner:str
class Ledger(NamedTuple):
    binding:Binding; key:str; generation:int; revision:int; cuts:tuple
class Mount(NamedTuple):
    binding:Binding; generation:int; template:Template; pose:tuple; floor:float
    damage:frozenset; supported:frozenset; revision:int
class Journal:
    """One scene owner per binding; latest generation + revision. No untrusted snapshots accepted."""
    def __init__(self,cache=None):
        self._heads={}; self._last={}; self._epochs={}; self.cache=cache if cache is not None else Cache()
    def open_scene(self,scene,epoch):
        require(txt(scene) and type(epoch) is int and epoch>abs(self._epochs.get(scene,0)),'stale scene epoch')
        if self._epochs.get(scene,0)>0:self.close_scene(scene,self._epochs[scene])
        self._epochs[scene]=epoch
    def mount(self,binding,generation,source,pose,floor,ledger=None,*,route='common-upright-boxes'):
        require(isinstance(binding,Binding) and txt(binding.scene) and txt(binding.owner) and
                type(binding.epoch) is int and binding.epoch>0,'binding')
        require(type(generation) is int and generation>0,'generation')
        require(route in ('common-upright-boxes','world-aabb-cardinal'),'unsupported route')
        p=tuple(pose);require(len(p)==4 and all(map(finite,p)) and finite(floor),'pose: upright unit yaw only')
        yaw=p[3]
        if route=='world-aabb-cardinal':
            require(yaw==round(yaw/(math.pi/2))*(math.pi/2),'noncardinal world AABB != physical box')
        prev=self._last.get(binding)
        require(self._epochs.get(binding.scene)==binding.epoch,'scene not open or retired')
        require(binding not in self._heads,'already live')
        t,_=self.cache.get(source)
        if prev is None:require(ledger is None,'foreign or stale ledger')
        else:
            require(generation>prev.generation and t.key==prev.key,'stale generation/changed template')
            require(type(ledger) is Ledger and type(ledger.binding) is Binding and
                    txt(ledger.binding.scene) and type(ledger.binding.epoch) is int and txt(ledger.binding.owner)
                    and type(ledger.generation) is int and type(ledger.revision) is int and
                    type(ledger.cuts) is tuple and all(txt(v) for v in ledger.cuts) and
                    ledger==prev,'snapshot not current for this binding')
        cuts=frozenset(() if prev is None else ledger.cuts)
        out=self._state(binding,generation,t,p,floor,cuts,0 if prev is None else prev.revision)
        self._heads[binding]=out
        return out
    @staticmethod
    def _state(b,g,t,p,floor,damage,revision):
        ids=tuple(r[0] for r in t.rows)
        require(all(txt(v) for v in damage) and damage <= frozenset(ids),'unknown member, ordinal or wrong type')
        live=tuple(i not in damage for i in ids)
        # Placement evaluated on each mount, including vertical offsets; reference flat ground plane only.
        ground=[r[4]+p[1] <= floor+RULE[3] and r[7]+p[1]>=floor-RULE[3] for r in t.rows]
        supported={i for i in range(len(ids)) if ground[i] and live[i]}
        q=deque(i for i in supported if t.carries[i])
        while q:
            i=q.popleft()
            for j in t.neighbors[i]:
                if live[j] and j not in supported:
                    supported.add(j)
                    if t.carries[j]: q.append(j)
        return Mount(b,g,t,p,floor,damage,frozenset(ids[i] for i in supported),revision)
    def damage(self,state,targets):
        require(self._heads.get(state.binding) is state,'stale write')
        require(isinstance(targets,(list,tuple,frozenset,set)) and all(txt(i) for i in targets),'stable ids only')
        cuts=state.damage|frozenset(targets)
        if cuts==state.damage:return state
        updated=self._state(state.binding,state.generation,state.template,state.pose,state.floor,cuts,state.revision+1)
        self._heads[state.binding]=updated
        return updated
    def unmount(self,state):
        require(self._heads.get(state.binding) is state,'stale departure')
        l=Ledger(state.binding,state.template.key,state.generation,state.revision,tuple(sorted(state.damage)))
        self._last[state.binding]=l;del self._heads[state.binding];return l
    def close_scene(self,scene,epoch):
        require(self._epochs.get(scene)==epoch,'unknown/current scene epoch required')
        self._epochs[scene]=-epoch  # keep the retired epoch as a tombstone until strictly newer session
        for records in (self._heads,self._last):
            for b in list(records):
                if (b.scene,b.epoch)==(scene,epoch):del records[b]
