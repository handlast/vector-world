import { makeKit } from './voxel-kit.mjs';
import { applyCharacterProfile } from './character-profile.mjs';

// Independent voxel design for the manifested apparition rather than the human child.
const palette={
  bone:0xddd5ce, white:0xf7eddc, upper:0xeae1d8, edge:0xbeb8cd,
  shadow:0x7e7798, deepest:0x473858, mouth:0x190f27, lip:0x64344a,
  gums:0xa44963, tooth:0xfff4e0, toothShadow:0xd8c2b2,
  veil:0x4d3e66, ink:0x2a233b, crest:0x655070, tip:0xeae0d6
};
export default function build(){
  const {T,part}=makeKit(palette);
  const root=new T.Group(); root.name='Rika_Hunched_Voxel';
  // The waist follows a crook back toward -Z, without a vertical stump.
  const waist=part(root,'Hips',[0,18,0],b=>{
    b(-2,2,-2,3,-4,2,'edge');
    b(-3,3,-2,1,-5,0,'bone');
    b(-2,2,2,6,-5,1,'shadow');
    for(let i=0;i<3;i++){
      const z=1-i;
      b(-3,3,2*i,2*i+1,z-4,z+1,'upper');
      b(-1,1,2*i+1,2*i+2,z-1,z+1,'bone');
    }
  });
  const body=part(waist,'Torso',[0,5,0],b=>{
    // Sculpt the concave inner curve separately from the dorsal ridge.
    // Each station stores bottom y, half-breadth, back z, front z.
    const stations=[
     [0, 3,-6,0],[3, 3,-8,-2],[6, 4,-10,-4],[9, 5,-12,-5],
     [12,6,-13,-4],[15,7,-13,-3],[18,6,-12,-2],
     [21,5,-11,-2],[23,4,-9,-3],[25,2,-7,-4],[26,0,0,0]
    ];
    for(let i=0;i<stations.length-1;i++){
      const [y,w,z,f]=stations[i],top=stations[i+1][0];
      b(1-w,w-1,y,top,z,f,(x,y,z)=>z===f-1?'shadow':'bone');
      b(-w,w,y,top,z+1,f-1,'edge');
      b(-1,1,y,top,z-1,z+1,'shadow');
      b(-1,1,y+1,Math.min(y+3,top),z-2,z,'white');
      if(i>0&&i<8)for(const side of [-1,1]){
        const flank=(a,d,...rest)=>b(...(side<0?[-d,-a]:[a,d]),...rest);
        flank(1,w,y+1,top,z-1,z+2,'upper');
        flank(w-1,w+1,y,y+1,z+1,f-1,'white');
        flank(w-2,w,y-1,y+1,f-1,f+1,'bone');
        flank(w-2,w,y-1,y,f+1,f+2,'upper');
      }
    }
    // A narrow projecting sternum connects the shoulders to the hanging skull.
    b(-4,4,15,21,-6,0,'edge');b(-3,3,14,19,-1,4,'shadow');
    b(-3,3,12,17,3,7,'upper');b(-2,2,10,15,6,11,'edge');
    for(let k=0;k<3;k++) b(-2,2,18-k,20-k,k*2,2+k*2,'white');
  });
  const head=part(body,'Head',[0,6,11],b=>{
    // Narrow palate beneath a fluted hood. The deep well is open in front.
    b(-5,5,0,13,-6,-3,'deepest'); b(-6,6,1,11,-4,0,'mouth');
    b(-7,7,8,13,-5,4,'upper');b(-6,6,12,15,-5,3,'bone');
    b(-4,4,14,16,-6,1,'white');
    for(const sign of [-1,1]){
      const side=(x0,x1,...rest)=>b(...(sign<0?[-x1,-x0]:[x0,x1]),...rest);
      side(5,7,1,10,-4,4,'deepest');side(6,8,2,10,-3,4,'edge');
      side(7,9,5,10,-6,2,'bone');side(6,8,3,9,2,5,'upper');side(5,6,2,8,2,5,'gums');
      for(let i=0;i<3;i++){
        const y=6+3*i;
        side(6,9,y,y+2,-8,0,'bone');side(7,10,y+1,y+3,-10,-5,'upper');
        side(8,11,y+2,y+4,-13,-9,'white');side(9,11,y+3,y+4,-15,-12,'edge');
        side(7,8,y,y+1,-8,-2,'shadow');
      }
      // swept lateral locks; no added accessories or extra eyes
      side(6,8,6,9,3,6,'upper');side(5,7,4,7,5,7,'bone');
      side(5,6,2,5,6,7,'white');
      for(let i=0;i<3;i++){
       const x=i*2,y=13-i;
       side(x,x+2,y-3,y+2,2,5,'bone');side(x,x+1,y-4,y+1,5,6,'edge');
       side(x+1,x+2,y-4,y,4,6,'white');side(x,x+2,8-i,10-i,4,6,'veil');
      }
    }
    b(-2,2,9,13,5,7,'upper');b(-1,1,8,11,6,7,'white');
    b(-5,5,7,9,0,6,'mouth');b(-5,5,7,8,5,7,'lip');
    for(const x of [-5,-3,-1,1,3]){
      const y=Math.abs(x+.5)>3?2:Math.abs(x+.5)>1?3:4;
      b(x,x+2,6,8,6,7,'toothShadow'); b(x,x+1,y,7,6,8,'tooth');b(x,x+1,y-1,y,6,7,'white');
    }
    b(-5,5,11,14,-8,-5,'edge');b(-3,3,13,15,-10,-6,'upper');
    b(-2,2,14,16,-12,-8,'bone');b(-1,1,15,17,-14,-11,'white');
  });
  head.rotation.x=.09;
  const jaw=part(head,'Jaw',[0,0,-2],b=>{
    b(-5,5,-3,0,-2,6,'edge');b(-4,4,-4,-2,1,6,'bone');
    b(-5,5,0,1,0,7,'mouth');b(-4,4,0,1,4,7,'gums');
    b(-5,5,-1,0,6,9,'lip');b(-4,4,-3,-1,6,9,'upper');b(-3,3,-4,-3,4,7,'white');
    for(const x of [-4,-2,0,2,4]){
     b(x,x+1,0,Math.abs(x)===4?4:3,7,8,'tooth');b(x,x+1,0,1,6,7,'toothShadow');
    }
    b(-6,-4,-2,1,1,6,'bone');b(4,6,-2,1,1,6,'bone');
  });
  jaw.rotation.x=.59;
  // The taper grows out of the lumbar BACK (-Z); it never starts below the pelvis.
  const tail=part(waist,'Tail',[0,-1,-3],b=>{
    b(-3,3,-2,3,-5,1,'edge');b(-2,2,-2,3,-8,-4,'bone');
    b(-2,2,-2,-1,-7,-3,'shadow');b(-2,2,2,3,-7,-3,'upper');b(-1,1,3,4,-7,-3,'white');
  });
  const mid=part(tail,'TailMid',[0,-.8,-7],b=>{
    b(-2,2,-2,3,-4,1,'edge');b(-2,2,-3,2,-8,-3,'upper');
    b(-2,2,-4,0,-9,-6,'shadow');b(-1,1,2,3,-7,-3,'bone');
  });
  mid.rotation.x=-.17;mid.rotation.y=.19;
  const curve=part(mid,'TailCurve',[0,-2.1,-8],b=>{
    b(-2,2,-2,2,-5,1,'edge');b(-1,2,-3,1,-8,-4,'shadow');
  });
  curve.rotation.x=-.19;curve.rotation.y=-.32;
  const tip=part(curve,'TailTip',[0,-2,-7],b=>{
    b(-1,2,-1,2,-5,1,'edge');b(-1,1,-2,0,-7,-4,'deepest');b(0,1,-1,0,-8,-6,'tip');
  });
  tip.rotation.y=.54;tip.rotation.x=.65;
  for(const s of [-1,1]){
    const n=s<0?'R':'L';
    const a=part(body,'UpperArm_'+n,[s*7,16,-5],b=>{
      b(-3,3,-3,2,-3,3,(x,y,z)=>z===2?'upper':'bone');
      b(-2,2,-10,-2,-2,2,'edge');b(-1,1,-11,-9,-2,2,'shadow');
      b(-2,2,1,4,-3,2,'upper');b(-1,1,3,5,-2,1,'white');
      const j=s<0?-4:2;b(j,j+2,-2,2,-2,2,'edge');
      b(-2,2,-6,-4,-2,2,'shadow');b(-1,1,-7,-2,1,3,'upper');
    });
    a.rotation.z=s*.39;a.rotation.x=-.32;
    const f=part(a,'Forearm_'+n,[0,-10,0],b=>{
      b(-2,2,-11,0,-2,2,(x,y,z)=>z===1?'upper':'edge');
      b(-3,3,-7,-3,-2,2,'bone');b(-2,2,-11,-9,-2,2,'shadow');
      for(let i=0;i<3;i++){b(-2,2,-7+i*2,-6+i*2,2,3,'white');b(-1,1,-8+i*2,-7+i*2,2,3,'shadow');}
    });f.rotation.x=-.64;
    const hand=part(f,'Hand_'+n,[0,-10.8,0],b=>{
      b(-4,4,-3,1,-2,2,(x,y,z)=>z===1?'upper':'bone');
      b(s<0?3:-6,s<0?6:-3,-4,-1,-1,2,'edge');
    });
    hand.rotation.z=-s*.18;hand.rotation.x=.6;
    for(const [i,x] of [-4,-2,0,2].entries()){
      const digit=part(hand,'Claw'+i+'_'+n,[x,-2,0],b=>{
        const tip=i===0||i===3? -5:-6;
        b(0,1,tip+1,0,-2,2,'bone');b(0,1,tip,tip+2,0,3,'tip');
        b(0,1,tip,tip+1,2,4,'tooth');b(0,1,tip+1,tip+2,3,5,'deepest');b(0,1,tip+2,tip+3,4,5,'ink');
      });
      digit.rotation.x=-.28;digit.rotation.z=(i-1.5)*.14;
    }
  }
  return applyCharacterProfile(T,root,{kind:'creature',height:2.85,clearance:.18,chains:[
    ['Hips','Torso','Head','Jaw'],
    ['Hips','Tail','TailMid','TailCurve','TailTip'],
    ...['L','R'].map(side=>['Torso','UpperArm_'+side,'Forearm_'+side,'Hand_'+side,'Claw0_'+side])
  ]});
}
