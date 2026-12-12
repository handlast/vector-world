import { makeKit } from './voxel-kit.mjs';

// Independent chibi interpretation. The katana is a static, sheathed costume prop.
const palette={
  skin:0xe9b99a, shade:0xc08776, blush:0xca8f80, lip:0x9f7069,
  ivory:0xfff4e2, seam:0xaeb5c0, gray:0xd7dbe2, collor:0xbac2cc,
  slate:0x434b5c, hair:0x171427, tuft:0x403753, hairShadow:0x29263d,
  pants:0x1d2635, side:0x303a4b, boot:0x22252e, sole:0x505063,
  eye:0x3a3543, pupil:0x201a29, eyeWhite:0xf6e9d9, darkEye:0xa06767,
  ring:0xe8c583, strap:0x555164, sheath:0x292134, sheathHi:0x4a4157,
  trim:0x807589, blue:0x3b6774, linen:0xc5bec4, iris:0x61637c, glint:0xffe8bf, fringe:0x514966,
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
    // Trim the waist. Stepped wrap panels and the raised collar have distinct silhouettes.
    for(let y=-1;y<19;y++){
      const w=y<2?7:y<9?6:7;
      const d=y<4||y>11?4:3;
      b(-w,w,y,y+1,-3,d,(x,y,z)=>x===-w||x===w-1||z===-3?'gray':y===-1?'linen':'ivory');
      const x=y<9?-3:-3+Math.floor((y-9)*.66);
      b(x,x+1,y,y+1,d-1,d,'seam');
      if(y===4||y===9||y===14)b(x,x+1,y,y+1,d,d+1,'ring');
      if(y>1&&y<8)b(3,4,y,y+1,d-1,d,'gray');
      if(y===3||y===4)b(4,6,y,y+1,d-1,d,'linen');
    }
    b(-8,8,16,18,-3,3,'gray'); b(-5,5,18,20,-4,4,'linen');
    b(-4,4,19,21,-3,3,'slate');b(-3,3,20,22,-2,2,'shade');
    b(-5,-1,18,21,2,5,'ivory'); b(1,5,18,20,2,5,'gray');
    b(-4,2,17,19,4,5,'ivory'); b(0,1,18,19,5,6,'ring');
    b(3,5,13,15,4,5,'blue');b(3,4,14,15,5,6,'glint');
    for(let y=0;y<18;y++){const x=Math.floor(y*.63)-5;b(x,x+2,y,y+1,-4,-3,'strap');}
  });
  // Half-step head grid: preserve the six-head bind profile and the old pivot.
  const faceKit=makeKit(palette,1.8/76);
  const head=faceKit.part(core,'Head',[0,42,0],b=>{
    b(-5,5,0,2,-4,7,'shade');
    b(-7,7,1,4,-6,8,'skin');b(-8,8,3,15,-7,8,(x,y,z)=>x===-8||z<1?'shade':'skin');
    b(-7,7,14,18,-6,7,'shade');
    for(const s of [-1,1]){
     const side=(x0,x1,...rest)=>b(...(s<0?[-x1,-x0]:[x0,x1]),...rest);
     side(8,10,6,11,-2,3,'skin');side(8,10,7,9,1,3,'blush');
     side(2,7,7,9,7,8,'eyeWhite');side(3,5,7,9,7,8,'iris');side(3,5,8,9,7,8,'pupil');
     side(2,7,9,10,7,8,'eye');side(6,7,8,9,7,8,'eye');
     side(3,6,6,7,7,8,'darkEye');side(2,5,11,12,7,8,'hairShadow');side(5,7,12,13,7,8,'hairShadow');
    }
    b(-1,1,5,7,8,9,'skin');b(-2,2,3,4,7,8,'lip');
    // Navy-violet, offset locks; accent only the ridges, not the entire fringe.
    b(-9,9,11,19,-9,3,'hair');b(-8,8,16,21,-8,7,'hairShadow');
    b(-6,6,19,23,-6,5,'hair');b(-4,3,22,24,-3,4,'hairShadow');
    b(-8,8,5,13,-9,-5,'hairShadow');b(-6,6,3,7,-8,-5,'hair');
    for(const s of [-1,1]){
     const side=(x0,x1,...rest)=>b(...(s<0?[-x1,-x0]:[x0,x1]),...rest);
     side(7,10,10,17,-6,5,'hairShadow');side(9,11,14,17,-6,1,'hair');
     side(7,9,7,14,4,8,'hair');side(7,8,6,9,6,8,'hairShadow');
     side(8,10,6,13,-7,-3,'hair');side(5,7,3,9,-9,-6,'hairShadow');
    }
    for(const [x,y,w,len,dx,c] of [[-6,19,4,8,-1,'hair'],[-4,21,5,11,-1,'hairShadow'],[-1,22,4,13,-1,'hair'],[1,21,4,7,1,'tuft'],[3,20,4,8,1,'hair'],[5,19,4,9,1,'hairShadow']]){
     for(let i=0;i<len;i++){
      const l=x+dx*Math.floor(i*.35), r=Math.max(1,w-Math.max(0,i-len+4));
      const z=7+Math.min(3,Math.floor(i/3));
      b(l,l+r,y-i,y-i+1,2,z,c);
      if(i>1&&i<5)b(l,l+1,y-i,y-i+1,z-1,z,'fringe');
     }
    }
    b(-9,-5,19,21,-6,1,'hair');b(-7,-3,21,22,-5,2,'tuft');
    b(-11,-7,17,19,-5,2,'tuft');b(-10,-8,12,15,4,6,'tuft');
    b(6,10,18,19,-4,4,'tuft');b(7,11,9,11,-9,-6,'hair');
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
      b(-2,2,-4-arm,1,-2-(sixHeads?1:0),2,(x,y,z)=>z===1?'ivory':'gray'); b(-2,2,-4-arm,-3-arm,-2,-1,'seam');b(-2,2,-6,0,1,3,'ivory');b(-2,2,-7,-6,1,3,'gray');b(-2,2,-10,-9,1,2,'linen');
    });
    a.rotation.z=s*.105;
    const f=part(a,'Forearm_'+n,[0,-3.95-arm,0],b=>{
      b(-2,2,-5-arm,0,-2-(sixHeads?1:0),2,(x,y,z)=>y===-5-arm?'seam':z===1?'ivory':'gray');
      b(-2,2,-4,-3,1,2,'gray');b(-2,2,-9,-5,-3,3,'ivory');b(-2,2,-10,-9,-3,3,'linen');b(-2,2,-11,-10,-2,2,'slate');
    });
    f.rotation.x=-.12;
    part(f,'Hand_'+n,[0,-4.8-arm,0],b=>{
      b(-1,2,-3,0,-1,2,(x,y,z)=>y===-3?'shade':'skin');
      b(s<0?2:-2,s<0?3:-1,-2,-1,0,2,'skin');
      if(s>0) b(-1,0,-2,-1,2,3,'ring');
    });
    const l=part(hips,'Thigh_'+n,[s*(2.65+frame*.35),0,0],b=>{b(-3,3,-16,0,-3,3,(x,y,z)=>x===-3||z===-3?'side':'pants');b(-2,2,-18,-15,-2,2,'pants');b(-2,2,-16,-14,2,3,'side');b(0,1,-12,-3,2,3,'side')});
    const k=part(l,'Shin_'+n,[0,-4.75-leg,0],b=>{
      b(-2,2,-4-leg,0,-2,2,'pants'); b(-2,2,-4-leg,-3-leg,0,2,'side');b(-3,3,-10,-2,-2,2,'pants');b(-3,3,-5,-4,1,2,'side');b(-2,2,-16,-14,1,2,'slate');
    });
    part(k,'Foot_'+n,[0,-4.25-leg,0],b=>{
      b(-2,2,-2,0,-2,sixHeads?5:4,'boot');b(-2,2,-2,-1,-2,sixHeads?5:4,'sole');b(-2,2,-1,0,2,sixHeads?5:4,'side');b(-2,2,0,1,1,4,'boot');b(-2,2,-2,-1,4,5,'linen');
    });
  }
  return root;
}
