import assert from 'node:assert/strict';
import test from 'node:test';
import {planDistrict} from '../web/tw-buildings/city/district.mjs';
import {generateBuilding,localToWorld} from '../web/tw-buildings/city/grammar.mjs';
import {source,sourceBox} from '../tools/vw142_exact_city_boxes.mjs';
test('all exported corners match source transform exactly to numeric precision',()=>{
  const out=source(), lots=planDistrict(11,30).lots;
  let vertices=0;
  for(let i=0;i<lots.length;i++){
    const lot=lots[i],parts=generateBuilding(lot,11).parts;
    for(let j=0;j<parts.length;j++){
      const p=parts[j],r=out[i].rows[j], [x,y,z,X,Y,Z]=r.slice(3);
      assert.deepEqual(r.slice(0,3),[p.id,p.role,p.color]);
      for(let k=0;k<4;k++) for(let zi=0;zi<2;zi++){
        const [sx,sy]=p.poly[k], expected=localToWorld(p.origin,p.yaw,sx,sy,p.z[zi]);
        const px=[x,X,X,x][k],py=[y,y,Y,Y][k],pz=[z,Z][zi], [tx,ty,tz,t]=out[i].pose;
        const actual=[tx+px*Math.cos(t)+pz*Math.sin(t),ty+py,tz-px*Math.sin(t)+pz*Math.cos(t)];
        assert.ok(actual.every((v,n)=>Math.abs(v-expected[n])<1e-10));vertices++;
      }
    }
  }
  assert.equal(vertices,12641*8);
});
test('new shapes and independent rotations are rejected',()=>{
  const l=planDistrict(11,30).lots[0],p=generateBuilding(l,11).parts[0];
  assert.throws(()=>sourceBox({...p,yaw:p.yaw+.1},l));
  assert.throws(()=>sourceBox({...p,origin:[0,0]},l));
  const q=structuredClone(p);q.poly[1][1]+=.01;
  assert.throws(()=>sourceBox(q,l));
});
