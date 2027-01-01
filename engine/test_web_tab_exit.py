"""WebSocket lifecycle: count accepted tabs, not only fully-initialized games."""
import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import web_bridge as w


class TabExitTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.server = SimpleNamespace(should_exit=False, force_exit=False)
        self.scope = patch.multiple(w, _active_server=self.server, _shutdown_task=None,
                                    _active_ws_clients=0, _auto_shutdown_delay=.01, _navigation_grace_until=0.0)
        self.scope.start()

    async def asyncTearDown(self):
        w._cancel_pending_shutdown()
        await asyncio.sleep(0)
        self.scope.stop()

    async def wait_for_exit(self):
        async def poll():
            while not self.server.should_exit:
                await asyncio.sleep(.005)
        await asyncio.wait_for(poll(), timeout=5)

    def ws(self):
        return SimpleNamespace(accept=AsyncMock(), receive_json=AsyncMock(side_effect=w.WebSocketDisconnect(1001)),
                               query_params={})

    async def test_startup_failure_releases_tab(self):
        with patch.object(w, "ArenaBridge", side_effect=RuntimeError("init")):
            with self.assertRaisesRegex(RuntimeError, "init"):
                await w.websocket_endpoint(self.ws())
        self.assertEqual(w._active_ws_clients, 0)
        await self.wait_for_exit()
        self.assertTrue(self.server.should_exit)

    async def test_cleanup_failure_releases_tab(self):
        bridge = Mock()
        bridge.game.elapsed = 0.0  # Real freeze-diagnostic receipt expects numeric simulation time.
        bridge.close.side_effect = RuntimeError("cleanup")
        with patch.object(w, "ArenaBridge", return_value=bridge):
            with self.assertRaisesRegex(RuntimeError, "cleanup"):
                await w.websocket_endpoint(self.ws())
        self.assertEqual(w._active_ws_clients, 0)
        await self.wait_for_exit()
        self.assertTrue(self.server.should_exit)

    async def test_concurrent_tab_and_reconnect_cancel_pending_exit(self):
        with w._accepted_tab():
            with w._accepted_tab():
                self.assertEqual(w._active_ws_clients, 2)
            self.assertIsNone(w._shutdown_task)
        self.assertIsNotNone(w._shutdown_task)
        with w._accepted_tab():
            await asyncio.sleep(.04)
            self.assertFalse(self.server.should_exit)
        await self.wait_for_exit()
        self.assertTrue(self.server.should_exit)

    async def test_navigation_grace_is_bounded_and_cleared_by_new_tab(self):
        with patch.object(w, "_NAVIGATION_GRACE_SECONDS", .12):
            with w._accepted_tab():
                w._renew_navigation_grace()
            await asyncio.sleep(.04)
            self.assertFalse(self.server.should_exit)
            with w._accepted_tab():
                self.assertEqual(w._navigation_grace_until, 0.0)
                await asyncio.sleep(.04)
                self.assertFalse(self.server.should_exit)
            await self.wait_for_exit()
            self.assertTrue(self.server.should_exit)

    async def test_abandoned_navigation_still_shuts_down(self):
        with patch.object(w, "_NAVIGATION_GRACE_SECONDS", .08):
            with w._accepted_tab():
                w._renew_navigation_grace()
            await asyncio.sleep(.03)
            self.assertFalse(self.server.should_exit)
            await self.wait_for_exit()
            self.assertTrue(self.server.should_exit)

    async def test_persistent_mode_kept(self):
        with patch.object(w, "_auto_shutdown_delay", 0):
            with w._accepted_tab():
                pass
        self.assertEqual(w._active_ws_clients, 0)
        self.assertIsNone(w._shutdown_task)


class HostAudioTest(unittest.TestCase):
    def test_silence_only_this_explicit_server_run(self):
        saved = w.sound_fx.DEFAULT_SOUND_BANK
        with patch.object(w.uvicorn.Server, "run", side_effect=lambda: self.assertFalse(
                w.sound_fx.DEFAULT_SOUND_BANK.enabled)):
            w.main(["--no-host-audio"])
        self.assertIs(w.sound_fx.DEFAULT_SOUND_BANK, saved)
        with patch.object(w.uvicorn.Server, "run", side_effect=lambda: self.assertIs(
                w.sound_fx.DEFAULT_SOUND_BANK, saved)):
            w.main([])
