/**
 * Single source of truth for the unified Vector World playtest hub.
 * Keeps all original direct URLs intact while labeling real-survey vs procedural vs stress scopes honestly.
 */

export const PLAYTEST_MODES = Object.freeze([
  Object.freeze({
    id: "shibuya_ward_fps",
    title: "全涩谷五宿手操",
    subtitle: "五条悟 vs 两面宿傩 · 第一人称实战与室内探索",
    url: "/?scene=shibuya_ward_2025&play=1",
    scene: "shibuya_ward_2025",
    fighter: "gojo",
    play: true,
    cameraRole: "first_person",
    cameraLabel: "第一人称手操",
    scopeTag: "实景涩谷 · 15.11 km²",
    scopeNote: "基于涩谷区 2025 实测建筑底图分区流送；QFRONT / MAGNET / 外区临街室内为游戏设计推定。",
  }),
  Object.freeze({
    id: "scramble_bvb_director",
    title: "站前 BvB 导演镜头",
    subtitle: "涩谷站前 AI 对决 · 电影运镜观战",
    url: "/?scene=shibuya_scramble&play=0",
    scene: "shibuya_scramble",
    fighter: "gojo",
    play: false,
    cameraRole: "spectator_director",
    cameraLabel: "导演镜头（观战，不替代第一人称）",
    scopeTag: "实景涩谷站前样板 · 半径 71 m",
    scopeNote: "站前精细建筑破坏样板，默认电影导演观战；按 C 可随时切换视角。",
  }),
  Object.freeze({
    id: "yuta_rika_vs_sukuna",
    title: "乙骨 × 里香 对宿傩",
    subtitle: "站前双体协同 · 第一人称手操",
    url: "/?scene=shibuya_scramble&fighter=yuta&play=1",
    scene: "shibuya_scramble",
    fighter: "yuta",
    play: true,
    cameraRole: "first_person",
    cameraLabel: "第一人称手操",
    scopeTag: "实景涩谷站前样板 · 乙骨×里香",
    scopeNote: "乙骨忧太与里香连接协同对决宿傩，独立键位与领域「真赝相爱」。",
  }),
  Object.freeze({
    id: "tokyo_10km_procedural",
    title: "10 km 程序都市",
    subtitle: "涩谷—新宿 10 km 宏城流送与破坏",
    url: "/?scene=tokyo_10km&play=1",
    scene: "tokyo_10km",
    fighter: "gojo",
    play: true,
    cameraRole: "first_person",
    cameraLabel: "第一人称手操",
    scopeTag: "程序都市 · 10 km 宏城",
    scopeNote: "程序化大尺度城市与地标骨架，并非实测新宿全城建筑还原。",
  }),
  Object.freeze({
    id: "rift_7km_dismantle",
    title: "7 km 解压测",
    subtitle: "7 km 双线长距试场 · 解与远距流送压测",
    url: "/?scene=rift_7000&play=1",
    scene: "rift_7000",
    fighter: "relay",
    play: true,
    cameraRole: "first_person",
    cameraLabel: "第一人称手操",
    scopeTag: "7 km 长距压测试场",
    scopeNote: "用于长距「解」斩击与流送稳定性压测，非虎杖悠仁最终版角色。",
  }),
]);

export const DIRECT_PREVIEWS = Object.freeze([
  Object.freeze({ title: "站前立面样板预览", url: "/previews/shibuya-scramble/" }),
  Object.freeze({ title: "体素角色资产预览", url: "/previews/character-voxel/" }),
  Object.freeze({ title: "十影式神预览", url: "/previews/ten-shadows/" }),
]);

export const SCOPE_DISCLOSURE =
  "范围说明：涩谷全区与站前样板使用实景轮廓底图（室内布局为游戏设计推定）；10 km 场景为程序生成都市，不声称已还原新宿全城；7 km 试场为解压测基准，不声称已做出虎杖最终版。";
