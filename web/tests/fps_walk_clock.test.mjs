import test from 'node:test';
import assert from 'node:assert/strict';
import { FpsControls } from '../fps_controls.js';

// A lower rendering rate need not mean that DOM input/timers are blocked.
// Drive them independently, and explicitly test a blocked event loop too.
function makeClock(t) {
  let now = 0, alarm = null;
  t.mock.method(globalThis, 'setTimeout', (wake, ms) => {
    assert.equal(alarm, null, 'only one pending walk callback');
    alarm = { at: now + ms, wake };
    return alarm;
  });
  t.mock.method(globalThis, 'clearTimeout', timer => {
    if (alarm === timer) alarm = null;
  });
  return {
    get now() { return now; },
    get pending() { return alarm !== null; },
    advance(ms, blocked = false) {
      const target = now + ms;
      while (alarm && alarm.at <= target) {
        now = blocked ? target : alarm.at;
        const { wake } = alarm;
        alarm = null;
        wake();
      }
      now = target;
    }
  };
}

test('walking: same 200 steps in 9 s at 10–144 render Hz, including timer/frame ties', t => {
  const clock = makeClock(t);
  for (const hz of [10, 15, 20, 24, 30, 60, 90, 120, 144]) {
    const input = new FpsControls(), steps = [], start = clock.now;
    function sample() {
      if (input.walkDue(clock.now, sample)) steps.push(clock.now - start);
    }
    for (let frame = 0; frame < hz * 9; frame++) {
      clock.advance(start + frame * 1000 / hz - clock.now);
      sample();
    }
    clock.advance(start + 8999 - clock.now);
    assert.deepEqual(steps, Array.from({ length: 200 }, (_, i) => i * 45), String(hz));
    input.clear();
    assert.equal(clock.pending, false);
  }
});

test('wake samples current input, cancels on clear and never replays missed steps', t => {
  const clock = makeClock(t), input = new FpsControls(), keys = new Set(['w']), steps = [];
  function sample() {
    const { forward, strafe } = input.axes(keys);
    if ((forward || strafe) && input.walkDue(clock.now, sample)) steps.push([clock.now, forward, strafe]);
  }
  sample();
  clock.advance(25);
  keys.delete('w');
  keys.add('d');
  sample();
  clock.advance(20);
  clock.advance(3000, true);
  sample(); // render resumes at the same instant as the overdue callback
  assert.deepEqual(steps, [[0, 1, 0], [45, 0, 1], [3045, 0, 1]]);
  keys.clear();
  clock.advance(200);
  assert.equal(clock.pending, false);
  assert.equal(steps.length, 3);
  keys.add('s');
  sample();
  input.clear();
  clock.advance(3000);
  assert.equal(steps.length, 4);
});

test('switching to Shift cancels walk wake without granting another step', t => {
  const clock = makeClock(t), input = new FpsControls();
  assert.equal(input.walkDue(clock.now, () => assert.fail('stale walk wake')), true);
  clock.advance(10);
  input.stopWalkClock();
  assert.equal(input.stepDue(clock.now), false);
  clock.advance(35);
  assert.equal(input.stepDue(clock.now), true);
  assert.equal(clock.pending, false);
});
