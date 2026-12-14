import unittest
from tokyo_survey import ANCHOR_LON_LAT, build_survey_manifest, project
from scene_blueprint import MacroDistrictStreamer


def ward(rows, key="shibuya"):
    return {"id":key,"source":"https://example.org/test-fixture","coverage":"synthetic test only",
            "buildings":rows}


def manifest(*wards,inner_cut=520):
    return build_survey_manifest({"schema":"tokyo-survey/1","wards":list(wards)}, inner_cut=inner_cut)


class TokyoSurveyTest(unittest.TestCase):
    def test_project_orientation_and_scale(self):
        lon, lat = ANCHOR_LON_LAT
        self.assertAlmostEqual(abs(project(lon, lat)[0]), 0)
        self.assertAlmostEqual(abs(project(lon, lat)[1]), 0)
        xe, zn = project(lon+.001, lat+.001)
        self.assertTrue(89.0 < xe < 93.0)
        self.assertTrue(-112.0 < zn < -109.0)

    def test_source_proxy_masks_authored_core_and_has_no_colliders(self):
        lon, lat = ANCHOR_LON_LAT
        a = manifest(ward([[lon,lat,12,12,120],[lon,lat+.030,15,16,99],[lon+.007,lat+.005,5,6,12]]))
        self.assertEqual(a["survey_skyline_count"],1)
        self.assertEqual(a["survey"]["wards"]["shibuya"]["clipped_or_core"],1)
        s=MacroDistrictStreamer(a)
        payload, cols=s.initial_payload(0,0,lambda *_: self.fail("proxy must not register collision"))
        self.assertEqual(cols,[])
        self.assertEqual(payload["total_buildings"],2)
        self.assertEqual(payload["survey"]["kind"],"source_building_proxy_preview")
        delta, cols=s.update_focus(1900,-3500,lambda *_: self.fail("must not create collider"))
        self.assertIsNotNone(delta)
        self.assertIsNone(cols)
        self.assertTrue(delta["remove"])

    def test_sources_do_not_allow_faked_or_missing_height(self):
        lon,lat=ANCHOR_LON_LAT
        with self.assertRaises(ValueError):
            manifest(ward([[lon,lat,12,13,None]]))
        with self.assertRaises(ValueError):
            manifest(ward([[lon,lat,12,13,20]]),ward([[lon,lat,12,13,20]]))
