import { makeKit } from './voxel-kit.js';

// Independent chibi interpretation. The katana is a static, sheathed costume prop.
const palette={
  skin:0xe9b99a, shade:0xc08776, blush:0xca8f80, lip:0x9f7069,
  ivory:0xefedf0, seam:0xaeb5c0, gray:0xd7dbe2, collor:0xbac2cc,
  slate:0x434b5c, hair:0x151a25, tuft:0x2e3442, hairShadow:0x222733,
  pants:0x1d2635, side:0x303a4b, boot:0x22252e, sole:0x505063,
  eye:0x3a3543, pupil:0x201a29, eyeWhite:0xf6e9d9, darkEye:0xa06767,
  ring:0xe3c18c, strap:0x555164, sheath:0x292134, sheathHi:0x4a4157,
  grip:0x4a413c, wrap:0xbaae92
};
export default function build({longline=false,sixHeads=false}={}){
  const leg=sixHeads?13:longline?4:0;
  const torso=sixHeads?10:longline?3:0;
  const arm=sixHeads?6:longline?2:0;
  const frame=sixHeads?2:0;
  const {T,part}=makeKit(palette);
  const root=new T.Group(); root.name='Yuta_Voxel';
  const hips=part(root,'Hips',[0,11+2*leg,0],b=>b(-5-frame,5+frame,0,3,-3,3,(x,y,z)=>x===-5||x===4?'side':'pants'));
  const core=part(hips,'Torso',[0,2,0],b=>{
    b(-5-frame,5+frame,-1,9+torso,-3,3,(x,y,z)=>z===2&&x===0?'seam':z===-3?'gray':'ivory');
    b(-6-frame,6+frame,7+torso,9+torso,-3,3,'ivory'); b(-4,4,0,1,2,3,'gray');
    b(-3,3,9+torso,12+torso,-2,3,'gray'); b(-3,-1,10+torso,12+torso,2,3,'ivory'); b(1,3,10+torso,12+torso,2,3,'ivory');
    b(-1,1,9+torso,11+torso,2,3,'collor'); b(-5,-3,5,6,2,4,'gray');
    b(-3,4,3,4,2,3,'gray');
    if(sixHeads){
      b(-6,-5,2,11,2,3,'gray');b(5,6,4,13,2,3,'gray');
      b(-1,0,7,17,2,3,'gray');b(-4,-3,10,14,2,3,'seam');
    }
    for(let y=1;y<9;y++){const x=Math.floor(y/2)-3;b(x,x+1,y,y+1,-4,-3,'strap');}
  });
  part(core,'Head',[0,11+torso,0],b=>{
    b(-4,4,0,1,-2,4,'shade');
    b(-5,5,1,9,-4,4,(x,y,z)=>z===3&&x!==-5&&x!==4?'skin':x<0?'shade':'skin');
    b(-4,4,8,11,-3,4,'skin');
    b(-6,-5,3,6,-1,2,'shade'); b(5,6,3,6,-1,2,'skin');
    for(const x of [-4,2]){
      b(x,x+3,4,5,3,4,'eyeWhite'); b(x+1,x+2,4,5,3,4,'pupil');
      b(x,x+3,5,6,3,4,'eye'); b(x,x+2,3,4,3,4,'darkEye');
    }
    b(-1,1,2,3,3,4,'lip');b(0,1,3,4,4,5,'skin');
    b(-5,6,7,10,-5,4,'hair'); b(-4,5,10,12,-4,3,'hairShadow');
    b(-6,6,6,9,-5,0,'hairShadow'); b(-5,5,4,7,-5,-4,'hair');b(-3,4,3,6,-5,-4,'hairShadow');
    b(-5,-2,7,9,3,5,'tuft'); b(-4,-2,6,8,4,5,'hairShadow');
    b(-2,2,8,11,3,4,'tuft'); b(-1,2,7,9,4,5,'hair');
    b(2,5,7,10,3,5,'hairShadow'); b(3,5,6,8,4,5,'hair');b(4,5,5,7,4,5,'hair');
    b(3,6,9,10,-2,2,'tuft'); b(-5,-2,10,11,0,3,'hairShadow');
  });
  const saya=part(core,'SheathedKatana',[1,4+torso/2,-4],b=>{
    b(-1,1,-10,10,-1,1,'sheath'); b(-1,0,-10,9,-1,0,'sheathHi');
    b(-1,1,-10,-8,-1,1,'strap'); b(-1,1,8,10,-1,1,'sheathHi');
    b(-2,2,10,11,-1,1,'wrap'); b(-1,1,11,16,-1,1,'grip');
    b(-1,1,12,13,-1,1,'wrap'); b(-1,1,14,15,-1,1,'wrap');b(-1,1,15,16,-1,1,'sheathHi');
  });
  saya.rotation.z=-.58;
  for(const s of [-1,1]){
    const n=s<0?'R':'L';
    const a=part(core,'UpperArm_'+n,[s*(5.65+frame),7.8+torso,0],b=>{
      b(-2,2,-4-arm,1,-2-(sixHeads?1:0),2,(x,y,z)=>z===1?'ivory':'gray'); b(-2,2,-4-arm,-3-arm,-2,-1,'seam');
    });
    a.rotation.z=s*(sixHeads?.09:.17);
    const f=part(a,'Forearm_'+n,[0,-3.95-arm,0],b=>{
      b(-2,2,-5-arm,0,-2-(sixHeads?1:0),2,(x,y,z)=>y===-5-arm?'seam':z===1?'ivory':'gray');
      b(-2,2,-4,-3,1,2,'gray');
    });
    f.rotation.x=-.12;
    part(f,'Hand_'+n,[0,-4.8-arm,0],b=>{
      b(-1,2,-3,0,-1,2,(x,y,z)=>y===-3?'shade':'skin');
      b(s<0?2:-2,s<0?3:-1,-2,-1,0,2,'skin');
      if(s>0) b(-1,0,-2,-1,2,3,'ring');
    });
    const l=part(hips,'Thigh_'+n,[s*(2.65+frame*.35),0,0],b=>b(-2,2,-5-leg,0,-2,2,(x,y,z)=>z===1?'pants':'side'));
    const k=part(l,'Shin_'+n,[0,-4.75-leg,0],b=>{
      b(-2,2,-4-leg,0,-2,2,'pants'); b(-2,2,-4-leg,-3-leg,0,2,'side');
    });
    part(k,'Foot_'+n,[0,-4.25-leg,0],b=>{
      b(-2,2,-2,0,-2,sixHeads?5:4,'boot');b(-2,2,-2,-1,-2,sixHeads?5:4,'sole');b(-2,2,-1,0,2,sixHeads?5:4,'side');
    });
  }
  return root;
}
