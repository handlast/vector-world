"""Offline analysis. Never infer displayed intervals from rAF or backend timings."""
import csv
import json
import math
from collections import defaultdict

BUDGET = 16.7


def stats(rows, field):
    if not rows:
        return None
    values = sorted(r[field] for r in rows)
    worst = max(rows, key=lambda r: r[field])
    return dict(n=len(rows), p95=round(values[math.ceil(.95*len(values))-1], 3),
                p99=round(values[math.ceil(.99*len(values))-1], 3), max=round(values[-1], 3),
                over=sum(t > BUDGET for t in values), worst=worst)


def presentmon(path, pid, start, end, chain=None):
    """PresentMon 2.x --qpc_time_ms. A dropped Present has no displayed duration."""
    groups = defaultdict(list)
    dropped = defaultdict(int)
    with path.open(encoding="utf-8-sig", newline="") as src:
        reader = csv.DictReader(src)
        required = {"ProcessID", "SwapChainAddress", "CPUStartQPCTime", "DisplayLatency", "DisplayedTime"}
        if required - set(reader.fieldnames or ()):
            raise ValueError("Expected PresentMon 2.x --qpc_time_ms and display tracking")
        for row in reader:
            if int(row["ProcessID"]) != pid:
                continue
            t = float(row["CPUStartQPCTime"])
            name = row["SwapChainAddress"].strip().lower()
            if row["DisplayedTime"].strip().lower() in ("na", "n/a", ""):
                if start <= t < end:
                    dropped[name] += 1
                continue
            latency = float(row["DisplayLatency"])
            duration = float(row["DisplayedTime"])
            if not math.isfinite(t + latency + duration) or duration <= 0 or latency < 0:
                raise ValueError("Invalid display timing")
            # This row's duration starts at display, not CPU start.
            if start <= t + latency < end:
                groups[name].append(dict(at=t+latency, displayed=duration))
    selected = chain.lower() if chain else (next(iter(groups)) if len(groups) == 1 else None)
    if selected not in groups:
        raise ValueError("Missing or ambiguous swap chain for GPU process; inspect before --chain: " +
                         str({k: len(v) for k, v in groups.items()}))
    rows = groups[selected]
    if min(r["at"] for r in rows) > start+250 or max(r["at"]+r["displayed"] for r in rows) < end-250:
        raise ValueError("Incomplete display capture: check QPC timestamps and swap chain")
    return rows, dict(chain=selected, droppedByCPUStart=dropped[selected])


def build(output, chain=None):
    trace = json.loads((output / "browser.json").read_text(encoding="utf-8"))
    backend = json.loads((output / "server.json").read_text(encoding="utf-8"))
    sync, finish = trace["sync"], trace["endSync"]
    delta = sync["delta"]
    error = max(sync["uncertainty"], finish["uncertainty"]) + abs(finish["delta"]-delta)
    start, end = trace["start"] + delta, trace["end"] + delta
    rows = trace["rows"]
    if trace["errors"] or not rows or not all(row["valid"] for row in rows):
        raise ValueError(f"Invalid first-person session: {trace['errors']}")
    if [m["key"] for m in trace["markers"]] != ["Shift", "2", "2"]:
        raise ValueError("Input sequence incomplete")
    shift, first, repeat = [m["at"] + delta for m in trace["markers"]]
    turn = [r["yaw"] for r in rows if start <= r["at"] + delta < shift]
    if not turn or max(turn)-min(turn) < .6:
        raise ValueError("No observed first-person turn")
    if len(trace["sends"]) != 2:
        raise ValueError("Missing browser skill send")
    casts = [cmd for r in backend for cmd in r["inputs"] if cmd["key"] == "2"]
    if len(casts) != 2 or not all(c["ok"] for c in casts):
        raise ValueError(f"Expected exactly two acknowledged casts: {casts}")
    for cmd, yaw in zip(casts, [0, .7488]):
        if abs(math.remainder(cmd["yaw"] - yaw, 2*math.pi)) > .01 or abs(cmd["pitch"]+.04) > .01:
            raise ValueError(f"Pointer route diverged: {cmd}")
        if math.dist(cmd["pos"], [-12.6, -22]) > .1:
            raise ValueError(f"Dash endpoint diverged: {cmd}")
    contacts = []
    for i, cmd in enumerate(casts):
        limit = casts[i+1]["at"] if i == 0 else end
        hit = next(((row, e) for row in backend if cmd["at"] <= row["at"] < limit
                    for e in row["events"] if e["target_kind"] == "terrain"), None)
        if not hit:
            raise ValueError(f"No real terrain contact on shot {i+1}")
        row, event = hit
        observed = next((r for r in rows if event["seq"] in r["events"]), None)
        contacts.append(dict(keyAt=[first,repeat][i], sendAt=trace["sends"][i]+delta,
                             serverCommand=cmd, projectile=event,
                             firstObservedTick=observed, contactStep=row))
    if contacts[0]["projectile"]["id"] == contacts[1]["projectile"]["id"]:
        raise ValueError("Repeat was not a distinct projectile")
    frames = [dict(b, at=a["now"]+delta, interval=b["now"]-a["now"])
              for a,b in zip(rows,rows[1:])]
    pm, display = [], None
    if (output / "presentmon.csv").exists():
        if trace["platform"] != "win32" or trace["software"]:
            raise ValueError("Refusing display attribution outside native Windows capture")
        pm, display = presentmon(output / "presentmon.csv", trace["gpuPid"], start, end, chain)
    phases = {}
    # Deliberately overlapping windows: never sum these phase counts.
    windows = [("empty_turn",start,shift), ("dash_and_cast",shift,first+350),
               ("first",first,repeat), ("repeat",repeat,end)]
    for label, c in zip(("first_contact","repeat_contact"), contacts):
        t = c["contactStep"]["at"]
        windows.append((label, t-100, min(t+1000,end)))
    for label, a, b in windows:
        cpu = [r for r in backend if a <= r["at"] < b]
        browser = [r for r in frames if a <= r["at"] < b]
        samples = [r for r in pm if a <= r["at"] < b]
        phases[label] = dict(start=a, end=b, serverWork=stats(cpu,"work"),
                             browserRAF=stats(browser,"interval"), display=stats(samples,"displayed"))
        for field in ("browserRAF", "display"):
            summary = phases[label][field]
            if summary:
                worst = summary["worst"]
                near = [r for r in backend if worst["at"]-error <= r["at"]+r["work"]
                        and r["at"] <= worst["at"]+summary["max"]+error]
                summary["concurrentServerWork"] = max(near, key=lambda r:r["work"], default=None)
    events = [dict(tick=r["tick"], work=r["work"], destroy=r["destroy"], rigid=r["rigid"], event=e)
              for r in backend if start <= r["at"] < end for e in r["events"]]
    return dict(events=events, metadata={k:v for k,v in trace.items() if k not in ("rows","markers")}, display=display,
                clockUncertaintyMs=error, contacts=contacts, phases=phases)


def write_report(output, chain=None):
    report = build(output, chain)
    md = ["# QFRONT | First-person timing (ms)", "",
          f"Browser: {report['metadata']['browser']} · {report['metadata']['renderer']}",
          f"Canvas: {report['metadata']['canvas']} · cross-clock estimate ±{report['clockUncertaintyMs']:.2f} ms.",
          "Displayed: " + (str(report["display"]) if report["display"] else "NOT MEASURED"),
          "", "Nearest-rank percentiles; n < 100 makes p99 the maximum. No input-to-photon inference.",
          "", "| Window | Track | n | p95 | p99 | max | >16.7 | Worst sample |",
          "|---|---|---:|---:|---:|---:|---:|---|"]
    for phase, data in report["phases"].items():
        for track in ("serverWork","browserRAF","display"):
            values = data[track]
            if not values:
                md.append(f"| {phase} | {track} | 0 | — | — | — | — | no samples |")
                continue
            r = values["worst"]
            note = f"t={r['at']:.1f}"
            if track == "serverWork":
                note += (f" tick {r['tick']}: sim {r['simulation']:.2f} (destroy {r['destroy']:.2f}), "
                         f"VEC1 {r['vector']:.2f}, state {r['state']:.2f}, {r['rigid']} rigid")
            else:
                near = values["concurrentServerWork"]
                if near:
                    note += f" concurrent server tick {near['tick']} ({near['work']:.2f} ms); not causal proof"
            md.append(f"| {phase} | {track} | {values['n']} | {values['p95']} | {values['p99']} | "
                      f"{values['max']} | {values['over']} | {note} |")
    md.extend(["", "## Shot timeline (ms, same host monotonic clock)",
               "Keydown → WebSocket send → server command → first terrain tick start → first sampled client state with event (not presentation)."])
    for contact in report["contacts"]:
        e = contact["projectile"]
        r = contact["contactStep"]
        observed = contact["firstObservedTick"]
        sample = f"{observed['at']+report['metadata']['sync']['delta']:.2f}" if observed else "unobserved"
        md.append(f"- {e['id']}: {contact['keyAt']:.2f} → {contact['sendAt']:.2f} → "
                  f"{contact['serverCommand']['at']:.2f} → {r['at']:.2f} → {sample}")
    md.extend(["", "## All observed contacts / terminals (costs belong to the tick, not individual events)"])
    for row in report["events"]:
        e = row["event"]
        md.append(f"- {e['id']} / {e['kind']} / {e['target_kind']} at {e['point']}: tick {row['tick']}, "
                  f"server work {row['work']:.2f} ms incl. destroy {row['destroy']:.2f} ms; {row['rigid']} rigid.")
    (output / "report.json").write_text(json.dumps(report, indent=2),encoding="utf-8")
    (output / "report.md").write_text("\n".join(md)+"\n",encoding="utf-8")
    print(output / "report.md", flush=True)
    return report
