"""Sample match trajectories through the real server, no visual/HTTP timing."""
import argparse, collections, json, math, random
from unittest.mock import patch
import uuid
import web_bridge
from shinjuku_duel import GOJO_PRESET, SUKUNA_PRESET

def run(scene, orientation, start_distance, seconds):
    random.seed(20261212)
    ids = random.Random(1042)
    with patch("world_runtime.uuid.uuid4", side_effect=lambda: uuid.UUID(int=ids.getrandbits(128), version=4)):
        return _run(scene, orientation, start_distance, seconds)

def _run(scene, orientation, start_distance, seconds):
    b=web_bridge.ArenaBridge(scene)
    g,s=b._duelist(GOJO_PRESET),b._duelist(SUKUNA_PRESET)
    try:
        if orientation:
            cx,cz=b.game.world.shrine
            for actor,side in ((g,-orientation),(s,orientation)):
                actor.anchor=(cx+side*start_distance/2,cz)
                actor.base_y=b.game.collision.ground_height(*actor.anchor)
                actor.spawn_anchor=actor.anchor
        cast={g.preset:collections.Counter(),s.preset:collections.Counter()}
        intent={g.preset:collections.Counter(),s.preset:collections.Counter()}
        distances=[]; active_domains=set(); control_ticks=collections.Counter()
        lowest=collections.Counter({g.preset:g.hp,s.preset:s.hp})
        health_still=0; old_hp=(g.hp,s.hp); summon=set()
        dt=1/30
        for t in range(max(1, round(seconds/dt))):
            pending={a.preset:(a.ai_pending_skill,a.ai_cast_count) for a in (g,s)}
            b.advance(dt)
            d=math.dist(g.anchor,s.anchor); distances.append(d)
            for a in (g,s):
                old_pending,old_cast=pending[a.preset]
                if a.ai_pending_skill and old_pending!=a.ai_pending_skill: intent[a.preset][a.ai_pending_skill]+=1
                if a.ai_cast_count>old_cast and old_pending: cast[a.preset][old_pending]+=1
                lowest[a.preset]=min(lowest[a.preset],a.hp)
                if getattr(a,'domain_burnout',0)>0: control_ticks[a.preset+'_burnout']+=1
                if getattr(a,'_void_lock_sources',None): control_ticks[a.preset+'_void']+=1
            active_domains.update(domain.spec.domain_id for domain in b.game.domain_manager.active.values())
            summon.update(a.preset for a in b.game.roster.actors.values() if a.alive and a.preset not in (GOJO_PRESET,SUKUNA_PRESET))
            control_ticks['clash']+=int(any(x.clashing for x in b.game.domain_manager.active.values()))
            health_still+=int(old_hp==(g.hp,s.hp))
            old_hp=(g.hp,s.hp)
            if not (g.alive and s.alive): break
        score=(g.hp/g.max_hp)-(s.hp/s.max_hp)
        return dict(scene=scene,orientation=orientation,initial_gap=start_distance or None,
                    elapsed=round((t+1)*dt,3), hp=[round(g.hp,2),round(s.hp,2)], max_hp=[g.max_hp,s.max_hp],
                    result=('Gojo' if g.alive else 'Sukuna') if g.alive!=s.alive else 'unfinished',
                    hp_ratio_diff=round(score,4), median_gap=round(sorted(distances)[len(distances)//2],2),
                    no_hp_change_fraction=round(health_still/len(distances),3),lowest_hp=lowest,intents=intent,
                    cast_from_windup=cast, domains=sorted(active_domains),
                    status_seconds={k:round(v*dt,2) for k,v in control_ticks.items()},summons=sorted(summon))
    finally:
        b.close()
if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--seconds',type=float,default=40)
    cli.add_argument('--scene',default='shinjuku_ruins')
    cli.add_argument('--controlled',action='store_true')
    n=cli.parse_args()
    cases=[(0,0),(1,12),(-1,12),(1,32),(-1,32)] if n.controlled else [(0,0)]
    if not 0 < n.seconds <= 180:
        cli.error("--seconds must be in (0, 180]")
    for o,d in cases:
        print(json.dumps(run(n.scene,o,d,n.seconds),sort_keys=True),flush=True)
