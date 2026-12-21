# Branch recovery inventory — 2026-12-21

These nine branch tips were independently verified to be ancestors of `main` at `2eaafaaa33e871f26a02801692f5f3b9297d43d3`, with zero branch-only commits. The tip SHAs remain reachable after the branch labels are removed. This is a recovery record, not a statement that every deletion succeeded.

| Branch | Recoverable tip |
| --- | --- |
| `exp/material-face-profiles` | `5a6b030e3736590e9a4c9ec3b6941ab859b7510a` |
| `exp/playtest-freeze-diagnostics` | `ac312dfe96498be14b5773cd53c2680eafba0214` |
| `exp/procedural-city-facades` | `49ba65c60e84857253547ec80109ef21b927a5b9` |
| `exp/shibuya-deathmatch` | `793f345b00a9231ac54006bae36ed1b2adeb9aef` |
| `integration/shibuya-main-20261219` | `8afa200d7bd6523f5232a09d3ebb8f1900a3c8b9` |
| `main2.0` | `2d407813b2b284649c3ac2e930ca8138a57545d6` |
| `pilot/character-rigs-and-7km-stress` | `9c199fb4759446d9fba8a600fa88af2ba6c20f84` |
| `pilot/shibuya-chase-and-skill-aftermath` | `7bb109ba4a9808049295b623e9937c01af5faae1` |
| `refactor/domain-presentation-authority-v1` | `b2c8b45b28280b5f968369921a10d626018d4553` |

Restore a local branch by fetching `main` and running `git branch <old-name> <tip-sha>`. Restore a remote branch only if it is needed again and the name is free. Branches with unique commits and the earlier archive branch were omitted from cleanup.
