"""Game-owned source registration. Only authoritative contacts and projectile data."""
from typing import Any


class GameEffectSources:
    def __init__(self, epoch: int):
        self.epoch = epoch
        self._event_counter: int = 0
        self._last_domain_seq = 0
        self._prev_ladder_contacts: dict[tuple[str, str], float] = {}
        self._active_ladder_events: dict[tuple[str, str], str] = {}
        self._seen_red_impact_seqs: dict[int, str] = {}

    def _next_event_id(self, skill: str, cast_id: str, target_id: str) -> str:
        self._event_counter += 1
        return f"ev:{self.epoch}:{self._event_counter}:{skill}:{cast_id}:{target_id}"

    def collect(self, bridge, public_state, sim_t):
        instances: dict[str, dict[str, Any]] = {}

        self.register_contacts(instances, bridge, sim_t)
        self.register_projectiles(instances, public_state, sim_t)
        self.register_fractures(instances, public_state)
        return instances

    def register_fractures(self, instances, public_state):
        # The server records a discrete break. Its rolling history is not a
        # duration: only the renderer knows when the last fragments leave.
        previous = self._last_domain_seq
        for event in public_state.get("domain_events") or ():
            seq = event.get("seq")
            if type(seq) is not int or seq <= 0:
                continue
            self._last_domain_seq = max(self._last_domain_seq, seq)
            if event.get("kind") != "collapse" or event.get("shell_type") != "closed_barrier":
                continue
            if not event.get("shell_id") or event.get("shell_opened_at") is None:
                continue
            iid = f"fracture:{seq}"
            instances[iid] = {
                "instance_id": iid,
                "event_id": f"domain:{self.epoch}:{seq}",
                "cast_id": f"{event['owner']}:{event['shell_id']}:{event['shell_opened_at']}",
                "owner_id": event["owner"],
                "kind": event["kind"],
                "position": event.get("point"),
                "phase": "break" if seq > previous else "tail",
                "triggered_this_frame": seq > previous,
                "effect_active": False,
            }

    def register_contacts(self, instances, bridge, sim_t):
        dm = getattr(bridge.game, "domain_manager", None)
        active_doms = getattr(dm, "active", {}) or {}
        yuta_inst = next(
            (inst for inst in active_doms.values() if str(inst.spec.domain_id) == "authentic_mutual_love"),
            None,
        )
        if yuta_inst is not None:
            opened_at = round(float(getattr(yuta_inst, "opened_at", 0.0) or 0.0), 4)
            cast_id = f"{yuta_inst.owner_id}:authentic_mutual_love:{opened_at}"
            clashing = bool(getattr(yuta_inst, "clashing", False))
            dom_sim_t = float(getattr(dm, "_sim_time", sim_t))
            last_contacts = getattr(yuta_inst, "last_contact_at", None) or {}
            any_target_entry = False
            for tid, contact_t_raw in last_contacts.items():
                tid_s = str(tid)
                contact_t = float(contact_t_raw)
                age = dom_sim_t - contact_t
                key = (cast_id, tid_s)
                prev_t = self._prev_ladder_contacts.get(key)
                if not clashing and age < 0.16:
                    if prev_t is None or (contact_t - prev_t) >= 0.16:
                        phase = "new_hit"
                        ev_id = self._next_event_id("jacobs_ladder", cast_id, tid_s)
                        self._active_ladder_events[key] = ev_id
                    else:
                        phase = "sustained"
                        ev_id = self._active_ladder_events.get(key) or self._next_event_id("jacobs_ladder", cast_id, tid_s)
                    self._prev_ladder_contacts[key] = contact_t
                    any_target_entry = True
                    inst_id = f"jacobs_ladder:{tid_s}"
                    instances[inst_id] = {
                        "instance_id": inst_id,
                        "skill": "jacobs_ladder",
                        "event_id": ev_id,
                        "cast_id": cast_id,
                        "target_id": tid_s,
                        "phase": phase,
                        "triggered_this_frame": (phase == "new_hit"),
                        "effect_active": True,
                        "contact_at_s": round(contact_t, 4),
                        "sim_t": sim_t,
                    }
                elif 0.16 <= age < 0.45:
                    any_target_entry = True
                    ev_id = self._active_ladder_events.get(key) or self._next_event_id("jacobs_ladder", cast_id, tid_s)
                    inst_id = f"jacobs_ladder:{tid_s}"
                    instances[inst_id] = {
                        "instance_id": inst_id,
                        "skill": "jacobs_ladder",
                        "event_id": ev_id,
                        "cast_id": cast_id,
                        "target_id": tid_s,
                        "phase": "fade_residue",
                        "triggered_this_frame": False,
                        "effect_active": False,
                        "contact_at_s": round(contact_t, 4),
                        "sim_t": sim_t,
                    }
            if not any_target_entry:
                # Domain is open, but Jacob's Ladder has NOT hit anyone!
                instances["jacobs_ladder:none"] = {
                    "instance_id": "jacobs_ladder:none",
                    "skill": "jacobs_ladder",
                    "event_id": None,
                    "cast_id": cast_id,
                    "target_id": None,
                    "phase": "suppressed_by_clash" if clashing else "domain_open_no_hit",
                    "triggered_this_frame": False,
                    "effect_active": False,
                    "sim_t": sim_t,
                }

    def register_projectiles(self, instances, public_state, sim_t):
        for proj in (public_state.get("projectiles") or ()):
            if not isinstance(proj, dict) or proj.get("skill") != "reversal_red":
                continue
            if not proj.get("id"):
                continue
            pid = str(proj["id"])
            inst_id = f"red_flight:{pid}"
            instances[inst_id] = {
                "instance_id": inst_id,
                "skill": "reversal_red",
                "event_id": f"ev:{self.epoch}:flight:reversal_red:{pid}",
                "cast_id": pid,
                "target_id": None,
                "phase": "flight",
                "owner_id": proj.get("owner_id"),
                "triggered_this_frame": False,
                "effect_active": True,
                "position": proj.get("pos", proj.get("position")),
                "sim_t": sim_t,
            }
        for ev in (public_state.get("projectile_events") or ()):
            if not isinstance(ev, dict) or ev.get("skill") != "reversal_red":
                continue
            ev_seq = ev.get("seq")
            if not isinstance(ev_seq, int):
                continue
            if not ev.get("id"):
                continue
            pid = str(ev["id"])
            if ev_seq not in self._seen_red_impact_seqs:
                self._seen_red_impact_seqs[ev_seq] = self._next_event_id("reversal_red", pid, str(ev.get("kind") or "impact"))
                is_new = True
            else:
                is_new = False
            inst_id = f"red_impact:{ev_seq}:{pid}"
            instances[inst_id] = {
                "instance_id": inst_id,
                "skill": "reversal_red",
                "event_id": self._seen_red_impact_seqs[ev_seq],
                "cast_id": pid,
                "target_id": ev.get("target_id"),
                "target_kind": ev.get("target_kind"),
                "kind": ev.get("kind"),
                "owner_id": ev.get("owner_id"),
                "phase": "impact_tail",
                "triggered_this_frame": is_new,
                "effect_active": True,
                "position": ev.get("point"),
                "sim_t": sim_t,
            }
