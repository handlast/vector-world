"""Pinned reproducible replay. Emit one JSON object to stdout."""
import hashlib
import json
import platform
import subprocess
from dataclasses import asdict
from pathlib import Path
from statistics import median
from time import perf_counter_ns, process_time_ns

from . import AABB, Replay, Reply, SceneItem, View, WebGL2QueryCapabilities, baseline

ROOT = Path(__file__).resolve().parents[2]
BASE = "b93a871c35bd0dce1042d9039769348a818dca87"
CAPTURE = "68380b2726342c51d97d6540d21b23089a4ea35e95b9dcc38832bef70478c40f"
CLOCK = dict(scene=1, generation=1, view_epoch=1)
MOCK = WebGL2QueryCapabilities(True, True, True, True, True, False)


def _find_symbol_lines(lines: list[str], symbol: str) -> list[int]:
    return [idx + 1 for idx, ln in enumerate(lines) if symbol in ln]


def capture():
    # VW-189 lexical diagnostics only. Check all pinned files before invoking Node.
    hashes = {}
    for line in Path(__file__).with_name("source.sha256").read_text().splitlines():
        expected, path = line.split()
        actual = hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError("WAIT_INPUT source mismatch " + path)
        hashes[path] = actual
    anchors = {}
    for path, symbol in (("web/vector_renderer.js", "createVisibleInstances"),
                         ("web/arena/vec1_visible_instances.js", "export function createVisibleInstances"),
                         ("web/tw-buildings/preview.js", "world.prepareView"),
                         ("web/tw-buildings/city/render.mjs", "bakeSector(")):
        lines = (ROOT / path).read_text(encoding="utf8").splitlines()
        anchors[path] = {s: _find_symbol_lines(lines, s) for s in
                         (symbol, "createQuery", "beginQuery", "ANY_SAMPLES_PASSED")}
    cmd = ["node", "--no-warnings", "--experimental-loader", "./tools/vw138_three_loader.mjs",
           "tools/chc_offline/capture.mjs"]
    start = perf_counter_ns()
    raw = subprocess.check_output(cmd, cwd=ROOT)
    elapsed = (perf_counter_ns() - start) / 1e6
    if hashlib.sha256(raw).hexdigest() != CAPTURE:
        raise ValueError("WAIT_INPUT capture mismatch")
    return json.loads(raw), dict(source_sha256=hashes, symbols=anchors, capture_sha256=CAPTURE,
                                 capture_wall_ms=elapsed, command=cmd)


def _timed(fn):
    cpu, wall = process_time_ns(), perf_counter_ns()
    result = fn()
    return result, dict(cpu_ms=(process_time_ns()-cpu)/1e6, wall_ms=(perf_counter_ns()-wall)/1e6)


def run():
    data, provenance = capture()
    v = data["view"]
    view = View(tuple(v["eye"]), tuple(v["half"]), v["near"], v["far"])
    rows = data["rows"]
    items = tuple(SceneItem(r["id"], data["owner"], AABB(tuple(r["lo"]), tuple(r["hi"])))
                  for r in rows)
    ids = [it.item_id for it in items]
    witnesses = {s[0] for s in data["samples"] if s}
    if not witnesses or not witnesses.issubset(ids):
        raise RuntimeError("bad witness set")

    def a():
        return [it.item_id for it in baseline(items, view)]

    def b():
        return Replay().step(items, view, frame=1, **CLOCK)

    def check(report, front):
        if (report["draw"] != ids or report["frustum_candidates"] != front
                or not witnesses.issubset(front) or report["physical_queries"] != 0):
            raise RuntimeError("membership or order changed")

    timings = []
    for _ in range(21):
        first, t1 = _timed(a)
        report, t2 = _timed(b)
        last, t3 = _timed(a)
        if first != last or report["hypothetical_omissions"] or report["simulated_issued"]:
            raise RuntimeError("unstable baseline or unexpected issue")
        check(report, first)
        timings.append(dict(A1=t1, B=t2, A2=t3))

    # Deliberately lie about every issued ticket, independent of triangle hits.
    sim = Replay()
    pending = sim.step(items, view, frame=1, simulate=MOCK, **CLOCK)
    replies = [Reply(t, 2, False) for t in pending["simulated_issued"]]
    challenged = sim.step(items, view, frame=2, simulate=MOCK, replies=replies, **CLOCK)
    for result in (pending, challenged):
        check(result, first)
    conflicts = sorted(witnesses.intersection(challenged["hypothetical_omissions"]))
    if not conflicts or not report["rectangle_pairs"]:
        raise RuntimeError("vacuous negative control or rectangle pass")
    return dict(base=BASE, python=platform.python_version(), platform=platform.platform(),
                node=subprocess.check_output(["node", "-v"], text=True).strip(),
                provenance=provenance, owner=data["owner"], parts=len(ids), triangles=data["triangles"],
                rays=len(data["samples"]), hits=sum(bool(s) for s in data["samples"]),
                hit_ids=sorted(witnesses), fallback=report, simulated_first=pending,
                injected_false_replies=replies, simulated_second=challenged,
                counterexamples=conflicts, timings=timings,
                median_cpu_ms={k: median(x[k]["cpu_ms"] for x in timings) for k in timings[0]})


if __name__ == "__main__":
    print(json.dumps(run(), default=asdict, sort_keys=True, allow_nan=False))
