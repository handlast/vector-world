"""Isolated profiling fixture; never imported by the game server."""
import ctypes
from collections import deque
import json
from pathlib import Path
import sys
import time


if sys.platform == "win32":
    # Use raw QPC, not a wall-clock timestamp or a per-process epoch.
    _freq = ctypes.c_longlong()
    ctypes.windll.kernel32.QueryPerformanceFrequency(ctypes.byref(_freq))

    def now_ms():
        n = ctypes.c_longlong()
        ctypes.windll.kernel32.QueryPerformanceCounter(ctypes.byref(n))
        return n.value * 1000 / _freq.value
else:
    def now_ms():
        return time.perf_counter_ns() / 1e6


def serve(trace_file, port):
    # Run the selected checkout's real WebSocket handler, UI, skills and physics.
    sys.path.insert(0, str(Path.cwd() / "engine"))
    import web_bridge
    import boss_ai
    import scene_destruction
    import vertical_traversal

    boss_ai.step_all = lambda game, dt: game.combat_feel.step_projectiles(game, dt)
    destruction = scene_destruction.destroy
    costs = []

    def measured_destroy(*args, **kwargs):
        t = now_ms()
        result = destruction(*args, **kwargs)
        costs.append((now_ms() - t, int(result)))
        return result

    scene_destruction.destroy = measured_destroy

    class Probe(web_bridge.ArenaBridge):
        def __init__(self, *args, **kwargs):
            self.samples = deque(maxlen=12000)
            self.seq = 0
            self.inputs = []
            self.row = {}
            super().__init__(*args, **kwargs)
            player = self._duelist("gojo_satoru")
            target = self._duelist("ryomen_sukuna")
            # Keep the same surveyed firing point when comparing dash tunings.
            player.anchor, target.anchor = (-12.6, -22. + vertical_traversal.TAP_DASH_DISTANCE), (-12.6, -32.)
            player.base_y = target.base_y = 0.

        def apply_command(self, cmd):
            start = now_ms()
            ack = super().apply_command(cmd)
            if cmd.get("skill_key") or cmd.get("type") == "player_shift":
                self.inputs.append(dict(at=start, elapsed=now_ms()-start, key=cmd.get("skill_key"),
                                        phase=cmd.get("phase"), yaw=cmd.get("yaw"), pitch=cmd.get("pitch"),
                                        ok=ack.get("ok"), pos=ack.get("pos"), reason=ack.get("reason")))
            return ack

        def advance(self, dt):
            start = now_ms()
            super().advance(dt)
            self.row = dict(at=start, simulation=now_ms()-start, dt=dt*1000, inputs=self.inputs)
            self.inputs = []

        def vector_frame(self, *args, **kwargs):
            start = now_ms()
            data = super().vector_frame(*args, **kwargs)
            self.row.update(vector=now_ms()-start, bytes=len(data))
            return data

        def public_state(self, *args, **kwargs):
            start = now_ms()
            state = super().public_state(*args, **kwargs)
            end = now_ms()
            if "at" in self.row:
                fresh = [{k: e.get(k) for k in ("seq", "id", "kind", "point", "target_kind")}
                         for e in state["projectile_events"] if e["seq"] > self.seq]
                if fresh:
                    self.seq = max(e["seq"] for e in fresh)
                self.row.update(tick=state["tick"], state=end-start, work=end-self.row["at"],
                                events=fresh, destroy=sum(t for t, _ in costs),
                                changed=sum(n for _, n in costs), rigid=len(state["rigid_blocks"]))
                costs.clear()
                self.samples.append(self.row)
                self.row = {}
            return state

        def close(self):
            if self.samples:
                target = Path(trace_file)
                temp = target.with_suffix(".tmp")
                temp.write_text(json.dumps(list(self.samples)), encoding="utf-8")
                temp.replace(target)
            super().close()

    web_bridge.ArenaBridge = Probe
    web_bridge.main(["--host", "127.0.0.1", "--port", port, "--auto-shutdown-delay", "0"])


if __name__ == "__main__":
    serve(*sys.argv[1:])
