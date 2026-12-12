// Overlay the existing support geometry: no transparent decal, extra pass, or
// VEC1 code. Never float across a hole or paint the face of a vertical wall.
export const SHRINE_POOL_GLSL = /* glsl */ `
  uniform vec4 uShrinePool; // world footing + open fraction
  uniform vec2 uShrineAxis; // cos(yaw), sin(yaw), fixed for the lifetime of the cast
  uniform float uShrineAge;

  float poolNoise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f*f*(3.0-2.0*f);
    vec4 seeds = dot(i, vec2(.06711,.00584)) + vec4(0.,.06711,.00584,.07295);
    vec4 h = fract(52.9829 * fract(seeds));
    return mix(mix(h.x,h.y,f.x),mix(h.z,h.w,f.x),f.y);
  }

  vec3 shrineFilm(vec3 base, vec3 world, vec3 n, vec3 viewDir) {
    if (uShrinePool.w <= .01 || n.y < .9) return base;
    vec3 delta = world - uShrinePool.xyz;
    if (abs(delta.y) > .46 || dot(delta.xz,delta.xz) > 144.) return base;
    mat2 toLocal = mat2(uShrineAxis.x,uShrineAxis.y,-uShrineAxis.y,uShrineAxis.x);
    vec2 p = toLocal * delta.xz;
    // Stable lobes and separated rivulets, no expanding circular shock wave.
    float coarse = poolNoise(p*.61);
    float fine = poolNoise(p*2.3);
    float depth = 8.85 - length(p*vec2(.94,1.01)) + 2.45*(coarse-.47) + .83*(fine-.5);
    float wet = smoothstep(-.04,.06,depth) * (1.-smoothstep(.16,.46,abs(delta.y))) * uShrinePool.w;
    if (wet <= .001) return base;

    // A viscous, dark core with a translucent iron-red film at the fringes.
    float t = uShrineAge;
    vec2 ripple = vec2(sin(p.x*3.8 + p.y*1.47 + t*.91 + coarse*5.),
                       sin(p.y*8.7 - t*1.37 + p.x*.77 + fine*2.8));
    float broken = poolNoise(p * vec2(1.7,8.5) + ripple*.24);
    float film = clamp(.32 + .63*coarse + .34*(broken-.5) - .26*smoothstep(.3,2.3,depth),0.,1.);
    vec3 liquid = mix(vec3(.029,.002,.009),vec3(.168,.007,.019),film*film);
    liquid += base * (.008 + .085*(1.-smoothstep(.0,.62,depth)));

    // Analytical reflected silhouette of the plinth, posts and warm lintel.
    // Intersect the perturbed reflected ray with the near facade; no scene copy.
    vec2 ray = -toLocal * viewDir.xz;
    if (abs(p.x) > abs(p.y)) { p=p.yx; ray=ray.yx; }
    float travel = (abs(p.y)-2.50) / max(.02,-sign(p.y)*ray.y);
    vec2 mirror = vec2(p.x+ray.x*travel,travel*viewDir.y) +
                  (ripple*.079 + (broken-.5)*.33) * min(1.+travel*.21,2.);
    float x = abs(mirror.x), y = mirror.y;
    float occluded = (1.-smoothstep(4.65,5.02,x)) * (1.-smoothstep(5.9,6.3,y));
    float post = 1.-smoothstep(.19,.40,abs(x-3.68));
    float lintel = 1.-smoothstep(.14,.33,abs(y-5.7));
    float grazing = pow(1.-clamp(viewDir.y,0.,1.),3.);
    float glint = smoothstep(.84,.95,broken + ripple.y*.09);
    vec3 sky = vec3(.105,.022,.037)*(.10+.90*grazing);
    vec3 reflection = mix(sky, vec3(.135,.028,.021) * max(post,lintel),occluded);
    liquid += reflection * (.4+.6*broken) + vec3(.72,.39,.34)*glint*(.095+.58*grazing)
            + vec3(.82,.69,.58)*smoothstep(.91,.984,broken+ripple.y*.054)*(.21+1.3*grazing);
    return mix(base,liquid,wet);
  }
`;
