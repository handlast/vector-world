"""Build optional TW appearance sidecar from the authored TG12 JSON, never infer roles."""
import argparse
import base64
import hashlib
import json
import struct
from pathlib import Path


def build(bundle, root):
    if bundle.get("schema") != "tg_vw_sample_bundle.v1":
        raise ValueError("unrecognized TG12 export")
    samples = {s["sample_id"]: s for s in bundle["samples"]}
    roles = sorted(bundle["palette"])
    if len(roles) > 256:
        raise ValueError("too many roles")
    lut = {r: i for i, r in enumerate(roles)}
    out = {"schema": 1, "roles": roles, "samples": {}}
    for item in json.loads((root / "manifest.json").read_bytes()):
        name = item["id"]
        s = samples[name]
        raw = (root / (name + ".vec1")).read_bytes()
        n = item["voxels"]
        core = {k: v for k, v in s.items() if k not in ("canonical_sha256", "generation_ms")}
        canonical = json.dumps(core, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        if (hashlib.sha256(canonical.encode("utf-8")).hexdigest() != item["source"] or
            s["canonical_sha256"] != item["source"] or
            hashlib.sha256(raw).hexdigest() != item["sha256"] or
            struct.unpack_from("<6I", raw) != (0x31434556, 21, n, n, 0, 0) or
            len(raw) != 24 + 18*n or len(s["voxels"]) != n):
            raise ValueError(f"{name}: wrong source/frame")
        labels = bytearray()
        for i, v in enumerate(s["voxels"]):
            xyz = struct.unpack_from("<3f", raw, 24 + i*12)
            rgb = raw[24 + 12*n + 4*i:27 + 12*n + 4*i]
            mat16, = struct.unpack_from("<H", raw, 24 + 16*n + i*2)
            if (xyz != (v["x"], v["y"], v["z"]) or
                rgb != bytes.fromhex(v["color"].lstrip("#")) or
                mat16 != v["mat16"]):
                raise ValueError(f"{name}[{i}]: wire/author mismatch")
            labels.append(lut[v["role"]])
        out["samples"][name] = {"sha256": item["sha256"], "source": item["source"],
                                "labels": base64.b64encode(labels).decode()}
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("tg12_bundle", type=Path)
    ap.add_argument("--root", type=Path, default=Path("web/tw-buildings"))
    args = ap.parse_args()
    (args.root / "surface-roles.json").write_text(
        json.dumps(build(json.loads(args.tg12_bundle.read_bytes()), args.root), indent=2) + "\n",
        encoding="utf-8")
