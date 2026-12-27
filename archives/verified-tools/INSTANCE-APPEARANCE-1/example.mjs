// Run as module input from the patched repository root.
import {Scene} from 'three';
import {createPreview,plannedRecipe} from './research/preview/preview.mjs';
import {openInstance} from './research/preview/instance_appearance/instance.mjs';

const preview = createPreview(), scene = new Scene();
const {bridge,recipe:{lotId:id}} = preview.load(plannedRecipe(11).json,'all');
const record = bridge.getRecord(id);
const a = openInstance(bridge,id,record), b = openInstance(bridge,id,record);
const chosen = ['nw_01/core/main','nw_01/core/setback'];
function paint(instance,name) {
  const plan = instance.preview(name);
  const rows = chosen.map(id=>plan.candidates.find(row=>row.memberId===id));
  const result = instance.apply(plan,'pair',rows);
  if (!result.ok) throw Error(result.code);
  return result.state;
}
function show(stage) {
  const left = a.borrow(), right = b.borrow();
  try {
    const views = [left.read(),right.read()];
    views[1].mesh.position.x = 60;
    scene.add(...views.map(v=>v.mesh));
    scene.updateMatrixWorld(true);
    console.log(JSON.stringify({stage,instances:views.map(v=>{
      const g = v.mesh.geometry, colors = g.getAttribute('color');
      const face = v.triangle_member.indexOf(v.partIds.indexOf(chosen[0]));
      if (face<0) throw Error('INACTIVE_MEMBER');
      const i = g.index.getX(face*3);
      return {mesh:v.mesh.id,geometry:g.id,version:v.state.colorVersion,
        member:chosen[0],vertex:i,rgb:[colors.getX(i),colors.getY(i),colors.getZ(i)]};
    })}));
  } finally { scene.clear(); left.release(); right.release(); }
}
try {
  show('initial');
  const state = paint(a,'warm_terracotta');
  show('warm A');
  paint(b,'cool_slate');
  show('warm A + cool B');
  if (!a.undo(state,'pair').ok) throw Error('UNDO_FAILED');
  show('undo A');
} finally { a.close(); b.close(); preview.dispose(); }
