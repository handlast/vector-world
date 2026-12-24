// Optional: emit one immutable door-state snapshot; no server, filesystem writes or networking.
import {planDistrict} from '../../web/tw-buildings/city/district.mjs';
import {buildStreetscape} from '../../web/tw-buildings/city/streetscape.mjs';
import {make,renderParts} from './model.mjs';
import {route} from './oracle.mjs';
const [seedArg='11',id='nw_02',state='open']=process.argv.slice(2),seed=Number(seedArg);
if(!Number.isSafeInteger(seed)||!['open','closed'].includes(state))throw Error('usage: node export.mjs [integer seed] [lot id] [open|closed]');
const d=planDistrict(seed,30),lot=d.lots.find(x=>x.id===id);if(!lot)throw Error('unknown lot '+id);
const m=make(lot,seed,buildStreetscape(d,seed),{open:state==='open'});
console.log(JSON.stringify({version:1,seed,id,state,scope:'offline only; no interactive player',lot,
 projection:'bounds=[xmin,ymin,zmin,xmax,ymax,zmax], lot-local X/Z, absolute world Y',
 solids:m.parts,sourceSite:m.ground,renderPrisms:renderParts(m),rooms:m.rooms,route:m.legs,checks:[route(m),route(m,true)]}));
