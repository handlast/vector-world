import { makeKit } from './voxel-kit.js';
import { applyCharacterProfile } from './character-profile.js';

// Independent voxel design for the manifested apparition rather than the human child.
const palette={
  bone:0xddd5ce, white:0xf7eddc, upper:0xeae1d8, edge:0xbcb6ce,
  shadow:0x8985a4, deepest:0x5c5378, mouth:0x241b37, lip:0x755264,
  gums:0x925a71, tooth:0xffead6, toothShadow:0xd8c2b2,
  veil:0x4d3e66, ink:0x2a233b, crest:0x655070, tip:0xeae0d6
};
export default function build(){
  const {T,part}=makeKit(palette);
  const root=new T.Group(); root.name='Rika_Hunched_Voxel';
  // Compact shoulder-heavy apparition with articulated waist and tapering wisps.
  const waist=part(root,'Hips',[0,18,0],b=>{
    b(-5,5,-2,6,-4,4,(x,y,z)=>z===3?'bone':'edge');
    b(-4,4,-4,1,-3,3,'shadow');b(-3,3,-5,-3,-2,2,'edge');
    for(const x of [-3,2])b(x,x+1,-2,5,3,4,'upper');
  });
  const body=part(waist,'Torso',[0,5,0],b=>{
    // Rebuild the profile from pelvis to raised scapula and down to the neck.
    // Stacked broad voxel bands, preserving thickness in every cross-section.
    b(-6,6,0,5,-5,5,(x,y,z)=>z>2?'bone':'edge');
    b(-7,7,4,9,-8,5,(x,y,z)=>z<0?'shadow':'bone');
    b(-8,8,8,13,-11,5,(x,y,z)=>z<0?'edge':'bone');
    b(-10,10,12,17,-13,3,(x,y,z)=>z<0?'edge':'upper');
    b(-9,9,16,20,-12,2,'upper');
    b(-7,7,19,23,-11,0,'bone');
    b(-5,5,22,25,-10,-2,'white');
    b(-3,3,24,26,-9,-4,'white');
    // Paired broad scapulae retain a lower-value groove along the spine.
    for(const x of [-1,1]){
      const a=x<0?-8:2,bx=x<0?-2:8;
      b(a,bx,13,17,-14,-12,'edge');
      b(a+x*-1,bx+x*-1,17,20,-13,-11,'upper');
    }
    b(-1,1,14,20,-13,-12,'shadow');
    b(-2,2,20,23,-12,-10,'edge');
    // The throat points downhill and forward from the top of the hump.
    b(-5,5,12,18,1,6,'shadow');
    b(-4,4,11,16,5,9,'edge');
    b(-3,3,10,14,8,11,'bone');
    for(const [y,x] of [[2,4],[5,5],[8,6],[11,6]]){
      b(-x,-2,y,y+1,4,6,'upper'); b(2,x,y,y+1,4,6,'upper');
      b(-2,2,y-1,y,4,5,'shadow');
    }
  });
  const head=part(body,'Head',[0,8,11],b=>{
    // Solid rear skull with large side walls leaving the forward gape unfilled.
    b(-6,6,0,13,-6,-1,(x,y,z)=>y<4?'deepest':y>10?'upper':'edge');
    b(-7,7,6,12,-4,4,(x,y,z)=>z>0?'bone':'upper');
    b(-6,6,10,14,-4,4,'upper');b(-5,5,13,15,-4,1,'white');
    b(-4,4,12,14,3,5,'upper');
    b(-8,-5,2,8,-2,5,'bone');b(5,8,2,8,-2,5,'bone');
    b(-7,-5,1,5,2,6,'edge');b(5,7,1,5,2,6,'edge');
    b(-5,5,5,7,-2,-1,'mouth');
    b(-6,6,6,8,3,6,'lip');b(-7,7,8,10,3,6,'veil');
    b(-5,5,10,11,4,6,'crest');
    b(-2,2,10,13,4,5,'edge');
    b(-1,1,9,10,5,6,'ink'); // subtle hidden upper-eye seam
    for(const x of [-5,-3,-1,1,3]){
      b(x,x+1,4+(Math.abs(x)>=3?1:0),7,4,6,'tooth');
    }
    b(-8,-6,7,11,-3,4,'edge');b(6,8,7,11,-3,4,'edge');
    b(-7,-6,10,13,-5,1,'white');b(6,7,10,13,-5,1,'white');
    b(-5,5,9,12,-8,-5,'bone');b(-4,4,10,13,-10,-8,'edge');
    b(-3,3,11,14,-11,-9,'upper');
  });
  head.rotation.x=.19; // Cranial pitch only; waist stays planted vertically.
  const jaw=part(head,'Jaw',[0,2,-1],b=>{
    b(-6,6,-2,0,-2,5,'edge');b(-5,5,-1,0,1,7,'bone');
    b(-6,6,0,1,4,7,'lip');b(-4,4,0,1,1,4,'mouth');
    for(const x of [-5,-3,-1,1,3]){
      b(x,x+1,1,2+(Math.abs(x)<2?1:0),5,7,'toothShadow');
    }
    b(-6,-4,-1,1,2,6,'bone');b(4,6,-1,1,2,6,'bone');
  });
  jaw.rotation.x=.27;
  // The taper grows out of the lumbar BACK (-Z); it never starts below the pelvis.
  const tail=part(waist,'Tail',[0,-1,-3],b=>{
    b(-4,4,-3,3,-5,1,'edge');b(-3,3,-3,3,-8,-4,'bone');
    b(-3,3,-3,-1,-7,-3,'shadow');b(-2,2,2,3,-7,-3,'upper');
  });
  const mid=part(tail,'TailMid',[0,-.8,-7],b=>{
    b(-3,3,-2,3,-4,1,'edge');b(-2,2,-3,2,-8,-3,'upper');
    b(-2,2,-4,0,-9,-6,'shadow');
  });
  mid.rotation.x=-.17;mid.rotation.y=.19;
  const curve=part(mid,'TailCurve',[0,-2.1,-8],b=>{
    b(-2,2,-2,2,-5,1,'edge');b(-1,2,-3,1,-8,-4,'shadow');
  });
  curve.rotation.x=-.19;curve.rotation.y=-.32;
  const tip=part(curve,'TailTip',[0,-2,-7],b=>{
    b(-1,2,-1,2,-5,1,'edge');b(-1,1,-2,0,-7,-4,'deepest');b(0,1,-1,0,-8,-6,'tip');
  });
  tip.rotation.y=.45;tip.rotation.x=.26;
  for(const s of [-1,1]){
    const n=s<0?'R':'L';
    const a=part(body,'UpperArm_'+n,[s*9.2,15,-1],b=>{
      b(-4,4,-4,2,-4,4,(x,y,z)=>z===3?'upper':'bone');
      b(-3,3,-9,-3,-3,3,(x,y,z)=>z===2?'bone':'edge');
      b(-2,2,-10,-8,-2,2,'shadow');b(-3,3,-2,1,-5,-4,'edge');
    });
    a.rotation.z=s*.30;a.rotation.x=-.38;
    const f=part(a,'Forearm_'+n,[0,-9.3,0],b=>{
      b(-3,3,-10,0,-3,3,(x,y,z)=>z===2?'upper':'edge');
      b(-4,4,-8,-4,-3,3,'bone');b(-2,2,-8,-2,3,4,'upper');
      b(-3,3,-10,-8,-2,2,'shadow');
    });f.rotation.x=-.56;
    const hand=part(f,'Hand_'+n,[0,-9.8,0],b=>{
      b(-4,4,-3,1,-3,3,(x,y,z)=>z===2?'upper':'bone');
      b(s<0?3:-6,s<0?6:-3,-4,-1,-1,2,'edge');
    });
    hand.rotation.z=-s*.12;
    for(const [i,x] of [-4,-2,0,2].entries()){
      const digit=part(hand,'Claw'+i+'_'+n,[x,-2,0],b=>{
        const tip=i===0||i===3? -5:-6;
        b(0,1,tip+1,0,-2,2,'bone');b(0,1,tip,tip+2,0,3,'tip');
        b(0,1,tip,tip+1,2,4,'tooth');
      });
      digit.rotation.x=-.16;digit.rotation.z=(i-1.5)*.14;
    }
  }
  return applyCharacterProfile(T,root,{kind:'creature',height:2.85,clearance:.18,chains:[
    ['Hips','Torso','Head','Jaw'],
    ['Hips','Tail','TailMid','TailCurve','TailTip'],
    ...['L','R'].map(side=>['Torso','UpperArm_'+side,'Forearm_'+side,'Hand_'+side,'Claw0_'+side])
  ]});
}
