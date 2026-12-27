import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
const {createPreview,plannedRecipe,saveRecipe,readRoom,ALLOWED_REPO_ROOMS} =
  await import(pathToFileURL(resolve('research/preview/preview.mjs')));
const preview = createPreview();
const a = plannedRecipe(11);
const b = saveRecipe({...a.recipe,paletteOverride:{glass:0}});
for (const [stage,saved] of [['A1',a],['B',b],['A2',a]]) {
  const {bridge,recipe} = preview.load(saved.json,'all');
  const id = recipe.lotId;
  const memberId = bridge.listMembers(id).find(name=>name.includes('/win'));
  const key = bridge.getMemberKey(id,memberId);
  const {member} = bridge.lookupMemberByKey(key);
  const hit = bridge.memberAt(id,{faceIndex:member.start/3});
  const request = preview.requestCapture(stage);
  console.log(stage,hit,member.tag.role,request.displayHashes.color,request.status);
}
preview.dispose();
const room = readRoom(ALLOWED_REPO_ROOMS[0]);
console.log(room.room_name,room.survey_label,room.furniture_count);
