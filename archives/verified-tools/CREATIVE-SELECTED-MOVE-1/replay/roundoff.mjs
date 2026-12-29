import {pathToFileURL} from 'node:url';
const {ManualPartTransactionPort}=await import(pathToFileURL(process.cwd()+'/research/vw_636/manualPartTransaction.mjs'));
const {tiltExistingPart}=await import(pathToFileURL(process.cwd()+'/tools/creative_corner/manual_tilt.mjs'));
for(const deg of [15,30,40]){
 const b=new ManualPartTransactionPort('corner');
 const id='corner/1';
 b.create({id,origin:[0,0],widthM:1.8,height:1.8,depthM:.2,yawRad:0,baseY:.18,role:'wood',color:0xb58c58});
 b.previewControlledEdit(id,{op:'tilt',transform:p=>tiltExistingPart(p,deg*Math.PI/180)}).commit();
 const src=b.get(id).part.meta,t=b.previewMove(id,{dxM:.375,dzM:-.25}),draft=t.part.meta;
 console.log(deg,src.widthM,src.height,draft.widthM,draft.height);
 t.cancel();
}
