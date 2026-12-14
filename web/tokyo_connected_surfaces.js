// Tokyo environment only. World metres, never cube UVs: splitting a coplanar
// surface into neighbouring voxels must not restart the bond, chips or stains.
// All detail is analytic; no texture/image assets or per-instance data.
export const CONNECTED_SURFACES_GLSL = /* glsl */ `
  float cellSeed(vec2 cell) {
    vec3 p = fract(cell.xyx * vec3(.1031, .1030, .0973));
    p += dot(p, p.yzx + 33.33);
    return fract((p.x+p.y)*p.z);
  }

  // Wide half-bond stone courses with a lit upper edge, dark grout and
  // occasional mineral inclusions. Quantise only the aggregate, not the bevel.
  vec3 connectedStone(vec3 lit, vec2 plane, vec2 footprint, float fade, float detail) {
    vec2 tiles = plane / vec2(1.6,.8);
    tiles.x += .5*mod(floor(tiles.y), 2.);
    vec2 st = fract(tiles) * vec2(1.6,.8);
    vec2 edge = min(st,vec2(1.6,.8)-st);
    vec2 aa = clamp(footprint * .55, .002, .085);
    vec2 cover = smoothstep(.019-aa,.019+aa,edge);
    float lip = 1.-smoothstep(.022,.052+aa.y,abs(st.y-.04));
    float slab = cellSeed(floor(tiles));
    vec2 chip = floor(plane*8.);
    float grit = cellSeed(chip);
    float clusterTone = cellSeed(floor(chip / vec2(3.,2.)));
    float tone = .84 + .31*slab +
      detail*(.13*(clusterTone-.5) + .16*step(.86,grit) - .21*step(grit,.11));
    float contrast = mix(.40,tone+lip*.27,cover.x*cover.y);
    return lit*mix(1.,contrast,fade);
  }

  // Broken city lights on wet streets. Pixel clusters stay on the pavement;
  // only the existing reflection/Fresnel terms depend on the moving camera.
  vec3 connectedRoad(vec3 lit, vec2 plane, float fade, float detail, float wet, float pud, float fres) {
    vec2 cell = floor(plane * vec2(4.,8.));
    float grain = cellSeed(cell);
    float clusterTone = cellSeed(floor(cell/vec2(3.,2.)));
    vec2 pool = floor(cell/vec2(8.,54.));
    float hue = cellSeed(pool);
    vec3 signColor = mix(vec3(.024,.31,.55),vec3(.58,.052,.21),step(.54,hue));
    float streak = smoothstep(.58,.87, .40*grain+.38*clusterTone+.22*hue);
    float film = smoothstep(.14,.68,pud+.25*(clusterTone-.5));
    float glint = wet*film*(.21+.79*fres)*streak;
    float chip = .22*(clusterTone-.50) + .22*step(.86,grain)-.24*step(grain,.12);
    return lit*(1.+chip*detail) + signColor*glint*fade;
  }

  // Precast formwork in 3.2 x 1.6 m modules with countersunk tie holes.
  // A two-scale aggregate makes concrete different from the flat road glitter.
  vec3 connectedConcrete(vec3 lit, vec2 plane, vec2 footprint, float fade, float detail) {
    vec2 panel = plane / vec2(3.2,1.6);
    vec2 uv = fract(panel);
    vec2 aa = clamp(.55*footprint,.003,.075);
    vec2 edge = min(uv,1.-uv)*vec2(3.2,1.6);
    vec2 fill = smoothstep(.025-aa,.025+aa,edge);
    float lip = 1.-smoothstep(.012,.036+aa.y,abs(edge.y-.06));
    vec2 tie = (abs(uv-.5)-vec2(.375,.30))*vec2(3.2,1.6);
    float hole = 1.-smoothstep(.036,.064+aa.x,length(tie));
    vec2 chip = floor(plane*8.);
    float fleck = cellSeed(chip);
    float vein = cellSeed(floor(chip/vec2(2.,5.)));
    float patina = .90+.20*cellSeed(floor(panel)) + detail*
      (.15*(vein-.5) + .15*step(.87,fleck)-.22*step(fleck,.12));
    float frame = mix(.48,patina+.17*lip,fill.x*fill.y);
    return lit*mix(1.,frame,fade)*(1.-.67*hole*detail);
  }
`;
