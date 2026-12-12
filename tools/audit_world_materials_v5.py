"""Run with PYTHONPATH=engine from the repository root; intended for the V4.1 baseline shader."""
import collections as C, json,re,struct
from pathlib import Path
import numpy as np
from web_bridge import ArenaBridge
import scene_destruction as sd
b=ArenaBridge('tokyo_10km');g=b.game
sd._ensure_state(g)
n=b._vector_env_count; ids=b._vector_material
gs=g.world.entity.glyphs[:n]; pos=g.rasterizer.positions[:n]
bank=re.search(r'MAT_PBR\[64\].*?\((.*?)\n +\);',Path('web/vector_renderer.js').read_text(),re.S)[1]
params=[list(map(float,s.split(','))) for s in re.findall(r'vec4\(([^)]*)\)',bank)]
assert len(params)==64
owned=g.collision.vector_buildings.owner[:n]>=0
actors=np.zeros(n,dtype=bool)
for a in g.roster.base_actors.values():
 idx=np.asarray(a.glyph_indexes,dtype=np.intp)
 actors[idx[(idx>=0)&(idx<n)]]=True
active=np.asarray(g.rasterizer.active[:n]) & ~actors
frame=b.vector_frame(include_actors=False)
header=struct.unpack_from('<4sIIIII',frame)
raw=list(frame[-n:]); assert all(i==(j&63) for i,j in zip(ids,raw))
r=[]
for i in range(64):
 idx=np.flatnonzero((ids==i)&~actors); parts=C.Counter(gs[j].part for j in idx)
 phys=C.Counter(sd.classify_material(gs[j].part) for j in idx[g._destructible_env_mask[idx]])
 combos=C.Counter(f'{float(g._material_min_strength[j]):.3g}/{float(g._material_radius_scale[j]):.3g}/{sd.MATERIAL_PROFILES[sd.classify_material(gs[j].part)]["block_size"]:.3g}' for j in idx[g._destructible_env_mask[idx]])
 r.append(dict(id=i,count=len(idx),active=int(np.count_nonzero(active[idx])),actor_slots=int(np.count_nonzero((ids==i)&actors)),terrain=int(np.count_nonzero(g._terrain_env_mask[idx])),near=int(np.count_nonzero(np.max(abs(pos[idx][:,[0,2]]),axis=1)<=160)),solid=int(np.count_nonzero(b._vector_solid[idx])),owned=int(np.count_nonzero(owned[idx])),destructible=int(np.count_nonzero(g._destructible_env_mask[idx])),bonded=int(np.count_nonzero(g._bonded_mask[idx])),parts=dict(parts.most_common()),profiles=phys,physical_triplets=combos,pbr=params[i]))
state=b.public_state()
macro=state.get("macro_city",{})
macro_summary={
    "keys":sorted(macro),
    "skyline":len(macro.get("skyline", [])),
    "initial_chunks":len(macro.get("chunks", [])),
    "initial_proxy_buildings":sum(len(ch) for ch in macro.get("chunks", {}).values()),
}
out={'baseline':'40ed58824bc4cfcaf93beb3de3234e7a16fb9570','env_vectors':n,'used_slots':sum(o['count']>0 for o in r),'actor_slots':int(actors.sum()),'active_environment':int(active.sum()),'physical':C.Counter(sd.classify_material(gs[i].part) for i in np.flatnonzero(g._destructible_env_mask[:n])),'full_packet':dict(flags=header[1],bytes=len(frame),material_bytes=n),'rows':r,'macro':macro_summary}
if out['macro'] and isinstance(out['macro'],dict):out['macro']={key:len(value) if isinstance(value,list) else value for key,value in out['macro'].items() if key!="keys"}
print(json.dumps(out,ensure_ascii=False,indent=2))
b.close()
