# Runtime checks

From the repository root in an environment with the relevant dependencies:

```text
python -m unittest discover -s engine -p "test_*.py"
node --test web/tests/*.test.mjs
python tools/verify_standalone_browser.py
```

The browser check needs the development requirements and a Playwright Chromium installation.
An existing Chromium path can be supplied with `--browser-path`; use `--software-webgl` for Linux software rendering, not hardware FPS claims. Use `--screenshot <path>` only when a visual artifact is useful. The runner starts and closes its own local server, on a separate port. Check `--help` before using optional feature flags.

| Change | Evidence | Counterexample to check |
|---|---|---|
| Skill loadout or aim | Same start, one changed module, actual paths and target HP before/after; preview uses server geometry | Drawn area without a hit, or repeated HP loss where the same cast's lanes overlap |
| Building destruction | Live VEC1 deltas and a player move through the exact affected opening | Nearby intact wall still blocks; no visual-only shell |
| Boss blueprint or detach | Validated blueprint; formed parts and moving colliders; record connection ID, poses and enabled moves | A graze away from the connection must not detach; after detachment the old collider and pending dependent attack must not survive |
| Scene change or reset | Observe JSON and VEC1 with a delayed full frame; capture the first rendered new scene | Old data cannot pair with the new scene; no empty ready frame or stale player input |
| Rendering or performance | Matched camera before/after and a real browser run; document viewport and renderer | Verify outside the chosen shot; do not call a synthetic or off-screen metric on-screen FPS |

This matrix includes future feature gates, not a claim that every mechanic or automation already exists. Inspect the current branch before testing.
