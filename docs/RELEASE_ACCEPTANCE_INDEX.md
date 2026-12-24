# Vector World: unified release and acceptance index (2026-12-24)

This is a developer acceptance entry, not a gameplay release. The pinned gameplay baseline is `586d01ca3900c740c255773e7f24df9d316ac923`. The two independent experimental changes below are carried as exact, checksum-verified data by `tools/verify_eye_windows.py`; they are applied only to temporary detached worktrees. No branch creation, dependency installation, push, or changes to your existing files are performed by the runner. No new capability is marked accepted until a real game draw is tested.

## Windows one-command QA

From any existing checkout with origin pointing at this repo, get the latest main without touching local edits:

```powershell
git fetch origin main
$qa = Join-Path $env:TEMP ("vector-world-main-" + (Get-Date -Format 'yyyyMMdd-HHmmss'))
git worktree add --detach $qa FETCH_HEAD
python -X utf8 (Join-Path $qa 'tools/verify_eye_windows.py') --repo $qa --channel msedge
```

Use Python 3.10+ from your existing game environment with its existing Playwright dependency and installed Edge. If Playwright or the browser is unavailable the runner reports a failure/unverified state, not PASS. It does not install anything. Each candidate uses its own local test server and detached worktree; the two candidates are not merged together. Retained evidence directory and `summary.json` are printed at the end. `--prepare-only` verifies the pinned exact trees without starting a browser; that is explicitly not acceptance. `--headless` is optional; native GPU and software rendering are not interchangeable.

| item | exact candidate tree | purpose | independent evidence / remaining gate |
|---|---|---|---|
| VW-108 | `526a59fc2ba86a965c31f8fb050627ce8bc86e52` | Associate a submitted visible vector block with source identity and correct full-message generation; mark missing provenance unknown | 20 backend and 403 frontend tests; real backend wire replay; actual browser draw identity, same-round swaps and reset still required |
| VW-113 | `7d6a3e8e61b6a69ac4a02f7dbbd0ba74d7c9266d` | Read bounded local pixels only on requested ordinary final WebGL draw, after first-person foreground; exclude diagnostics and redraws | 414 frontend tests; controlled GL substitute measured, real final-frame pixels still required |
| VW-109–112 | independent reviewed tools | Ground source audit, appearance metrics, projection/unknown occlusion, bounded history | Offline or replay evidence only; not integrated into gameplay here |

## Pinned main gameplay options

- `/playtest`: wood plank/board/panel correction and fake night illumination default on; true louvers remain distinct. `timberFinish=0` and `nightLight=0` are separate rollback controls.
- `/playtest?surfaceNormals=1&fractures=1`: optional surface normals and polygon fracture effects; default off.
- `/playtest?shellIndex=1`: optional room shell spatial index; default off.
- Typed Shape Eye is integrated into main; visible box/fracture queries are conditional on the corresponding actually submitted geometry. It does not by itself prove final pixel visibility, collision, or photorealistic visual quality.
- Remaining non-wood stripe/grid correction (VW-059), full multi-storey/furniture dynamics, broad material and visual effects coverage are not claimed approved by this tool.

## Remote branch inventory at the pinned main before the QA-only commit

Ahead/behind counts are against the exact baseline above; 'already reachable' refers to Git history, not gameplay equivalence. Do not delete or blindly merge divergent branches. Preserve recoverability; review unique code against the current call chain, then test actual gameplay and only integrate passing changes. No new remote branch needed.

| branch | tip | ahead | behind | decision |
|---|---|---:|---:|---|
| `archive/branch-cleanup-20261219` | `eeb94df` | 1 | 17 | Retain; inspect unique changes before integration. |
| `codex/vectorfix5-wip` | `d313f30` | 24 | 141 | Retain; inspect unique changes before integration. |
| `exp/material-face-profiles` | `5a6b030` | 0 | 23 | Already reachable from main; do not merge again. |
| `exp/playtest-freeze-diagnostics` | `ac312df` | 0 | 24 | Already reachable from main; do not merge again. |
| `exp/procedural-city-facades` | `49ba65c` | 0 | 22 | Already reachable from main; do not merge again. |
| `exp/shibuya-deathmatch` | `793f345` | 0 | 21 | Already reachable from main; do not merge again. |
| `exp/vector-translator-v2` | `204c84e` | 1 | 21 | Retain; inspect unique changes before integration. |
| `exp/visual-evidence-v3.2` | `fdcf7ed` | 24 | 17 | Retain; inspect unique changes before integration. |
| `exp/yuta-domain-sight-v1` | `8ab30ea` | 3 | 21 | Retain; inspect unique changes before integration. |
| `integration/shibuya-main-20261219` | `8afa200` | 0 | 20 | Already reachable from main; do not merge again. |
| `main2.0` | `2d40781` | 0 | 113 | Already reachable from main; do not merge again. |
| `pilot/budgeted-long-ribbon-sweep` | `e5d8eb5` | 1 | 41 | Retain; inspect unique changes before integration. |
| `pilot/character-rigs-and-7km-stress` | `9c199fb` | 0 | 31 | Already reachable from main; do not merge again. |
| `pilot/shibuya-chase-and-skill-aftermath` | `7bb109b` | 0 | 41 | Already reachable from main; do not merge again. |
| `pilot/shibuya-structural-fps` | `dc514a8` | 1 | 68 | Retain; inspect unique changes before integration. |
| `pilot/shibuya-wallrun-parkour` | `67677a6` | 1 | 56 | Retain; inspect unique changes before integration. |
| `refactor/domain-presentation-authority-v1` | `b2c8b45` | 0 | 18 | Already reachable from main; do not merge again. |
| `test-combined` | `bff7e44` | 1 | 141 | Retain; inspect unique changes before integration. |

The old visual-evidence branch contains original-draw/motion evidence; vector-translator v2 and Yuta sight partially share history. The three pilot branches contain ribbon sweep, structural support and parkour experiment code. The legacy V5 skill/VFX branches are substantially behind the current gameplay; their unique changes need compatibility review rather than wholesale replay. The archive is recovery metadata, not an engine feature.

## Independent review of diverged historical branches

| branch | unique behavior / evidence | integration decision |
|---|---|---|
| exp/visual-evidence-v3.2 | 24 unique commits, 5 identical files already present. Old terrain receipt accepts a fabricated matching header without a VEC1 receive event; it cannot prove original rendered terrain. | Salvage standalone universal verifier only; its nine local tests pass. Do not overwrite the current renderer/receipt pipeline. |
| exp/vector-translator-v2 | Encoder can truncate a 40-actor keyframe, cache all 40 as sent, then omit them in future deltas; inspect response returned 2130B under a 1024B cap. | Keep old branch as history, do not merge the runtime; repair independently if needed. |
| exp/yuta-domain-sight-v1 | Contains v2 and two Yuta changes. Main already has Yuta domain presentation; shared newer renderer overlaps. | Do not merge wholesale or repeat v2. |
| pilot/budgeted-long-ribbon-sweep | All three changed blobs are identical to current main and used by sweep course. | No transplant required. |
| pilot/shibuya-structural-fps | Newer main has structural profiles v2 and replacement support implementation. Old collision filter returned zero candidates for an active solid claimed wall with zero displacement; current returned one. | Do not regress collision. Historical handoff doc obsolete. |
| pilot/shibuya-wallrun-parkour | Current core preserves old functions and adds mantle, eight probe directions, momentum limits and new Q/Space/Z controls. Old airborne camera smoothing differs from current conservative authoritative correction. | Correct outdated control/frame-pacing docs only. Real route required before changing interpolation. |
| codex/vectorfix5-wip | 24 old commits, 141 behind. Some features already match main; others superseded. Old training range and generic fracture test design are candidate ideas, not compatible production code. | Retain history; defer skill changes, remake general fracture fixture if useful. |
| test-combined | Its unique commit is the first unique commit of the V5 WIP. | Not an independent feature set. |
| archive/branch-cleanup-20261219 | Historical recovery manifest only. | Preserve it; not engine code. |

### General-purpose verification recovered from the old visual evidence branch

A standalone, reviewed verifier with its two test modules, synthetic demo adapter, sample cases and adapter contract now resides in `tools/`. Execute:

```powershell
python -B -m unittest discover -s tools -p 'test_universal_verifier*.py' -v
```

Nine tests passed on the pinned main baseline. PASS/FAIL/UNTESTED are separate states; an adapter's returned target string does not prove the checkout. Only execute reviewed trusted adapter commands, not untrusted suite-provided instructions. The demo measures a synthetic work unit, not the game's frame time. This addition and the two documentation changes do not change game behavior. Existing relevant movement and structure runs passed 37 of 38 backend checks; the macro wall-climb height counterexample (77.962m versus 79m) is unresolved. No whole-game or GPU frame-rate claim.
