import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import uvicorn

import web_bridge


class BrowserLaunchTest(unittest.IsolatedAsyncioTestCase):
    async def test_only_opens_for_successful_startup_at_the_bound_port(self):
        server = web_bridge._BrowserLaunchServer(uvicorn.Config(web_bridge.app, port=0))
        socket = SimpleNamespace(getsockname=lambda: ("127.0.0.1", 48765))

        async def start_success(instance, sockets=None):
            instance.servers = [SimpleNamespace(sockets=[socket])]
            instance.started = True

        with patch.object(uvicorn.Server, "startup", start_success):
            with patch.object(web_bridge.threading, "Thread") as thread:
                await server.startup()
                thread.assert_called_once_with(
                    target=web_bridge._open_arena_page, args=("127.0.0.1", 48765, "/playtest"), daemon=True,
                )
                thread.return_value.start.assert_called_once()

    async def test_does_not_open_browser_when_port_could_not_bind(self):
        server = web_bridge._BrowserLaunchServer(uvicorn.Config(web_bridge.app))
        with patch.object(uvicorn.Server, "startup", side_effect=SystemExit(1)):
            with patch.object(web_bridge.threading, "Thread") as thread:
                with self.assertRaises(SystemExit):
                    await server.startup()
                thread.assert_not_called()


class FreshCheckoutTest(unittest.TestCase):
    def test_first_session_creates_runtime_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.object(web_bridge, "ROOT", root):
                bridge = web_bridge.ArenaBridge()
                try:
                    self.assertEqual(bridge.public_state()["scene_id"], "shibuya_crossing")
                    self.assertTrue((root / "tmp").is_dir())
                finally:
                    bridge.close()


if __name__ == "__main__":
    unittest.main()
