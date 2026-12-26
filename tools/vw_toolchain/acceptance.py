"""VW-425. Live, bounded R3 reference captures for offline static-building checks.

Only run_acceptance starts a session. There is no import path from a caller's
manifest, capture IDs, subprocess metadata, or old output to an independent pass.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
from pathlib import Path
from time import perf_counter, process_time

from .adapters.base import canonical_json_bytes, detect_node_binary, sha256_bytes
from .ir_validator import REQUIRED_SOURCE_FILES, validate_record_dir

ROOT = Path(__file__).resolve().parents[2]
BASE = "9b03fe4767bcee809bf2a7d79878bca23d84a215"
TREE = "0738805e6b949020a3b9575502c6ccff714609ed"
CAPTURE = "tools/vw_toolchain/capture_building.mjs"
WORLD = "tw-city-tokyo"


def _require(condition, reason):
    if not condition:
        raise ValueError(reason)


def _sources():
    """Pin both the executed entry and the files read by R3 to the reference tree."""
    paths = (*REQUIRED_SOURCE_FILES, CAPTURE, "tools/vw_toolchain/ir_validator.py",
             "web/tw-buildings/city/render.mjs")
    lines = subprocess.check_output(
        ["git", "--no-replace-objects", "ls-tree", TREE, "--", *paths],
        cwd=ROOT, text=True, timeout=15, env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
    )
    pins = {}
    for line in lines.splitlines():
        metadata, path = line.split("\t")
        data = (ROOT / path).read_bytes()
        oid = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
        _require(metadata.split()[2] == oid, f"source drift: {path}")
        pins[path] = oid
    _require(set(pins) == set(paths), "missing reference source")
    return pins


def _lots(node, seed, count):
    ids = json.loads(subprocess.check_output([
        node, "--input-type=module", "-e",
        "import {planDistrict} from './web/tw-buildings/city/district.mjs';"
        "console.log(JSON.stringify(planDistrict(+process.argv[1],+process.argv[2]).lots.map(l=>l.id)))",
        str(seed), str(count),
    ], cwd=ROOT, timeout=30))
    _require(len(ids) == len(set(ids)) == count, "incomplete or duplicate lots")
    if count == 10:
        _require(ids[:2] == ["nw_01", "ne_01"], "unexpected renderer lots")
        return ids[:2]
    return ids


def _files(directory):
    result = {}
    for path in directory.rglob("*"):
        _require(not path.is_symlink(), "linked evidence")
        if path.is_dir():
            continue
        _require(path.is_file() and path.stat().st_nlink == 1, "invalid evidence file")
        data = path.read_bytes()
        result[path.relative_to(directory).as_posix()] = {
            "bytes": len(data), "sha256": sha256_bytes(data),
        }
    return result


def _capture(node, directory, seed, count, lot, revision):
    directory.mkdir()
    command = [node, CAPTURE, "--repo-root", str(ROOT), "--out-dir", str(directory),
               "--seed", str(seed), "--count", str(count), "--building-id", lot,
               "--world-id", WORLD, "--scene-revision", str(revision)]
    start = perf_counter()
    with subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE) as child:
        try:
            stdout, _ = child.communicate(timeout=60)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
            raise
        _require(child.returncode == 0, f"capture failed: {lot}")
    evidence = _verify(directory, node, seed, count, lot, revision, json.loads(stdout))
    return {**evidence, "pid": child.pid, "command": command,
            "wall_ms": round((perf_counter() - start) * 1000, 3)}


def _verify(directory, node, seed, count, lot, revision, summary):
    """Content checks alone never establish independent execution."""
    files = _files(directory)
    record, buffers, checked = validate_record_dir(
        directory, repo_root=ROOT, node_bin=node, verify_generator=True,
    )
    identity = (record["world_id"], record["scene_revision"], record["seed"],
                record["district_count"], record["lot"]["id"], record["building_id"])
    _require(identity == (WORLD, revision, seed, count, lot, lot), "wrong capture identity")
    _require(checked["generator_binding"]["verified"] is True
             and checked["source_verification"]["verified_on_disk"] == len(REQUIRED_SOURCE_FILES)
             and checked["member_count"] > 0 and checked["triangle_count"] > 0,
             "unverified or empty coverage")
    binary = {}
    for name, digest in buffers.digests.items():
        suffix = "u32" if name in ("triangle_member", "index") else "f32"
        path = f"buffers/{name}.{suffix}"
        _require(record["buffers"][name]["path"] == path, "wrong channel path")
        binary[name] = {"bytes": buffers.byte_sizes[name], "sha256": digest}
        _require(files[path] == binary[name], "changed buffer")
    expected = {
        "ok": True, "seed": seed, "building_id": lot, "scene_revision": revision,
        "out_dir": str(directory), "record_path": str(directory / "record.json"),
        "source_bundle_sha256": record["source_bundle_sha256"],
        "record_sha256": files["record.json"]["sha256"], "record_bytes": files["record.json"]["bytes"],
        "buffers": binary, **{k: checked[k] for k in ("member_count", "vertex_count", "triangle_count")},
    }
    _require(len(files) == 8 and len(binary) == 7 and
             canonical_json_bytes({k: summary[k] for k in expected}) == canonical_json_bytes(expected),
             "capture disagrees with verified files")
    # Revision is checked above and on every member by R3. Strip ONLY that
    # changing field when comparing the complete restored semantic record.
    del record["scene_revision"]
    for member in record["members"]:
        del member["scene_revision"]
    return {
        "building_id": lot, "capture_cpu_ms": summary["cpu_ms"],
        "members": checked["member_count"], "triangles": checked["triangle_count"],
        "roles": checked["role_counts"], "lod": record["lod_tiers"],
        "source_bundle_sha256": record["source_bundle_sha256"], "files": files,
        "state_sha256": sha256_bytes(canonical_json_bytes(record)),
    }


def _check(root, plan, lots, stages):
    """Internal check over this invocation's captures, before returning to any observer."""
    _require(len(stages) == len(plan) and len(plan) in (3, 4) and lots, "incomplete stages")
    expected_files = {}
    states = []
    for stage, (name, seed, revision) in zip(stages, plan):
        _require((stage["stage"], stage["seed"], stage["revision"]) == (name, seed, revision),
                 "wrong stage order or revision")
        entries = stage["buildings"]
        _require([b["building_id"] for b in entries] == lots, "missing or duplicate building")
        for entry in entries:
            prefix = f"{name}/{entry['building_id']}/"
            _require(entry["members"] > 0 and entry["triangles"] > 0
                     and len(entry["files"]) == 8, "empty capture")
            expected_files.update({prefix + key: value for key, value in entry["files"].items()})
        states.append(entries)
    _require(_files(root) == expected_files, "files changed after capture")
    for group in zip(*states):
        first, *edits, restored = group
        _require(first["state_sha256"] == restored["state_sha256"], "A2 record differs")
        for path in first["files"]:
            if path.startswith("buffers/"):
                _require(first["files"][path] == restored["files"][path], f"A2 differs: {path}")
        positions = {b["files"]["buffers/position.f32"]["sha256"] for b in [first, *edits]}
        _require(len(positions) == 1 + len(edits), "no actual geometry change")


def run_acceptance(out_dir: Path, *, district: bool = False, with_c: bool = False) -> dict:
    """Capture two specific lots at count 10, or every lot at count 30."""
    start, cpu = perf_counter(), process_time()
    pins = _sources()
    _require(not os.environ.get("NODE_OPTIONS"), "disable Node preload options for verification")
    node, version = detect_node_binary()
    count = 30 if district else 10
    plan = [("A1", 11, 1), ("B", 17, 2)]
    if with_c:
        plan.append(("C", 23, 3))
    plan.append(("A2", 11, len(plan) + 1))
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=False)
    out = out.resolve(strict=True)
    lots = None
    stages = []
    for name, seed, revision in plan:
        current_lots = _lots(node, seed, count)
        if lots is None:
            lots = current_lots
        _require(current_lots == lots, "district coverage changed")
        stage = out / name
        stage.mkdir()
        captures = [_capture(node, stage / lot, seed, count, lot, revision) for lot in lots]
        stages.append({"stage": name, "seed": seed, "revision": revision, "buildings": captures})
    _check(out, plan, lots, stages)
    _require(_sources() == pins, "source drift during run")
    return {
        "schema": "vw-static-reference-v1", "status": "STATIC_REFERENCE_PASS",
        "base": BASE, "tree": TREE, "source_blobs": pins, "world_id": WORLD,
        "node": version, "district_count": count, "lots": lots, "stages": stages,
        "wall_ms": round((perf_counter() - start) * 1000, 3),
        "python_cpu_ms": round((process_time() - cpu) * 1000, 3),
        "observer": "WAIT_INPUT", "gpu": "WAIT_INPUT", "gameplay": "WAIT_INPUT",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, required=True, help="New output directory only")
    parser.add_argument("--district", action="store_true", help="Capture all 30 lots")
    parser.add_argument("--with-c", action="store_true", help="Require a separate seed 23 stage before A2")
    args = parser.parse_args()
    try:
        result = run_acceptance(args.out_dir, district=args.district, with_c=args.with_c)
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print(json.dumps({"status": "UNKNOWN" if isinstance(exc, subprocess.TimeoutExpired) else "FAIL",
                          "error": str(exc)}))
        return 1
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
