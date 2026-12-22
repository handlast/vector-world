"""Full scene recovery through the real ASGI socket must keep the current round."""
import json
import asyncio
from collections import deque
import struct
import unittest

from starlette.websockets import WebSocketDisconnect

import web_bridge


class RecordedSocket:
    """Only transport is substituted; ArenaBridge, tick, serialization and
    command handling are the normal accepted socket entry point."""
    query_params = {"scene": "shibuya_ward_2025", "vector": "1", "materials": "1024",
                    "surfaceDelta": "1", "diag": "1"}

    def __init__(self):
        self.inputs = deque([None, None, {"type": "resync_vectors", "input_seq": 71},
                            None, {"type": "reset", "input_seq": 72}])
        self.sent = []

    async def accept(self):
        pass

    async def receive_json(self):
        if not self.inputs:
            raise WebSocketDisconnect()
        return self.inputs.popleft()

    async def send_json(self, message):
        self.sent.append(message)

    async def send_bytes(self, message):
        self.sent.append(message)

    def recv(self, timeout=60):
        message = self.pending.popleft()
        return json.dumps(message) if isinstance(message, dict) else message


def state_and_vector(ws):
    while ws.pending:
        message = ws.recv()
        if not isinstance(message, str):
            continue
        state = json.loads(message)
        if "actors" not in state:
            continue
        binary = ws.recv() if ws.pending and isinstance(ws.pending[0], bytes) else None
        return state, binary
    raise AssertionError("no scene pair")


def ack(ws, sequence):
    while ws.pending:
        message = ws.recv()
        if not isinstance(message, str):
            continue
        response = json.loads(message)
        if response.get("input_seq") == sequence:
            return response
    raise AssertionError("no command receipt")


def full_vector(packet):
    magic, flags, count, entries, actors, _ = struct.unpack_from("<6I", packet)
    assert magic == web_bridge.VEC1_MAGIC and flags & 1 and count > 0 and entries == count
    material_bytes = (2 if flags & 16 else 1) if flags & 4 else 0
    assert len(packet) == 24 + count * (16 + material_bytes) + actors * 16
    return count


class WebResyncTest(unittest.TestCase):
    def test_ward_resync_preserves_round_and_ownership_then_manual_restart(self):
        ws = RecordedSocket()
        asyncio.run(web_bridge.websocket_endpoint(ws))
        ws.pending = deque(ws.sent)
        original, discarded = state_and_vector(ws)
        count = full_vector(discarded)
        self.assertIn("shibuya_ward", original)
        ids = {a["id"] for a in original["actors"]}
        before, _ = state_and_vector(ws)
        receipt = ack(ws, 71)
        recovered, packet = state_and_vector(ws)
        self.assertEqual(receipt["command"], "resync_vectors")
        self.assertTrue(receipt["ok"])
        self.assertEqual(receipt["diag_round"], 1)
        self.assertNotIn("scene_id", receipt)  # not a restart ACK
        self.assertEqual(full_vector(packet), count)
        self.assertEqual(recovered["scene_id"], original["scene_id"])
        self.assertEqual({a["id"] for a in recovered["actors"]}, ids)
        self.assertGreater(recovered["tick"], before["tick"])
        self.assertGreater(recovered["world_time"], before["world_time"])
        self.assertIn("battle_ownership", recovered["shibuya_ward"])
        self.assertIn("surface_relief", recovered)
        self.assertIn("surface_cuts", recovered)
        self.assertIs(recovered["terrain_substrate"]["full"], True)
        self.assertIsInstance(recovered["terrain_substrate"]["add"], list)
        _, delta = state_and_vector(ws)
        self.assertFalse(delta is not None and struct.unpack_from("<6I", delta)[1] & 1)
        restarted = ack(ws, 72)
        fresh, packet = state_and_vector(ws)
        self.assertEqual(restarted["diag_round"], 2)
        self.assertEqual(restarted["scene_id"], original["scene_id"])
        self.assertEqual(full_vector(packet), count)
        self.assertNotEqual({a["id"] for a in fresh["actors"]}, ids)
