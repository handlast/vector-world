"""Synthetic CSV tests do not claim Windows hardware results."""
import tempfile
from pathlib import Path
import unittest

from qfront_frames.report import presentmon, stats


class ReportTest(unittest.TestCase):
    def load(self, data, chain=None):
        with tempfile.TemporaryDirectory() as temp:
            csv = Path(temp) / "trace.csv"
            csv.write_text("ProcessID,SwapChainAddress,CPUStartQPCTime,DisplayLatency,DisplayedTime\n"
                           + data, encoding="utf-8-sig")
            return presentmon(csv, 42, 1000., 1100., chain)

    def test_qpc_display_epoch_filters_pid_and_dropped(self):
        rows, info = self.load("41,0xff,1000,2,55\n42,0xaa,980,21,17\n42,0xaa,1011,NA,NA\n"
                               "42,0xaa,1099,5,900\n42,0xaa,1010,8,16.7\n")
        self.assertEqual(rows, [{"at":1001., "displayed":17.}, {"at":1018., "displayed":16.7}])
        self.assertEqual(info, {"chain":"0xaa", "droppedByCPUStart":1})
        self.assertEqual(stats(rows,"displayed")["over"], 1)

    def test_ambiguous_or_empty_not_auto_selected(self):
        both = "42,0xaa,1000,1,17\n42,0xbb,1020,1,14\n"
        for text in (both, "", "42,0xaa,1000,NA,NA\n"):
            with self.assertRaisesRegex(ValueError, "ambiguous"):
                self.load(text)
        self.assertEqual(self.load(both, "0xBB")[0][0]["displayed"], 14.)

    def test_bad_timings_fail(self):
        for value in ("nan", "-1", "inf"):
            with self.assertRaises(ValueError):
                self.load(f"42,0xaa,1000,1,{value}\n")

    def test_nearest_rank_and_worst_tick(self):
        values = [{"tick":i, "work":float(i)} for i in range(100,0,-1)]
        s = stats(values, "work")
        self.assertEqual((s["p95"],s["p99"],s["max"],s["worst"]["tick"]), (95,99,100,100))
        self.assertIsNone(stats([], "work"))


if __name__ == "__main__":
    unittest.main()
