import test from 'node:test';
import assert from 'node:assert/strict';
import { playerFpsGesture } from '../fps_gestures.js';

const controlled = { id: 'hero', preset: 'gojo_satoru', player_controlled: true };
const opponent = { id: 'rival', preset: 'ryomen_sukuna', player_controlled: false };
const snapshot = (director, actors = [controlled, opponent]) => ({ actors, director });

test('a player hand seal follows only their own confirmed cast', () => {
  assert.equal(playerFpsGesture(snapshot({}), controlled.id), null);
  assert.equal(playerFpsGesture(snapshot({
    chant: { caster_id: opponent.id, skill: 'malevolent_shrine', progress: 0.4 },
  }), controlled.id), null);
  const chant = { caster_id: controlled.id, skill: 'reversal_red', progress: 0.5 };
  assert.equal(playerFpsGesture(snapshot({ chant }, [{ ...controlled, player_controlled: false }]), controlled.id), null);
  assert.deepEqual(playerFpsGesture(snapshot({ chant }), controlled.id),
    { name: 'sign_red', stage: 'windup', progress: 0.5 });
});

test('the confirmed two-hand merge follows windup and release progress, then clears', () => {
  const chant = { caster_id: controlled.id, skill: 'unlimited_purple', cast_action: 'cast_purple', progress: 0.63 };
  assert.deepEqual(playerFpsGesture(snapshot({ chant }), controlled.id),
    { name: 'sign_unlimited_purple', stage: 'windup', progress: 0.63 });
  const actor_actions = { [controlled.id]: { action: 'cast_purple_release', progress: 0.5 } };
  const release = playerFpsGesture(snapshot({ chant: { ...chant, released: true }, actor_actions }), controlled.id);
  assert.equal(release.name, 'sign_unlimited_purple');
  assert.equal(release.stage, 'release');
  assert.equal(release.progress, 0.5);
  assert.equal(playerFpsGesture(snapshot({ chant: { ...chant, released: true } }), controlled.id), null);
});

test("a controlled Cleave reads its own chamber and committed chop even on an honest miss", () => {
  const sukuna = { ...opponent, player_controlled: true };
  const windup = { id:"cleave:7", skill:"cleave", duration:.40, remaining:.20 };
  const release = { ...windup, duration:.18, remaining:.09 };
  assert.deepEqual(playerFpsGesture(snapshot({}, [{ ...sukuna, skill_windup:windup }]), sukuna.id),
    { name:"sign_cleave", stage:"windup", progress:.5 });
  assert.deepEqual(playerFpsGesture(snapshot({}, [{ ...sukuna, skill_release:release }]), sukuna.id),
    { name:"sign_cleave", stage:"release", progress:.5 });
  assert.equal(playerFpsGesture(snapshot({}, [{ ...sukuna, skill_release:release, pose:"stun" }]), sukuna.id), null);
  assert.equal(playerFpsGesture(snapshot({}, [sukuna, { ...controlled, skill_windup:windup }]), sukuna.id), null);
});

test("World Slash uses the active chant and the committed release, not an interrupted pose",()=>{
  const sukuna={...opponent,player_controlled:true};
  const chant={caster_id:sukuna.id,skill:"world_cutting_slash",cast_action:"cast_world_slash",progress:.75};
  const gesture=director=>playerFpsGesture(snapshot(director,[sukuna]),sukuna.id);
  assert.deepEqual(gesture({chant}),{name:"sign_world_slash",stage:"windup",progress:.75});
  assert.equal(gesture({actor_actions:{[sukuna.id]:{action:"idle"}}}),null);
  assert.deepEqual(gesture({chant:{...chant,released:true},
    actor_actions:{[sukuna.id]:{action:"cast_world_slash_release",progress:.12}}}),
  {name:"sign_world_slash",stage:"release",progress:.12});
});
