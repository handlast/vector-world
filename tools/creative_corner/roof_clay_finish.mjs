// Pigment only. The authored finish, physical wedge and UVs remain intact.
import {stableSubpartSeed} from '../../web/tw-buildings/city/material_local.mjs';

const clamp01=x=>Math.max(0,Math.min(1,x));

export function applyRoofClayFinish(baked,children){
  const shingles=new Map(children.filter(c=>c.shingle&&c.part.role==='tile').map(c=>[c.childId,c]));
  const domeTiles=new Map(children.filter(c=>c.domeTile&&c.part.role==='tile').map(c=>[c.childId,c]));
  if(!shingles.size&&!domeTiles.size)return;
  const {position,aCol}=baked.geometry.attributes;
  for(const range of baked.ranges){
    const dome=domeTiles.get(range.id);
    if(dome){
      const roll=k=>stableSubpartSeed(dome.sourceId,dome.childId+'/'+k,'tile'),fired=roll('firing')-.5;
      const phase=roll('wash')*Math.PI*2;
      const [r,g,b]=[dome.part.color>>16&255,dome.part.color>>8&255,dome.part.color&255];
      const warm=clamp01((r-b)/140)*clamp01((r-g)/115);
      const indices=baked.lists[range.tier];
      for(const i of new Set(indices.slice(range.start,range.end))){
        const dy=position.getY(i)-dome.part.meta.baseY;
        const wash=Math.cos(dy*8.4+phase)*.045,spot=Math.max(0,Math.cos(dy*10.6+phase*1.38)-.5)*.06;
        const pigment=1+.24*fired+wash-spot;
        aCol.setXYZ(i,aCol.getX(i)*pigment*(1-warm*.16),aCol.getY(i)*pigment*(1-warm*.06),aCol.getZ(i)*pigment*(1+warm*.10));
      }
      continue;
    }
    const child=shingles.get(range.id);
    if(!child)continue;
    const {part,shingle:{face,row,col}}=child;
    const {origin,yaw,z,meta:{uvFrameSource}}=part;
    const [a,b]=uvFrameSource.poly;
    const [eave,ridge]=a[1]<b[1]?[a,b]:[b,a];
    const dx=ridge[0]-eave[0],dy=ridge[1]-eave[1],length=Math.hypot(dx,dy);
    const co=Math.cos(yaw),si=Math.sin(yaw);
    const lot=stableSubpartSeed(child.sourceId,face+'/kiln/'+Math.floor(row/2)+'/'+Math.floor(col/3),'tile');
    const roll=key=>stableSubpartSeed(child.sourceId,child.childId+'/'+key,'tile');
    const fired=(.38*lot+.62*roll('firing'))-.5;
    const phase=roll('wash')*Math.PI*2,freckle=roll('spot')>.70;
    const rimShade=.018+.045*roll('rim');
    const [r,g,b0]=[part.color>>16&255,part.color>>8&255,part.color&255];
    // Suppress saturated orange only when the authored pigment is already warm.
    const warm=clamp01((r-b0)/140)*clamp01((r-g)/115);
    const indices=baked.lists[range.tier];
    for(const i of new Set(indices.slice(range.start,range.end))){
      const wx=position.getX(i)-origin[0],wz=position.getZ(i)-origin[1];
      const localX=co*wx-si*wz,across=si*wx+co*wz-z[0];
      const along=((localX-eave[0])*dx+(position.getY(i)-eave[1])*dy)/length;
      const wash=Math.cos(along*8.4+across*6.2+phase);
      const spot=freckle?Math.max(0,Math.cos(along*10.6-across*7.1+phase*1.38)-.38):0;
      const atEave=1-clamp01(along/.063);
      const pigment=1+.40*fired+.073*wash-.12*spot-rimShade*atEave;
      aCol.setXYZ(i,
        aCol.getX(i)*pigment*(1-warm*(.26-.12*fired)),
        aCol.getY(i)*pigment*(1-warm*(.12+.19*fired)),
        aCol.getZ(i)*pigment*(1+warm*(.16-.19*fired)));
    }
  }
}
