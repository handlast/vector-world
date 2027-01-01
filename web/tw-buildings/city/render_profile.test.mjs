import test,{after} from 'node:test';
import assert from 'node:assert/strict';
import {parseOff} from './flags.mjs';
import {CITY_RENDER_PROFILES as profiles,createCity,createCityUniforms,createPreviewCity} from './render.mjs';

const opts={seed:11,count:1,presetKey:'day',on:parseOff(''),shadowSize:64,aoCell:4,lightFieldSize:32};
const legacy=createCity({...opts,renderProfile:profiles.LEGACY_CITY});
const creative=createCity({...opts,renderProfile:profiles.CREATIVE});
const preview=createPreviewCity(opts);
after(()=>{legacy.dispose();creative.dispose();preview.dispose();});
const materialSet=city=>{
  const found=new Set();
  city.group.traverse(o=>{if(o.material)found.add(o.material);});
  return [...found];
};
const defines=city=>materialSet(city).filter(m=>m.defines.LEGACY_CITY_IRRADIANCE===1);
const snapshot=city=>[city.state.celMode,city.uniforms.uFc.value.w,defines(city).length];

test('P stand-alone legacy render profile has realistic uniform at construction',()=>{
  assert.equal(legacy.renderProfile,'legacy-city');
  assert.deepEqual(snapshot(legacy),['realistic',0,3]);
});
test('P three sun-lit legacy shader programs receive the profile compile define',()=>{
  const actual=defines(legacy);
  assert.equal(actual.length,3);
  assert.ok(actual.every(m=>m.fragmentShader.includes('#ifdef LEGACY_CITY_IRRADIANCE')));
});
test('P explicit creative renderer preserves default cel crisp',()=>{
  assert.equal(creative.renderProfile,'creative');
  assert.deepEqual(snapshot(creative),['cel_crisp',2,0]);
});
test('P actual preview constructor defaults to creative',()=>{
  assert.equal(preview.renderProfile,'creative');
  assert.deepEqual(snapshot(preview),['cel_crisp',2,0]);
});
test('P bare shared uniform dictionary preserves creative factory default',()=>{
  assert.equal(createCityUniforms().uFc.value.w,2);
});
test('P creative can select all three valid modes and return to its original default',()=>{
  try{
    for(const [mode,code] of [['realistic',0],['cel_soft',1],['cel_crisp',2]]){
      creative.setCelMode(mode);
      assert.deepEqual(snapshot(creative),[mode,code,0]);
    }
  }finally{creative.setCelMode('cel_crisp');}
});
test('P direction-off flag changes legacy sun with profile and mode intact',()=>{
  try{
    legacy.setFlags(parseOff('off=sun'));
    assert.equal(legacy.uniforms.uFa.value.w,0);
    assert.deepEqual(snapshot(legacy),['realistic',0,3]);
  }finally{legacy.setFlags(opts.on);}
});
test('P legal same-mode refresh calls provided redraw exactly once',()=>{
  let redraws=0;
  legacy.setCelMode('realistic',()=>redraws++);
  assert.equal(redraws,1);
  assert.deepEqual(snapshot(legacy),['realistic',0,3]);
});

for(const renderProfile of [null,'','realistic','LEGACY_CITY',42,{},'__proto__']){
  test('N invalid constructor profile '+JSON.stringify(renderProfile)+' rejects before its invalid preset',()=>{
    assert.throws(()=>createCity({...opts,renderProfile,presetKey:null}),{message:'UNKNOWN_CITY_RENDER_PROFILE'});
  });
}
test('N creative preview cannot opt into a legacy entry profile',()=>{
  assert.throws(()=>createPreviewCity({...opts,renderProfile:'legacy-city'}),{message:'UNKNOWN_CITY_RENDER_PROFILE'});
});
test('N legacy rejects cel soft and cel crisp without calling redraw or changing any state',()=>{
  let redraws=0;const before=snapshot(legacy);
  for(const mode of ['cel_soft','cel_crisp'])assert.throws(()=>legacy.setCelMode(mode,()=>redraws++),{message:'LEGACY_CITY_REQUIRES_REALISTIC'});
  assert.equal(redraws,0);assert.deepEqual(snapshot(legacy),before);
});
test('N creative realistic does not borrow another renderer’s legacy define',()=>{
  creative.setCelMode('realistic');
  try{assert.deepEqual(snapshot(creative),['realistic',0,0]);assert.deepEqual(snapshot(legacy),['realistic',0,3]);}
  finally{creative.setCelMode('cel_crisp');}
});
test('N unknown mode leaves creative preview unaffected and does not redraw',()=>{
  let redraws=0;const before=snapshot(preview);
  assert.throws(()=>preview.setCelMode('legacy-city',()=>redraws++),{message:'UNKNOWN_CEL_MODE'});
  assert.equal(redraws,0);assert.deepEqual(snapshot(preview),before);
});
test('N actual redraw failure rolls the creative mode back without selecting the legacy profile',()=>{
  const before=snapshot(creative);
  assert.throws(()=>creative.setCelMode('realistic',()=>{throw Error('REDRAW_FAILED');}),{message:'REDRAW_FAILED'});
  assert.deepEqual(snapshot(creative),before);
});

test('P bare legacy entry preserves existing direct callers',()=>{
  const direct=createCity(opts);
  try{assert.equal(direct.renderProfile,'legacy-city');assert.deepEqual(snapshot(direct),['realistic',0,3]);}
  finally{direct.dispose();}
});
