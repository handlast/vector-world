---
name: vector-world-proof
description: Turn Vector World gameplay and browser changes into falsifiable checks and live evidence. Use for skill modules, Boss parts, vector destruction, and WebSocket scene or camera regressions in this repository.
---

# Verify Vector World behavior

**Make the first implementation worth copying.** A workaround left in the repository becomes a tempting example for the next developer or agent. In the code you touch, follow the best existing implementation, not the nearest one. If a shortcut is becoming the pattern, replace it with the smallest sound interface and a check that rejects the shortcut. Don't use this principle to start a repository-wide cleanup.

**Turn repeat failures into guardrails.** When a failure is mechanically detectable, encode it in the nearest existing test, schema, lint rule, or CI check. Demonstrate that the check catches the wrong behavior before claiming the fix. Prefer one authoritative implementation over a permanent fallback, duplicated logic, or an exception for one actor or building; when replacing a route, remove the obsolete path if no supported caller uses it. Do not add a dependency, framework, or blanket cleanup just to satisfy this rule. Manual visual criteria belong in the [game design standards](../../../docs/GAME_DESIGN_STANDARDS.md), not in pretend automation.

1. **Name the outcome and boundary.** In a sentence, state what the player will see or do, what must stay unchanged, and what observation would fail the task. Confirm ambiguous product choices; pick technical details by testing when possible.
2. **Start with raw evidence.** Compare the same scene, actor pose, camera and inputs on the baseline. Read the shortest relevant path from the engine decision through the WebSocket to Three.js. For a failure, capture the first layer where reality diverges.
3. **Make one small, enforceable change.** The engine owns geometry, hit, detach and damage decisions. The browser projects those decisions, never supplies a simulated success. For example, add a test that an old vector frame cannot leak geometry into a new scene, rather than telling future code to ignore the occasional flash.
4. **Prove both outcomes.** Run the actual path a player uses. For each new success assertion, check the nearest negative case: a miss, a surviving wall, a malformed blueprint, an old scene frame, or an already-cancelled attack. See [runtime checks](references/runtime-checks.md).
5. **Report what the evidence supports.** State the revision, exact command, outcome and limits. Pair screenshots with engine or wire values for behavior claims. Label controlled fixtures, software rendering, known baseline failures and untested Windows/hardware paths. If a check cannot run, report it as unverified.

Do not expand a verification task into a rewrite, deployment, or release. Put new deterministic checks in the relevant test file; revise this skill only when repeated use exposes a missing project-specific decision.

Adapted from Lauren Tan's [AI Engineer talk](https://ai.engineer/code/2026/talks/lauren-tan) and pstack's [goal framing](https://github.com/cursor/plugins/blob/main/pstack/docs/guide/02-poteto-mode.md) and [runtime verification](https://github.com/cursor/plugins/blob/main/pstack/docs/guide/06-verify-and-ship.md). These are project-specific instructions, not copied tutorials or an installed pstack dependency.
