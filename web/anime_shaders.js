import * as THREE from "three";

/**
 * Top-tier GLSL Anime Shader & Stylized VFX Library (WebGL2, 60FPS budget).
 * Inspired by Guilty Gear Strive / MAPPA Shibuya Incident / Three-js-Anime-Shader / BMX_Racer:
 *  1. Procedural Night Shibuya Sky Dome (deep indigo zenith, urban magenta-violet horizon, full moon, stepped cel clouds)
 *  2. UV-Scrolling FBM Turbulence + Fresnel Rim Energy Shader (for Hollow Purple, Fuga Arrow, Reversal Red, Lapse Blue)
 *  3. Jagged Ink-Brush Manga Slash Shader (for World-Cutting Slash, Dismantle, Cleave)
 *  4. Single-pass anime cinema color grade and vignette
 */

const NOISE_GLSL = /* glsl */ `
  float hash21(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
  }
  float vnoise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash21(i);
    float b = hash21(i + vec2(1.0, 0.0));
    float c = hash21(i + vec2(0.0, 1.0));
    float d = hash21(i + vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
  }
  float fbm(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    mat2 rot = mat2(0.8, 0.6, -0.6, 0.8);
    for (int i = 0; i < 4; i++) {
      v += a * vnoise(p);
      p = rot * p * 2.03 + vec2(17.1, 31.7);
      a *= 0.5;
    }
    return v;
  }
`;

export function createAnimeSkyDome() {
  const geo = new THREE.SphereGeometry(1, 32, 20);
  const mat = new THREE.ShaderMaterial({
    side: THREE.BackSide,
    depthWrite: false,
    depthTest: false,
    fog: false,
    uniforms: {
      uTime: { value: 0 },
      uVoidWeight: {value:0},
      uShrineWeight: {value:0},
    },
    vertexShader: /* glsl */ `
      varying vec3 vDir;
      void main() {
        vDir = position;
        // Treat the dome as world directions. A stationary 420m sphere loses a
        // circular cap to the 420m camera far plane when the camera moves off axis.
        vec4 clip = projectionMatrix * vec4(mat3(viewMatrix) * position, 1.0);
        gl_Position = clip.xyww;
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uVoidWeight;
      uniform float uShrineWeight;
      varying vec3 vDir;
      ${NOISE_GLSL}
      void main() {
        vec3 d = normalize(vDir);
        float h = clamp(d.y, 0.0, 1.0);

        // Night Shibuya Anime Palette: rich midnight indigo zenith -> violet-blue mid -> crimson-amber city horizon glow
        vec3 zenith = vec3(0.007, 0.013, 0.044);
        vec3 midSky = vec3(0.025, 0.042, 0.095);
        vec3 horizon = vec3(0.068, 0.057, 0.105);
        vec3 cityGlow = vec3(0.17, 0.055, 0.069);

        // Quantised anime sky bands blended smoothly for hand-painted feel
        float band = mix(h, floor(h * 7.0) / 7.0, 0.35);
        vec3 col = mix(horizon, midSky, smoothstep(0.0, 0.28, band));
        col = mix(col, zenith, smoothstep(0.24, 0.82, band));
        col += cityGlow * pow(1.0 - smoothstep(0.0, 0.16, h), 2.2) * 0.65;

        // Stepped cel-shaded nocturnal anime clouds
        if (d.y > 0.03) {
          vec2 cloudUv = d.xz / (d.y + 0.22) * 1.45 + vec2(uTime * 0.008, -uTime * 0.004);
          float n = fbm(cloudUv);
          float cloudMask = smoothstep(0.50, 0.56, n) * smoothstep(0.03, 0.18, d.y) * (1.0 - smoothstep(0.55, 0.92, d.y));
          float cloudRim = smoothstep(0.58, 0.66, n) * cloudMask;
          vec3 cloudDark = vec3(0.037, 0.048, 0.099);
          vec3 cloudLit = vec3(0.12, 0.153, 0.24);
          col = mix(col, mix(cloudDark, cloudLit, cloudRim), cloudMask * 0.58);
        }

        // Crisp stylized Shibuya full moon + atmospheric halo
        vec3 moonDir = normalize(vec3(-0.42, 0.56, -0.71));
        float mDot = dot(d, moonDir);
        float moonDisk = smoothstep(0.9968, 0.9978, mDot);
        float moonHalo = pow(max(0.0, mDot), 48.0) * 0.55 + pow(max(0.0, mDot), 8.0) * 0.10;
        col += vec3(0.76, 0.88, 1.0) * moonHalo;
        col = mix(col, vec3(0.98, 0.99, 1.0), moonDisk);

        // Subtle crisp starfield near zenith
        if (d.y > 0.22) {
          vec2 starGrid = floor(d.xz / (d.y + 0.1) * 95.0);
          float st = hash21(starGrid);
          if (st > 0.992) {
            float tw = 0.6 + 0.4 * sin(uTime * 2.5 + st * 400.0);
            vec2 star = fract(d.xz / (d.y + 0.1) * 95.0) - .5;
            col += (1.-smoothstep(.04,.18,length(star))) * vec3(0.85, 0.92, 1.0) * tw * smoothstep(0.22, 0.55, d.y) * 0.75;
          }
        }

        // Smooth domain atmosphere takeover (Unlimited Void cosmic indigo / Malevolent Shrine crimson)
        // Iron-oxide horizon, lacquer-red cloud banks and a dark upper sky.
        // Do not tint the actual actors/street or put a wall around an open field.
        vec3 shrineSky=mix(vec3(.34,.045,.046),vec3(.108,.009,.022),smoothstep(.0,.77,h));
        float relief=dot(col,vec3(.24,.58,.18));
        shrineSky+=vec3(.205,.029,.036)*(relief-.15);
        col=mix(col,shrineSky,clamp(uShrineWeight,0.,1.));
        col=mix(col,vec3(.012,.018,.042),clamp(uVoidWeight*.8,0.,1.));
        gl_FragColor = vec4(col, 1.0);
      }
    `,
  });
  const mesh = new THREE.Mesh(geo, mat);
  mesh.name = "anime-sky-dome";
  mesh.frustumCulled = false;
  mesh.renderOrder = -400;
  return { mesh, material: mat };
}

/**
 * Animated UV-Scrolling FBM Turbulence + Fresnel Rim Energy Shader.
 * Turns a single low-poly mesh into roaring anime flames, Hollow Purple plasma, or gravitational vortex!
 */
export function createEnergyFlowMaterial({
  coreColor = 0xffffff,
  edgeColor = 0x9b3cff,
  speed = 2.6,
  scaleX = 3.0,
  scaleY = 5.0,
  opacity = 0.92,
  fresnelPower = 1.8,
  alphaClip = 0.22,
  additive = true,
} = {}) {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    toneMapped: false,
    side: THREE.DoubleSide,
    blending: additive ? THREE.AdditiveBlending : THREE.NormalBlending,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: opacity },
      uCoreColor: { value: new THREE.Color(coreColor) },
      uEdgeColor: { value: new THREE.Color(edgeColor) },
      uSpeed: { value: speed },
      uScale: { value: new THREE.Vector2(scaleX, scaleY) },
      uFresnelPower: { value: fresnelPower },
      uAlphaClip: { value: alphaClip },
    },
    vertexShader: /* glsl */ `
      varying vec2 vUv;
      varying vec3 vNormalW;
      varying vec3 vViewDir;
      void main() {
        vUv = uv;
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vNormalW = normalize(mat3(modelMatrix) * normal);
        vViewDir = normalize(cameraPosition - wp.xyz);
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uOpacity;
      uniform vec3 uCoreColor;
      uniform vec3 uEdgeColor;
      uniform float uSpeed;
      uniform vec2 uScale;
      uniform float uFresnelPower;
      uniform float uAlphaClip;
      varying vec2 vUv;
      varying vec3 vNormalW;
      varying vec3 vViewDir;
      ${NOISE_GLSL}
      void main() {
        vec2 uv1 = vUv * uScale + vec2(0.0, -uTime * uSpeed);
        vec2 uv2 = vUv * (uScale * 1.65) + vec2(uTime * uSpeed * 0.35, -uTime * uSpeed * 1.45);
        float n = fbm(uv1) * 0.65 + fbm(uv2) * 0.35;

        // Hard cel-stepped plasma tongues (Guilty Gear / MAPPA stylized VFX!)
        float plasma = smoothstep(uAlphaClip, uAlphaClip + 0.28, n);
        float coreBand = smoothstep(0.56, 0.72, n);

        float fres = pow(1.0 - abs(dot(normalize(vNormalW), normalize(vViewDir))), uFresnelPower);
        vec3 col = mix(uEdgeColor, uCoreColor, clamp(coreBand + fres * 0.55, 0.0, 1.0));

        // Soft fade at mesh ends so cylinders/cones never show hard geometric caps
        float endFade = smoothstep(0.0, 0.14, vUv.y) * smoothstep(1.0, 0.84, vUv.y);
        float alpha = clamp((plasma * 0.85 + fres * 0.45) * endFade * uOpacity, 0.0, 1.0);
        if (alpha < 0.03) discard;
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

/**
 * Jagged Ink-Brush Manga Slash Shader (for World-Cutting Slash, Dismantle, Cleave).
 */
export function createSlashRibbonMaterial({
  coreColor = 0xffffff,
  edgeColor = 0xff1e44,
  darkSlit = true,
  opacity = 0.92,
} = {}) {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    blending: darkSlit ? THREE.NormalBlending : THREE.AdditiveBlending,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: opacity },
      uCoreColor: { value: new THREE.Color(coreColor) },
      uEdgeColor: { value: new THREE.Color(edgeColor) },
      uDarkSlit: { value: darkSlit ? 1.0 : 0.0 },
    },
    vertexShader: /* glsl */ `
      varying vec2 vUv;
      void main() {
        vUv = uv;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uOpacity;
      uniform vec3 uCoreColor;
      uniform vec3 uEdgeColor;
      uniform float uDarkSlit;
      varying vec2 vUv;
      ${NOISE_GLSL}
      void main() {
        // Taper sharply at both tips like a manga katana ink stroke
        float xTaper = sin(vUv.x * 3.14159265);
        float n = fbm(vec2(vUv.x * 8.0 - uTime * 7.0, vUv.y * 4.0));
        float distCenter = abs(vUv.y - 0.5) * 2.0;
        float width = xTaper * (0.68 + n * 0.38);
        float mask = 1.0 - smoothstep(width * 0.55, width, distCenter);
        if (mask < 0.04) discard;

        float innerLine = 1.0 - smoothstep(width * 0.14, width * 0.34, distCenter);
        vec3 col = mix(uEdgeColor, uCoreColor, innerLine);
        if (uDarkSlit > 0.5) {
          // Razor pitch-black dimensional void slit down the center of the crimson cut!
          float voidSlit = 1.0 - smoothstep(width * 0.08, width * 0.22, distCenter);
          col = mix(col, vec3(0.02, 0.01, 0.04), voidSlit * 0.96);
        }
        gl_FragColor = vec4(col, mask * uOpacity);
      }
    `,
  });
}

/**
 * Single-pass anime cinema contrast and subtle vignette.
 */
export const AnimeCinemaShader = {
  uniforms: {
    tDiffuse: { value: null },
    uVignette: { value: 0.28 },
  },
  vertexShader: /* glsl */ `
    varying vec2 vUv;
    void main() {
      vUv = uv;
      gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
    }
  `,
  fragmentShader: /* glsl */ `
    uniform sampler2D tDiffuse;
    uniform float uVignette;
    varying vec2 vUv;

    void main() {
      vec2 center = vec2(0.5);
      vec2 dir = vUv - center;
      float dist = length(dir);

      // Crisp anime color contrast & gentle cinema vignette
      vec4 sampleColor = texture2D(tDiffuse, vUv);
      vec3 col = pow(max(sampleColor.rgb, vec3(0.0)), vec3(1.03));
      float vig = 1.0 - smoothstep(0.46, 1.05, dist) * uVignette;
      col *= vig;

      gl_FragColor = vec4(col, sampleColor.a); // signed local World Slash mask, or ordinary alpha
    }
  `,
};
// Camera-relative lensing and two winding caustics on the surface itself.
// All three techniques use one program and keep the opaque centre in depth.
export function createCursedCore(kind) {
  const blue = kind === "blue", red = kind === "red", purple = !blue && !red;
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    uniforms: {
      uTime: {value:0},
      uKind: {value: blue ? 0.0 : red ? 1.0 : 2.0},
      uBody: {value:new THREE.Color(red ? 0x5c060c : blue ? 0x05183a : 0x3b0f66)},
      uCold: {value:new THREE.Color(red ? 0xdd2222 : blue ? 0x2288ff : 0x9933dd)},
      uHot: {value:new THREE.Color(blue ? 0x7ac8ff : red ? 0xff7058 : 0xe070ff)},
    },
    vertexShader: `
      varying vec3 localDir;
      varying vec3 eye;
      varying vec3 norm;
      uniform float uTime;
      uniform float uKind;
      void main() {
        localDir=position;
        float disp = sin(position.x*6.0 + uTime*4.2) * cos(position.y*6.5 - uTime*3.4) * sin(position.z*5.8 + uTime*3.1);
        float amp = uKind < 0.5 ? 0.065 : (uKind < 1.5 ? 0.045 : 0.055);
        vec3 p = position + normal * (disp * amp);
        vec4 mv=modelViewMatrix*vec4(p,1.);
        norm=normalMatrix*normal;
        eye=-mv.xyz;
        gl_Position=projectionMatrix*mv;
      }`,
    fragmentShader: `
      varying vec3 localDir, eye, norm;
      uniform vec3 uBody,uCold,uHot;
      uniform float uTime, uKind;
      float plasma(vec3 p){
        float a=sin(p.x*4.2+uTime*3.1)*cos(p.y*4.7-uTime*2.4)+sin(p.z*5.1+uTime*2.8)*.6;
        float b=sin(p.y*9.5-p.x*7.2+uTime*4.5)*.45;
        return .5+.35*a+.25*b;
      }
      void main(){
        vec3 d=normalize(localDir), n=normalize(norm), v=normalize(eye);
        float ndv=max(0.,dot(n,v));
        float edgeFade=smoothstep(0.,0.48,ndv);
        float twist=atan(d.z,d.x)+d.y*4.2+uTime*2.6;
        float swirl=plasma(d*1.85+vec3(0.,uTime*.38,0.));
        float stream1=exp(-6.0*abs(d.y+.30*sin(2.*twist+swirl*2.0)));
        float stream2=exp(-8.0*abs(d.x*cos(uTime*1.4)+d.z*sin(uTime*1.4)+.26*cos(3.*twist)));
        vec3 base=mix(uBody,uCold,clamp(swirl*.78,0.,1.));
        vec3 col=base*(.58+.42*swirl)+uCold*(stream1*.62+stream2*.48);
        if (uKind < 0.5) {
          // Blue: deep blue center with higher center transparency, light-blue edge glow
          float rimGlow = pow(1.0 - ndv, 1.8) * edgeFade;
          col = mix(uBody * 0.7, uCold * 1.25, rimGlow * 1.25 + stream1 * 0.45) + uHot * (rimGlow * 0.75 + stream1 * 0.35);
          float alpha = edgeFade * mix(0.32, 0.90, 1.0 - ndv * 0.65);
          gl_FragColor = vec4(col, clamp(alpha, 0.0, 0.92));
        } else if (uKind > 1.5) {
          // Purple: inner #2288ff Blue & outer #dd2222 Red churning into heavy #9933dd
          vec3 innerBlue = vec3(0.133, 0.533, 1.0);
          vec3 outerRed = vec3(0.867, 0.133, 0.133);
          float churn = clamp(0.5 + 0.5 * sin(twist * 2.0 + swirl * 4.0), 0.0, 1.0);
          vec3 collide = mix(innerBlue, outerRed, smoothstep(0.25, 0.85, 1.0 - ndv * 0.7 + (churn - 0.5) * 0.5));
          col = mix(col, collide, 0.42) + uHot * (pow(ndv, 2.0) * 0.35 + stream1 * 0.25);
          float alpha = clamp(edgeFade * (.80 + .20 * stream1), 0., 0.94);
          gl_FragColor = vec4(col, alpha);
        } else {
          // Red: high-pressure outward core
          col += uHot * (pow(ndv, 1.9) * 0.65 + stream1 * 0.42);
          float alpha = clamp(edgeFade * (.78 + .22 * stream1), 0., 0.94);
          gl_FragColor = vec4(col, alpha);
        }
      }`,
  });
}
