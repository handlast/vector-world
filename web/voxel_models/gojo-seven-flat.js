import { makeKit } from './voxel-kit.js';
import { applyCharacterProfile } from './character-profile.js';

const gojo={
  skin:0xe8b49d, skinH:0xf6c6b1, skinS:0xb98278,
  black:0x1a1b2a, veil:0x262a3f, veilH:0x454961,
  snow:0xe9effa, frost:0xc9d9f1, white:0xf6f9ff, hairS:0x9badcd,
  navy:0x252b40, cloth:0x323a53, fold:0x404b67, shade:0x24283d, seam:0x49526b,
  pant:0x262d43, panel:0x2b354e, sole:0x45506b, shoe:0x181f31,
};

// Build actual integer voxel envelopes; the profile only applies uniform stature fitting.
export function buildAdultBody(root, part, style){
  const isSukuna=style==='sukuna';
  const adultWidth=isSukuna ? .70 : 0;
  const hips=part(root,'Hips',[0,42,0],b=>{
    b(-9,9,0,6,-5,5,(x,y,z)=>z===4?'pant':'panel');
    b(-9,9,5,9,-5,5,'pant');
    b(-9,9,7,10,-6,6,isSukuna?'belt':'shade');
    b(-9,9,8,9,5,6,isSukuna?'beltH':'seam');
    if(isSukuna){b(-2,3,6,9,6,7,'beltH');b(1,3,3,7,5,6,'belt');}
  });
  const chest=part(hips,'Torso',[0,8,0],b=>{
    b(-8,8,-1,5,-5,5,'navy');
    b(-8,8,4,9,-6,5,'cloth');
    b(-9,9,8,17,-6,5,(x,y,z)=>x< -7||x>6?'shade':'cloth');
    b(isSukuna ? -11 : -10,isSukuna ? 11 : 10,13,18,-6,5,'navy');
    b(-9,9,16,19,-5,5,'cloth');
    b(-7,7,18,20,-5,5,'navy');
    // Keep the chest a continuous garment panel. All visible accents below
    // the neckline recolor the front surface instead of adding thickness.
    b(-8,8,5,17,4,5,'cloth');
    b(-9,-7,10,15,4,5,'shade');b(7,9,10,15,4,5,'shade');
    if(!isSukuna){
      b(-1,0,4,17,4,5,'navy');
      b(0,1,7,17,4,5,'shade');
      b(-7,-5,8,9,4,5,'navy');b(5,7,7,8,4,5,'navy');
    }
    b(-9,-4,10,17,-7,-6,'cloth');b(4,9,10,17,-7,-6,'cloth');
    b(-6,6,16,18,-7,-6,'fold');
    b(-3,3,19,22,-4,4,isSukuna?'skin':'shade');
    if(isSukuna){
      // The robe crosses diagonally on one flat fabric layer.
      b(-2,3,17,20,4,5,'skin');b(-1,1,16,18,4,5,'skinS');
      for(let y=4;y<=18;y++){
        const x=Math.floor((y-4)*.58)-5;
        b(x,x+1,y,y+1,4,5,y>10?'navy':'shade');
        if(y>7)b(x-1,x,y,y+1,4,5,'fold');
      }
    }else{
      b(-3,3,19,21,4,5,'navy');b(-3,3,21,22,3,4,'fold');
      b(-1,1,19,21,5,6,'seam');
    }
  });

  for(const s of [-1,1]){
    const side=s<0?'R':'L';
    const a=part(chest,'UpperArm_'+side,[s*(9.90+adultWidth),15,0],b=>{
      b(-3,3,-9,-1,-4,4,'navy');
      b(-4,4,-6,2,-4,4,(x,y,z)=>y===1?'cloth':z>1?'fold':'cloth');
      b(-3,3,-12,-6,-4,4,(x,y,z)=>z===3?'cloth':'navy');
      b(-3,3,-14,-11,-3,3,'navy');
      if(isSukuna)b(-3,3,-13,-12,3,4,'shade');
    });
    a.rotation.z=s*.047;
    const fore=part(a,'Forearm_'+side,[0,-13.25,0],b=>{
      b(-3,3,-5,1,-4,4,isSukuna?'skin':'cloth');
      b(-3,3,-10,-5,-3,4,isSukuna?'skin':'navy');
      b(-3,3,-13,-9,-3,3,isSukuna?'skinS':'shade');
      b(-3,3,-12,-11,-3,3,isSukuna?'mark':'fold');
      if(isSukuna)b(-3,3,-7,-6,3,4,'mark');else b(-3,3,-6,-4,3,4,'fold');
    });
    fore.rotation.x=-.12;
    part(fore,'Hand_'+side,[0,-12,0],b=>{
      b(-3,3,-5,0,-2,3,(x,y,z)=>y===-5?'skinS':'skin');
      b(-2,2,-6,-5,-2,2,'skinS');
      b(s<0?2:-3,s<0?3:-2,-3,0,0,3,'skinH');
      b(-2,2,-4,-3,2,3,isSukuna?'mark':'skinH');
    });
    const thigh=part(hips,'Thigh_'+side,[s*4.6,0,0],b=>{
      b(-4,4,-13,1,-5,5,(x,y,z)=>z===4?'pant':'panel');
      b(-4,4,-21,-12,-4,4,'pant');
      b(-3,3,-20,-19,3,4,'panel');
    });
    const shin=part(thigh,'Shin_'+side,[0,-20,0],b=>{
      b(-4,4,-9,1,-4,4,'pant');b(-3,3,-17,-8,-4,3,'pant');
      b(-3,3,-17,-16,-3,3,'panel');
    });
    part(shin,'Foot_'+side,[0,-16,0],b=>{
      b(-4,4,-6,-4,-5,9,isSukuna?'belt':'sole');
      b(-4,4,-4,-2,-4,8,'shoe');b(-3,3,-2,0,-4,4,'shoe');
      b(-3,3,-4,-3,6,8,isSukuna?'beltH':'shade');
    });
  }
  return chest;
}

export default function build(){
  const {T,part}=makeKit(gojo);
  const root=new T.Group();root.name='Gojo_SevenHead_Flat_Voxel';
  const chest=buildAdultBody(root,part,'gojo');
  part(chest,'Head',[0,22,0],b=>{
    b(-4,4,0,2,-3,4,'skinS');
    b(-5,5,2,9,-4,4,(x,y,z)=>z>=3?'skin':'skinS');
    b(-4,4,2,5,4,5,'skin');b(-2,2,2,3,4,5,'skinS');
    b(-6,-5,4,7,-1,2,'skinS');b(5,6,4,7,-1,2,'skin');
    b(-5,5,5,8,4,5,(x,y)=>y===7?'veilH':y===5?'black':'veil');
    b(-6,-5,5,8,-3,4,'black');b(5,6,5,8,-3,4,'black');
    b(-5,5,6,8,-5,-4,'veil');
    b(0,1,4,5,5,6,'skinH');b(-1,2,2,3,4,5,'skinS');
    b(-5,5,8,10,-5,4,'snow');b(-5,5,7,9,-5,-1,'frost');
    b(-6,6,8,10,-4,1,'frost');b(-4,4,9,11,-4,3,'snow');
    b(-5,-2,9,11,2,5,'snow');b(-6,-4,9,10,0,4,'frost');
    b(-7,-5,10,11,0,2,'frost');b(-5,-3,10,12,1,4,'white');
    b(-2,1,9,12,-2,3,'white');b(-2,0,8,9,4,5,'frost');b(-2,-1,7,8,4,5,'snow');
    b(1,4,10,12,-3,0,'white');b(3,6,9,11,0,3,'snow');b(5,7,9,10,1,3,'frost');
    b(1,4,8,10,3,5,'frost');b(3,5,7,9,2,4,'snow');b(4,5,6,7,2,4,'hairS');
    b(-5,-3,6,8,-4,-1,'hairS');b(3,5,6,8,-4,-1,'hairS');
    b(-5,4,5,8,-6,-4,'frost');b(-3,4,4,6,-5,-4,'hairS');
    b(-4,4,9,11,-6,-4,'snow');
  });
  return applyCharacterProfile(T,root,{kind:'humanoid',height:1.90,targetHeads:7});
}
