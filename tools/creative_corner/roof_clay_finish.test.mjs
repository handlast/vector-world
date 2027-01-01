import test from 'node:test';
import assert from 'node:assert/strict';
import {ManualPartTransactionPort as Board} from '../../research/vw_636/manualPartTransaction.mjs';
import {bakeSector} from '../../web/tw-buildings/city/bake.mjs';
import {planRoomBrush} from './room_brush.mjs';
import {buildRoofSpecFromLoop,detectClosedWallLoops} from './roof_generator.mjs';
import {bakeCreativeParts,deriveCreativeParts} from './creative_material_consumer.mjs';

const options=b=>({expectedRevision:b.revision,expectedHead:b.historyHead});
const board=new Board('clay');
const room=planRoomBrush([[-1.7,-1.5],[1.7,1.5]],{idPrefix:'clay/room',role:'tile',
  color:0xdc6041,construction:'runningBond',height:2.35,depthM:.18,baseY:.18,boardChildren:0,support:()=>true});
board.previewCreateBatch(room.specs,options(board)).commit();
const roof=board.create(buildRoofSpecFromLoop(detectClosedWallLoops(board.list())[0],
  {id:'clay/roof',role:'tile',color:0xdc6041,cladding:'craft'}),options(board)).part;
const wall=board.list()[0].part;
const compare=(parts,verify,bakeOptions={})=>{
  const b=bakeCreativeParts(parts,bakeOptions), a=bakeSector(b.children.map(c=>c.part),bakeOptions);
  try{
    const before=a.geometry.attributes.aCol,after=b.geometry.attributes.aCol;
    const rows=b.ranges.map(range=>{
      const child=b.children.find(c=>c.childId===range.id);
      const ids=[...new Set(b.lists[range.tier].slice(range.start,range.end))];
      const old=ids.map(i=>[before.getX(i),before.getY(i),before.getZ(i)]);
      const newColor=ids.map(i=>[after.getX(i),after.getY(i),after.getZ(i)]);
      return {child,old,newColor};
    });
    verify(a,b,rows);
  }finally{a.geometry.dispose();b.geometry.dispose();}
};
const tileRows=rows=>rows.filter(r=>r.child.shingle&&r.child.part.role==='tile');
const averages=colors=>[0,1,2].map(k=>colors.reduce((sum,r)=>sum+r[k],0)/colors.length);
const delta=(a,b)=>a.map((v,i)=>v-b[i]);
const data=({geometry},key)=>key==='index'?geometry.index.array:geometry.attributes[key].array;
const copy=(part,fields)=>({...part,...fields});
const unchanged=(parts,verify=()=>{})=>compare(parts,(a,b,rows)=>{
  assert.deepEqual(data(a,'aCol'),data(b,'aCol'));
  verify(rows);
});

test('P actual derived wedges all have color variation and retain source geometry',()=>compare([roof],(a,b,rows)=>{
  const r=tileRows(rows);
  assert.ok(r.length>100);
  assert.ok(r.every(x=>new Set(x.newColor.map(c=>c[0])).size>=4));
  assert.equal(r[0].child.part.poly.length,5);
}));
test('P matte clay pigment is appreciably less red on orange tiles',()=>compare([roof],(a,b,rows)=>{
  const r=tileRows(rows);
  const ratio=x=>{const [r,g]=averages(x);return r/g;};
  assert.ok(r.filter(x=>ratio(x.newColor)<ratio(x.old)*.94).length>r.length*.8);
}));
test('P separate authentic pieces gain nonuniform relative firing tones',()=>compare([roof],(a,b,rows)=>{
  const tones=tileRows(rows).map(x=>averages(x.newColor)[0]/averages(x.old)[0]);
  assert.ok(Math.max(...tones)-Math.min(...tones)>.20);
}));
test('P blue authored clay keeps dominant blue without inventing a red cast',()=>compare([copy(roof,{color:0x526ca7})],(a,b,rows)=>{
  assert.ok(tileRows(rows).every(x=>{const [r,g,b]=averages(x.newColor);return b>g&&g>r;}));
}));
test('P shared macro/detail list handling reaches the genuine detail roof',()=>compare([copy(roof,{lod:'detail'}),wall],(a,b,rows)=>{
  assert.ok(b.ranges.some(r=>r.tier==='detail'));
  assert.ok(tileRows(rows).length>0);
  assert.ok(tileRows(rows).every(x=>x.newColor.some((c,i)=>c[0]!==x.old[i][0])));
}));
test('P real color responds to the existing calibrated palette input',()=>compare([roof],(a,b,rows)=>{
  assert.ok(tileRows(rows).some(x=>x.newColor.some((c,i)=>Math.abs(c[0]-x.old[i][0])>.02)));
},{keyColors:[0xccc0aa,0xa98771]}));
test('P rigid relocation keeps local pigment and real child identity',()=>{
  const a=bakeCreativeParts([roof]),b=bakeCreativeParts([copy(roof,{origin:[roof.origin[0]+1.25,roof.origin[1]-.75],yaw:roof.yaw+.41})]);
  try{
    assert.deepEqual(a.children.map(c=>c.childId),b.children.map(c=>c.childId));
    assert.notDeepEqual(data(a,'position'),data(b,'position'));
    assert.ok(data(a,'aCol').every((x,i)=>Math.abs(x-data(b,'aCol')[i])<1e-6));
  }finally{a.geometry.dispose();b.geometry.dispose();}
});
test('P same source and seeded bake give byte-exact colors',()=>{
  const a=bakeCreativeParts([roof]),b=bakeCreativeParts([structuredClone(roof)]);
  try{assert.deepEqual(data(a,'aCol'),data(b,'aCol'));}
  finally{a.geometry.dispose();b.geometry.dispose();}
});

for(const attribute of ['position','normal','aUv','aSem','index']){
  test('N kiln pigment leaves '+attribute+' byte-identical',()=>compare([roof,wall],(a,b)=>assert.deepEqual(data(a,attribute),data(b,attribute))));
}
test('N ordinary terracotta brick wall unchanged',()=>unchanged([wall],rows=>assert.ok(rows.length>1)));
test('N ordinary wall retains exact color even alongside real clay wedges',()=>compare([roof,wall],(a,b,rows)=>{
  const wallRows=rows.filter(x=>x.child.sourceId===wall.id);
  assert.ok(wallRows.length>1);
  for(const row of wallRows)assert.deepEqual(row.newColor,row.old);
}));
test('N structural roof and gables do not inherit the clay surface',()=>compare([roof],(a,b,rows)=>{
  const base=rows.filter(x=>!x.child.shingle);
  assert.ok(base.length>1);
  for(const row of base)assert.deepEqual(row.newColor,row.old);
}));
test('N wood wedge cladding is not painted clay',()=>unchanged([copy(roof,{role:'wood'})],rows=>{
  assert.ok(rows.some(r=>r.child.shingle));
}));
test('N plain unshingled surface remains unchanged',()=>unchanged([copy(roof,{meta:{...roof.meta,roof:{...roof.meta.roof,cladding:'plain'}}})],rows=>{
  assert.ok(rows.every(r=>!r.child.shingle));
}));
test('N rendering never writes the mutable authored record or derived identity',()=>{
  const before=structuredClone(roof),children=deriveCreativeParts(roof);
  compare([roof],(a,b)=>assert.deepEqual(b.children,children));
  assert.deepEqual(roof,before);
});
test('N closed wedge seam duplicates at one position receive the same pigment',()=>compare([roof],(a,b,rows)=>{
  const {position,aCol}=b.geometry.attributes;
  for(const range of b.ranges){
    if(!b.children.find(r=>r.childId===range.id)?.shingle)continue;
    const unique=new Map();
    for(const i of new Set(b.lists[range.tier].slice(range.start,range.end))){
      const key=[position.getX(i),position.getY(i),position.getZ(i)].join('/');
      const pigment=[aCol.getX(i),aCol.getY(i),aCol.getZ(i)];
      if(unique.has(key))assert.deepEqual(pigment,unique.get(key));
      else unique.set(key,pigment);
    }
  }
}));
