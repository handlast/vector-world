"""Capture a fresh blind set. Only anonymous.txt goes to the text reader."""

import base64
import hashlib
import json
import sys

import verify_visual_evidence as suite
import visual_browser as browser


def capture(page, base, out):
    browser.enter(page, base, "gojo")
    page.evaluate("placeHoldout()")
    pair = page.evaluate("readOverlappingEvidence()")
    browser.save(out / "overlap.json", pair)
    a, b = pair["a"], pair["b"]
    browser.require(a["instance_id"] == pair["visible"] and a["facts"]["rgb_diff_nonzero"], "positive lost")
    browser.require(b["_raw_capture"]["mesh_submitted"] is False and b["_raw_capture"]["pixels"] is None,
                    "hidden target sampled")
    browser.require(b["instance_id"] == pair["hidden"] and not b["facts"]["sample_valid"]
                    and "grids" not in b["pixel_truth"] and b["geometry_truth"] is None,
                    "wrong target received pixel evidence")
    if "--overlap-only" in sys.argv:
        return {"visible": a["facts"], "hidden": b["facts"]}
    packet = page.evaluate("readHoldout()")
    (out / "canvas.png").write_bytes(base64.b64decode(packet["canvas"].split(",")[1], validate=True))
    with (out / "events.jsonl").open(encoding="utf8") as source:
        events = next(row["holdout"] for line in source if "holdout" in (row := json.loads(line)))
    by_id = {e["instance_id"]: e for e in events}
    captures = packet["captures"]
    browser.require(len(captures) == 3 and {d["row"]["id"] for d in captures} == set(by_id), "missing target")
    samples, texts, frames, restored = {}, [], set(), set()
    for event, name in zip(events, "ABC"):
        data = next(d for d in captures if d["row"]["id"] == event["instance_id"])
        result = data["result"]
        cap = result["_raw_capture"]
        frames.add((cap["epoch"], cap["state_seq"], cap["render_frame_id"], cap["camera_hash_before"]))
        browser.require(data["row"]["event_id"] == event["event_id"], "source mismatch")
        browser.require(all(data["draws"].get(part) == 2 for part in cap["part_ids"]), "target draw count")
        browser.require(
            all(count == (2 if part in cap["part_ids"] else 3) for part, count in data["draws"].items()),
            "other target toggled",
        )
        browser.record(out, name, data, blocked=event["shape"] == "screened")
        restored.add(hashlib.sha256((out / name / "on1.png").read_bytes()).hexdigest())
        samples[name] = dict(event=event, facts=result["facts"], frame=result["frame_id"])
        texts.append(suite.ve.format_targeted_evidence(result, anonymous=True, anonymous_label=name))
    browser.require(len(frames) == len(restored) == 1, "inconsistent frame or camera")
    text = "\n\n".join(texts)
    for term in ["band", "pieces", "screened", "holdout", *by_id]:
        browser.require(term not in text, "label leakage")
    (out / "anonymous.txt").write_bytes(text.encode("utf8"))
    return samples


if __name__ == "__main__":
    result = browser.run(suite.ARTIFACT_DIR, suite._free_port(), 65, holdout=capture)
    print(result.get("reason", result["status"]))
    sys.exit(int(result["status"] != "CAPTURED"))
