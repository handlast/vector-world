"""Fixed geometry, single player frame, native sRGB readback. No human verdict inferred."""

import argparse
import hashlib
import json
import math
import os
import random
import sys

import verify_visual_evidence as suite
import visual_browser as browser


def capture(page, base, out, strengths):
    browser.enter(page, base, "gojo")
    page.evaluate("placeHoldout()")
    captures = page.evaluate("s => readBloomSeries(s)", strengths)
    browser.require(len(captures) == len(strengths), "incomplete sweep")
    with (out / "events.jsonl").open(encoding="utf8") as f:
        (event,) = json.loads(next(f))["holdout"]
    labels = list("ABCDEFGHIJKLMNOPQRSTUVWXYZ"[: len(strengths)])
    random.SystemRandom().shuffle(labels)
    samples, texts, projections = {}, {}, set()
    for strength, name, data in zip(strengths, labels, captures):
        result = data["result"]
        cap = result["_raw_capture"]
        browser.require(
            data["bloom"] == dict(enabled=True, strength=strength) and cap["postprocessing_active"],
            "bloom unavailable",
        )
        browser.require(cap["readback_mode"] == "canvas_srgb_rgba8", "not final canvas")
        browser.require(event["event_id"] == cap["source_event_id"], "wrong source")
        browser.require(
            result["frame_id"] == captures[0]["result"]["frame_id"]
            and data["settings"] == captures[0]["settings"],
            "frame or scene changed",
        )
        browser.require(
            len(cap["part_ids"]) == 8 and data["draws"] == dict.fromkeys(cap["part_ids"], 2),
            "unexpected draw counts",
        )
        browser.record(out, name, data)
        geometry = result["geometry_truth"]
        browser.require(geometry and geometry["components"] == 8, "unverified projected geometry")
        projections.add(hashlib.sha256((out / name / "geometry.png").read_bytes()).hexdigest())
        peaks = result["pixel_truth"]["presented_peaks"]
        browser.require(peaks is not None, "unknown luminance profile")
        samples[name] = dict(
            strength=strength,
            geometry=geometry["components"],
            frame=result["frame_id"],
            peak_count=peaks["peak_count"],
            deep_gaps=peaks["deep_gaps"],
            luminance_range=peaks["luminance_range"],
            strip_contrast=peaks["strip_contrast"],
            valleys=peaks["valleys"],
        )
        print(name, strength, peaks["peak_count"], peaks["strip_contrast"], flush=True)
        texts[name] = suite.ve.format_targeted_evidence(result, anonymous=True, anonymous_label=name)
    browser.require(len(projections) == 1, "geometry mask changed")
    (out / "anonymous.txt").write_bytes("\n\n".join(texts[k] for k in sorted(texts)).encode())
    return samples


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--strengths", type=float, nargs="+", required=True)
    strengths = parser.parse_args().strengths
    if not (
        2 <= len(strengths) <= 8
        and len(set(strengths)) == len(strengths)
        and all(math.isfinite(x) and x >= 0 for x in strengths)
    ):
        parser.error("Specify two to eight distinct, finite, nonnegative strengths.")
    os.environ["VW_BLOOM_PAIR"] = "1"
    result = browser.run(
        suite.ARTIFACT_DIR,
        suite._free_port(),
        65,
        holdout=lambda page, base, out: capture(page, base, out, strengths),
    )
    print(result.get("reason", result["status"]))
    sys.exit(int(result["status"] != "CAPTURED"))
