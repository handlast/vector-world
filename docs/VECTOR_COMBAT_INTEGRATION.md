# Vector World: vector combat integration

This is a private Three.js experiment, not the hackathon release. The terminal
entry point is unchanged. This branch is also not a promise of a new complete
six-Boss mode: the web round has Gojo and Sukuna, can summon Mahoraga and Agito,
has no Merlin web actor, and has no Yuta actor or model. The Merlin fire module
is an original demonstration modifier, not the complete Merlin Boss.

## Try it

1. Use the ordinary Windows launcher or run `python engine/web_bridge.py`.
2. Default camera: let the Bosses fight. Use **操控主角** to play the same arena.
3. Open **向量技能装配 · 实验**. Pick an actor, a slot, one projectile carrier,
   and optional modifiers; click **装入**. **测试施放** offers a direct comparison.
   In first person the equipped left/right mouse or number slot takes priority.
   Otherwise those inputs retain their original behavior.
4. Compare **解** to **解 + 梅林·火元素附着**, then try a second projectile with
   雷元素 and 三重散射. A miss must not produce element damage. Judge the
   module from the server receipt, not the color.

The current experimental catalog covers five projectile carriers and seven modifiers.
Loadout slots use a shared per-actor mana and cast cooldown, and reconfiguration
doesn't reset that budget. An autonomous actor can use a matching configured
plan when its normal policy selects that carrier. This does not replace the
scripted tactical opening or cover all special move paths.

## Rule boundaries

- Keep **carrier** (collision and delivery permission), **trajectory** (aim
  samples), and **payload** (delivery-independent damage fractions) separate.
  Modifiers cannot turn a normal projectile into a domain sure-hit or a
  spatial-boundary bypass. Resolve domain overlap then sure-hit independently.
- Relative attributes populate the existing eight-component clash vector.
  Split shots divide power rather than duplicate it. Same-cast rays share one
  adaptation exposure; slash/fire or force/lightning remain distinct phenomena.
- For the next version, extend the bounded terminal triggers with typed ongoing effects, explicit stack
  policies, and worst-case branching/work budgets. Do not expose the engine to arbitrary user code, use
  names to confer privileges, or claim that a multiplier is a new mechanic.
- Visual slash and contact marks consume real runtime events. Changing geometry or material
  does not establish a hit. Cleave uses approximate body reach and vector
  obstruction, not hand-bone collision.
- Building holes support real passage after debris clears; the intact adjacent
  wall still blocks. Reconnection presently opens a fresh round.

Design references: [Epic Gameplay Effects](https://dev.epicgames.com/documentation/unreal-engine/gameplay-effects-for-the-gameplay-ability-system-in-unreal-engine),
[Path of Exile 2 Support Gems](https://pathofexile2.com/en/early-access),
[Noita](https://noitagame.com/), and [Warframe explicit status stacking](https://www.warframe.com/en/patch-notes/psn/36-0-0).

### Terminal triggers

The optional end-of-flight modules are ordinary loadout modifiers. Each lane
ends once: actual actor damage qualifies as a hit, a terminal terrain contact,
lost clash, or fully defended contact is a block, and only a surviving lane at
its lifetime limit expires. The last valid movement segment can hit before
expiry. Scene resets and capacity eviction do not count as attacks or expiry.
For example, attach push or pull to a confirmed hit (not both), chip a wall and
stop at terrain, or emit a visual echo on expiry. A block against an actor or
spell does not chip scenery. Spread divides impulse and terrain strength.
Terminal effects neither spawn recursive casts nor grant bypass permissions.
The web panel displays the server's terminal receipt for the test cast.

### Skill-art checks

- With the same camera and cast direction, plain **解** should read as a
  moving curved blade with a short aftercut, not a line along its flight.
  **捌** has no flying blade; one thin mark and a short palm follow-through
  follow the confirmed actor hit. A block or immunity leaves no victim cut or recoil.
- Compare a plain cast, thermal infusion, electric infusion, and spread.
  Look for short tongues of flame, small forked strokes, and separate engine
  projectile lanes respectively, not just a different hue. The effects do not
  change collision, damage, or spread; use the gameplay receipt to verify those.
- Check both PvE and spectator views with bloom reduced: the silhouette and
  timing, not a full-screen flash, should carry the effect.
