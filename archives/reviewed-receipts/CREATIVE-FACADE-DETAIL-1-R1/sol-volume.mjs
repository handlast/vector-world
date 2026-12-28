import {planDistrict} from '../creative-facade-detail-joint-1/checkout/web/tw-buildings/city/district.mjs';
import {generateStockFacades} from '../creative-facade-detail-joint-1/checkout/web/tw-buildings/city/stockFacade.mjs';
const {stock,buildings}=generateStockFacades(planDistrict(8,6).lots,8);
const old=stock.find(b=>b.id==='nw_03'),b=buildings.find(b=>b.id==='nw_03');
const a=b.parts.find(p=>p.id==='nw_03/main/f1/back/win1/trim_reveal/sill'),p=old.parts.find(p=>p.id==='nw_03/main/left/cornerL');
const ranges=o=>[o.poly.map(p=>p[0]),o.poly.map(p=>p[1]),o.z].map(a=>[Math.min(...a),Math.max(...a)]);
const A=ranges(a),P=ranges(p),d=A.map(([l,h],i)=>Math.min(h,P[i][1])-Math.max(l,P[i][0]));
console.log(JSON.stringify({trim:a,corner:p,overlapAlongLocalAxes:d,volume:d.reduce((x,y)=>x*y,1)}));
