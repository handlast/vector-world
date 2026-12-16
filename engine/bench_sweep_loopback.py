"""Run against an already started local web_bridge: true WS receive cadence.

Reports JSON state arrival cadence while receiving VEC1, not render FPS. No fake or synthetic bytes.
"""
import argparse
import json
import math
import time
import struct

from websockets.sync.client import connect
from bench_sweep_course import DIRECTIONS, stats


def run(port, which):
    x,z=DIRECTIONS[which]
    start=time.perf_counter()
    with connect(f"ws://127.0.0.1:{port}/ws?vector=1&materials=1024&surfaceDelta=1&scene=rift_7000&pilot=1",
                 max_size=4*1024*1024,open_timeout=30) as sock:
        intervals=[]
        tick=None
        ack=None
        launched=None
        first_hit=None
        removed=baseline=0
        received=0
        while time.perf_counter()-start<30.:
            data=sock.recv(timeout=20)
            now=time.perf_counter()
            if isinstance(data,bytes):
                if data[:4]!=b"VEC1":
                    raise ValueError("invalid VEC1 frame")
                removed=struct.unpack_from("<6I",data)[5]
                received+=len(data)
                if launched is not None:
                    continue
                baseline=removed  # pre-inactive rows, not course damage
                # The first state is followed by a full scene. Empty
                # deltas are omitted from the stream on later ticks.
                actor=next(a for a in message["actors"] if a["preset"]=="rift_runner")
                cmd={"type":"player_control","actor_id":actor["id"],"active":True,
                    "view":"first_person","yaw":math.atan2(-x,-z),"pitch":0.,"skill_key":"1"}
                launched=time.perf_counter()
                sock.send(json.dumps(cmd))
                tick=launched
                continue
            message=json.loads(data)
            if message.get("type")=="ack":
                if not message.get("ok"):
                    raise RuntimeError(message)
                ack=round(1000*(now-launched),3)
                continue
            if launched is None:
                continue
            status=message["course"]
            intervals.append((now-tick)*1000)
            tick=now
            if status["seq"] and first_hit is None:
                first_hit=round(1000*(now-launched),3)
            if status.get("done"):
                # Drain the associated delta, if any; the next JSON
                # message is also a safe boundary for a no-op frame.
                final=sock.recv(timeout=20)
                if isinstance(final,bytes):
                    removed=struct.unpack_from("<6I",final)[5]
                    received+=len(final)
                    now=time.perf_counter()
                removed-=baseline
                if (ack is None or removed!=status["removed"] or
                        status["columns"]!=(146,438)[which] or status["bands_completed"]!=7000):
                    raise RuntimeError((ack,removed,status))
                return {"direction":[x,z],"initial_ms":round(1000*(launched-start),3),
                    "ack_ms":ack,"release_ms":first_hit,"completion_ms":round(1000*(now-launched),3),
                    "ticks":len(intervals),"columns":status["columns"],"removed":removed,
                    "damage":status["damage"],"vec1_bytes":received,"receive_ms":stats(intervals)}
        raise TimeoutError("course did not complete within 30 seconds")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port",type=int,default=8767)
    args=parser.parse_args()
    print(json.dumps([run(args.port,i) for i in (0,1)],indent=2))
