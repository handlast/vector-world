import {makeKit} from './voxel-kit.js';
import {applyCharacterProfile} from './character-profile.js';

// Manga silhouette study; independently built geometry, no copied panel art.
// Ref: Jujutsu Kaisen vol. 26 ch. 233–234 publisher pages and public panel excerpt.
// Crown horns, layered pale feather mantle, concentric protruding eyes,
// pointed central face plate, exposed flank stripes and articulated serpent.
export default function build() {
  const {T,part}=makeKit({
    bone:0xc8ccd1,ivory:0xe7ebe7,skin:0xb9c4cb,shade:0x83949f,crease:0x647785,
    mane:0x242034,maneLight:0x3b334a,maneTip:0x56526a,ink:0x151a23,mask:0x2e3946,
    amber:0xe5a75f,eye:0xffd284,teeth:0xf1efcf,inner:0x865969,claw:0x343e4b,
    irisLight:0xe5d1af,irisShadow:0x77655e,feather:0xd0d5d4,featherTip:0xe2e8e4,hide:0xa9b5ba,
    scales:0x504563,scaleLight:0x8a7892,under:0xccbbc2
  });
  const root=new T.Group();root.name='Agito_Manga_Voxel';
  const hips=part(root,'Hips',[0,14,0],b=>{
    b(-6,6,-2,4,-4,4,'shade');b(-5,5,-1,4,-4,4,'skin');
    b(-6,-3,-1,3,3,5,'bone');b(3,6,-1,3,3,5,'bone');
    b(-2,2,-1,3,4,5,'crease');
  });
  const torso=part(hips,'Torso',[0,3,0],b=>{
    // Tall, pinched waist under a feathered yoke; organic stepped outline.
    for(let y=0;y<17;y++){
      const w=y<4?4:y<8?5:y<11?6:y<14?7:y<16?8:6;
      b(-w,w,y,y+1,-4,y<6?3:4,(x,yy,z)=>{
        const outer=Math.abs(x+.5)>w-2.1;
        if (outer && y>=4 && y<=12 && ((y+Math.floor(Math.abs(x+.5)))%5 <2)) return 'ink';
        return z>=2?'bone':z<-2?'shade':'hide';
      });
    }
    b(-3,3,15,20,-3,3,'shade');
    b(-6,6,13,16,3,5,'feather');
    // Collar feathers are angular tapered tufts rather than plates.
    for(let k=-3;k<=3;k++){
      const x=k*2, h=Math.abs(k)>1?12:11;
      b(x,x+2,h+1,15,4,6,k%2?'bone':'feather');
      b(x,x+1,h,h+2,5,6,'featherTip');
    }
    for (const sign of [-1,1]){
      const q=(a,c,y0,y1,z0,z1,p)=>b(sign>0?a:-c,sign>0?c:-a,y0,y1,z0,z1,p);
      q(5,9,13,16,-6,-3,'bone');q(7,10,12,15,-5,-4,'featherTip');
      q(3,7,12,16,-7,-4,'feather');q(3,5,10,13,-8,-5,'bone');
      q(1,4,9,12,-7,-5,'featherTip');
    }
  });
  const head=part(torso,'Head',[0,17,1],b=>{
    b(-4,4,1,10,-4,3,'bone');
    b(-5,5,3,8,-3,4,'bone');b(-5,5,7,10,-2,4,'feather');
    b(-4,4,9,11,-3,3,'ivory');b(-3,3,10,12,-3,2,'featherTip');
    // Blade-like central mask projects to a small pointed ridge above the gap.
    b(-3,3,6,9,4,5,'ivory');b(-2,2,4,7,4,6,'featherTip');
    b(-1,1,4,6,6,8,'bone');
    b(-3,3,1,4,4,5,'mask');b(-2,2,1,3,5,6,'ink');
    b(-4,-3,2,5,3,5,'bone');b(3,4,2,5,3,5,'bone');
    for(const s of [-1,1]){
      const q=(a,c,y0,y1,z0,z1,p)=>b(s>0?a:-c,s>0?c:-a,y0,y1,z0,z1,p);
      // Eyes protrude as stepped rings with a small dark centre.
      q(2,6,5,9,3,5,'irisShadow');q(2,6,5,9,5,6,'irisLight');
      q(3,5,5,9,6,7,'ivory');q(2,6,6,8,6,7,'ivory');
      q(3,5,6,8,7,8,'irisShadow');q(3,4,6,8,8,9,'ink');
      q(3,4,7,8,9,10,'eye');
      // Radiating pale mane around cheek and rear, not animal ears.
      q(4,7,2,9,-4,2,'feather');q(6,9,4,7,-3,-1,'featherTip');
      q(5,8,7,9,-5,-2,'ivory');q(6,8,2,5,-4,0,'bone');
      q(4,6,0,3,-5,0,'featherTip');q(3,5,7,10,-6,-3,'feather');
    }
    b(-3,3,2,10,-6,-4,'feather');b(-2,2,2,8,-7,-6,'mane');
    b(-2,-1,3,4,4,6,'teeth');b(1,2,3,4,4,6,'teeth');
  });head.rotation.x=.16;
  const jawHead=part(head,'Jaw',[0,2,2],b=>{
    b(-3,3,-2,0,-1,4,'bone');b(-2,2,-3,-1,1,4,'shade');
    b(-2,2,-1,0,2,4,'ivory');b(-2,2,-1,0,1,2,'inner');
    b(-2,-1,0,1,3,4,'teeth');b(1,2,0,1,3,4,'teeth');
  });jawHead.rotation.x=.10;
  for(const s of [-1,1]){
    const side=s>0?'L':'R';
    const crown=part(head,'Horn_'+side,[s*3.7,9,-2],b=>{
      const q=(a,c,y0,y1,z0,z1,p)=>b(s>0?a:-c,s>0?c:-a,y0,y1,z0,z1,p);
      q(-1,2,-1,3,-2,2,'mane');q(0,4,1,4,-3,1,'maneLight');
      q(2,6,2,5,-4,0,'mane');q(4,7,4,7,-5,-1,'mane');
      q(5,8,6,9,-6,-2,'maneLight');q(6,8,8,11,-7,-4,'ink');
      q(6,7,10,12,-8,-6,'ink');
      // A rear tine breaks the crown silhouette without becoming an upright ear.
      q(3,5,3,6,-7,-3,'mane');q(4,6,5,7,-9,-6,'ink');
      q(5,6,6,8,-10,-8,'maneLight');
    });crown.rotation.z=-s*.13;
    const a=part(torso,'UpperArm_'+side,[s*7,13,0],b=>{
      for(let y=-8;y<3;y++){
        const w=y>=-2?4:y>=-5?3:2;
        b(-w,w,y,y+1,-3,3,y>=0?'feather':'bone');
      }
      b(-3,3,-2,0,2,4,'feather');b(-4,-2,-3,0,-4,0,'featherTip');
      b(2,4,-4,-1,-4,0,'featherTip');b(-2,2,-7,-5,2,3,'hide');
    });
    a.rotation.z=s*.31;
    const f=part(a,'Forearm_'+side,[0,-7.25,.2],b=>{
      for(let y=-10;y<1;y++){
        const w=y>-2?4:y>-6?3:2;
        b(-w,w,y,y+1,-3,3,(x,yy,z)=>z===2&&((x+y)%7===0)?'shade':'bone');
      }
      b(-3,3,-4,-1,2,4,'feather');
      b(-4,-2,-2,1,-4,0,'featherTip');b(2,4,-3,0,-4,0,'feather');
      b(-2,2,-10,-8,-2,2,'hide');
    });
    f.rotation.x=-.48;f.rotation.z=-s*.14;
    part(f,'Hand_'+side,[0,-9.65,.35],b=>{
      b(-4,4,-4,1,-3,2,'skin');b(-3,3,-3,-1,2,4,'bone');
      for(const x of [-4,-2,0,2]) {b(x,x+1,-5,-3,-1,3,'bone');b(x,x+1,-6,-5,0,3,'claw');b(x,x+1,-7,-6,1,2,'ink');}
      b(s<0?2:-4,s<0?4:-2,-3,-1,0,2,'bone');
    });
    const t=part(hips,'Thigh_'+side,[s*3.7,.1,0],b=>{
      b(-3,3,-6,1,-3,3,'skin');b(-4,4,-4,0,-2,3,'bone');
      b(-2,2,-5,-1,3,4,'ivory');
    });
    const sh=part(t,'Shin_'+side,[0,-5.6,0],b=>{
      b(-2,2,-7,1,-2,2,'shade');b(-2,2,-4,0,2,3,'bone');b(-2,2,-7,-5,1,3,'skin');
    });
    part(sh,'Foot_'+side,[0,-6.5,0],b=>{
      b(-3,3,-2,1,-2,4,'bone');
      for(const x of [-2,0,2])b(x,x+1,-2,0,4,5,'claw');
    });
  }
  const tail0=part(hips,'Tail_01',[0,1,-3.8],b=>{
    b(-2,2,-2,2,-6,1,'scales');b(-2,2,-1,2,-6,-4,'scaleLight');
  });tail0.rotation.x=.15;tail0.rotation.y=.12;
  const tail1=part(tail0,'Tail_02',[0,0,-5.2],b=>{
    b(-2,2,-2,2,-7,1,'scales');b(-1,1,-1,2,-7,-2,'scaleLight');b(-1,1,-2,-1,-7,1,'under');
  });tail1.rotation.y=.19;tail1.rotation.x=.34;
  const tail2=part(tail1,'Tail_03',[0,0,-6.2],b=>{
    b(-2,2,-2,2,-8,1,'scales');b(-1,1,1,2,-8,0,'scaleLight');b(-1,1,-2,-1,-8,1,'under');
  });tail2.rotation.y=.23;tail2.rotation.x=.41;
  const tail3=part(tail2,'Tail_04',[0,0,-7.2],b=>{
    b(-2,2,-2,2,-8,1,'scales');b(-1,1,1,2,-8,1,'scaleLight');b(-1,1,-2,-1,-8,1,'under');
  });tail3.rotation.y=.24;tail3.rotation.x=.53;
  const end=part(tail3,'TailHead',[0,0,-7.5],b=>{
    b(-3,4,-2,3,-5,1,'scales');b(-3,4,0,4,-7,-2,'bone');
    b(-2,3,1,3,-11,-6,'ivory');b(-2,3,0,1,-10,-6,'mask');
    b(-2,3,2,4,-5,-1,'scaleLight');b(-1,2,4,5,-5,-2,'scaleLight');
    for (const x of [-3,3]) {
      b(x,x+1,1,3,-8,-5,'ink');b(x,x+1,2,3,-8,-7,'eye');
    }
    for (const x of [-2,1]) b(x,x+1,-1,1,-10,-9,'teeth');
  });end.rotation.x=-.93;end.rotation.y=-.13;
  const jaw=part(end,'TailJaw',[0,-1,-4.5],b=>{
    b(-2,3,-2,0,-6,0,'shade');b(-2,3,-1,0,-6,-1,'under');
    b(-2,3,0,1,-4,0,'mask');
  });jaw.rotation.x=-.18;
  return applyCharacterProfile(T,root,{
    kind:'creature',height:2.46,chains:[
      ['Hips','Tail_01','Tail_02','Tail_03','Tail_04','TailHead','TailJaw'],
      ['Torso','Head','Horn_L'],['Torso','Head','Horn_R'],['Head','Jaw'],
      ['Torso','UpperArm_L','Forearm_L','Hand_L'],
      ['Torso','UpperArm_R','Forearm_R','Hand_R']
    ]
  });
}
