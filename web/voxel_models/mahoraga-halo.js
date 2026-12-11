import {makeKit} from './voxel-kit.js';
import {applyCharacterProfile} from './character-profile.js';

// Independently authored appearance. Local +Z faces forward; named rigid pieces
// let the halo rotate without altering the head or a future combat collider.
export default function build() {
  const {T,part}=makeKit({
    ivory:0xdce6de,white:0xf3f5e8,bone:0xc1d0c7,shade:0x93aaa5,dark:0x627c7b,
    ink:0x171d24,teeth:0xf6efe0,gum:0x613b48,navy:0x222a3b,fold:0x364256,
    foldHi:0x506075,belt:0xd4cfb1,beltDark:0x999478,
    bronze:0x876536,gold:0xcd9d51,bright:0xecc981,ox:0x5b442c,
    cloth:0xd9d6bc,clothDark:0x8f9d95
  });
  const root=new T.Group();root.name='Mahoraga_Horizontal_Halo_Voxel';
  const hips=part(root,'Hips',[0,17,0],b=>{
    b(-7,7,-2,4,-4,4,'navy'); b(-8,8,2,5,-4,4,'fold');
    b(-8,8,3,6,-5,5,(x,y,z)=>y===3?'beltDark':'belt');
    // Pixel knots and trailing ends are part of the cloth, not torso armor.
    b(-6,-1,3,6,5,7,'beltDark');b(-5,-2,4,7,6,8,'belt');
    b(-5,-3,-2,4,5,6,'belt');b(-2,0,0,4,5,6,'beltDark');
  });
  const torso=part(hips,'Torso',[0,5,0],b=>{
    // V silhouette: deep lat shelf and clavicles, deeply inset waist,
    // raised pec pads with a one-cell sternum gap, and paired obliques.
    b(-5,5,0,5,-4,4,'shade');b(-6,6,3,8,-5,5,'bone');
    b(-8,8,6,11,-6,5,'ivory');b(-11,11,9,15,-6,5,'ivory');
    b(-12,12,12,16,-5,5,'ivory');b(-9,9,15,17,-5,4,'bone');
    b(-6,6,16,18,-4,4,'shade');b(-4,4,17,20,-3,3,'bone');
    for(const side of [-1,1]){
      const m=(a,c,y0,y1,z0,z1,p)=>b(side>0?a:-c,side>0?c:-a,y0,y1,z0,z1,p);
      m(1,9,10,14,5,7,'ivory');m(2,8,11,14,7,8,'white');
      m(1,9,9,10,5,6,'shade');m(2,10,14,15,5,6,'bone');
      m(1,4,4,6,4,5,'ivory');m(1,4,6,8,5,6,'ivory');
      m(1,5,8,9,5,6,'bone');
      m(4,8,5,9,-6,-5,'shade');m(4,10,8,14,-7,-6,'ivory');m(3,8,11,15,-8,-7,'bone');
      m(3,8,14,16,-6,-5,'shade');
    }
    b(-1,1,9,14,5,6,'shade');b(-1,1,6,16,-7,-6,'dark');
  });
  const head=part(torso,'Head',[0,18.4,1],b=>{
    // Deep cranial bulb, no human eyes. The curved rear tapers in separate bones.
    b(-4,4,0,2,-4,4,'bone');b(-5,5,2,5,-5,5,'ivory');
    b(-6,6,4,11,-6,4,'ivory');b(-5,5,10,13,-6,4,'white');
    b(-4,4,12,14,-5,2,'white');b(-3,3,6,12,-8,-6,'bone');
    b(-4,4,6,10,4,5,'bone');b(-5,5,1,3,4,6,'ivory');
    b(-4,4,3,5,4,6,'ink');b(-4,4,2,3,5,6,'gum');
    for(const x of [-3,-1,1,3])b(x,x+1,4,5,6,7,'teeth');
    for(const x of [-2,0,2])b(x,x+1,3,4,6,7,'teeth');
  });
  // Scale only the head branch; its cranial tail and independently bound fins follow.
  head.scale.setScalar(.8);
  const cranial=part(head,'CranialTail',[0,9,-6],b=>{
    b(-4,4,-3,3,-4,1,'bone');b(-3,3,-4,2,-7,-3,'ivory');
    b(-2,2,-5,0,-10,-6,'bone');b(-2,2,-1,2,-5,-2,'white');
  });
  const mid=part(cranial,'CranialTailMid',[0,-3,-9],b=>{
    b(-2,2,-2,2,-4,1,'bone');b(-2,2,-3,1,-6,-3,'ivory');b(-1,1,-4,0,-8,-5,'bone');
  });
  part(mid,'CranialTailTip',[0,-3,-7],b=>{
    b(-1,1,-2,1,-4,1,'bone');b(-1,1,-3,-1,-6,-3,'shade');b(-1,0,-3,-2,-7,-5,'ivory');
  });
  for(const s of [-1,1]){
    const side=s>0?'L':'R';
    // Two clearly swept head-wing layers per side. Each can articulate
    // separately and both read from three-quarter and side angles.
    const upper=part(head,'HeadWingUpper_'+side,[s*4.9,8,1],b=>{
      const fin=(a,c,y0,y1,z0,z1,p)=>b(s>0?a:-c,s>0?c:-a,y0,y1,z0,z1,p);
      fin(0,4,-1,2,0,3,'bone');fin(2,7,0,4,-1,2,'ivory');
      fin(4,9,1,5,-3,0,'white');fin(6,11,3,6,-5,-2,'ivory');
      fin(9,12,4,7,-8,-4,'white');fin(11,13,6,8,-10,-6,'white');
      fin(5,8,0,2,-3,0,'shade');fin(9,11,3,5,-7,-4,'bone');
    });
    part(head,'HeadWingLower_'+side,[s*5.0,5.1,1.8],b=>{
      const fin=(a,c,y0,y1,z0,z1,p)=>b(s>0?a:-c,s>0?c:-a,y0,y1,z0,z1,p);
      fin(0,4,-2,0,0,3,'bone');fin(2,7,-2,1,-1,2,'ivory');
      fin(4,9,-1,1,-3,0,'white');fin(7,10,-1,1,-5,-2,'bone');
      fin(9,11,0,2,-7,-4,'ivory');
    });
    const arm=part(torso,'UpperArm_'+side,[s*11,13,0],b=>{
      b(-5,5,-6,3,-4,4,'bone');b(-6,6,-2,2,-4,4,'ivory');b(-5,5,-3,1,4,6,'white');
      b(-4,4,-10,-4,-3,3,'bone');b(-3,3,-8,-3,3,5,'ivory');
      b(-2,2,-7,-2,-4,-3,'shade');
    });
    arm.rotation.z=s*.18; 
    const fore=part(arm,'Forearm_'+side,[0,-8.9,0],b=>{
      b(-3,3,-8,1,-3,3,'bone');b(-5,5,-5,0,-4,4,'ivory');b(-4,4,-5,-1,4,5,'white');
      b(-3,3,-7,-5,-3,3,'shade');b(-3,3,-7,-6,3,4,'white');
      if(s<0){ b(-4,4,-8,-5,-4,4,'cloth');b(-4,4,-7,-6,4,5,'clothDark'); }
    });
    fore.rotation.x=-.20;
    part(fore,'Hand_'+side,[0,-7.5,.4],b=>{
      b(-3,3,-4,1,-2,3,'ivory');b(-3,3,-5,-3,-2,2,'bone');
      for(const x of [-2,0,2]) b(x,x+1,-5,-3,2,3,'white');
      b(s>0?-4:3,s>0?-3:4,-3,0,1,3,'bone');
    });
    const leg=part(hips,'Thigh_'+side,[s*5,0,0],b=>{
      b(-5,5,-8,1,-5,5,'navy');b(-4,4,-9,-7,-4,4,'navy');b(-4,4,-7,-2,4,6,'fold');
      b(-4,4,-8,-2,3,4,(x,y)=>Math.abs(x)<=1?'fold':'navy');
      b(-4,4,-2,0,2,4,'fold');
    });
    const shin=part(leg,'Shin_'+side,[0,-8,0],b=>{
      b(-4,4,-6,1,-3,3,'navy');b(-3,3,-6,-2,2,4,'fold');
      b(-3,3,-6,-5,-3,4,'foldHi');
    });
    part(shin,'Foot_'+side,[0,-6,.2],b=>{
      b(-3,3,-3,0,-3,5,'ink');b(-3,3,-2,1,-2,4,'shade');b(-2,2,-1,1,1,4,'bone');
    });
  }
  const wheel=part(torso,'AdaptationWheel',[0,34.35,.5],b=>{
    // XZ annulus, independently rotates about the vertical Y joint.
    // Top/bottom color layers and stepped eight-spoke radial handles.
    const pixel=(x,z,y0,y1,p)=>b(x,x+1,y0,y1,z,z+1,p);
    for(let z=-11;z<=10;z++)for(let x=-11;x<=10;x++){
      const d=Math.hypot(x+.5,z+.5);
      if(d>=8.1&&d<=10.55){
        pixel(x,z,-1,0,'bronze');pixel(x,z,0,1,d<9.6?'bright':'gold');
      }
    }
    for(let k=0;k<8;k++){
      const a=k*Math.PI/4,ux=Math.cos(a),uz=Math.sin(a);
      for(let z=-13;z<=12;z++)for(let x=-13;x<=12;x++){
        const cx=x+.5,cz=z+.5,d=cx*ux+cz*uz,l=Math.abs(-cx*uz+cz*ux);
        if(d>=1.4&&d<=11.7&&l<.75){
          pixel(x,z,-1,0,'bronze');pixel(x,z,0,1,'gold');
        }
        if(d>=10.3&&d<=12.65&&l<1.4){
          pixel(x,z,-1,1,'gold');
          if(d>=11.05&&d<=12.2&&l<.76)pixel(x,z,1,2,'bright');
        }
      }
    }
    b(-2,2,-1,1,-2,2,'bronze');b(-2,2,1,2,-2,2,'gold');
    b(-1,1,2,3,-1,1,'bright');
  });
  return applyCharacterProfile(T,root,{kind:'creature',height:3.8,heightExclusions:['AdaptationWheel'],chains:[
    ['Torso','Head','CranialTail','CranialTailMid','CranialTailTip'],
    ['Head','HeadWingUpper_L'],['Head','HeadWingUpper_R'],
    ['Head','HeadWingLower_L'],['Head','HeadWingLower_R'],
    ['Torso','AdaptationWheel'],['Torso','UpperArm_L','Forearm_L','Hand_L'],
    ['Hips','Thigh_L','Shin_L','Foot_L']
  ]});
}
