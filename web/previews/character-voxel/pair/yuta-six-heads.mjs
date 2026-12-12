import {makeKit} from './voxel-kit.mjs';
import buildYuta from './yuta.mjs';
import {applyCharacterProfile} from './character-profile.mjs';
export default function build(){
 return applyCharacterProfile(makeKit({}).T,buildYuta({sixHeads:true}),{
   kind:'humanoid',height:1.80,targetHeads:6
 });
}
