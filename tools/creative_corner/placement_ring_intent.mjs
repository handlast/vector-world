// Ordinary pointer placement already uses this CSS-pixel threshold.
// The ring arm never writes the board; its caller may commit only a verified
// frozen real valid preview, with the existing authoritative commitPlacement.
import {isFurnitureRecipe} from './furniture_table.mjs';
import {isBookRecipe} from './desk_book.mjs';
export const isHorizontalPlacementRecipe=id=>isFurnitureRecipe(id)||isBookRecipe(id);
export const PLACEMENT_CLICK_PX=4;
export function legalRotationRings(projection,part){
 return isHorizontalPlacementRecipe(part?.meta?.construction)?{...projection,rings:projection.rings.filter(r=>r.axisKind==='yaw_world_y')}:projection;
}
const finitePoint=p=>p&&Number.isFinite(p.x)&&Number.isFinite(p.y);
const near=(a,b)=>finitePoint(a)&&finitePoint(b)&&Math.hypot(a.x-b.x,a.y-b.y)<=PLACEMENT_CLICK_PX;
const supportKey=s=>s&&JSON.stringify([s.kind,s.id,s.childId,s.version,s.generation,s.topY]);
const candidateKey=p=>p&&JSON.stringify([p.spec,p.rawSpec,p.anchor,supportKey(p.support)]);
export function armFurnitureCenterClick({part,axis,pointer,center,event,preview,revision,head,cameraKey}){
 if(!isHorizontalPlacementRecipe(part?.meta?.construction)||axis!=='yaw_world_y'||event.pointerType!=='mouse'||!event.isTrusted||!event.isPrimary||
    event.button!==0||event.buttons!==1||!near(pointer,center)||!preview?.valid||!preview.support||preview.revision!==revision)return null;
 return Object.freeze({id:event.pointerId,pointer:Object.freeze({...pointer}),center:Object.freeze({...center}),revision,head,cameraKey,
    support:supportKey(preview.support),candidate:candidateKey(preview)});
}
// A clean release must still be inside the actual support-center aperture.
// Any observed drag permanently excludes the one-click route even if the
// pointer subsequently returns to its initial position.
export function confirmFurnitureCenterClick(intent,{event,pointer,moved,captured,onCanvas,revision,head,cameraKey,preview,verifiedSupport}){
 return !!(intent&&event.pointerType==='mouse'&&event.isTrusted&&event.isPrimary&&event.button===0&&event.buttons===0&&event.pointerId===intent.id&&
    !moved&&captured&&onCanvas&&revision===intent.revision&&head===intent.head&&cameraKey===intent.cameraKey&&
    preview?.valid&&preview.revision===revision&&candidateKey(preview)===intent.candidate&&supportKey(verifiedSupport)===intent.support&&
    near(pointer,intent.pointer)&&near(pointer,intent.center));
}
