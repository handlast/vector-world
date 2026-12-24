"""Reduce original TG-12 role records to geometry inputs for two rectangular shell fixtures."""
import argparse, hashlib, itertools, json
from pathlib import Path

def extract(s, expected):
    # TG-12 excludes the self-reported digest and timing from canonical source.
    core = {k: v for k, v in s.items() if k not in ("canonical_sha256", "generation_ms")}
    canonical = json.dumps(core, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    computed = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    if computed != expected["source"] or s["canonical_sha256"] != expected["source"]:
        raise ValueError("authoring bundle/manifest source mismatch")
    vox = s["voxels"]
    cells = [v for v in vox if v["role"] in ("wall_stone","wall_plaster","quoin")]
    layers = []
    for y,g in itertools.groupby(sorted(cells,key=lambda v:v["y"]), key=lambda v:v["y"]):
        g=list(g); box=[min(v["x"] for v in g), max(v["x"] for v in g), min(v["z"] for v in g), max(v["z"] for v in g)]
        if min(box[1]-box[0],box[3]-box[2]) < 2: continue # small dormer not an entire storey
        walls=[v["role"] for v in g if v["role"]!="quoin"]
        if not walls: continue
        mat=max(sorted(set(walls)),key=walls.count)
        if layers and layers[-1]["bounds"]==box and layers[-1]["hi"]==y-1 and layers[-1]["role"]==mat:
            layers[-1]["hi"]=y
        else: layers.append(dict(lo=y,hi=y,bounds=box,role=mat))
    terrain=sorted([[v["x"], v["z"],v["role"]] for v in vox if v["y"]==0])
    chimney=[v for v in vox if v["role"]=="chimney"]
    return dict(id=s["sample_id"],source=expected["source"],packet=expected["sha256"],bounds=s["bounds"],layers=layers,land=terrain,openings=[{k:o[k] for k in ("kind","min","max","opening_id")} for o in s["openings"]],chimney=([chimney[0]["x"],chimney[0]["z"]] if chimney else None))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("bundle");a=p.parse_args()
    web=Path(__file__).resolve().parents[1]/"web/tw-buildings"
    mani={s["id"]:s for s in json.loads((web/"manifest.json").read_text())}
    s=json.loads(Path(a.bundle).read_text())
    out=[]
    for sample in s["samples"]:
        if sample["sample_id"] not in ("gable_inn_2f","lakeside_cottage"):continue
        m=mani[sample["sample_id"]]
        if hashlib.sha256((web/(m["id"]+".vec1")).read_bytes()).hexdigest()!=m["sha256"]:raise ValueError("VEC1 hash mismatch")
        out.append(extract(sample,m))
    (web/"form/sources.json").write_text(json.dumps(out,separators=(",",":"))+"\n")
