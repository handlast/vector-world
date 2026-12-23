// One public arena. A roster selection changes actors, not maps.
export function wardMatchUrl(fighter = "gojo", play = "1", diag = false, surfaceNormals = false) {
  const query = new URLSearchParams({
    scene: "shibuya_ward_2025",
    fighter: ["gojo", "sukuna", "yuta"].includes(fighter) ? fighter : "gojo",
    play: play === "0" ? "0" : "1",
  });
  if (diag) query.set("diag", "1");
  if (surfaceNormals === true) query.set("surfaceNormals", "1");
  return "/?" + query;
}

export const LAB_MODES = [
  {title:"10 km 程序都市", note:"流送与立面样板，不是实测新宿。", url:"/?scene=tokyo_10km&play=1"},
  {title:"7 km「解」双线试场", note:"轴线和斜线压测，不是正式角色。", url:"/?scene=rift_7000&play=1"},
  {title:"旧站前 · 导演镜头", note:"保留站前样板，供镜头与破坏回归对照。", url:"/?scene=shibuya_scramble&play=0"},
  {title:"旧站前 · 乙骨×里香", note:"保留角色联动回归。", url:"/?scene=shibuya_scramble&fighter=yuta&play=1"},
];
export const DIRECT_PREVIEWS = [
  { title:"站前立面样板预览", url:"/previews/shibuya-scramble/" },
  { title:"体素角色资产预览", url:"/previews/character-voxel/" },
  { title:"十影式神预览", url:"/previews/ten-shadows/" },
];
