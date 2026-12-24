"""Independent adversarial regressions; no browser FPS claim."""
import unittest
from unittest.mock import patch
import numpy as np
import shibuya_ward_battle as w
import ward_interiors as wi
from test_room_shell_spatial_lifecycle import _populate_real_id_shells


class Independent(unittest.TestCase):
    def test_multi_actor_outside_then_inside_same_grid(self):
        p=w.ShibuyaWardPack(w.DEFAULT_PACK_DIR,shell_spatial_index=True)
        m=w.CompiledBuildingMeta(bldg_id="r",chunk_key="0,0",is_scramble=False,source_key="r",
          cx=-30,cz=-30,half_w=5,half_d=5,height=20,pitch=2.4,style=0,local_start=0,local_stop=10,
          footprint_ring=[(-35,-35),(-25,-35),(-25,-25),(-35,-25)],has_interior=True,interior_preload_radius=85)
        p._core_parts=[]
        p._interior_shell_index.upsert(m)
        self.assertEqual(p.occupied_interiors([(-10,-10),(-30,-30)]),{"r":"0,0"})
        self.assertEqual(p.occupied_interiors([(-30,-30),(-10,-10)]),{"r":"0,0"})

    def test_flag_isolation_context_and_oriented_session(self):
        base=w.ShibuyaWardPack.load()
        t=w.WARD_SHELL_SPATIAL_INDEX.set(True)
        try:
            on=w.ShibuyaWardPack.load()
        finally:w.WARD_SHELL_SPATIAL_INDEX.reset(t)
        self.assertIsNot(base,on)
        self.assertTrue(on.shell_spatial_index_enabled())
        self.assertFalse(base.shell_spatial_index_enabled())
        self.assertIs(w.ShibuyaWardPack.load(),base)
        oriented=on.oriented_session(0,0)
        self.assertIsNot(on._interior_shell_index,oriented._interior_shell_index)
        self.assertIsNot(on._closed_interior_shells,oriented._closed_interior_shells)
        self.assertIsNot(on._interior_rings,oriented._interior_rings)

    def test_core_closed_reload_after_real_lru_eviction(self):
        p=w.ShibuyaWardPack(w.DEFAULT_PACK_DIR,shell_spatial_index=True,closed_shell_cache_limit=4)
        reg=wi.InteriorRoomRegistry()
        for bid in (wi.QFRONT_ID,wi.MAGNET_ID,wi.KOEN_DORI_ARCADE_ID):reg.register_profile(wi.default_registry().get(bid).profile)
        p.interior_registry=reg
        p._core_parts=p._compile_scramble_shells()
        target=wi.MAGNET_ID
        expected=[a.copy() for a in p.get_closed_interior_shell(target)[1:]]
        _populate_real_id_shells(p,reg,12,min_dist_from_origin=600)
        self.assertNotIn(target,p._closed_interior_shells)
        actual=p.get_closed_interior_shell(target)
        self.assertIsNotNone(actual)
        for a,b in zip(expected,actual[1:]):self.assertTrue(np.array_equal(a,b))
        self.assertLessEqual(len(p._closed_interior_shells),4)
        self.assertFalse(p._pinned_closed_shell_ids)

    def test_actual_eviction_reload_data_and_budget(self):
        p=w.ShibuyaWardPack(w.DEFAULT_PACK_DIR,shell_spatial_index=True,closed_shell_cache_limit=4)
        reg=wi.InteriorRoomRegistry()
        for bid in (wi.QFRONT_ID,wi.MAGNET_ID,wi.KOEN_DORI_ARCADE_ID):reg.register_profile(wi.default_registry().get(bid).profile)
        added=_populate_real_id_shells(p,reg,6)
        c,bid,rec=added[0];before=p.get_closed_interior_shell(bid,chunk_key=c)
        self.assertIsNotNone(before)
        expected=[a.copy() for a in before[1:]]
        for ck,k,r in added[1:]:p._compile_ward_building(r,ck)
        self.assertLessEqual(len(p._closed_interior_shells),4)
        self.assertNotIn(bid,p._closed_interior_shells)
        fetched=p.get_closed_interior_shell(bid,chunk_key=c)
        self.assertIsNotNone(fetched)
        for a,b in zip(expected,fetched[1:]):self.assertTrue(np.array_equal(a,b))
        self.assertLessEqual(len(p._closed_interior_shells),4)


class RealLifecycle(unittest.TestCase):
    def test_real_red_unload_evict_return(self):
        # Reuse baseline movement inputs, not an injected destroy event.
        from test_magnet_shop_interior import MagnetShopInteriorTest
        h=MagnetShopInteriorTest("test_03_magnet_cover_destruction_cross_zone_unload_and_revisit_persistence")
        self.addCleanup(h.doCleanups)
        t=w.WARD_SHELL_SPATIAL_INDEX.set(True)
        try:h.setUp()
        finally:w.WARD_SHELL_SPATIAL_INDEX.reset(t)
        p=h.stream.pack
        self.assertTrue(p.shell_spatial_index_enabled())
        original=h.go
        evicted=[]
        def go(x,z,*args,**kwargs):
            result=original(x,z,*args,**kwargs)
            if z<=-270 and not evicted:
                self.assertNotIn(wi.MAGNET_ID,h.stream.active_room_ids)
                rec=h.stream.ledger.get("0,0",wi.MAGNET_ID+"/interior/center-display-counter")
                self.assertTrue(rec and rec["offsets"])
                reg=wi.InteriorRoomRegistry()
                for bid in (wi.QFRONT_ID,wi.MAGNET_ID,wi.KOEN_DORI_ARCADE_ID):reg.register_profile(wi.default_registry().get(bid).profile)
                h.stream.interior_registry=reg
                _populate_real_id_shells(p,reg,80,min_dist_from_origin=1000)
                self.assertNotIn(wi.MAGNET_ID,p._closed_interior_shells)
                self.assertLessEqual(len(p._closed_interior_shells),64)
                evicted.append(True)
            return result
        h.go=go
        h.test_03_magnet_cover_destruction_cross_zone_unload_and_revisit_persistence()
        self.assertTrue(evicted)


class SessionOption(unittest.TestCase):
    def test_opt_in_lifespan_and_default_wire(self):
        from web_bridge import ArenaBridge
        def bridge(**kw):
            b=ArenaBridge("shibuya_ward_2025",materials1024=True,ward_oriented=True,**kw)
            self.addCleanup(b.close)
            return b
        a=bridge(); on=bridge(shell_index=True); off=bridge(shell_index=False)
        self.assertFalse(a._ward_streamer.pack.shell_spatial_index_enabled())
        self.assertTrue(on._ward_streamer.pack.shell_spatial_index_enabled())
        self.assertFalse(off._ward_streamer.pack.shell_spatial_index_enabled())
        self.assertIsNot(a._ward_streamer.pack._closed_interior_shells,on._ward_streamer.pack._closed_interior_shells)
        self.assertEqual(a.vector_frame(force_full=True,include_actors=False),on.vector_frame(force_full=True,include_actors=False))
        self.assertEqual(a.vector_frame(force_full=True,include_actors=False),off.vector_frame(force_full=True,include_actors=False))
        self.assertNotIn("room_shell_index",a.public_state())
        self.assertNotIn("room_shell_index",off.public_state())
        self.assertTrue(on.public_state()["room_shell_index"]["enabled"])
        old=on._ward_streamer.pack
        on.reset("shibuya_ward_2025")
        self.assertIsNot(old,on._ward_streamer.pack)
        self.assertTrue(on.public_state()["room_shell_index"]["enabled"])
        self.assertFalse(a._ward_streamer.pack.shell_spatial_index_enabled())
