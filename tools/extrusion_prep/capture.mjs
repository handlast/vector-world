// Offline bounded source capture. No DOM, WebGL or game.
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
const root=resolve(process.argv[2]??'.');
const anchors={
 'web/tw-buildings/city/district.mjs':'ddd7ed231efb6a1d12bfd3e8899e80552be68612',
 'web/tw-buildings/city/grammar.mjs':'a8f231227b1c4b67efc72ab22436382ed85f3807',
 'web/tw-buildings/city/palette.mjs':'57e7f1b6201a138795c04d344ab9ca950e5b674d',
 'web/tw-buildings/finish/rng.mjs':'77ffef2c75f202b3064db7d530de55dc28292cd2',
 'web/tw-buildings/finish/palette.mjs':'223a86398f24cde7964c10bef7667a9164da1176'
};
for(const [p,sha] of Object.entries(anchors)){
 const b=readFileSync(resolve(root,p));
 const actual=createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex');
 if(actual!==sha)throw new Error('source changed: '+p);
}
const {planDistrict}=await import(pathToFileURL(resolve(root,'web/tw-buildings/city/district.mjs')));
const {generateBuilding}=await import(pathToFileURL(resolve(root,'web/tw-buildings/city/grammar.mjs')));
const buildings=planDistrict(11,3).lots.map(lot=>{
 const b=generateBuilding(lot,11);
 return {id:b.id,archetype:b.archetype,totalParts:b.parts.length,parts:b.parts.filter(p=>/\/main\/(front|back|left|right)\/corner[LR]$|\/main\/f1\/front\/sp[BT]$/.test(p.id))};
});
console.log(JSON.stringify({base:'7a505ccd74d3570e982eacd9a4bc7ee198f22bf1',seed:11,anchors,buildings}));
