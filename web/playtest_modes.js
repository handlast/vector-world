// One public arena. A roster selection changes actors, not maps.
import { carryFpsAimOptions } from "./arena/fps_aim_response.js";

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

// Real, already-wired opt-in flags supported by web/anime_arena.js and /ws.
// Existing five options stay opt-in; TW finish defaults on in the formal Ward.
export const EXPERIENCE_OPT_IN_FLAGS = [
  {
    key: "keyLayout",
    value: "apex",
    label: "新版键位 (Apex)",
    note: "E 冲刺 / 左 Ctrl 或 C 滑铲 / K 切镜头 / F 固定镜头；关闭沿用旧键位。",
    scope: "client",
  },
  {
    key: "fpsAim",
    value: "1",
    label: "第一人称瞄准响应",
    note: "有限值保护、视角归一化与可选 FOV/灵敏度参数。",
    scope: "client",
  },
  {
    key: "combatReadout",
    value: "1",
    label: "命中确认与冷却面板",
    note: "手操时展示后端确认事件及已报告的冷却。",
    scope: "client+ws",
  },
  {
    key: "surfaceNormals",
    value: "1",
    label: "涩谷区表面法线增强",
    note: "进入涩谷全区时按需加载法线资源。",
    scope: "ward",
  },
  {
    key: "fractures",
    value: "1",
    label: "已有破碎批次表现",
    note: "请求涩谷实战中已有的碎片表现，需发生对应破坏。",
    scope: "client+ws",
  },
  {
    key: "twFinish",
    value: "1",
    defaultEnabled: true,
    label: "TW 连续材质与环境补光（实验）",
    note: "只调整实战环境表面的连续细节、反射和模拟环境补光；不改变场景几何、碰撞或全局日夜（涩谷实战默认开启，twFinish=0 可回退）。",
    scope: "client",
  },
];

export const ALWAYS_ON_DEFAULTS = [
  "命中脉冲去重（常开）",
  "nightLight / timberFinish / wardEdges（默认开启，仅 URL 显式传 0 关闭）",
];

// Process-level server env flag: cannot be toggled or verified by the browser client.
export const PROCESS_LEVEL_CONFIGS = [
  {
    key: "VW_PARKOUR_MOMENTUM_V2",
    label: "新版连续跑酷动量",
    status: "process_only",
    note: "服务端进程环境变量。客户端无法开启或验证服务端是否已启用，未设置时保持原版跑酷。",
    commandPosix: "VW_PARKOUR_MOMENTUM_V2=1 python engine/web_bridge.py --open-browser",
    commandPowerShell: '$env:VW_PARKOUR_MOMENTUM_V2="1"; python engine/web_bridge.py --open-browser',
  },
];

// Standalone prototypes not wired into the live arena entry.
export const UNAVAILABLE_FEATURES = [
  {
    label: "都市新楼体原型（VW-136–143）与新版家具布局",
    status: "unavailable",
    note: "这些新功能未接入本入口；已有房间的旧家具不受影响。",
  },
];

// The formal Ward defaults on; other developer routes retain old defaults.
export function isTwFinishEnabled(params, scene = "shibuya_ward_2025") {
  const val = params.get("twFinish");
  return val === "1" || (val !== "0" && scene === "shibuya_ward_2025");
}

export function carryTwFinishOptions(source, target) {
  const val = source.get("twFinish");
  if (val === "0" || val === "1") target.set("twFinish", val);
  const preset = source.get("twPreset");
  if (preset === "night" || preset === "dusk" || preset === "day") target.set("twPreset", preset);
  return target;
}

export function setExperienceFlag(params, item, enabled) {
  if (enabled) params.set(item.key, item.value);
  else if (item.defaultEnabled) params.set(item.key, "0");
  else params.delete(item.key);
  return params;
}

export function readExperienceState(input = "") {
  const params = input instanceof URLSearchParams
    ? input
    : new URLSearchParams(typeof input === "string" ? input : "");
  const flags = {};
  let enabledCount = 0;
  for (const item of EXPERIENCE_OPT_IN_FLAGS) {
    const active = item.key === "twFinish"
      ? isTwFinishEnabled(params, params.get("scene") || "shibuya_ward_2025")
      : params.get(item.key) === item.value;
    flags[item.key] = active;
    if (active) enabledCount++;
  }
  const totalCount = EXPERIENCE_OPT_IN_FLAGS.length;
  return {
    flags,
    enabledCount,
    totalCount,
    anyEnabled: enabledCount > 0,
    allEnabled: enabledCount === totalCount,
  };
}

export function applyExperienceFlags(params, flags = {}) {
  for (const item of EXPERIENCE_OPT_IN_FLAGS) {
    setExperienceFlag(params, item, flags[item.key]);
  }
  return params;
}

export function clearExperienceFlags(params) {
  for (const item of EXPERIENCE_OPT_IN_FLAGS) {
    setExperienceFlag(params, item, false);
  }
  return params;
}

// Carry only validated arena/hub options symmetrically between /playtest and /.
export function carryWardHubOptions(source, target) {
  if (source.get("diag") === "1") target.set("diag", "1");
  carryFpsAimOptions(source, target);
  if (source.get("keyLayout") === "apex") target.set("keyLayout", "apex");
  if (source.get("combatReadout") === "1") target.set("combatReadout", "1");
  if (source.get("surfaceNormals") === "1") target.set("surfaceNormals", "1");
  if (source.get("fractures") === "1") target.set("fractures", "1");
  carryTwFinishOptions(source, target);
  for (const key of ["shellIndex", "timberFinish", "nightLight", "wardEdges"]) {
    const val = source.get(key);
    if (val === "0" || val === "1") target.set(key, val);
  }
  return target;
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
