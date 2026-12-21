"""Exercise the browser evaluator, including a queued draw that never starts."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import visual_browser


BROWSER_CASE = r"""
const assert = require('node:assert/strict');
const run = eval('(' + process.argv[1] + ')');
const args = JSON.parse(process.argv[2]);
const stalled = process.argv[3] === 'stalled';
const timers = new Map();
let draw, reads = 0, releaseObserve;
global.setTimeout = (fn, ms) => {
  assert.ok(ms > 0 && ms <= 1000);
  timers.set(1, fn);
  return 1;
};
global.clearTimeout = id => timers.delete(id);
global.__vwDiag = {
  withRenderedFrame: fn => new Promise(resolve => { draw = () => resolve(fn()); }),
  quickObserve: async () => {
    reads++;
    if (!stalled) await new Promise(resolve => { releaseObserve = resolve; });
    return {frame_id: {state_seq: 4}, objects: [{id: 'sample', phase: 'placed',
      event_id: 'ev', source_event_id: 'ev', cast_id: 'cast', render_state: 'submitted_isolated'}]};
  },
  targetedEvidence: async (id, options) => ({id, options}),
};
global.practiceBloom = () => ({enabled: false});
(async () => {
  const sample = run(args);
  if (stalled) {
    assert.equal(timers.size, 1);
    timers.get(1)();
    let rejected;
    await assert.rejects(sample, error => {
      rejected = error.message;
      return /waiting for the next rendered evidence frame/.test(rejected);
    });
    draw();  // Late callback cannot sample after the request expired.
    assert.equal(reads, 0);
    assert.equal(timers.size, 0);
    console.log(JSON.stringify({error: rejected}));
  } else {
    draw();
    assert.equal(timers.size, 0);  // Capture remains on the existing success path.
    releaseObserve();
    assert.equal(reads, 1);
    console.log(JSON.stringify(await sample));
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
"""


class _Page:
    def __init__(self, mode):
        self.mode = mode

    def evaluate(self, expression, args):
        result = subprocess.run(
            ["node", "-e", BROWSER_CASE, expression, json.dumps(args), self.mode],
            capture_output=True, text=True, timeout=15, check=True,
        )
        reply = json.loads(result.stdout)
        if isinstance(reply, dict) and "error" in reply:
            raise TimeoutError(reply["error"])
        return reply


class VisualBrowserFrameWaitTests(unittest.TestCase):
    def test_no_next_draw_fails_and_skips_late_capture(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(visual_browser, "record") as record:
            with self.assertRaisesRegex(TimeoutError, "waiting for the next rendered evidence frame"):
                visual_browser.sample(_Page("stalled"), Path(tmp), "unnamed", ["placed"], timeout=1)
            record.assert_not_called()

    def test_next_draw_keeps_original_capture_arguments_and_result(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            visual_browser, "record", return_value={"event_id": "ev"},
        ) as record:
            truth = visual_browser.sample(_Page("success"), Path(tmp), "unnamed", ["placed"], timeout=1)
            self.assertEqual(truth, {"event_id": "ev"})
            self.assertEqual(record.call_args.args[2]["result"], {
                "id": "sample",
                "options": {"includeRawCapture": True, "preferAsync": False, "sampleWidth": 256, "sampleHeight": 144},
            })
