# Yuta domain sight experiment

This experiment is based on Vector Translator v2 at `204c84ee0ba69dd17486444452b7ef2ab85a024b`, not current `main`. It adds debug sight exports, a specialized Yuta domain presentation, and a reproducible test harness. Do not merge this branch wholesale: its domain renderer overlaps the newer shared domain presentation on `main`, and the existing v2 stream's replay and strict budget gaps have not been accepted.

In an existing Windows checkout on this branch, with dependencies installed in the existing virtual environment, start the local game from the repo root:
```powershell
& .\.venv\Scripts\python.exe -u engine\web_bridge.py --port 8767 --open-browser --auto-shutdown-delay 0
```

Open http://127.0.0.1:8767/playtest?diag=1, select 乙骨忧太 × 里香 in first person, and press 5 after the match loads. In the browser console, export the live state and frontend observations without rerendering for pixels:
```js
await window.__vwDiag.translate({
  format: "v2", mode: "sight", max_bytes: 16000, pixel_probe: false, pixel_ab: false
});
```

Linux deterministic checks (Python and Node test dependencies installed):
```sh
python tools/verify_yuta_domain_sight.py
```
It runs focused tests and controlled CPU comparisons (solo and clash use the same camera coordinates in both layers). The manual route above was checked in separate Linux Chromium/Playwright runs with controlled sparring and with normal AI. Neither used pixel A/B.

The bundled CDP screenshot path (`--chromium`, optionally `--controlled` and explicitly `--pixel-ab`) is experimental and can reach the browser's five-second export deadline even with pixel probes disabled. It returns nonzero if the required cast/export checks time out. Use the manual route rather than assuming that a screenshot means the live export succeeded. Keep a CPU timing separate from Windows GPU FPS. An async or stale frontend observation does not verify the current authoritative state. A delta from the shared domain root does not verify any individual shell.

Raw recordings and diagnostic exports are generated locally and are not part of this branch.
