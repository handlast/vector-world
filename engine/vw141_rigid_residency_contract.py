"""VW-141 offline reference state machine; not installed in the Ward runtime.

Logical keys never contain a storage slot. A pool chooses one active scene (the
first admitted scene by default). Switching scenes/unloading hides bodies;
resetting a scene explicitly advances its generation and retires old records.
Released bodies are archived, not silently discarded or immediately respawned.
This is a single-threaded model. Restore prepares an entire FIFO batch before
mutating it, not a concurrent physics or rendering implementation.
"""
from __future__ import annotations
from collections import deque
from dataclasses import dataclass, asdict, field, fields, replace
from enum import Enum
import copy
import math

Vec3 = tuple[float, float, float]
ZERO = (0.0, 0.0, 0.0)
FORBIDDEN_SLOT_KEYS = frozenset("slot slot_id slot_index slot_start slot_stop glyph_index glyph_indices env_slot env_index indices raw_slot".split())


class ResidencyState(str, Enum):
    RESIDENT_ORDINARY = "resident_ordinary"
    RESIDENT_RESERVE = "resident_reserve"
    PENDING_RESTORE = "pending_restore"
    ARCHIVED = "archived"
    DESTROYED = "destroyed"


class PendingAoEPolicy(str, Enum):
    DEFER_LOGICAL_HIT_RECORD = "defer_logical_hit_record"
    REJECT_UNTIL_RESIDENT = "reject_until_resident"


class ContractViolation(ValueError):
    pass


def require(ok, reason):
    if not ok:
        raise ContractViolation(reason)


def number(n):
    try:
        return type(n) in (int, float) and math.isfinite(n)
    except OverflowError:
        return False


def uint(n):
    return type(n) is int and n >= 0


def ident(x):
    return type(x) is str and bool(x.strip())


def vector(v):
    require(type(v) in (tuple, list) and len(v) == 3 and all(number(x) for x in v), "invalid nonfinite or nonnumeric vec3")
    return tuple(v)


def schema(d, keys):
    require(type(d) is dict and set(d) == set(keys), "missing or unexpected wire field")


def reject_forbidden_slot_fields(payload, *, path="$"):
    if isinstance(payload, dict):
        for k, v in payload.items():
            require(type(k) is str and k.lower() not in FORBIDDEN_SLOT_KEYS, f"forbidden reusable slot or invalid key at {path}.{k}")
            reject_forbidden_slot_fields(v, path=f"{path}.{k}")
    elif isinstance(payload, (tuple, list)):
        for value in payload:
            reject_forbidden_slot_fields(value, path=path)


@dataclass(frozen=True)
class LogicalOwner:
    scene: str
    chunk_key: str
    owner_id: str
    member_id: str
    generation: int = 0

    def key(self):
        return (self.scene, self.chunk_key, self.owner_id, self.member_id, self.generation)


@dataclass(frozen=True)
class PendingHitIntent:
    wave_token: str
    damage_delta: int
    impulse: Vec3
    omega_delta: Vec3 = ZERO


def validate_hit(h):
    require(isinstance(h, PendingHitIntent) and ident(h.wave_token) and uint(h.damage_delta), "invalid hit token or damage")
    vector(h.impulse)
    vector(h.omega_delta)


@dataclass
class FragmentSnapshot:
    owner: LogicalOwner
    group_id: str
    phase: str
    base_position: Vec3
    centroid: Vec3
    velocity: Vec3
    omega: Vec3
    local_offsets: tuple[Vec3, ...]
    radius_y: float
    support_ref: str | None = None
    settled: bool = False
    collapse_mode: str = ""
    collapse_phase: str = ""
    fracture_stage: int = 0
    parent_fragment_id: str | None = None
    damage_by_member: dict[str, int] = field(default_factory=dict)
    destroyed_members: frozenset[str] = frozenset()
    destroyed: bool = False
    unhit_ordinary: bool = False
    displacement_eps: float = 1e-4
    pending_hits: tuple[PendingHitIntent, ...] = ()
    original_pool: str | None = None
    remaining_lifetime_s: float | None = None
    wave_history: tuple[str, ...] = ()

    def to_dict(self):
        validate_snapshot(self)
        d = asdict(self)
        for k in ("base_position", "centroid", "velocity", "omega"):
            d[k] = list(d[k])
        d["local_offsets"] = [list(v) for v in self.local_offsets]
        d["pending_hits"] = [dict(wave_token=h.wave_token, damage_delta=h.damage_delta,
                                  impulse=list(h.impulse), omega_delta=list(h.omega_delta)) for h in self.pending_hits]
        d["destroyed_members"] = sorted(self.destroyed_members)
        d["wave_history"] = list(self.wave_history)
        d["schema_version"] = 2
        return d

    @classmethod
    def from_dict(cls, payload):
        reject_forbidden_slot_fields(payload)
        schema(payload, {"schema_version", *(f.name for f in fields(cls))})
        d = copy.deepcopy(payload)
        require(type(d["schema_version"]) is int and d.pop("schema_version") == 2, "unsupported snapshot schema")
        schema(d["owner"], (f.name for f in fields(LogicalOwner)))
        d["owner"] = LogicalOwner(**d["owner"])
        for k in ("base_position", "centroid", "velocity", "omega"):
            d[k] = vector(d[k])
        for k in ("local_offsets", "pending_hits", "destroyed_members", "wave_history"):
            require(type(d[k]) is list, f"invalid wire array {k}")
        d["local_offsets"] = tuple(vector(v) for v in d["local_offsets"])
        hits = []
        for h in d["pending_hits"]:
            schema(h, (f.name for f in fields(PendingHitIntent)))
            hits.append(PendingHitIntent(h["wave_token"], h["damage_delta"], vector(h["impulse"]), vector(h["omega_delta"])))
        d["pending_hits"] = tuple(hits)
        dead = d["destroyed_members"]
        require(all(ident(x) for x in dead) and len(set(dead)) == len(dead), "invalid destroyed member list")
        d["destroyed_members"] = frozenset(dead)
        d["wave_history"] = tuple(d["wave_history"])
        s = cls(**d)
        validate_snapshot(s)
        return s


def validate_snapshot(s):
    require(isinstance(s, FragmentSnapshot) and isinstance(s.owner, LogicalOwner), "invalid snapshot owner")
    require(all(ident(x) for x in s.owner.key()[:4]) and uint(s.owner.generation), "invalid logical key")
    require(ident(s.group_id) and ident(s.phase), "missing group or phase")
    require(s.original_pool in (None, "ordinary", "reserve"), "invalid original pool")
    require(s.remaining_lifetime_s is None or number(s.remaining_lifetime_s) and s.remaining_lifetime_s >= 0, "invalid lifetime")
    require(all(type(x) is str for x in (s.collapse_mode, s.collapse_phase)), "invalid collapse fields")
    require(all(x is None or ident(x) for x in (s.support_ref, s.parent_fragment_id)), "invalid logical references")
    require(all(type(x) is bool for x in (s.settled, s.destroyed, s.unhit_ordinary)), "invalid flags")
    require(uint(s.fracture_stage) and (not s.fracture_stage or s.parent_fragment_id is not None), "invalid fracture lineage")
    require(number(s.radius_y) and s.radius_y > 0 and number(s.displacement_eps) and s.displacement_eps >= 0, "invalid radius/tolerance")
    for v in (s.base_position, s.centroid, s.velocity, s.omega):
        vector(v)
    require(type(s.local_offsets) in (tuple,list) and len(s.local_offsets) > 0, "missing local geometry")
    for v in s.local_offsets:
        vector(v)
    require(type(s.damage_by_member) is dict and all(ident(k) and uint(v) for k, v in s.damage_by_member.items()), "invalid damage")
    require(type(s.destroyed_members) is frozenset and all(ident(k) for k in s.destroyed_members), "invalid destroyed members")
    require(s.destroyed or s.owner.member_id not in s.destroyed_members, "self marked dead in live snapshot")
    require(type(s.wave_history) is tuple and all(ident(k) for k in s.wave_history)
            and len(set(s.wave_history)) == len(s.wave_history), "invalid or duplicate hit history")
    require(type(s.pending_hits) is tuple and not (s.destroyed and s.pending_hits), "invalid deferred hits")
    for h in s.pending_hits:
        validate_hit(h)
    tokens = [h.wave_token for h in s.pending_hits]
    require(len(tokens) == len(set(tokens)) and set(tokens).issubset(s.wave_history), "deferred hit missing receipt or duplicate")


@dataclass
class ResidencyView:
    state: ResidencyState
    snapshot: FragmentSnapshot
    visible: bool
    collidable_as_live: bool


TABLE = (("ordinary", ResidencyState.RESIDENT_ORDINARY), ("reserve", ResidencyState.RESIDENT_RESERVE),
         ("pending_restore", ResidencyState.PENDING_RESTORE), ("archived", ResidencyState.ARCHIVED),
         ("destroyed", ResidencyState.DESTROYED))


def apply_hits(s):
    """Build and validate all deferred changes before any state is committed."""
    if not s.pending_hits:
        return s
    vel, omega = s.velocity, s.omega
    damage = dict(s.damage_by_member)
    moves = False
    for h in s.pending_hits:
        vel = vector(tuple(x+y for x,y in zip(vel, h.impulse)))
        omega = vector(tuple(x+y for x,y in zip(omega, h.omega_delta)))
        moves |= any(h.impulse) or any(h.omega_delta)
        if h.damage_delta:
            k = s.owner.member_id
            damage[k] = damage.get(k, 0) + h.damage_delta
    p = replace(s, velocity=vel, omega=omega, damage_by_member=damage, settled=False if moves else s.settled,
                pending_hits=(), unhit_ordinary=False)
    validate_snapshot(p)
    return p


class RigidResidencyPool:
    def __init__(self, *, ordinary_capacity, reserve_capacity, aoe_policy=PendingAoEPolicy.DEFER_LOGICAL_HIT_RECORD):
        require(uint(ordinary_capacity) and uint(reserve_capacity), "invalid capacity")
        require(isinstance(aoe_policy, PendingAoEPolicy), "invalid AoE policy")
        self.ordinary_capacity, self.reserve_capacity = ordinary_capacity, reserve_capacity
        self.aoe_policy = aoe_policy
        self.generations = {}
        self.active_scene = None
        self.mount_epochs = {}
        self.events = []
        for name, _ in TABLE:
            setattr(self, name, {})
        self.pending_order = deque()

    @property
    def _applied_wave_tokens(self):
        return {(k,t) for name,_ in TABLE for k,s in getattr(self,name).items() for t in s.wave_history}

    def _event(self, kind, k, **extra):
        self.events.append(dict(kind=kind, owner=k, **extra))

    def _locate(self, key):
        for name, state in TABLE:
            bucket = getattr(self, name)
            if key in bucket:
                return name, state, bucket[key]
        return None

    def state_of(self, owner):
        row = self._locate(owner.key())
        if row is None:
            return None
        name, state, s = row
        live = name in ("ordinary", "reserve")
        return ResidencyView(state, copy.deepcopy(s), live, live)

    def _choose(self, preference, n, r):
        choices = ("reserve", "ordinary") if preference == "reserve" else ("ordinary", "reserve")
        return next((name for name in choices if (n < self.ordinary_capacity if name == "ordinary" else r < self.reserve_capacity)), None)

    def mount_epoch(self, owner):
        return self.mount_epochs.get(owner.key())

    def _guard_epoch(self, key, expected):
        if expected is not None:
            require(uint(expected) and self.mount_epochs.get(key) == expected, "stale residency callback")

    def _bump(self, key):
        self.mount_epochs[key] = self.mount_epochs.get(key, 0) + 1

    def _set_pending(self, s):
        k = s.owner.key()
        self.pending_restore[k] = s
        self._bump(k)
        self.pending_order.append(k)

    def select_scene(self, scene, generation=0):
        """The trusted world manager alone changes scene epochs. Old events cannot advance one."""
        require(ident(scene) and uint(generation) and generation >= self.generations.get(scene,0), "stale scene activation")
        if self.active_scene != scene:
            for bucket in ("ordinary","reserve"):
                for k,s in list(getattr(self,bucket).items()):
                    self._set_pending(replace(s, original_pool=s.original_pool or bucket))
                    del getattr(self,bucket)[k]
        if generation > self.generations.get(scene,0):
            for name,_ in TABLE:
                b = getattr(self,name)
                for k in [k for k in b if k[0] == scene]:
                    del b[k]
                    self.mount_epochs.pop(k, None)
            self.pending_order = deque(k for k in self.pending_order if k in self.pending_restore)
        self.generations[scene] = generation
        self.active_scene = scene

    def admit_live(self, snap, *, prefer_reserve=False):
        # Conversion also breaks references to caller-owned mutable nested data.
        s = FragmentSnapshot.from_dict(snap.to_dict())
        scene, k = s.owner.scene, s.owner.key()
        require(s.owner.generation == self.generations.get(scene,0), "stale or unregistered generation")
        if s.destroyed:
            s = replace(s, destroyed_members=s.destroyed_members | {s.owner.member_id})
        row = self._locate(k)
        if row:
            require(row[2].to_dict() == s.to_dict(), "conflicting replay for existing fragment")
            return row[1]
        if s.pending_hits:
            apply_hits(s)   # reject poisoned future restore now
        if self.active_scene is None:
            self.active_scene = scene
        self.generations.setdefault(scene, s.owner.generation)
        if s.destroyed:
            require(not s.pending_hits, "dead record has deferred hits")
            self.destroyed[k] = s
            self._bump(k)
            return ResidencyState.DESTROYED
        pool = self._choose("reserve" if prefer_reserve else s.original_pool, len(self.ordinary), len(self.reserve)) if self.active_scene == scene else None
        if pool:
            getattr(self,pool)[k] = apply_hits(s)
            self._bump(k)
            return dict(TABLE)[pool]
        self._set_pending(s)
        return ResidencyState.PENDING_RESTORE

    def _check_scope(self, scope):
        # Local synchronous calls may omit scope. Queue/delayed callbacks must
        # carry the captured scene and generation rather than resolve "current".
        if scope is not None:
            require(type(scope) is tuple and len(scope) == 2 and ident(scope[0]) and uint(scope[1])
                    and scope[0] == self.active_scene and self.generations.get(scope[0]) == scope[1],
                    "stale or foreign active-window scope")

    def unload_chunk(self, chunk_key, *, scope=None):
        self._check_scope(scope)
        require(ident(chunk_key), "invalid chunk")
        moved = []
        for name in ("ordinary", "reserve"):
            b = getattr(self,name)
            for k in sorted(k for k in b if k[0] == self.active_scene and k[1] == chunk_key):
                s = b.pop(k)
                self._set_pending(replace(s, original_pool=s.original_pool or name))
                moved.append(s.owner)
        return moved

    def release_slot(self, owner, *, expected_epoch=None):
        """Explicitly release hardware residency; preserve state until requested again."""
        k = owner.key()
        self._guard_epoch(k, expected_epoch)
        row = self._locate(k)
        if not row or row[0] not in ("ordinary","reserve"):
            return False
        name,_,s = row
        self.archived[k] = replace(s, original_pool=s.original_pool or name)
        del getattr(self,name)[k]
        self._bump(k)
        self._event("release_to_archive", k)
        return True

    def request_archived(self, owner):
        k = owner.key()
        if k not in self.archived:
            return False
        self._set_pending(self.archived.pop(k))
        return True

    def request_evict_ordinary(self, owner, *, requester):
        k = owner.key()
        s = self.ordinary.get(k)
        if not s or s.unhit_ordinary:
            return False
        self._set_pending(replace(s, original_pool=s.original_pool or "ordinary"))
        del self.ordinary[k]
        return True

    def destroy(self, owner, *, expected_epoch=None):
        k = owner.key()
        self._guard_epoch(k, expected_epoch)
        row = self._locate(k)
        require(row is not None, "destroy of unknown/retired generation")
        name,_,s = row
        if name == "destroyed":
            return
        self.destroyed[k] = replace(s, destroyed=True, destroyed_members=s.destroyed_members | {owner.member_id}, pending_hits=())
        del getattr(self,name)[k]
        if name == "pending_restore":
            self.pending_order.remove(k)
        self._bump(k)
        self._event("mark_destroyed", k)

    def apply_aoe_hit(self, owner, intent, *, expected_epoch=None):
        validate_hit(intent)
        k, h = owner.key(), copy.deepcopy(intent)
        self._guard_epoch(k, expected_epoch)
        row = self._locate(k)
        require(row is not None, "hit on unknown/retired generation")
        name,_,s = row
        if name == "destroyed":
            return "ignored_destroyed"
        if h.wave_token in s.wave_history:
            return "ignored_duplicate_wave"
        pending = name in ("pending_restore","archived")
        if pending and self.aoe_policy == PendingAoEPolicy.REJECT_UNTIL_RESIDENT:
            return "rejected_pending_policy"
        next_s = replace(s, pending_hits=s.pending_hits+(h,), wave_history=s.wave_history+(h.wave_token,))
        validate_snapshot(next_s)
        live = apply_hits(next_s)  # preflight sums before recording token; no live/pending poison
        getattr(self,name)[k] = next_s if pending else live
        self._event("deferred" if pending else "hit", k, wave_token=h.wave_token)
        return "deferred_logical_hit" if pending else "applied_live"

    def restore_active_chunks(self, active_chunk_keys, *, inject_failure_for=None, scope=None):
        self._check_scope(scope)
        require(isinstance(active_chunk_keys,(set,frozenset)) and all(ident(k) for k in active_chunk_keys), "invalid active chunks")
        self.assert_invariants()
        n,r = len(self.ordinary),len(self.reserve)
        plan = []
        result = dict(restored_ordinary=[], restored_reserve=[], still_pending=[])
        for k in self.pending_order:
            s = self.pending_restore[k]
            if k[0] != self.active_scene or k[1] not in active_chunk_keys:
                continue
            name = self._choose(s.original_pool,n,r)
            if name is None:
                result["still_pending"].append(s.owner)
                continue
            prepared = apply_hits(s)
            if s.owner == inject_failure_for:
                raise RuntimeError("injected atomic restore failure")
            n += name == "ordinary"
            r += name == "reserve"
            plan.append((name,k,prepared))
            result["restored_"+name].append(s.owner)
        if plan:
            # No mutable input, validation, calls to foreign code, or per-record fault hooks after preflight.
            for name,k,s in plan:
                getattr(self,name)[k] = s
                del self.pending_restore[k]
                self._bump(k)
                self._event("restore_committed",k,target_pool=name)
            self.pending_order = deque(k for k in self.pending_order if k in self.pending_restore)
        return result

    def assert_invariants(self):
        require(len(self.ordinary)<=self.ordinary_capacity and len(self.reserve)<=self.reserve_capacity,"capacity exceeded")
        seen = set()
        for name,_ in TABLE:
            for k,s in getattr(self,name).items():
                validate_snapshot(s)
                require(k == s.owner.key() and k not in seen, "duplicate or mismatched owner")
                seen.add(k)
                require(self.generations.get(k[0]) == k[4], "unregistered or stale generation")
                require((name=="destroyed") == s.destroyed, "tombstone mismatch")
                if name=="destroyed":
                    require(s.owner.member_id in s.destroyed_members, "unmarked tombstone")
                if name in ("ordinary","reserve"):
                    require(k[0]==self.active_scene,"cross-scene active body")
                if name not in ("pending_restore","archived"):
                    require(not s.pending_hits,"deferred hits on nondormant record")
                if s.pending_hits:
                    apply_hits(s)
        require(set(self.mount_epochs) == seen and all(uint(n) and n>0 for n in self.mount_epochs.values()), "invalid residency incarnations")
        require(set(self.pending_order)==set(self.pending_restore) and len(self.pending_order)==len(self.pending_restore), "invalid pending FIFO")

    def to_dict(self):
        """Strict wire checkpoint. Queue order, archived records, hit receipts and scene epochs survive reload."""
        self.assert_invariants()
        return dict(version=2, ordinary_capacity=self.ordinary_capacity, reserve_capacity=self.reserve_capacity,
                    policy=self.aoe_policy.value, active_scene=self.active_scene, generations=dict(self.generations),
                    records={name:[getattr(self,name)[k].to_dict() | {"mount_epoch": self.mount_epochs[k]} for k in (self.pending_order if name=="pending_restore"
                                     else getattr(self,name))] for name,_ in TABLE})

    @classmethod
    def from_dict(cls,d):
        schema(d,("version","ordinary_capacity","reserve_capacity","policy","active_scene","generations","records"))
        require(type(d["version"]) is int and d["version"]==2,"unsupported checkpoint schema")
        try:
            policy=PendingAoEPolicy(d["policy"])
        except (ValueError,TypeError) as e:
            raise ContractViolation("invalid checkpoint policy") from e
        p=cls(ordinary_capacity=d["ordinary_capacity"],reserve_capacity=d["reserve_capacity"],aoe_policy=policy)
        gs=d["generations"]
        require(type(gs) is dict and all(ident(k) and uint(v) for k,v in gs.items()),"invalid scene generations")
        p.generations=dict(gs)
        p.active_scene=d["active_scene"]
        require((p.active_scene is None and not gs) or ident(p.active_scene) and p.active_scene in gs,"invalid active scene")
        schema(d["records"],dict(TABLE))
        for name,_ in TABLE:
            rows=d["records"][name]
            require(type(rows) is list,"invalid checkpoint records")
            for row in rows:
                require(type(row) is dict and uint(row.get("mount_epoch")) and row["mount_epoch"]>0, "missing or invalid residency incarnation")
                epoch=row["mount_epoch"]
                s=FragmentSnapshot.from_dict({k:v for k,v in row.items() if k!="mount_epoch"})
                k=s.owner.key()
                p.mount_epochs[k]=epoch
                b=getattr(p,name)
                require(k not in b,"duplicate checkpoint key")
                b[k]=s
                if name=="pending_restore":
                    p.pending_order.append(k)
        p.assert_invariants()
        return p
