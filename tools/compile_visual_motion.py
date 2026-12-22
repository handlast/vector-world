"""Offline draw-pair diagnostic. Exit 0 for checked receipts, 2 for UNKNOWN."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
from visual_evidence import compile_visual_motion
from visual_motion import ORIGINAL_V2

compile_pair = compile_visual_motion



def _unique_fields(pairs):
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError("duplicate JSON field")
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pair", type=Path)
    args = parser.parse_args()
    try:
        payload = json.loads(args.pair.read_text(encoding="utf-8"), object_pairs_hook=_unique_fields)
    except (OSError, ValueError, RecursionError) as exc:
        result = compile_visual_motion(None)
        result["reason"] = "unreadable_input" if isinstance(exc, OSError) else "invalid_json"
    else:
        result = compile_pair(payload)
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0 if result["status"] == "CONFIRMED" else 2


if __name__ == "__main__":
    sys.exit(main())
