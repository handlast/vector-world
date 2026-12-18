"""Run from the repo root. See docs/BVB_DIRECTOR_REGRESSION.md."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

from bvb_director.fixtures import CASES, ROOT, record_replays


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "tmp" / "bvb-director")
    parser.add_argument("--keep-packets", action="store_true", help="keep JSONL + original VEC1 for exact A/B")
    parser.add_argument("--chromium", default=os.environ.get("CHROME"))
    parser.add_argument("--software", action="store_true", help="force SwiftShader")
    parser.add_argument("--headed", action="store_true")
    parser.add_argument("--width", type=int, default=960)
    parser.add_argument("--height", type=int, default=540)
    parser.add_argument("--live-frames", type=int, default=36)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--replay-only", action="store_true")
    mode.add_argument("--browser-only", action="store_true")
    args = parser.parse_args()
    if min(args.width, args.height) < 160 or args.live_frames < 8:
        parser.error("use at least 8 submitted frames and a usable viewport")
    args.output = args.output.resolve()
    args.output.mkdir(exist_ok=True, parents=True)
    failures = []
    with tempfile.TemporaryDirectory() as work:
        folder = args.output if args.keep_packets else Path(work)
        recordings = []
        if not args.browser_only:
            recordings.append(folder / "controlled.jsonl")
            record_replays(recordings[-1])
        if not args.replay_only:
            from bvb_director.browser import run_browser
            recordings.append(folder / "browser.jsonl")
            browser = run_browser(recordings[-1], args)
            (args.output / "controls.json").write_text(json.dumps(browser, indent=2), encoding="utf-8")
            failures.extend(browser["failures"])
        subprocess.run(["node", ROOT / "tools/bvb_director/replay.mjs", args.output, *recordings], check=True)
        metrics = json.loads((args.output / "metrics.json").read_text(encoding="utf-8"))
        expected = {}
        if not args.replay_only:
            expected["live/browser"] = args.live_frames
        if not args.browser_only:
            expected.update({f"{case}/{view}": n for case, n in CASES.items()
                             for view in ("desktop", "portrait")})
        counts = {key: result["count"] for key, result in metrics["cases"].items()}
        if counts != expected:
            raise AssertionError(f"Missing or extra camera samples: {counts}, expected {expected}")
        for key, result in metrics["cases"].items():
            failures.extend(key + ": " + f for f in result["failures"])
    print("Evidence:", args.output)
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
