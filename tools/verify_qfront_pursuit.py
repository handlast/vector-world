"""Controlled first-person QFRONT pursuit gates and comparison. See docs/QFRONT_PURSUIT.md."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from qfront_pursuit.route import HZ, ROOT, require, run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "tmp" / "qfront-pursuit")
    parser.add_argument("--simulation-only", action="store_true", help="no browser, ffmpeg or fonts needed")
    parser.add_argument("--software", action="store_true", help="replay using Chromium SwiftShader")
    parser.add_argument("--chromium", default=os.environ.get("CHROME"))
    parser.add_argument("--stride", type=int, choices=[2, 3, 4, 6], default=3, help="ticks per video sample")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    recordings = {}
    results = {}
    for case in ("around", "breach", "miss"):
        capture = None
        if not args.simulation_only and case != "miss":
            from qfront_pursuit.recording import recorder
            recordings[case] = []
            capture = recorder(recordings[case], args.stride)
        results[case] = run(case, capture)
        row = results[case]
        print(case, "arrival_s", (row["arrival_tick"]+1)/HZ if row["arrival_tick"] else None,
              "path_m", row["distance_at_arrival_m"], "damage", row["hp_loss"],
              "shortcut fractions", row["shortcut_fraction"], flush=True)
    a, b = results["around"], results["breach"]
    require([s["pos"] for s in a["samples"][:129]] == [s["pos"] for s in b["samples"][:129]],
            "Routes diverged before reaching the fork")
    require(b["arrival_tick"] < a["arrival_tick"] and b["distance_at_arrival_m"] < a["distance_at_arrival_m"],
            "Breach lost its shortcut in the controlled route")
    report = dict(simulation_hz=HZ, zero_based_ticks=True, target="stationary", results=results)
    (output / "route.json").write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    if recordings:
        from qfront_pursuit.recording import record, compose
        record(output, recordings, args.chromium, args.software, args.stride)
        print("Comparison:", compose(output, results, args.stride))
    print("Evidence:", output)


if __name__ == "__main__":
    main()
