"""Bounded, per-owner Ten Shadows rules; no network commands and no hidden damage.

Evidence: Shueisha's official character index (shonenjump.com/j/vote_jujutsu_kaisen/)
describes White -> Black Totality, Nue + Toad as an extension, Round Deer healing and
Piercing Ox's straight-line charge. Original chapter locators for destruction and the
ritual are https://shonenjumpplus.com/episode/10834108156754144339 (#47) and
https://shonenjumpplus.com/episode/13933686331800208144 (#117); interior pages require
licensed access. The rules below are a conservative playable interpretation, not scan
transcriptions. Numeric ranges, budget, ritual HP and intent parameters are game tuning.
"""
from dataclasses import dataclass
from types import MappingProxyType
import math

SCHEMA = "ten-shadows/1"
WHITE, BLACK = "divine_dog_white", "divine_dog_black"
TOTALITY, EXTENSION = "divine_dog_totality", "wells_unknown_abyss"

@dataclass(frozen=True)
class Form:
    family: str
    label: str
    cost: int = 1
    effect: str = ""  # semantic intent, not a claim that an actor rig exists


FORMS = MappingProxyType({
    WHITE: Form("divine_dogs", "玉犬·白", effect="pounce"),
    BLACK: Form("divine_dogs", "玉犬·黑", effect="pounce"),
    "nue": Form("nue", "鵺", effect="airborne_shock"),
    "toad": Form("toad", "虾蟇", effect="tether"),
    "great_serpent": Form("great_serpent", "大蛇", effect="constrict"),
    "max_elephant": Form("max_elephant", "满象", cost=2, effect="water"),
    "rabbit_escape": Form("rabbit_escape", "脱兔", effect="decoy"),
    "round_deer": Form("round_deer", "圆鹿", effect="restore"),
    "piercing_ox": Form("piercing_ox", "贯牛", effect="straight_charge"),
    "mourning_tiger": Form("mourning_tiger", "虎葬"),  # no invented solo attack
    "mahoraga": Form("mahoraga", "魔虚罗", effect="adapt"),
})
DERIVED = MappingProxyType({
    TOTALITY: Form("divine_dogs", "玉犬·浑", effect="pounce"),
    EXTENSION: Form("extension", "不知井底", effect="flying_tether"),
    "agito": Form("totality", "嵌合兽·颚吐", effect="combined_support"),
})
_ALL = {**FORMS, **DERIVED}


@dataclass(frozen=True)
class Manifest:
    owner: str
    form: str
    entity: str
    generation: int


@dataclass
class _Trial:
    token: int
    form: str
    entity: str
    hp: float
    assisted: bool = False


class ShadowRegistry:
    """Rules ledger, never a second set of hitpoints for live controlled actors.

    Controllers pass actual entity IDs and accepted combat outcomes. Generation
    stamps make delayed callbacks from a previous manifestation harmless. The
    capacity is a simultaneous presence budget, not another cursed-energy pool.
    """
    def __init__(self, owner, controlled=(WHITE, BLACK), *, scenario_agito=False, capacity=2):
        if not isinstance(owner, str) or not owner or len(owner) > 120:
            raise ValueError("invalid_owner")
        if type(capacity) is not int or not 1 <= capacity <= 10:
            raise ValueError("invalid_capacity")
        initial = frozenset(controlled)
        if not initial <= FORMS.keys():
            raise ValueError("unknown_base_form")
        self.owner, self.capacity = owner, capacity
        self.controlled, self.destroyed = set(initial), set()
        self._scenario_agito = bool(scenario_agito)
        self.active, self._trial, self.revision = {}, None, 0

    @classmethod
    def shinjuku(cls, owner):
        # Existing story actors are available in THIS preset. Don't pretend
        # playing the duel proved a solo ritual or invent how each donor died.
        return cls(owner, ("mahoraga",), scenario_agito=True)

    @staticmethod
    def _source(form):
        return BLACK if form == TOTALITY else form

    def _accessible(self, form):
        if self._source(form) in self.destroyed:
            return "destroyed"
        if form == EXTENSION:
            return "ready" if {"nue", "toad"} <= self.controlled - self.destroyed else "needs_parents"
        if form == TOTALITY:
            return "ready" if WHITE in self.destroyed and BLACK in self.controlled else "needs_inheritance"
        if form == "agito":
            return "ready" if self._scenario_agito else "needs_authored_recipe"
        return "ready" if form in self.controlled else "untamed"

    def eligibility(self, form):
        if not isinstance(form, str) or form not in _ALL:
            return "unknown_form"
        access = self._accessible(form)
        if access != "ready":
            return access
        if any(self._source(f) == self._source(form) for f in self.active):
            return "already_active"
        if sum(_ALL[f].cost for f in self.active) + _ALL[form].cost > self.capacity:
            return "capacity"
        return "ready"

    def manifest(self, form, entity):
        if (self.eligibility(form) != "ready" or not isinstance(entity, str)
                or not entity or len(entity) > 160 or entity == self.owner
                or self._trial and entity == self._trial.entity
                or any(m.entity == entity for m in self.active.values())):
            return None
        self.revision += 1
        receipt = Manifest(self.owner, form, entity, self.revision)
        self.active[form] = receipt
        return receipt

    def end(self, receipt, *, defeated=False):
        if not isinstance(receipt, Manifest) or self.active.get(receipt.form) != receipt:
            return False
        del self.active[receipt.form]
        if defeated and receipt.form != EXTENSION:
            self.destroyed.add(self._source(receipt.form))
        # The temporary extension's defeat never kills either parent. Ending
        # control on other summons never destroys or inherits their technique.
        self.revision += 1
        return True

    def start_trial(self, form, entity, hp):
        if (self._trial is not None or not isinstance(form, str) or form not in FORMS
                or form in self.controlled or form in self.destroyed
                or not isinstance(entity, str) or not entity or len(entity) > 160
                or entity == self.owner or any(m.entity == entity for m in self.active.values())
                or not _positive(hp)):
            return None
        self.revision += 1
        self._trial = _Trial(self.revision, form, entity, float(hp))
        return self._trial.token

    def assist_trial(self, token):
        """Register an outside participant/intervention, even if it deals no damage."""
        if self._trial is None or token != self._trial.token:
            return False
        if not self._trial.assisted:
            self._trial.assisted = True
            self.revision += 1
        return True

    def abandon_trial(self, token):
        if self._trial is None or self._trial.token != token:
            return False
        self._trial = None
        self.revision += 1
        return True

    def hit_trial(self, token, entity, source, confirmed_damage):
        """Standalone ritual resolver; pass resolved damage once. Never use client claims.

        Only the owner and currently controlled manifestations count as solo.
        An outside hit invalidates acquisition even when the owner lands the last blow.
        """
        trial = self._trial
        if trial is None or trial.token != token or trial.entity != entity or not _positive(confirmed_damage):
            return "ignored"
        if source != self.owner and not any(m.entity == source for m in self.active.values()):
            trial.assisted = True
        trial.hp = max(0., trial.hp - float(confirmed_damage))
        self.revision += 1
        if trial.hp > 0:
            return "ongoing"
        self._trial = None
        if trial.assisted:
            return "void_assisted"
        self.controlled.add(trial.form)
        return "tamed"

    def snapshot(self):
        return {"schema": SCHEMA, "owner": self.owner, "revision": self.revision,
                "controlled": sorted(self.controlled), "destroyed": sorted(self.destroyed),
                "scenario_forms": ["agito"] if self._scenario_agito else [],
                "active": {f: m.entity for f, m in sorted(self.active.items())},
                "capacity_used": sum(_ALL[f].cost for f in self.active), "capacity": self.capacity,
                "trial": self._trial.form if self._trial else None}


def _positive(n):
    return type(n) in (float, int) and 0 < n <= 1.e8


@dataclass(frozen=True)
class Reach:
    effect: str
    length: float
    sweep_radius: float


REACH = MappingProxyType({
    WHITE: Reach("pounce", 3., .35), BLACK: Reach("pounce", 3., .35),
    TOTALITY: Reach("pounce", 4.5, .55), "toad": Reach("tether", 8., .15),
    EXTENSION: Reach("flying_tether", 8., .15),
})


def contact_intent(receipt, registry, origin, forward, target, target_radius, *, obstacle_at=None):
    """Return resolved swept-sphere contact (or None); no targeting by name or free damage.

    'obstacle_at' is the world's first blocking contact along the same sweep.
    The consuming movement/damage system, not this geometry helper, owns response.
    """
    if not isinstance(receipt, Manifest) or registry.active.get(receipt.form) != receipt:
        return None
    rule = REACH.get(receipt.form)
    if not rule or not _positive(target_radius):
        return None
    def vec3(v):
        return isinstance(v, (tuple, list)) and len(v) == 3 and all(
            type(n) in (float, int) and -1.e7 <= n <= 1.e7 for n in v)
    if not all(vec3(p) for p in (origin, forward, target)):
        return None
    if obstacle_at is not None and (type(obstacle_at) not in (float, int) or not 0 <= obstacle_at <= 1.e8):
        return None
    norm = math.hypot(*forward)
    if norm < 1.e-8:
        return None
    unit = tuple(n/norm for n in forward)
    offset = tuple(b-a for a, b in zip(origin, target))
    projection = sum(x*y for x, y in zip(offset, unit))
    perpendicular2 = max(0., sum(x*x for x in offset) - projection*projection)
    discriminant = (target_radius + rule.sweep_radius)**2 - perpendicular2
    if discriminant < 0:
        return None
    span = math.sqrt(discriminant)
    t = max(0., projection - span)
    if projection + span < 0 or t > rule.length or obstacle_at is not None and obstacle_at <= t:
        return None
    return {"schema": "shadow-contact/1", "source": receipt.entity, "form": receipt.form,
            "effect": rule.effect, "distance": t, "point": tuple(x+t*d for x,d in zip(origin,unit))}
