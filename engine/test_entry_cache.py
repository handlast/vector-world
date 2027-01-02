"""ENTRY-A1-R5: actual counted HTTP documents bypass cache, never all static assets."""
import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient
import web_bridge as w


class EntryCacheHTTP(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(w.app, follow_redirects=False)
        self.addCleanup(self.client.close)

    def entry(self, url, expected):
        with patch.object(w, '_renew_navigation_grace') as renew:
            response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['cache-control'], 'no-store')
        self.assertEqual(response.content, (w.WEB_DIR / expected).read_bytes())
        self.assertEqual(response.headers['content-type'].split(';')[0], 'text/html')
        renew.assert_called_once_with()

    def other(self, url, method='get', code=200, **kw):
        with patch.object(w, '_renew_navigation_grace') as renew:
            response = getattr(self.client, method)(url, **kw)
        self.assertEqual(response.status_code, code, response.text[:100])
        self.assertNotIn('no-store', response.headers.get('cache-control', ''))
        renew.assert_not_called()
        return response

    def test_pos_etag_old_cache_revalidate_network_200(self):
        old = self.client.get('/playtest')
        with patch.object(w, '_renew_navigation_grace') as renew:
            result = self.client.get('/playtest', headers={'If-None-Match':old.headers['etag']})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.headers['cache-control'], 'no-store')
        self.assertEqual(old.content, result.content)
        renew.assert_called_once_with()

    def test_pos_last_modified_revalidation_200(self):
        old = self.client.get('/previews/creative/')
        with patch.object(w, '_renew_navigation_grace') as renew:
            result = self.client.get('/previews/creative/', headers={'If-Modified-Since':old.headers['last-modified']})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.headers['cache-control'], 'no-store')
        renew.assert_called_once_with()

    def test_neg_static_etag_remains_cacheable_304(self):
        r = self.other('/playtest_modes.js')
        self.other('/playtest_modes.js',code=304,headers={'If-None-Match':r.headers['etag']})

    def test_neg_malformed_path_does_not_renew(self):
        self.other('/previews/creative/no-such.html',code=404)

    def test_neg_method_not_allowed(self):
        self.other('/playtest',method='post',code=405)

    def test_neg_creative_post_no_grace(self):
        self.other('/previews/creative/',method='post',code=405)

    def test_neg_root_wrong_method(self):
        self.other('/',method='post',code=405)

    def test_neg_missing_html(self):
        self.other('/definitely_missing_html.html',code=404)

    def test_neg_unrelated_preview_does_not_renew(self):
        self.other('/previews/character-voxel/')


def _positive(url, file):
    def test(self): self.entry(url,file)
    return test
for name,url,file in [
    ('root','/','playtest.html'),('diag','/?diag=1','playtest.html'),
    ('hub','/playtest','playtest.html'),('lab','/playtest/lab','playtest.html'),
    ('hub_alias','/playtest.html','playtest.html'),
    ('creative','/previews/creative/','previews/creative/index.html'),
    ('creative_alias','/previews/creative/index.html','previews/creative/index.html'),
    ('creative_query','/previews/creative/?x=1','previews/creative/index.html'),
    ('old_deeplink','/?scene=shibuya_ward_2025&play=1','index.html'),
    ('old_deeplink2','/?scene=tokyo_10km','index.html')]:
    setattr(EntryCacheHTTP,'test_pos_'+name,_positive(url,file))


def _negative(url):
    def test(self): self.other(url)
    return test
for name,url in [('arena_index','/index.html'),('module','/anime_arena.js'),
                 ('assets','/assets/ward-surfaces-v1.rg8'),('city','/tw-buildings/city/bake.mjs'),
                 ('vendor','/vendor/three/build/three.module.min.js'),('old_modes','/playtest_modes.js'),
                 ('preview_city','/previews/shibuya-scramble/')]:
    setattr(EntryCacheHTTP,'test_neg_'+name,_negative(url))


class EntryCacheTimers(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.server=SimpleNamespace(should_exit=False,force_exit=False)
        self.scope=patch.multiple(w,_active_server=self.server,_shutdown_task=None,
                                   _active_ws_clients=0,_auto_shutdown_delay=.02,
                                   _navigation_grace_until=0.0,_NAVIGATION_GRACE_SECONDS=.12)
        self.scope.start()

    async def asyncTearDown(self):
        w._cancel_pending_shutdown(); await asyncio.sleep(0); self.scope.stop()

    async def test_pos_real_network_navigation_longer_than_idle_accepted(self):
        with w._accepted_tab():
            result=await w.creative_preview()
            self.assertEqual(result.headers['cache-control'],'no-store')
        await asyncio.sleep(.06)
        self.assertFalse(self.server.should_exit)
        with w._accepted_tab():
            self.assertEqual(w._navigation_grace_until,0.0)
            self.assertEqual(w._active_ws_clients,1)

    async def test_neg_last_normal_tab_exit_unchanged(self):
        with w._accepted_tab(): pass
        await asyncio.sleep(.05)
        self.assertTrue(self.server.should_exit)

    async def test_neg_abandoned_navigation_bounded(self):
        with w._accepted_tab(): await w.playtest_hub()
        await asyncio.sleep(.04)
        self.assertFalse(self.server.should_exit)
        await asyncio.sleep(.12)
        self.assertTrue(self.server.should_exit)

    async def test_neg_zero_delay_mode_no_grace(self):
        w._auto_shutdown_delay=0
        with w._accepted_tab():
            await w.creative_preview()
            self.assertEqual(w._navigation_grace_until,0.0)
        self.assertIsNone(w._shutdown_task)

    async def test_neg_arbitrary_websocket_messages_do_not_renew(self):
        fake=SimpleNamespace(accept=AsyncMock(),receive_text=AsyncMock(side_effect=[
            '{"type":"navigation","ttl":99999999}', 'nav', 'http://evil.invalid',w.WebSocketDisconnect(1000)]))
        await w.playtest_hub_ws(fake)
        self.assertEqual(w._navigation_grace_until,0.0)
        self.assertEqual(w._active_ws_clients,0)
        await asyncio.sleep(.05)
        self.assertTrue(self.server.should_exit)

    async def test_neg_second_live_tab_no_exit_even_after_grace_expiry(self):
        with w._accepted_tab():
            with w._accepted_tab(): pass
            await asyncio.sleep(.15)
            self.assertEqual(w._active_ws_clients,1)
            self.assertFalse(self.server.should_exit)
            self.assertIsNone(w._shutdown_task)

    async def test_neg_reconnect_no_extension_on_normal_close(self):
        with w._accepted_tab(): await w.playtest_hub()
        with w._accepted_tab(): self.assertEqual(w._navigation_grace_until,0.0)
        await asyncio.sleep(.05)
        self.assertTrue(self.server.should_exit)


class EntryLeaseTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=EntryCacheTimers.asyncSetUp
    asyncTearDown=EntryCacheTimers.asyncTearDown
    def socket(self,messages=(),origin='http://local.test',host='local.test',scheme='ws'):
        return SimpleNamespace(accept=AsyncMock(),receive_text=AsyncMock(side_effect=[*messages,w.WebSocketDisconnect(1000)]),
                               headers={'origin':origin,'host':host},url=SimpleNamespace(scheme=scheme))

    async def test_pos_valid_same_origin_navigation_lease(self):
        await w.playtest_hub_ws(self.socket(['entry-nav:/previews/creative/']))
        self.assertGreater(w._navigation_grace_until,0)
        await asyncio.sleep(.05);self.assertFalse(self.server.should_exit)
        with w._accepted_tab():self.assertEqual(w._navigation_grace_until,0)

    async def test_pos_valid_https(self):
        d=w._entry_navigation_deadline(self.socket(origin='https://local.test',scheme='wss'),'entry-nav:/playtest')
        self.assertGreater(d,w.time.monotonic())

    async def test_neg_cross_origin_denied(self):
        await w.playtest_hub_ws(self.socket(['entry-nav:/playtest'],origin='https://other.test'))
        self.assertEqual(w._navigation_grace_until,0)

    async def test_neg_null_origin_denied(self):
        self.assertEqual(w._entry_navigation_deadline(self.socket(origin='null'),'entry-nav:/playtest'),0)

    async def test_neg_no_host_denied(self):
        self.assertEqual(w._entry_navigation_deadline(self.socket(host=''),'entry-nav:/playtest'),0)

    async def test_neg_external_target_denied(self):
        self.assertEqual(w._entry_navigation_deadline(self.socket(),'entry-nav:https://other.test/playtest'),0)

    async def test_neg_unknown_path_denied(self):
        self.assertEqual(w._entry_navigation_deadline(self.socket(),'entry-nav:/ws'),0)

    async def test_neg_custom_timeout_denied(self):
        self.assertEqual(w._entry_navigation_deadline(self.socket(),'entry-nav:/playtest?ttl=99999'),0)

    async def test_neg_zero_delay_explicit_lease_denied(self):
        w._auto_shutdown_delay=0
        await w.playtest_hub_ws(self.socket(['entry-nav:/playtest']))
        self.assertEqual(w._navigation_grace_until,0);self.assertIsNone(w._shutdown_task)

    async def test_neg_explicit_lease_one_per_socket_and_deadline_not_extended(self):
        s=self.socket(); calls=[]
        async def receive():
            calls.append(w.time.monotonic())
            if len(calls)==1:return 'entry-nav:/playtest'
            if len(calls)==2:
                await asyncio.sleep(.07)
                return 'entry-nav:/previews/creative/'
            raise w.WebSocketDisconnect(1000)
        s.receive_text=receive
        await w.playtest_hub_ws(s)
        self.assertAlmostEqual(w._navigation_grace_until,calls[0]+w._NAVIGATION_GRACE_SECONDS,places=2)
        await asyncio.sleep(.08);self.assertTrue(self.server.should_exit)

    async def test_neg_expired_lease_does_not_preserve_stale_connection(self):
        s=self.socket();calls=[]
        async def receive():
            calls.append(1)
            if len(calls)==1:return 'entry-nav:/playtest'
            await asyncio.sleep(.14)
            raise w.WebSocketDisconnect(1000)
        s.receive_text=receive
        await w.playtest_hub_ws(s)
        self.assertEqual(w._navigation_grace_until,0)
        await asyncio.sleep(.05);self.assertTrue(self.server.should_exit)

    async def test_neg_lease_does_not_leak_to_unrelated_remaining_tab(self):
        with w._accepted_tab():
            await w.playtest_hub_ws(self.socket(['entry-nav:/playtest']))
            self.assertEqual(w._navigation_grace_until,0)
        await asyncio.sleep(.05);self.assertTrue(self.server.should_exit)
