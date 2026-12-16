import numpy as np
import pytest
from bench_sweep_course import command
from sweep_course import DIRECTIONS, SCENE, RANGE, START
from web_bridge import ArenaBridge


@pytest.mark.parametrize("lane,breaks,removed,damage",[(0,146,1166,136),(1,438,3501,0)])
def test_contact_coverage_and_sync(lane,breaks,removed,damage):
    a=ArenaBridge(SCENE,pilot=True,materials1024=True)
    try:
        c=a.course
        coll=a.game.collision
        aim=DIRECTIONS[lane]
        def at(d):
            return START[0]+d*aim[0],START[1]+d*aim[1]
        def blocked(d):
            x,z=at(d)
            return coll.blocked_3d(x,.34,z,radius=.33,height=1.74)
        assert blocked(36) and blocked(6998) and blocked(7006)
        assert a.vector_frame(include_actors=False)
        assert a.apply_live_command(command(a,aim))["ok"]
        assert a.apply_live_command(command(a,aim))["reason"]=="cast_busy"
        target=a._duelist("ryomen_sukuna")
        for tick in range(160):
            before=c.broken
            a.advance(1/60)
            assert c.broken-before<=12 and len(c.moving)<=48
            if tick<16:
                assert c.seq==0 and c.cue()["stage"]=="windup"
            a.vector_frame(include_actors=False)
            if c.done is not None:
                break
        assert c.done and c.work.covered==RANGE
        assert (c.broken,c.removed,c.damage)==(breaks,removed,damage)
        assert target.hp==1850-damage
        assert not blocked(36) and not blocked(6998) and blocked(7006)
        assert np.array_equal(a._last_sent_env_active,a.game.rasterizer.active[:a._vector_env_count])
        assert a.apply_live_command(command(a,aim))["reason"]=="cooldown"
        # Invalidated columns cannot be detached twice.
        for _ in range(190):
            a.advance(1/60)
        assert a.apply_live_command(command(a,aim))["ok"]
        for _ in range(124):
            a.advance(1/60)
        assert c.seq==2 and c.done and not c.removed and not c.broken
        assert target.hp==1850-2*damage
    finally:
        a.close()


def test_cancel_on_release_and_takeover_guard():
    a=ArenaBridge(SCENE,pilot=True,materials1024=True)
    try:
        c=a.course
        cmd=command(a,DIRECTIONS[0])
        assert a.apply_live_command({**cmd,"actor_id":a._duelist("ryomen_sukuna").identifier})["reason"]=="course_partner"
        assert a.apply_live_command(cmd)["ok"]
        a.apply_live_command({"type":"player_control","active":False,"actor_id":c.fighter.identifier})
        for _ in range(30):
            a.advance(1/60)
        assert not c.pending and not c.work and c.ready<=a.game.elapsed
    finally:
        a.close()
