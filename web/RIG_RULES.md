# Arena rig contract: `anime-rig/1`

Used by the Three.js combat rig, not the ASCII renderer. Python remains authoritative for position, combat, damage and collision; these joints shape presentation and never change a hitbox.

- **Space:** joint offsets are in the immediate parent's local coordinate system. Rotations are local Euler angles in radians; the actor's root transforms the whole rig. Each preset can have different bind offsets without changing joint IDs.
- **Hierarchy:** root → hips → spine → chest → neck. Shoulders attach to chest, then elbow and hand. Hips also parent the thigh → knee chains. Character-specific groups extend the same tree: Mahoraga's wheel attaches to chest; Agito's tail attaches to hips.
- **Pose order:** restore bind offsets and neutral angles, apply the pose, constrain joints to display limits. A full-body spin isn't capped at a torso-joint limit. Invalid parents fail at construction; non-finite constrained angles fall back to neutral.
- **Attachments:** `cast_left` and `cast_right` carry hand effects, `grip_left` and `grip_right` carry props, and optional `adaptation_wheel` / `tail_base` track extensions. Geometry can be replaced while keeping stable sockets. `socketWorld(id)` evaluates the posed point for a visual effect; it does not confer damage.
- **Numeric inspection:** `window.__ANIME_ARENA__.rigSpec("gojo_satoru")` returns plain JSON for that live rig, including parent IDs, neutral offsets and sockets. It does not require screenshots. Custom VRM bone mapping remains a separate path.

Run `node web/tests/rig_rules.test.mjs` (Node 22.15+/23.5+ with `registerHooks`) to check all four procedural rigs.
