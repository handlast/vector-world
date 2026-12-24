import test from 'node:test';
import assert from 'node:assert/strict';
import { PRESET_APEX, cloneLayout, validateLayout, rebindAction, migrateStoredLayout, createKeybindingResolver } from '../keybinding_layout.js';

const ctx = {cameraMode:'player', fighterPreset:'gojo_satoru'};
const down = (r, code, extras, context=ctx) => r.resolveKeyDown({code,...extras}, context);
const up = (r, code, extras, context=ctx) => r.resolveKeyUp({code,...extras}, context);

test('restart stays KeyN, never a generic rebind target', () => {
  assert.equal(rebindAction(PRESET_APEX, 'round_restart', ['KeyY']).ok, false);
  const bad = cloneLayout(PRESET_APEX);
  bad.bindings.round_restart = ['KeyY'];
  bad.bindings.move_dash = ['KeyN'];
  assert.equal(validateLayout(bad).valid, false);
  const r = createKeybindingResolver(PRESET_APEX);
  assert.equal(down(r, 'KeyN', {shiftKey:true}).type, 'ignore');
  assert.equal(down(r, 'KeyN').actionId, 'round_restart');
});

test('a user layout may not lose sprint, a numbered slot, or repeat a code', () => {
  for (const id of ['sprint_traverse', 'skill_slot_1', 'skill_slot_4','skill_slot_8']) {
    assert.equal(rebindAction(PRESET_APEX, id, []).ok, false, id);
  }
  assert.equal(rebindAction(PRESET_APEX, 'move_dash', ['KeyE','KeyE']).ok, false);
});

test('storage with unknown actions, invalid optional lists, or unknown version is rejected', () => {
  for (const [label, edit] of [
    ['unknown action', x=>x.bindings.missing_action=['KeyK']],
    ['wrong optional type', x=>x.bindings.camera_fixed='KeyF'],
  ]) {
    const bad = cloneLayout(PRESET_APEX); edit(bad);
    assert.equal(migrateStoredLayout(bad).migrated, true, label);
  }
  const bad = cloneLayout(PRESET_APEX);
  bad.schemaVersion = 99;
  assert.equal(migrateStoredLayout(bad).layout.presetId, 'legacy');
});

test('one skill across physical aliases, one release using original owner, no phantom keyup', () => {
  const r=createKeybindingResolver(PRESET_APEX);
  assert.equal(up(r, 'Digit1').type, 'ignore');
  const original=down(r,'KeyQ');
  assert.equal(original.type,'slot');
  assert.equal(original.slot,'1');
  assert.equal(down(r,'Digit1').type,'ignore');
  assert.equal(up(r,'KeyQ').stillHeld,true);
  const final = up(r,'Digit1');
  assert.equal(final.type,'release');
  assert.equal(final.stillHeld,false);
  assert.equal(final.slot,'1');
  assert.equal(final.sourceCode,'KeyQ');
  assert.equal(up(r,'Digit1').type,'ignore');
});

test('layout change returns real cancellation records, repeats cannot resume a dropped key', () => {
  const r=createKeybindingResolver(PRESET_APEX);
  down(r,'KeyQ');
  const cancel=r.setLayout(PRESET_APEX);
  assert.deepEqual(cancel.releasedActions,['skill_tactical']);
  assert.equal(cancel.released[0].slot,'1');
  assert.equal(cancel.released[0].sourceCode,'KeyQ');
  assert.equal(down(r,'KeyQ',{repeat:true}).type,'ignore');
  assert.equal(up(r,'KeyQ').type,'ignore');
});

test('a Ctrl shortcut does not cause a slide, but a tap does; C remains immediate', () => {
  const r=createKeybindingResolver(PRESET_APEX);
  down(r,'KeyW');
  const press = () => down(r,'ControlLeft',{ctrlKey:true});
  assert.equal(press().type,'ignore');
  assert.equal(down(r,'KeyR',{ctrlKey:true}).type,'ignore');
  assert.equal(up(r,'ControlLeft').type,'ignore');
  assert.equal(press().type,'ignore');
  assert.equal(up(r,'ControlLeft').actionId,'move_slide');
  assert.equal(down(r,'KeyC').actionId,'move_slide');
});

test('use actual optional vector-loadout slot: check applicability without fabricating native capabilities', () => {
  const r=createKeybindingResolver(PRESET_APEX);
  assert.equal(down(r,'Mouse2').type,'noop');
  assert.equal(down(r,'Mouse2',{}, {...ctx, vectorLoadout:{RMB:{id:'actual'}}}).type,'action');
  assert.equal(down(r,'Digit4').type,'noop');
  assert.equal(down(r,'Digit4',{}, {...ctx, vectorLoadout:{'4':{id:'actual'}}}).type,'slot');
});
