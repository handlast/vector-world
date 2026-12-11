---
name: vector-world-vfx
description: Design and verify readable, hard-edged Three.js combat VFX for Vector World using authoritative projectile and contact events. Use for slashes, flames, domain visuals, and skill feel.
---

# Vector World skill effects

Use [the pinned rng-vfx Three.js reference](https://github.com/MRRengi/rng-vfx/blob/4134e03e760ae1e52366ba49f949e8248fd9eb1b/skills/rng-vfx/references/engines/threejs.md) for shader patterns and deterministic captures; use its pixel-style guidance for coarse stepped accents, not for a global low-resolution render. Do not add a runtime dependency to use the reference. Follow the repo's `docs/SKILL_VFX_BASELINE.md` for skill identity and `vector-world-proof` for real engine/browser evidence.

1. Trace the skill's windup, release, flight, contact, miss, and cancel through the engine and WebSocket. Write down the actual event or state used for each visual. Disappearance is not a hit; a screen-space line is not a destruction receipt.
2. Design one readable silhouette and short local feedback at the normal game camera. For flying slash, use a tapered hard-edged arc strip with a leading highlight, a wake close to the projectile, and no cast-to-target laser. For continuous flame, move outer tongues relative to the bright core; for domain atmosphere, keep background motion distinct from actual hits.
3. Reuse existing material/geometry and bounded pools. Avoid per-particle lights, per-tick mesh allocation, full-screen flashes and heavy new render passes. Prefer a local mesh or shader to a global post-process. Any fallback must preserve phase clarity and real geometry evidence.
4. Capture same-scene, same-camera baseline/revision at windup, release, flight, and hit; add a miss/cancel frame with no false damage marks. Log the underlying contact and terrain updates before claiming a gameplay outcome. Software WebGL proves rendering, not GPU FPS.
5. Do not change damage, movement, collision, or arena destruction semantics to make a screenshot look better. If a receipt is missing, fix and regression-test that interface separately.
