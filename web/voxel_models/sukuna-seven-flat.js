import {makeKit} from './voxel-kit.js';
import {applyCharacterProfile} from './character-profile.js';
import {buildAdultBody} from './gojo-seven-flat.js';

const ink={
 skin:0xd79983,skinH:0xebae94,skinS:0xaf6c5e,
 ink:0x362332,mark:0x452530,eye:0xf5dfc8,red:0xb3363f,mouth:0x653741,
 rose:0xc87574,light:0xe9958b,deep:0x975267,top:0xf3a398,
 navy:0xccc0ae,cloth:0xe6d8c3,fold:0xf4e4ca,shade:0xb4a18f,seam:0xf9ead5,
 pant:0x3d3445,panel:0x49394b,belt:0x7c3543,beltH:0xa94d54,
 shoe:0x2b2332,sole:0x493044
};

export default function build(){
 const {T,part}=makeKit(ink);
 const root=new T.Group();root.name='Sukuna_SevenHead_Flat_Voxel';
 const chest=buildAdultBody(root,part,'sukuna');
 part(chest,'Head',[0,22,0],b=>{
    b(-4,4,0,2,-3,4,'skinS');
    b(-5,5,2,9,-4,4,(x,y,z)=>z>=3?'skin':'skinS');
    b(-4,4,2,5,4,5,'skin');b(-6,-5,4,7,-1,2,'skinS');b(5,6,4,7,-1,2,'skin');
    b(-4,-1,5,6,4,5,'eye');b(1,4,5,6,4,5,'eye');
    b(-3,-2,5,6,4,5,'red');b(2,3,5,6,4,5,'red');
    b(-4,-1,6,7,4,5,'ink');b(1,4,6,7,4,5,'ink');b(-2,-1,5,6,4,5,'ink');b(1,2,5,6,4,5,'ink');
    b(-4,-3,2,5,4,5,'mark');b(3,4,2,5,4,5,'mark');
    b(-5,-4,3,5,3,4,'mark');b(4,5,3,5,3,4,'mark');
    b(-2,2,2,3,4,5,'mouth');b(0,1,4,5,5,6,'skinH');
    b(0,1,7,9,4,5,'mark');b(-1,2,8,9,4,5,'mark');
    b(-5,5,8,10,-4,3,'rose');b(-5,5,6,9,-5,-2,'deep');
    b(-5,5,9,11,-4,3,'rose');b(-6,-4,8,10,-3,3,'deep');b(4,6,8,10,-3,3,'deep');
    b(-5,-2,9,11,2,4,'light');b(-4,-2,10,12,1,3,'top');b(-2,1,9,12,-1,2,'light');
    b(0,2,10,12,-3,0,'top');b(2,4,10,12,-3,1,'light');b(3,6,9,11,-3,1,'rose');
    b(4,5,9,11,1,4,'light');b(-5,4,7,9,-6,-4,'deep');b(-4,3,9,11,-6,-4,'rose');
 });
 return applyCharacterProfile(T,root,{kind:'humanoid',height:1.87,targetHeads:7});
}
