import {makeKit} from './voxel-kit.js';
import buildYuta from './yuta.js';
import {applyCharacterProfile} from './character-profile.js';
export default function build(){
 return applyCharacterProfile(makeKit({}).T,buildYuta({sixHeads:true}),{
   kind:'humanoid',height:1.80,targetHeads:6
 });
}
