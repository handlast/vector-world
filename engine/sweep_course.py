"""Two repeatable 7 km urban facade lanes built from real VEC1 cells.

The training fixtures have independent vertical load paths, not the station's
cohesive floor graph. Distance is an authored game parameter, not source lore.
"""
from __future__ import annotations

import math

import actor_cues
import boss_ai
import domain_engine
import web_fps_aim as aim
from long_sweep import Box, Grid, Ribbon, Traversal

SCENE, FIGHTER, SKILL = "rift_7000", "rift_runner", "ribbon_7000"
RANGE, HALF_WIDTH, WINDUP, COOLDOWN = 7000., .68, .28, 2.8
PITCH = 2.4       # exact in the 6m/255 VEC1 scale byte
START = (-7., 0.)
DIRECTIONS = ((1.,0.),(.6,-.8))


def register():
    import world_runtime
    world_runtime.register_boss_preset(FIGHTER, 1650.)
    boss_ai.PRESET_DEFAULT_ARCHETYPE[FIGHTER] = FIGHTER
    boss_ai.ARCHETYPE_PROFILES[FIGHTER] = boss_ai.AIProfile(
        FIGHTER, 2.4, 13.5, .68, .24, ("arcane_impact",), seek_touch=True)
    boss_ai.SKILL_DAMAGE_PROFILE[SKILL] = (136., "slash", "shred", .01, 0.)


def compile_lane(builder, boxes, geometry, ranges, collider, record):
    # Regular lattice in world space for axial and tilted routes alike.
    # Each bay is a distinct column. Ground rows have their own ownership.
    pitch = PITCH
    seen = set()
    first = len(builder.glyphs)
    for lane,(dx,dz) in enumerate(DIRECTIONS):
        for step in range(12,2940):
            x,z = dx*step, dz*step
            for n in range(-2,3):
                gx,gz = round(x-n*dz), round(z+n*dx)
                if (gx,gz) in seen:
                    continue
                seen.add((gx,gz))
                tint = "#bc8352" if n in (-2,2) else "#465489"
                builder.add((START[0]+gx*pitch,-.3,START[1]+gz*pitch),(0,1,0),".",tint,"road")
        for station, d in enumerate([*range(36,6990,48),6998.,7006.]):
            # The oblique lane uses AABBs on a staggered row. Last two
            # stations are inside/outside sentinels and remain visible to QA.
            for bay in range(-4,5):
                # Keep 2.4 m between centres on the major cross axis.
                x=START[0]+d*dx+(bay*pitch if lane else 0)
                z=START[1]+d*dz+(0 if lane else bay*pitch)
                n = 6+(station*37+lane)%5
                start = len(builder.glyphs)
                for j in range(n):
                    part = "concrete-wall"
                    color = "#d69d53" if station%5==0 else "#8ca1b5"
                    if j==0 and not bay:
                        color = "#ef595d"
                    elif j not in (0,n-1) and bay%3:
                        color,part = ("#5d8b9f" if not lane else "#5a688d"),"glass"
                    builder.add((x,(j+.5)*pitch,z),(-dx,0,-dz),"#",color,part)
                box=collider(x,z,pitch/2,pitch/2,"midrise",height=n*pitch)
                boxes.append(box)
                geometry.append(record(0,box,start,len(builder.glyphs)))
    ranges.append((first,len(builder.glyphs),pitch))


class Course:
    def __init__(self, bridge):
        self.bridge = bridge
        self.columns = bridge._building_geometry
        self.grid = Grid(Box(b.x,b.z,b.half_width,b.half_depth) for b,_ in self.columns)
        # Reuse the ordinary static-collider broad phase without inventing
        # a visual district, colliders or proxies for the distant lanes.
        self.all_by_chunk = {}
        bridge.game.collision.set_streamed_colliders((),district=self)
        self.fighter = bridge._duelist(FIGHTER)
        self.ready = 0.
        self.pending = None
        self.work = None
        self.seq = self.frames = self.removed = self.broken = self.damage = self.falling = 0
        self.at = 0.
        self.slope = 0.
        self.done = None
        self.moving = []
        self.recent = []

    def cast(self, actor, sight):
        game = self.bridge.game
        result = {"skill":SKILL,"actor":actor.identifier}
        reason = None
        if actor is not self.fighter or sight is None or not getattr(actor,"_player_controlled",False):
            reason="aim_required"
        elif actor.time_lock_remaining > 0 or actor.frozen or domain_engine.void_controlled(actor):
            reason="disabled"
        elif self.pending or (self.work and self.done is None):
            reason="cast_busy"
        elif game.elapsed < self.ready:
            reason="cooldown"
        elif math.hypot(sight.direction[0],sight.direction[2]) < .01:
            reason="horizontal_aim_required"
        if reason:
            return {**result,"ok":False,"reason":reason}
        self.pending=(game.elapsed,sight.direction[0],sight.direction[1],sight.direction[2],float(sight.origin[1]))
        self.ready=game.elapsed + WINDUP + COOLDOWN
        return {**result,"ok":True,"windup":WINDUP,"reach":RANGE}

    def update_aim(self, sight):
        if self.pending is None or sight is None:
            return
        if math.hypot(sight.direction[0], sight.direction[2]) < .01:
            return
        self.pending = (self.pending[0], sight.direction[0], sight.direction[1], sight.direction[2], float(sight.origin[1]))

    def _hit_y_at(self, along: float) -> float:
        return self.y + max(0.0, along) * self.slope

    def _release(self, game, dx, dy, dz, origin_y):
        actor=self.fighter
        horiz=math.hypot(dx,dz)
        ribbon=Ribbon(*actor.anchor,dx,dz,RANGE,HALF_WIDTH)
        self.work=Traversal(self.grid,ribbon)
        self.seq+=1
        self.at=game.elapsed
        self.done=None
        self.frames=self.removed=self.broken=self.damage=self.falling=0
        pitched = abs(dy) >= 1e-5
        self.slope = (dy / horiz) if pitched else 0.0
        self.y = float(origin_y) if pitched else (actor.base_y + 1.48)
        point=None
        for other in list(game.roster.actors.values()):
            if (not other.alive or not other.roster_visible or other is actor
                    or not boss_ai.are_factions_hostile(actor.faction,other.faction)
                    or game.elapsed<self.bridge.invincible_until.get(other.identifier,0.)):
                continue
            _,height,radius=aim.dims(other,metric_height=game._metric_height)
            x,z=other.anchor
            along=(x-ribbon.x)*ribbon.dx+(z-ribbon.z)*ribbon.dz
            lateral=(x-ribbon.x)*ribbon.dz-(z-ribbon.z)*ribbon.dx
            hit_y = self._hit_y_at(along)
            if not (other.base_y <= hit_y <= other.base_y+height and
                    math.hypot(max(abs(lateral)-HALF_WIDTH,0),max(-along,along-RANGE,0))<=radius):
                continue
            point=(x,hit_y,z)
            self.damage += boss_ai._apply_damage_to_actor(
                game,actor,other,SKILL,boss_ai.resolve_profile(actor),
                impact=(point,(ribbon.dx,dy,ribbon.dz)))
        actor_cues.release(game,actor,SKILL,point=point,amount=self.damage,recovery=.56)

    def _hit(self, i):
        game=self.bridge.game
        box, ids=self.columns[i]
        r=self.work.ribbon
        along=(box.x-r.x)*r.dx+(box.z-r.z)*r.dz
        hit_y=self._hit_y_at(along)
        if not 0. <= hit_y < box.height:
            return
        # At most ten cells in one owned column. Disconnect its supported
        # suffix only. Repeated hits never duplicate a detached column.
        slot=int(hit_y/PITCH)
        ras=game.rasterizer
        idx=ids[slot]
        if not ras.active[idx]:
            return
        upper=ids[slot+1:]
        upper=upper[ras.active[upper]]
        ras.active[idx]=False
        if not slot:
            game.collision.breached_colliders.add(id(box))
        self.broken+=1
        self.removed+=1
        if len(upper):
            lifetime = .36 if math.dist((box.x,box.z),self.fighter.anchor)<120. else .065
            self.moving.append((upper,lifetime,game.elapsed))
            self.falling+=len(upper)
        self.recent.append([round(box.x,2),round(box.z,2),round(hit_y,2),game.elapsed])

    def step(self):
        game=self.bridge.game
        if self.pending:
            start,dx,dy,dz,origin_y=self.pending
            a=self.fighter
            if (not a.alive or not a.roster_visible or not getattr(a,"_player_controlled",False)
                    or a.frozen or a.time_lock_remaining>0 or domain_engine.void_controlled(a)):
                self.pending=None
                self.ready=game.elapsed
            elif game.elapsed-start >= WINDUP:
                self.pending=None
                self._release(game,dx,dy,dz,origin_y)
        if not self.work or self.done is not None:
            return
        self.frames+=1
        self.recent=[row for row in self.recent if game.elapsed-row[3]<.23][-20:]
        # Fixed cap independent of dt: back-pressure instead of dropping
        # queued contacts at high frame rates. Max 48*9 moving vector rows.
        if len(self.moving)<=36:
            self.work.advance(self._hit,max_hits=12,max_bands=2,max_visits=96)
        keep=[]
        ras=game.rasterizer
        for ids,lifetime,at in self.moving:
            p=min(1.,(game.elapsed-at)/lifetime)
            if p<1.:
                ras.offsets[ids,1]=-PITCH*p*p
                keep.append((ids,lifetime,at))
            else:
                ras.active[ids]=False
                ras.offsets[ids,1]=0
                self.removed+=len(ids)
        self.moving=keep
        if self.work.exhausted and not self.moving:
            self.done=game.elapsed
            self.recent.clear()

    def cue(self):
        if self.pending:
            return {"skill":SKILL,"stage":"windup","p":min(1.,max(0.,
                (self.bridge.game.elapsed-self.pending[0])/WINDUP))}
        return actor_cues.sample(self.fighter,self.bridge.game.elapsed)

    def status(self):
        now=self.bridge.game.elapsed
        state={"seq":self.seq,"reach":RANGE,"ready_in":round(max(0.,self.ready-now),2),
               "pending":bool(self.pending)}
        if not self.work:
            return state
        r=self.work.ribbon
        return {**state,"done":self.done is not None,"bands_completed":self.work.covered,
                "seconds":round((self.done or now)-self.at,3),"age":round(now-self.at,3),
                "origin":[r.x,self.y,r.z],"direction":[r.dx,r.dz],"slope":round(self.slope,6),"slices":self.frames,
                "columns":self.broken,"removed":self.removed,"damage":round(self.damage,2),
                "tiles":len(self.work.tiles),"tests":self.work.tests,
                "recent":[[x,z,y,round(now-t,3)] for x,z,y,t in self.recent]}
