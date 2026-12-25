"""CLI entrypoint: python3 -B -m tools.vw_toolchain [options]."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from .adapters import get_default_adapters
from .pipeline import REPO_ROOT_DEFAULT, run_independent_aba, run_single_building_pipeline


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python3 -B -m tools.vw_toolchain",
        description=(
            "Phase-1 Single-Building Research Toolchain: real building generation -> "
            "Three.js bakeSector -> binary TypedArray IR -> 5 archived tool adapters -> atomic report."
        ),
    )
    p.add_argument("--repo-root", default=str(REPO_ROOT_DEFAULT), help="Repository root path")
    p.add_argument(
        "--out-dir",
        default=str(Path(tempfile.gettempdir()) / "vw-toolchain-phase1"),
        help="Output directory for atomic releases and reports (never writes into repo)",
    )
    p.add_argument("--building", default="nw_01", help="Target building ID (default: nw_01)")
    p.add_argument("--seed", type=int, default=11, help="District seed (default: 11)")
    p.add_argument("--count", type=int, default=1, help="District lot count 1..30 (default: 1)")
    p.add_argument("--scene-revision", type=int, default=1, help="Scene revision integer >= 1")
    p.add_argument("--world-id", default="tw-city-tokyo", help="World identifier")
    p.add_argument("--adapters", default=None, help="Optional comma-separated subset of adapter names")
    p.add_argument("--skip-original-cli", action="store_true", help="Skip spawning original tool CLIs (fast mode)")
    p.add_argument("--aba", action="store_true", help="Run genuinely independent A1 -> B -> A2 verification")
    p.add_argument("--b-building", default="nw_01", help="B target building ID for --aba")
    p.add_argument("--b-seed", type=int, default=17, help="B target seed for --aba (default: 17)")
    p.add_argument("--b-count", type=int, default=1, help="B target district count for --aba")
    p.add_argument("--inject-failure", default=None, help="Fault-injection hook for rollback testing")
    p.add_argument("--compact", action="store_true", help="Emit compact single-line JSON to stdout")
    return p


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.aba:
        res = run_independent_aba(
            repo_root=args.repo_root,
            out_dir=args.out_dir,
            a_building=args.building,
            a_seed=args.seed,
            a_count=args.count,
            b_building=args.b_building,
            b_seed=args.b_seed,
            b_count=args.b_count,
            run_original_cli=not args.skip_original_cli,
        )
        out_payload = {k: v for k, v in res.items() if k != "reports"}
        print(json.dumps(out_payload, indent=None if args.compact else 2, sort_keys=True, allow_nan=False))
        return 0 if res["ok"] else 1

    adapters = get_default_adapters()
    if args.adapters is not None:
        known = {a.tool_name for a in adapters}
        wanted = [x.strip() for x in args.adapters.split(",") if x.strip()]
        unknown = [x for x in wanted if x not in known]
        if not wanted or unknown:
            print(json.dumps({"status": "FAIL", "reason": f"unknown or empty adapters: {unknown or args.adapters!r}"}))
            return 2
        wanted_set = set(wanted)
        adapters = [a for a in adapters if a.tool_name in wanted_set]

    report = run_single_building_pipeline(
        repo_root=args.repo_root,
        out_dir=args.out_dir,
        building_id=args.building,
        seed=args.seed,
        count=args.count,
        scene_revision=args.scene_revision,
        world_id=args.world_id,
        adapters=adapters,
        run_original_cli=not args.skip_original_cli,
        inject_failure=args.inject_failure,
    )
    print(json.dumps(report, indent=None if args.compact else 2, sort_keys=True, allow_nan=False))
    return 0 if report["status"] != "FAIL" else 1


if __name__ == "__main__":
    sys.exit(main())
