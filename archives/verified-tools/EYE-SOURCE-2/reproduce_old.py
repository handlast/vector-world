"""In a detached tree with EYE-STATIC-1 + original 350 and 351 R4 applied.
From that root run python3 -B - < /path/to/reproduce_old.py
"""
import hashlib
import json
import tempfile
from pathlib import Path

from tools.vw_toolchain.acceptance import run_acceptance
from tools.vw_visibility_350.verified_sources import REQUIRED_BUFFERS, VerifiedSourceRegistry


def demonstrate(root):
    reg = VerifiedSourceRegistry()
    for record in sorted(root.glob("*/*/record.json")):
        d = json.loads(record.read_bytes())
        try:
            reg.verify_and_register_record(record)
        except ValueError as exc:
            print(record.relative_to(root), d["world_id"], d["building_id"], d["seed"],
                  d["scene_revision"], d["source_bundle_sha256"], str(exc))
            assert str(exc) == "EMPTY_SOURCE_FIELD:world"
        else:
            raise AssertionError("expected legacy schema failure")
    assert len(list(root.glob("*/*/record.json"))) == 6
    with tempfile.TemporaryDirectory() as tmp:
        bad = Path(tmp)
        buffers = {}
        for name in REQUIRED_BUFFERS:
            f = bad / (name + ".bin")
            f.write_bytes(b"not real geometry")
            buffers[name] = dict(file=f.name, sha256=hashlib.sha256(f.read_bytes()).hexdigest())
        fake = bad / "record.json"
        fake.write_text(json.dumps(dict(world=d["world_id"], lot=d["building_id"], seed=d["seed"],
            revision=str(d["scene_revision"]), source_bundle=d["source_bundle_sha256"],
            buffers=buffers), sort_keys=True))
        src = reg.verify_and_register_record(fake)
        reg.assert_verified(src)
        print("LEGACY FALSE ACCEPT", src, len(buffers), "text files", buffers["position"])


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "fresh"
        report = run_acceptance(root)
        assert report["status"] == "STATIC_REFERENCE_PASS"
        demonstrate(root)
