"""Repeat the same real first-person input test on one or two local checkouts."""
import argparse
from datetime import datetime
from pathlib import Path
import subprocess
import sys

from qfront_frames.capture import run
from qfront_frames.report import write_report

ROOT = Path(__file__).resolve().parents[1]


def capture(checkout, output, args):
    def git(*command):
        return subprocess.check_output(["git", *command], cwd=checkout, text=True).strip()
    tree = git("rev-parse", "HEAD^{tree}")
    commit = git("rev-parse", "HEAD")
    if git("status", "--porcelain", "--untracked-files=normal", "--", "web", "engine", "data"):
        raise ValueError(f"Game files modified in {checkout}; use a clean worktree for profiling")
    run(checkout, output, args)
    (output / "revision.txt").write_text(f"commit {commit}\ntree {tree}\n", encoding="utf-8")
    return write_report(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, help="Existing clean local checkout; will not switch branches")
    parser.add_argument("--output", type=Path, default=ROOT/"tmp"/datetime.now().strftime("frames-%Y%m%d-%H%M%S"))
    parser.add_argument("--software", action="store_true", help="Headless SwiftShader smoke only")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--presentmon", type=Path, help="Windows PresentMon 2.x console EXE")
    parser.add_argument("--report", type=Path, help="Reanalyse one baseline or candidate output directory")
    parser.add_argument("--chain", help="Exact swap chain address; only for an independently identified trace")
    args = parser.parse_args()
    if args.report:
        return write_report(args.report, args.chain)
    if args.chain or args.width < 480 or args.height < 270:
        parser.error("--chain requires --report; minimum size 480x270")
    if args.presentmon and (args.software or sys.platform != "win32" or not args.presentmon.is_file()):
        parser.error("Use an installed Windows PresentMon console EXE without --software")
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    baseline = capture(args.baseline.resolve(), output/"baseline", args) if args.baseline else None
    candidate = capture(ROOT, output/"candidate", args)
    if not baseline:
        return
    for key in ("browser", "renderer", "screen", "canvas", "dpr", "software", "platform"):
        if baseline["metadata"][key] != candidate["metadata"][key]:
            raise ValueError(f"Unmatched {key}: runs are not comparable")
    md = ["# QFRONT · paired run", "",
          "One run each, not a speedup claim. Repeat with the same GPU/display settings.",
          "See each report.md for event locations, worst ticks and over-budget counts.",
          "", "| Window | Track | Baseline p99 / max ms | Candidate p99 / max ms |",
          "|---|---|---:|---:|"]
    def cell(report, label, track):
        sample = report["phases"][label][track]
        return f"{sample['p99']} / {sample['max']}" if sample else "NOT MEASURED"
    for label in candidate["phases"]:
        for track in ("serverWork", "browserRAF", "display"):
            md.append(f"| {label} | {track} | {cell(baseline,label,track)} | {cell(candidate,label,track)} |")
    (output/"comparison.md").write_text("\n".join(md)+"\n", encoding="utf-8")
    print(output/"comparison.md")


if __name__ == "__main__":
    main()
