// VEC1 10 km scene only. Stable indices, NOT the four-bit Shibuya IDs or
// collision classes. Art-directed reflected-light multipliers in linear space;
// the source glyph still supplies local albedo. The shader inlines constants
// once at module load; no texture, extra instance data, or per-frame JS loop.
export const TOKYO_FINISHES = Object.freeze([
  ["cast-cool", .93,1.04,1.19], ["cement-warm",1.16,1.04,.91],
  ["fine-silver",1.17,1.21,1.24], ["bridge-deck",.86,.89,.99],
  ["pier-blue",.78,.90,1.15], ["roof-seal",.86,.93,1.12],
  ["station-shell",1.03,1.12,1.12], ["weathered",.90,.84,.82],

  ["ice-pane",.81,1.06,1.26], ["blue-mirror",.67,.87,1.38],
  ["bronze-pane",1.23,1.03,.82], ["roof-diffuser",1.13,1.21,1.29],
  ["station-glass",.76,1.19,1.15], ["river-ink",.63,.92,1.22],
  ["river-teal",.58,1.21,1.07], ["wet-road",.89,.95,1.10],

  ["pearl-strip",.96,1.06,1.18], ["ruby-strip",1.32,.78,.83],
  ["amber-strip",1.21,1.05,.74], ["aqua-strip",.68,1.18,1.26],
  ["signal",1.25,1.11,.98], ["lantern",1.38,1.06,.73],
  ["beacon",1.41,.92,.92], ["shop-interior",1.15,1.01,.87],

  ["rolled-steel",.94,1.03,1.17], ["vent-steel",.77,.87,.94],
  ["enamel-pole",.84,.95,1.18], ["aluminium-satin",1.24,1.28,1.36],
  ["aluminium-bronze",1.34,1.14,.94], ["galvanized",1.05,1.15,1.19],
  ["train-clearcoat",1.10,1.19,1.37], ["auto-clearcoat",1.26,1.12,1.11],

  ["asphalt",.94,.99,1.09], ["bridge-asphalt",.87,.91,1.03],
  ["lane-paint",1.08,1.08,1.02], ["granite",1.08,1.06,1.03],
  ["ashlar",1.18,1.06,.88], ["river-stone",.81,.91,.97],
  ["blue-slate",.78,.97,1.19], ["sandstone",1.19,1.07,.95],

  ["ivory-glaze",1.18,1.10,.95], ["celadon",.84,1.13,1.12],
  ["cobalt-glaze",.77,.90,1.29], ["clay-glaze",1.28,.98,.88],
  ["smoke-matte",.85,.88,.99], ["jade-glaze",.76,1.13,.89],
  ["porcelain",1.16,1.23,1.34], ["plum-glaze",1.13,.88,1.09],

  ["fired-brick",1.28,.96,.80], ["kiln-umber",1.03,.83,.78],
  ["buff-brick",1.24,1.12,.88], ["smoked-brick",.81,.87,.98],
  ["cedar",1.29,.96,.73], ["charred-wood",.78,.74,.76],
  ["cypress",1.21,1.09,.85], ["lacquer",1.19,.76,.68],

  ["evergreen",.69,1.17,.90], ["blossom",1.27,.92,1.06],
  ["gold-leaf",1.34,1.19,.76], ["trunk-bark",1.18,.93,.76],
  ["turf",.83,1.17,.81], ["moss",1.04,1.17,.70],
  ["meadow",.76,1.25,.99], ["dry-grass",1.31,1.12,.74],
].map(row => Object.freeze(row)));

export const TOKYO_FINISH_GLSL = `const vec3 finishTint[64] = vec3[64](
  ${TOKYO_FINISHES.map(([,r,g,b]) => `vec3(${r},${g},${b})`).join(",\n  ")}
);`;

// Local cube faces, before oriented-building frames rotate them. A profile is
// compiled once with the shader; it does not allocate a material per voxel.
export const TREE_TRUNK_FACES = Object.freeze({default:"bark", up:"endGrain", down:"endGrain"});

export function localFaceMaskGLSL(profile, finish) {
  const pairs = [["east","west","x","y","z"], ["up","down","y","x","z"], ["south","north","z","x","y"]];
  if (!profile.default) throw new Error("Face finishes require a default");
  for (const face of Object.keys(profile)) {
    if (face !== "default" && !pairs.some(([pos,neg]) => pos === face || neg === face))
      throw new Error("Unknown local face: " + face);
  }
  const terms = [];
  let count = 0;
  for (const [pos,neg,axis,b,c] of pairs) {
    const positive = (profile[pos] ?? profile.default) === finish;
    const negative = (profile[neg] ?? profile.default) === finish;
    count += Number(positive) + Number(negative);
    if (!positive && !negative) continue;
    const coord = "vLocalPos." + axis;
    const test = positive && negative ? "abs(" + coord + ")" : positive ? coord : "-" + coord;
    terms.push(`(${test} >= max(abs(vLocalPos.${b}), abs(vLocalPos.${c})))`);
  }
  return count === 6 ? "true" : terms.join(" || ") || "false";
}
