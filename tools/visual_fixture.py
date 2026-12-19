"""Isolated loopback test process. No game endpoints or command handlers added."""

import json
import os
import random
import sys
import time
import uuid
from pathlib import Path

import uvicorn
import web_bridge as game


def log(**data):
    with (Path(sys.argv[2]) / "events.jsonl").open("a", encoding="utf8") as f:
        print(json.dumps(data, ensure_ascii=False), file=f)


def new_holdout():
    if os.environ.get("VW_BLOOM_PAIR") == "1":
        # Replay the exact eight poses of the prior held-out fragmented prop.
        items = [
            dict(
                instance_id=uuid.uuid4().hex,
                event_id=uuid.uuid4().hex,
                phase="placed",
                effect_active=True,
                shape="pieces",
                y=0.63,
                span=1.1474824666952634,
                thickness=0.07865515144377748,
                rotations=[
                    -0.2927014730941203,
                    0.1149268904211957,
                    -0.08777353650495062,
                    0.16912296134639881,
                    0.25833650103612227,
                    -0.07089226542144772,
                    -0.01862628336541916,
                    -0.335811897522328,
                ],
            )
        ]
        log(holdout=items)
        return items
    # One randomized layout, never selected for its measured appearance.
    rng = random.SystemRandom()
    slots = [0.63, 0.23, -0.17]
    kinds = ["band", "pieces", "screened"]
    rng.shuffle(slots)
    rng.shuffle(kinds)
    samples = []
    for kind, y in zip(kinds, slots):
        samples.append(
            dict(
                instance_id=uuid.uuid4().hex,
                event_id=uuid.uuid4().hex,
                phase="placed",
                effect_active=True,
                shape=kind,
                y=y,
                span=rng.uniform(1.14, 1.32),
                thickness=rng.uniform(0.065, 0.095),
                rotations=[rng.uniform(-0.37, 0.37) for _ in range(rng.randint(6, 10))],
            )
        )
    # Permit an exact layout replay after a transport failure, with fresh event IDs.
    replay = os.environ.get("VW_HOLDOUT_LAYOUT")
    if replay:
        with Path(replay).open(encoding="utf8") as f:
            prior = json.loads(next(f))["holdout"]
        for current, old in zip(samples, prior, strict=True):
            for field in ("shape", "y", "span", "thickness", "rotations"):
                current[field] = old[field]
    log(holdout=samples)
    return samples


class PracticeSources(game.visual_evidence.GameEffectSources):
    def collect(self, bridge, public_state, sim_t):
        sources = super().collect(bridge, public_state, sim_t)
        if bridge.prop:
            sources[bridge.prop["instance_id"]] = bridge.prop
        for item in bridge.holdout:
            sources[item["instance_id"]] = item
        return sources


class Practice(game.ArenaBridge):
    slow_until = 0

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.player = self._duelist("yuta_okkotsu") or self._duelist("gojo_satoru")
        self.partner = self._duelist("ryomen_sukuna")
        # A real scene prop, no skill or hit event. Retire it before combat.
        self.prop = None
        self.holdout = new_holdout() if "--holdout" in sys.argv else []
        if self.player.preset == "gojo_satoru" and not self.holdout:
            self.prop = dict(
                instance_id="prop",
                event_id=uuid.uuid4().hex,
                phase="placed",
                effect_active=True,
                position=[-2, 2, -2],
            )
            log(placed=self.prop)
        self.player._player_controlled = True
        self.partner._course_dummy = True
        self.player.anchor = (-7.0, 0.0)
        self.partner.anchor = (7.0, 0.0)
        log(
            player=self.player.identifier,
            target=self.partner.identifier,
            positions=[self.player.anchor, self.partner.anchor],
            scene=self.scene_id,
        )

    def public_state(self, **kwargs):
        state = super().public_state(**kwargs)
        state["practice_prop"] = self.prop
        if self.holdout:
            state["holdout"] = self.holdout
        return state

    def apply_live_command(self, command):
        result = super().apply_live_command(command)
        if command.get("skill_key"):
            self.prop = None
            log(input=command, ack=result, tick=self.tick, sim_t=self.game.elapsed)
            if result.get("ok"):
                self.slow_until = self.game.elapsed + (1.5 if self.game.domain_manager.active else 0)
        return result

    def advance(self, dt):
        if self.holdout:
            # Slow test transport while SwiftShader compiles and reads the first frame.
            time.sleep(0.16)
        self.partner.anchor = (7.0, 0.0)
        # Manual idle ownership also suppresses the AI's automatic domain counter.
        self.partner._player_controlled = True
        flying = self.game.combat_feel.projectiles
        if flying:
            self.slow_until = self.game.elapsed + 0.2
        if self.game.elapsed < self.slow_until:
            time.sleep(0.22 if flying else 0.12)  # pace short-lived frames for an external observer
            dt = 1 / 120 if flying else 1 / 60
        super().advance(dt)
        self.partner.anchor = (7.0, 0.0)


class Recorder(game.visual_evidence.EngineEvidenceTracker):
    def record_frame(self, **kwargs):
        stamp, frame = super().record_frame(**kwargs)
        if frame["instances"]:
            public = kwargs["public_state"]
            bridge = kwargs["bridge"]
            log(
                frame=frame,
                projectiles=public["projectile_events"],
                shots=public["projectiles"],
                player=bridge.player.identifier,
                partner=bridge.partner.anchor,
                contacts=[
                    dict(owner=d.owner_id, domain=d.spec.domain_id, times=d.last_contact_at)
                    for d in bridge.game.domain_manager.active.values()
                ],
            )
        return stamp, frame


if __name__ == "__main__":
    game.visual_evidence.GameEffectSources = PracticeSources
    game.ArenaBridge = Practice
    game.visual_evidence.EngineEvidenceTracker = Recorder
    uvicorn.run(game.app, host="127.0.0.1", port=int(sys.argv[1]), log_level="warning")
