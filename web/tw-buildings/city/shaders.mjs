// Urban shaders reusing NOISE, SKY_VS, and the lighting/ACES/shadow/AO math of ../finish/shaders.mjs.
// One shared ShaderMaterial family handles all static block batches & instanced urban props.
import { NOISE, SKY_VS } from '../finish/shaders.mjs';

export const CITY_UNIFORMS = /* glsl */`
uniform vec3 uCam; uniform float uTime;
uniform vec3 uSunDir,uSunCol,uSkyCol,uHorCol,uGndCol,uFogCol,uUrbanGlow;
uniform float uSharedSky;
uniform float uFogDen,uExposure,uNight,uAmbI,uLampOn,uSignOn,uWetness,uMoon;
uniform vec4 uFa; // x mat, y detail, z lod, w sun
uniform vec4 uFb; // x shadow, y ao, z lights, w interior
uniform vec4 uFc; // x street, y props, z sky/fog, w 0 original, 1 soft cel, 2 crisp cel
uniform vec4 uAblate; // x h-suppress scale (0=off), y albedo-flatten scale, z macro-band enable, w soft-spec enable
uniform float uCreativeCraft; // bits: wood, masonry, mineral finishes
uniform float uHandcraftB; // comparison only; zero for legacy and baseline
uniform float uCreativePaint; // creative editor pigment and brush layer
uniform float uProcTex; // 1.0 procedural texture on, 0.0 off (developer ablation)
#ifdef CREATIVE_WOODLAND_SHADOW
uniform float uWoodlandShadowMode; // 0 legacy, 1 resolution-only, 2 four PCF taps, 3 twelve PCF taps, 4 disabled diagnostic, 5 eight PCF taps
#endif
uniform sampler2D uShadow; uniform vec3 uShU,uShV,uShMin,uShScale; uniform float uShTexel;
uniform highp sampler3D uAO; uniform vec3 uAOMin,uAOInv;
uniform sampler2D uLightField; uniform vec4 uLFRect;
uniform float uLCount; uniform vec4 uLP[16]; uniform vec4 uLC[16];
`;

// One base gradient for visible sky and reflected rays in the two preview looks.
// Clouds and the sun disc stay in the background, with a broad glint in reflections.
const SKY_BASE = /* glsl */`
vec3 skyBase(float y){
 vec3 c=mix(uHorCol,uSkyCol,pow(clamp(y,0.,1.),.48));
 float ground=uSharedSky>.5?smoothstep(0.,.35,-y):(1.0 - smoothstep(-.35,0.,y));
 if(y<0.)c=mix(uHorCol,uGndCol*.85+uSkyCol*.25,ground);
 float glow=exp(-abs(y)*5.2)*uNight;
 return c+uUrbanGlow*glow*1.35;}
`;

const CITY_LIGHTING = /* glsl */`
${SKY_BASE}
struct S{vec3 alb;float rough;float spec;float h;float ao;vec3 emis;float metal;float aniso;vec3 F0;};
float fbmL(vec2 p,float f0,float fp,int octs){
 float s=0.,a=.5,f=f0;
 for(int i=0;i<4;i++){ if(i>=octs)break;
  float fade=uFa.z>.5?1.-smoothstep(.20,.50,fp*f):1.;
  s+=a*fade*(vn(p*f)-.5); f*=2.07;a*=.5;}
 return s*2.;}
vec3 bumpN(vec3 n,vec3 p,float h){
 vec3 dpdx=dFdx(p),dpdy=dFdy(p);float dhx=dFdx(h),dhy=dFdy(h);
 vec3 r1=cross(dpdy,n),r2=cross(n,dpdx);float det=dot(dpdx,r1);
 vec3 g=sign(det)*(dhx*r1+dhy*r2);return normalize(abs(det)*n-g);}
vec3 skyEnv(vec3 d){
 if(uSharedSky>.5){
  float y=clamp(d.y,-1.,1.);
  return skyBase(y)+uSunCol*pow(clamp(dot(d,uSunDir),0.,1.),48.)*.14;
 }
 float t=clamp(d.y*.5+.5,0.,1.);
 vec3 c=mix(uHorCol,uSkyCol,smoothstep(.5,.95,t));
 c=mix(uGndCol*.85,c,smoothstep(.38,.52,t));
 float horBand=exp(-abs(d.y)*6.5)*uNight;
 c+=uUrbanGlow*horBand*1.45;
 c+=uSunCol*pow(max(dot(d,uSunDir),0.),48.)*(uMoon>.5?.04:.14);
 return c;}
#ifdef CREATIVE_WOODLAND_SHADOW
// Interpolate four independent depth comparisons, never the stored depths.
float woodlandPCF(vec2 uv,float z,float tx){
 vec2 cell=uv/tx-.5, f=fract(cell), c=(floor(cell)+.5)*tx;
 float a=step(textureLod(uShadow,c,0.).r,z);
 float b=step(textureLod(uShadow,c+vec2(tx,0.),0.).r,z);
 float d=step(textureLod(uShadow,c+vec2(0.,tx),0.).r,z);
 float e=step(textureLod(uShadow,c+vec2(tx,tx),0.).r,z);
 return mix(mix(a,b,f.x),mix(d,e,f.x),f.y);
}
#endif
float sunShadow(vec3 wp,vec3 Ng,float ndl){
 #ifdef CREATIVE_WOODLAND_SHADOW
 if(uWoodlandShadowMode==4.)return 1.;
 #endif
 vec3 p=wp+Ng*uShTexel*1.55+uSunDir*uShTexel*.55;
 vec3 q=vec3(dot(p,uShU),dot(p,uShV),dot(p,uSunDir));
 vec3 uv=(q-uShMin)*uShScale;
 if(uv.x<=0.||uv.y<=0.||uv.x>=1.||uv.y>=1.)return 1.;
 float tx=1./float(textureSize(uShadow,0).x);
 float bias=(uShTexel*1.10+uShTexel*2.05*(1.-clamp(ndl,0.,1.)))*uShScale.z;
 float rot=uFc.w>1.5?.73:ign(gl_FragCoord.xy)*6.2832;
 float v=0.;
 #ifdef CREATIVE_WOODLAND_SHADOW
 // Fixed world-space kernel: no screen-space rotation flicker on forest edges.
 if(uWoodlandShadowMode>1.5){
  if(uWoodlandShadowMode<2.5){
   for(int i=0;i<4;i++)v+=woodlandPCF(uv.xy+vogel(i,4,.73)*tx*3.9,uv.z+bias,tx);
   return v*.25;
  }
  if(uWoodlandShadowMode>4.5){
   for(int i=0;i<8;i++)v+=woodlandPCF(uv.xy+vogel(i,8,.73)*tx*3.9,uv.z+bias,tx);
   return v*.125;
  }
  for(int i=0;i<12;i++)v+=woodlandPCF(uv.xy+vogel(i,12,.73)*tx*3.9,uv.z+bias,tx);
  return v/12.;
 }
 #endif
 for(int i=0;i<6;i++){
  vec2 o=vogel(i,6,rot)*tx*2.4;
  float d=textureLod(uShadow,uv.xy+o,0.).r;
  v+=step(d,uv.z+bias);
 }
 return v/6.;}
#ifdef CREATIVE_HOUSE_SHADOW
uniform float uHouseShadowOn,uHouseShadowTexel,uHouseShadowInvDepth,uHouseShadowFilterMode;
uniform sampler2D uHouseShadow;
uniform mat4 uHouseShadowClip;
// PCF: four independent binary depth tests, then bilinear interpolation.
float housePCF(vec2 uv,float z,float tx){
 vec2 cell=uv/tx-.5,f=fract(cell),c=(floor(cell)+.5)*tx;
 float a=step(z,textureLod(uHouseShadow,c,0.).r);
 float b=step(z,textureLod(uHouseShadow,c+vec2(tx,0.),0.).r);
 float d=step(z,textureLod(uHouseShadow,c+vec2(0.,tx),0.).r);
 float e=step(z,textureLod(uHouseShadow,c+vec2(tx,tx),0.).r);
 return mix(mix(a,b,f.x),mix(d,e,f.x),f.y);
}
float houseSunVisibility(vec3 wp,vec3 Ng,float ndl){
 float biasTexel=uHouseShadowFilterMode>2.5?uHouseShadowTexel*2.:uHouseShadowTexel;
 vec3 p=wp+Ng*biasTexel*.65+uSunDir*biasTexel*.25;
 vec3 uv=(uHouseShadowClip*vec4(p,1.)).xyz*.5+.5;
 if(any(lessThanEqual(uv,vec3(0.)))||any(greaterThanEqual(uv,vec3(1.))))return 1.;
 float texel=1./float(textureSize(uHouseShadow,0).x);
 float depthBias=biasTexel*uHouseShadowInvDepth*(.42+.72*(1.-clamp(ndl,0.,1.)));
 float light=0.;
 if(uHouseShadowFilterMode>2.5){
  // Separable five-by-five continuous tent. A newly entering cell starts
  // at weight zero, so grid transitions are continuous in both axes.
  vec2 cell=uv.xy/texel-.5,nearest=floor(cell+.5),f=cell-nearest;
  vec2 c=(nearest+.5)*texel;
  float wsum=0.;
  for(int j=-2;j<=2;j++)for(int i=-2;i<=2;i++){
   vec2 q=vec2(float(i),float(j));
   float w=max(0.,2.5-abs(q.x-f.x))*max(0.,2.5-abs(q.y-f.y));
   light+=w*step(uv.z-depthBias,textureLod(uHouseShadow,c+q*texel,0.).r);wsum+=w;
  }
  return light/wsum;
 }
 if(uHouseShadowFilterMode>.5){
  // Five deterministic comparison groups (20 reads). At 1024 retain
  // the legacy physical footprint by doubling offsets in texel units.
  float radius=uHouseShadowFilterMode>1.5?3.4:1.7;
  light=housePCF(uv.xy,uv.z-depthBias,texel);
  for(int i=0;i<4;i++)light+=housePCF(uv.xy+vogel(i,4,.73)*texel*radius,uv.z-depthBias,texel);
  return light*.2;
 }
 for(int i=0;i<9;i++){
  vec2 offset=i==0?vec2(0.):vogel(i-1,8,.73)*texel*1.7;
  float casterDepth=textureLod(uHouseShadow,uv.xy+offset,0.).r;
  light+=step(uv.z-depthBias,casterDepth);
 }
 return light/9.;
}
#endif
float volAO(vec3 wp,vec3 Ng){
 if(uFb.y<.5)return 1.;
 vec3 b=wp-uAOMin;
 float o=.46*texture(uAO,(b+Ng*1.4)*uAOInv).r+.34*texture(uAO,(b+Ng*3.2)*uAOInv).r+.20*texture(uAO,(b+Ng*6.0)*uAOInv).r;
 float up=.55*texture(uAO,(b+vec3(0.,2.2,0.)+Ng*.8)*uAOInv).r+.45*texture(uAO,(b+vec3(0.,6.5,0.)+Ng*.8)*uAOInv).r;
 float baseGrime=(1.0 - smoothstep(0.0,2.4,wp.y))*(1.-abs(Ng.y))*.26;
 return clamp((1.-.56*o)*(1.-.34*up*max(.35,1.-Ng.y*.5))*(1.-baseGrime),.26,1.);}
vec3 urbanLightField(vec3 wp,vec3 N){
 if(uFb.z<.5||uLampOn<.005)return vec3(0.);
 vec2 luv=(wp.xz-uLFRect.xy)/uLFRect.zw;
 if(luv.x<0.||luv.x>1.||luv.y<0.||luv.y>1.)return vec3(0.);
 vec4 lf=texture(uLightField,luv);
 float hFade=exp(-max(wp.y-.5,0.)*.065);
 float upW=mix(.52,1.0,clamp(N.y*.5+.5,0.,1.));
 // Subtle vertical neon bounce onto lower/mid facades
 vec3 facadeWash=lf.rgb*lf.a*exp(-max(wp.y-2.0,0.)*.042)*.24*(1.-abs(N.y));
 return (lf.rgb*hFade*upW*.82+facadeWash)*uLampOn;}
vec3 localLights(vec3 wp,vec3 N,vec3 V,float rough,float spec){
 if(uFb.z<.5||uLampOn<.005)return vec3(0.);
 vec3 acc=vec3(0.);
 for(int i=0;i<16;i++){
  if(float(i)>=uLCount)break;
  vec3 lp=uLP[i].xyz;
  vec3 d=lp-wp;
  float d2=dot(d,d);
  if(d2>420.)continue;
  d2=max(d2,.20);
  vec3 L=d*inversesqrt(d2);
  float nd=max(dot(N,L),0.);
  float att=uLP[i].w/(d2*.16+1.15);
  vec3 col=uLC[i].rgb*uLampOn*att;
  acc+=col*nd*.62;
  vec3 H=normalize(L+V);
  float sp=pow(max(dot(N,H),0.),mix(12.,140.,1.-rough))*(1.-rough);
  acc+=col*sp*spec*1.25;
 }
 return acc;}
// A shared paint palette for masonry, timber, foliage, glass and metal.
// Retain actual light visibility, reflected glints and local colour identity.
vec3 paintedSurface(vec3 radiance,S s,float sunT,float aov,vec3 Ng){
 if(uFc.w<.5)return radiance;
 // A1 (18:40 fix): retain warm/cool hand-painted cel readability even at full night
 // instead of collapsing to ~0.086 while preserving distinct day/dusk/night mood.
 float nightFloor=uFc.w>1.5?.36:.20;
 float amount=max(nightFloor,(uFc.w>1.5?.72:.34)*(1.-uNight*.52));
 float sky=clamp(Ng.y*.5+.5,0.,1.);
 vec3 pigment=pow(max(s.alb,vec3(0.)),vec3(.82));
 float value=dot(pigment,vec3(.25,.65,.10));
 pigment=mix(vec3(value),pigment,1.08);
 // Separate illuminated pigment from cool shadow pigment. The shadow palette
 // is weighted by real ambient occlusion and face direction, not a screen wash.
 vec3 bounce=mix(vec3(.25,.25,.32),vec3(.41,.57,.77),sky);
 bounce+=vec3(.095,.039,.012)*(1.-abs(Ng.y));
 vec3 cream=mix(vec3(1.20,.91,.56),uSunCol*.52,.38);
 // The daylight paint palette must not keep glowing after sundown. Preserve
 // a readable blue moonlit paint tone and actual local-light radiance.
 bounce=mix(bounce,bounce*vec3(.23,.35,.52),uNight);
 cream=mix(cream,uSunCol*.75,uNight);
 vec3 wash=(pigment*(bounce+cream*sunT)+vec3(.019,.030,.050)*(1.-sunT)*(1.-uNight*.72))
            *mix(.44,1.,aov)*mix(.49,1.,s.ao);
 // Compress specular peaks into a broad highlight without losing metal identity.
 vec3 glaze=uAblate.w>.5?min(vec3(.38),radiance*(.14+.28*s.metal)):vec3(0.);
 return mix(radiance,wash+glaze,amount);
}
#ifdef CREATIVE_LOG_SURFACE
vec3 logShadowNormal;
bool roundedLogSide;
#endif
vec3 shadeUrban(S s,vec3 Ng,vec3 N,vec3 wp,vec2 uv){
 vec3 V=normalize(uCam-wp);
 float ndl=dot(N,uSunDir),ndg=dot(Ng,uSunDir);
 float sh=1.;
 vec3 shadowNormal=Ng;
 float shadowNdl=ndg;
#ifdef CREATIVE_LOG_SURFACE
 if(roundedLogSide){
  shadowNormal=logShadowNormal;
  shadowNdl=dot(shadowNormal,uSunDir);
 }
#endif
 if(uFa.w>.5&&uFb.x>.5&&shadowNdl>-.1)sh=sunShadow(wp,shadowNormal,shadowNdl);
#ifdef CREATIVE_HOUSE_SHADOW
 if(uHouseShadowOn>.5&&uFa.w>.5&&uFb.x>.5&&shadowNdl>-.1)
  sh=min(sh,houseSunVisibility(wp,shadowNormal,shadowNdl));
#endif
 // Keep the existing irradiance path byte-for-byte in the default mode.
 // Only the geometric normal drives cel bands. Preserve fractional shadow
 // coverage across penumbrae, then tint the sun and indirect light separately.
 float sunT=max(ndl,0.)*sh*uFa.w;
 bool cel=uFc.w>.5 && uAblate.z>.5;
 if(cel){
  float width=min(.19,max(uFc.w<1.5?.115:.065,.65*fwidth(ndg)));
#ifdef CREATIVE_LOG_SURFACE
  if(roundedLogSide)width=max(width,.11);
#endif
  float lo=smoothstep(.22-width,.22+width,ndg);
  float hi=smoothstep(.68-width,.68+width,ndg);
  float bands=mix(mix(0.,.54,lo),1.,hi);
  sunT=mix(bands,max(ndg,0.),uFc.w<1.5?.24:.06)*sh*uFa.w;
 }
#ifdef CREATIVE_LOG_SURFACE
 if(roundedLogSide)sunT*=smoothstep(-.035,.09,shadowNdl);
#endif
 vec3 diffuseN=cel?Ng:N;
 float aov=volAO(wp,Ng);
 vec3 hemi=mix(uGndCol,uSkyCol,diffuseN.y*.5+.5)*uAmbI*(uFa.w>.5?1.:1.42);
 // Subtle warm-cool urban canyon bounce so dark night facades read crisply
 vec3 canyonFill=uUrbanGlow*(.28+.32*(1.-abs(diffuseN.y)))*uNight;
 vec3 lf=urbanLightField(wp,diffuseN);
 vec3 loc=localLights(wp,diffuseN,V,s.rough,s.spec);
 vec3 diff=uSunCol*sunT*mix(.66,1.,aov)+(hemi+canyonFill)*aov+lf;
 if(cel){
  vec3 cool=mix(vec3(.91,.98,1.10),vec3(1.),sunT);
  diff=uSunCol*vec3(1.08,1.02,.93)*sunT*mix(.66,1.,aov)+(hemi+canyonFill)*cool*aov+lf;
 }
#ifdef LEGACY_CITY_IRRADIANCE
 // Art-directed irradiance on the existing city light contract. Only diffuse
 // sunlight uses a soft geometric-normal band: the original bump, specular,
 // reflection, local lamps and emissive paths remain untouched.
 if(uFa.w>.5){
  float width=min(.19,max(.065,.65*fwidth(ndg)));
  float lo=smoothstep(.22-width,.22+width,ndg);
  float hi=smoothstep(.68-width,.68+width,ndg);
  float bands=mix(mix(0.,.54,lo),1.,hi);
  float diffuseSun=mix(sunT,bands*sh*uFa.w,.66);
  // Preserve fractional occluder visibility and the old direction-off
  // diagnostic; never introduce an unoccluded contribution through shadows.
  float moon=smoothstep(.52,1.,uNight);
  vec3 sunTint=mix(vec3(1.06,1.01,.93),vec3(.83,.88,.95),moon);
  vec3 ambientTint=mix(vec3(.96,.97,1.03),vec3(.78,.90,1.03),1.-clamp(ndg*sh,0.,1.));
  vec3 indirect=hemi*ambientTint*mix(.91,.82,moon);
  // Modest warm ground bounce, attenuated after sunset; cool sky fill
  // remains tied to the existing hemisphere palette and occupancy AO.
  indirect+=uGndCol*uAmbI*vec3(.14,.055,.012)*(1.-abs(Ng.y))*(1.-moon*.9);
  diff=uSunCol*sunTint*diffuseSun*mix(.58,1.,aov)+(indirect+canyonFill)*aov+lf;
 }
#endif
 vec3 H=normalize(uSunDir+V);
 float nh=max(dot(N,H),0.);
 vec3 R=reflect(-V,N);
 vec3 envR=skyEnv(R);
 // Ground & wet road reflections pick up nearby urban light field softly
 if(uFb.z>.5&&uLampOn>.01&&Ng.y>.7&&uWetness>.05){
  vec2 ruv=(wp.xz+R.xz*2.8-uLFRect.xy)/uLFRect.zw;
  if(ruv.x>0.&&ruv.x<1.&&ruv.y>0.&&ruv.y<1.){
   envR+=texture(uLightField,ruv).rgb*uLampOn*uWetness*1.15;
  }
 }
 if(s.F0.x>=0.){
  // Physically grounded creative material path: energy-conserving diffuse, colored metallic Fresnel,
  // and derivative-derived anisotropic tangent highlight for directional brushed/rolled metal.
  vec3 col=s.alb*diff*s.ao*(1.-s.metal*.88)+s.alb*loc*(1.-s.metal*.72);
  float ndv=max(dot(N,V),0.);
  vec3 F=s.F0+(vec3(1.)-s.F0)*pow(1.-ndv,5.);
  float sp=pow(nh,mix(10.,240.,1.-s.rough))*(1.-s.rough);
  if(s.aniso>.01){
   vec3 dp1=dFdx(wp),dp2=dFdy(wp);
   vec2 duv1=dFdx(uv),duv2=dFdy(uv);
   float detUV=duv1.x*duv2.y-duv1.y*duv2.x;
   vec3 fallbackT=abs(N.y)<.9?cross(vec3(0.,1.,0.),N):vec3(1.,0.,0.);
   vec3 rawT=abs(detUV)>1e-8?(dp1*duv2.y-dp2*duv1.y)/detUV:fallbackT;
   vec3 T=rawT-N*dot(rawT,N);
   float tLen=length(T);
   T=tLen>1e-5?T/tLen:normalize(fallbackT);
   vec3 B=normalize(cross(N,T));
   float ax=max(.055,s.rough*(1.+s.aniso*1.65));
   float ay=max(.032,s.rough*(1.-s.aniso*.65));
   float ht=dot(H,T),hb=dot(H,B),hn=max(nh,.001);
   float denom=(ht*ht)/(ax*ax)+(hb*hb)/(ay*ay)+hn*hn;
   float anisoD=(1./(3.14159*ax*ay*denom*denom+.001))*.15;
   sp=mix(sp,anisoD,clamp(s.aniso*1.15,0.,1.));
   vec3 envSmear=.5*(skyEnv(reflect(-V,normalize(N+T*.11*s.aniso)))+skyEnv(reflect(-V,normalize(N-T*.11*s.aniso))));
   envR=mix(envR,envSmear,s.aniso*.55);
  }
  col+=uSunCol*sp*F*sunT*mix(1.15,2.25,s.metal);
  col+=envR*F*pow(clamp(1.-s.rough,0.,1.),1.25)*aov*s.ao*mix(1.0,1.45,s.metal);
  return paintedSurface(col,s,sunT,aov,Ng)+s.emis;
 }
 vec3 col=s.alb*diff*s.ao*(1.-s.metal*.82)+s.alb*loc*(1.-s.metal*.65);
 float sp=pow(nh,mix(8.,200.,1.-s.rough))*(1.-s.rough);
 col+=uSunCol*sp*s.spec*sunT*mix(1.,s.alb.r*2.8+.25,s.metal);
 float fr=s.spec+(1.-s.spec)*pow(1.-max(dot(N,V),0.),5.);
 col+=envR*fr*(1.-s.rough)*aov*mix(vec3(1.),s.alb*1.75,s.metal);
 return paintedSurface(col,s,sunT,aov,Ng)+s.emis;}
vec3 finishCol(vec3 col,vec3 wp){
 if(uFc.z>.5){
  float d=max(0.,length(uCam-wp)-26.);
  float f=1.-exp(-d*uFogDen*exp(-max(wp.y,0.)*.018));
  col=mix(col,uFogCol,clamp(f,0.,.78));
 }
 if(uFc.w>.5&&uFc.z>.5){
  float mist=smoothstep(16.,90.,length(wp-uCam))*(1.-uNight)*(uFc.w>1.5?.20:.08);
  col=mix(col,vec3(.50,.73,.83),mist);
 }
 vec3 x=col*uExposure;
 x=clamp((x*(2.51*x+.03))/(x*(2.43*x+.59)+.14),0.,1.);
 return pow(x,vec3(1./2.2));}
`;

const URBAN_PATTERNS = /* glsl */`
void concreteMat(inout S s,vec3 wp,vec2 uv,float fp){
 float pw=2.4,ph=1.2;
 vec2 cell=floor(uv/vec2(pw,ph));
 vec2 f=fract(uv/vec2(pw,ph));
 float dj=min(min(f.x*pw,(1.-f.x)*pw),min(f.y*ph,(1.-f.y)*ph));
 float lw=.024;
 float vis=uFa.z>.5?clamp(lw/(fp*1.7),0.,1.):1.;
 float seam=smoothstep(0.,lw,dj);
 float rnd=h21(cell+3.7);
 float lowf=vn3(wp*.25)-.5;
 s.alb*=(.90+.18*rnd)*(1.+.14*lowf);
 s.alb*=mix(.82,1.,mix(1.,seam,vis*(uFa.y>.5?1.:.35)));
 float g=fbmL(uv,5.5,fp,3);
 s.alb*=1.+.045*g;
 // Subtle rain/base weathering near street level
 float gr=(1.0 - smoothstep(.2,2.2,wp.y))*(.45+.55*vn(vec2(uv.x*1.6,wp.y*1.4)));
 s.alb*=mix(vec3(1.),vec3(.74,.75,.76),gr*.42);
 if(uFa.y>.5)s.h=(seam-.8)*.0055*vis+g*.0018;
 s.rough=.86;s.spec=.04;}

void claddingMat(inout S s,vec3 wp,vec2 uv,float fp){
 float tw=.48,th=.22;
 float row=floor(uv.y/th),fy=fract(uv.y/th);
 float off=mod(row,2.)*.5*tw;
 float col=floor((uv.x+off)/tw),fx=fract((uv.x+off)/tw);
 float dj=min(min(fx*tw,(1.-fx)*tw),min(fy*th,(1.-fy)*th));
 float lw=.014;
 float vis=uFa.z>.5?clamp(lw/(fp*1.8),0.,1.):1.;
 float joint=smoothstep(0.,lw,dj);
 float rnd=h21(vec2(col,row)+9.1);
 vec3 tc=s.alb*(.86+.26*rnd);
 tc*=1.+.12*(vn3(wp*.35)-.5);
 s.alb=mix(tc*.68,tc,mix(.92,joint,vis*(uFa.y>.5?1.:.35)));
 float g=fbmL(uv,10.,fp,3);
 if(uFa.y>.5)s.h=(joint-.75)*.0045*vis+g*.0012;
 s.rough=.62;s.spec=.08;}

void metalMat(inout S s,vec3 wp,vec2 uv,float fp){
 float g=fbmL(vec2(uv.x*14.,uv.y*2.2),1.,fp,3);
 float lowf=vn3(wp*.8)-.5;
 s.alb*=1.+.14*lowf+.05*g;
 if(uFa.y>.5)s.h=g*.0008;
 s.rough=.36;s.spec=.34;s.metal=.62;}

void spandrelMat(inout S s,vec3 wp,vec2 uv,float fp){
 float lowf=vn3(wp*.25)-.5;
 s.alb*=1.+.08*lowf;
 s.rough=.18;s.spec=.18;s.metal=.10;}

void glassMat(inout S s,vec3 wp,vec2 uv,vec3 Ng,float fp,float seed,float emis,float warmBias){
 // Architectural recessed glass: reflective exterior + real interior room hierarchy when uFb.w (interior) is ON
 s.alb=s.alb*.42;
 s.rough=.09;s.spec=.24;s.metal=.06;
 if(uFb.w>.5){
  // Interior floor/ceiling depth gradient + subtle office blinds/structural partition inside real recessed pane
  float roomY=fract(wp.y*.31);
  float blind=smoothstep(.42,.92,vn(vec2(uv.x*.55+seed*19.,wp.y*.45)));
  float blindSlat=.86+.14*sin(uv.y*24.+seed*11.);
  float band=.44+.56*smoothstep(.16,.84,roomY);
  // Subtle interior ceiling fixture strips + lower desk shadow
  float ceilStrip=smoothstep(.74,.92,roomY)*(.62+.38*sin(uv.x*4.2+seed*17.));
  float subDiv=1.-.34*smoothstep(.90,1.,fract(uv.x*.65+seed*7.));
  // Night / dusk lit rooms (gated by lights flag + uLampOn + per-room occupancy emis)
  if(uFb.z>.5&&uLampOn>.01&&emis>.05){
   vec3 warmCol=vec3(1.00,.62,.26);
   vec3 coolCol=vec3(.58,.82,1.02);
   vec3 roomCol=mix(coolCol,warmCol,warmBias);
   // Occasional subtle amber/coral interior accent in commercial windows
   float accent=step(.86,h11(seed*97.3));
   roomCol=mix(roomCol,vec3(1.0,.76,.44),accent*.40);
   float occ=emis*uLampOn;
   float glow=(.44*band+.56*ceilStrip)*subDiv*blindSlat*(1.-.42*blind);
   s.emis+=roomCol*occ*(.38+glow*.96);
  }else{
   // Unlit interior reads deep dark slate-navy, not flat grey
   s.alb*=mix(.32,.52,1.-uNight);
  }
 }
 // Subtle glass wave distortion for skyscraper realism
 if(uFa.y>.5){
  float w=vn(uv*.65+seed*11.)-.5;
  s.h=w*.0012;
 }
}

void asphaltMat(inout S s,vec3 wp,vec2 uv,float fp){
 float g1=fbmL(wp.xz,6.5,fp,4);
 float g2=fbmL(wp.xz,24.,fp,3);
 float wear=smoothstep(.2,.8,vn(wp.xz*.18+4.2));
 s.alb*=(.82+.32*wear)*(1.+.09*g1+.05*g2);
 // Subtle lane tire polish & urban night dampness
 float puddle=smoothstep(.42,.74,vn(wp.xz*.28+1.7)+.25*g1)*uWetness;
 s.rough=mix(.84,.22,puddle);
 s.spec=mix(.04,.16,puddle);
 if(uFa.y>.5)s.h=(g1*.0032+g2*.0014)*(1.-puddle*.75);}

void sidewalkMat(inout S s,vec3 wp,vec2 uv,float fp){
 float sz=.60;
 vec2 f=fract(wp.xz/sz),cid=floor(wp.xz/sz);
 float dj=min(min(f.x,1.-f.x),min(f.y,1.-f.y))*sz;
 float lw=.014;
 float vis=uFa.z>.5?clamp(lw/(fp*1.7),0.,1.):1.;
 float gap=smoothstep(0.,lw,dj);
 float rnd=h21(cid+5.3);
 s.alb*=(.88+.22*rnd)*mix(.76,1.,mix(.92,gap,vis*(uFa.y>.5?1.:.35)));
 float damp=smoothstep(.52,.82,vn(wp.xz*.35+9.))*uWetness*.55;
 s.rough=mix(.82,.34,damp);
 s.spec=mix(.035,.10,damp);
 if(uFa.y>.5)s.h=(gap-.8)*.004*vis+fbmL(wp.xz,12.,fp,2)*.0015;}

void tactileMat(inout S s,vec3 wp,vec2 uv,float fp){
 float p=.075;
 vec2 f=fract(wp.xz/p)-.5;
 float stud=(1.0 - smoothstep(.18,.34,length(f)));
 float vis=uFa.z>.5?clamp(p/(fp*3.5),0.,1.):1.;
 s.alb*=mix(.92,1.08,stud*vis);
 if(uFa.y>.5)s.h=stud*.006*vis;
 s.rough=.66;s.spec=.06;}

void signEmisMat(inout S s,vec3 wp,vec2 uv,float fp,float seed,float emis){
 // Backlit Tokyo lightbox: dark perimeter border + crisp graphic/typography rhythm bands
 // so commercial signs read like real Japanese illuminated signs instead of flat blocks.
 float bx=min(fract(uv.x*.35),1.-fract(uv.x*.35));
 float by=min(fract(uv.y*.45),1.-fract(uv.y*.45));
 float glyph=smoothstep(.28,.72,vn(vec2(uv.x*3.6+seed*19.,uv.y*4.8+seed*11.)));
 float stripe=.68+.32*sin(uv.y*9.5+seed*29.);
 vec3 base=s.alb;
 float on=uFb.z>.5?uSignOn*max(emis,.65):0.;
 s.alb=base*.36;
 s.rough=.28;s.spec=.14;
 if(on>.01){
  // Rich hue contrast with crisp darker graphic bands
  vec3 glow=mix(base*.55,base*1.35+vec3(.03),glyph)*stripe*(.82+.18*smoothstep(0.,.08,min(bx,by)));
  s.emis=glow*on*1.55;
 }}

void lampEmisMat(inout S s,vec3 wp,float seed,float emis){
 float on=uFb.z>.5?max(uLampOn,.12)*max(emis,.5):0.;
 // Slow pulse for rooftop aviation beacons (y > 30m)
 float pulse=wp.y>30.?(0.35+0.65*smoothstep(-0.2,0.5,sin(uTime*2.4+seed*12.))):1.0;
 s.alb=s.alb*.35;
 s.rough=.25;s.spec=.15;
 if(on>.01)s.emis=s.alb*3.2*on*pulse+s.alb*1.4*on*pulse;}

void roofMembraneMat(inout S s,vec3 wp,vec2 uv,float fp){
 float g=fbmL(wp.xz,3.2,fp,3);
 float seam=smoothstep(0.,.03,min(fract(wp.x*.5),1.-fract(wp.x*.5)));
 s.alb*=(.90+.18*g)*mix(.86,1.,seam);
 s.rough=.90;s.spec=.025;
 if(uFa.y>.5)s.h=g*.0025;}

void woodAccentMat(inout S s,vec3 wp,vec2 uv,float fp,float seed){
 float g=fbmL(vec2(uv.x*2.2+seed*9.,uv.y*16.),1.,fp,3);
 float slat=smoothstep(0.,.14,fract(uv.x*8.));
 s.alb*=(.86+.26*g)*mix(.72,1.,slat);
 s.rough=.64;s.spec=.055;
 if(uFa.y>.5)s.h=slat*.003+g*.0012;}

void vehicleBodyMat(inout S s,vec3 wp,vec2 uv,float fp){
 s.rough=.22;s.spec=.26;s.metal=.35;
 float g=fbmL(uv,6.,fp,2);
 s.alb*=1.+.04*g;}

// ---- CREATIVE LOCAL-ANCHORED REALISM MATERIALS (vSem.w >= 0.5) ----
// Purely driven by local metric uv, deterministic per-child seed, and packed surfaceMode.
// Never reads world wp for intrinsic pattern; never draws panel-level fake seams on real sub-parts.

#ifdef CREATIVE_WOOD_SWATCH
uniform float uWoodSwatchMix;
uniform sampler2D uWoodSide,uWoodEnd;
// Set before material dispatch to keep derivatives defined across face edges.
vec2 woodUvDx,woodUvDy;
vec2 observedWood(vec2 uv,float seed,bool endFace,vec2 dx,vec2 dy){
 vec2 phase=vec2(h11(seed*191.+7.),h11(seed*213.+13.));
 if(endFace){
  vec2 scale=vec2(2.25,1.7);
  vec2 q=vec2(.37,.55)+vec2(uv.x-.11,uv.y)*scale+(phase-.5)*.055;
  float inside=1.-smoothstep(.36,.49,max(abs(q.x-.5),abs(q.y-.5)));
  return vec2(textureGrad(uWoodEnd,q,dx*scale,dy*scale).r,inside);
 }
 vec2 scale=vec2(.58,3.2);
 vec2 q=uv*scale+phase;
 float fiber=textureGrad(uWoodSide,q,dx*scale,dy*scale).r;
 float broad=textureGrad(uWoodSide,q*.49+vec2(.43,.17),dx*scale*.49,dy*scale*.49).r;
 return vec2(mix(fiber,broad,.26),1.);
}
#endif
void creativeWoodMat(inout S s,vec2 uv,float fp,float seed,float finishIdx,bool isSubpart,bool solidPattern,bool isEndGrain,bool paint,vec2 foot,float distanceM){
 float h1=h11(seed*53.1+1.7),h2=h11(seed*91.7+3.1),h3=h11(seed*137.3+7.9);
 float pSeed=seed;
 float boardSeam=1.;
 float visSeam=0.;
 int fi=int(floor(finishIdx+.5));
 bool craft=paint&&craftLayer(1.);
 if(solidPattern&&!isSubpart&&!craft){
  // Solid timber board: distinct horizontal edge-glued planks (different from real vertical slats)
  float pw=.22;
  float pi=floor(uv.y/pw),fy=fract(uv.y/pw);
  float dEdge=min(fy*pw,(1.-fy)*pw);
  float lw=.0055;
  visSeam=uFa.z>.5?clamp(lw/(fp*1.7),0.,1.):1.;
  boardSeam=smoothstep(0.,lw,dEdge);
  pSeed=fract(seed+h11(pi*19.3+seed*41.7)*.73);
  float pTone=.91+.18*h11(pi*31.1+seed*23.9);
  s.alb*=pTone*mix(.76,1.,mix(1.,boardSeam,visSeam));
 }else{
  // True wood bar/slat: stable per-member warm/cool color shift, ZERO fake internal slat lines
  vec3 tint=vec3(1.+(h1-.5)*.14,1.+(h2-.5)*.09,1.-(h1-.5)*.15);
  s.alb*=tint*(.89+.20*h3);
 }
 // B1: Respect local metric long axis uv.x with two-scale curved & forked grain (no straight stripes)
 float u=uv.x,v=uv.y;
 float bend=fbmL(vec2(u*.55+pSeed*13.,v*1.4+pSeed*5.),1.,fp,3);
 float fork=fbmL(vec2(u*1.7+bend*1.2+pSeed*19.,v*4.2+pSeed*9.),1.,fp,3);
 float ringPhase=(v*19.+bend*3.1+fork*1.15+pSeed*6.283)*6.2832;
 float ring=pow(.5+.5*sin(ringPhase),1.75);
 // R1/B2: End-grain strictly from local grainAxis face bit (aSem.w bit 6), never world Y
 if(isEndGrain){
  vec2 ec=vec2(fract(u*.65+pSeed*3.1)-.5,fract(v*.65+pSeed*5.7)-.5)*2.0;
  vec2 pith=vec2((h1-.5)*.45,(h2-.5)*.45);
  float er=length(ec-pith);
  float eRing=pow(.5+.5*sin((er*28.+fork*1.8+pSeed*9.1)*6.2832),1.5);
  ring=mix(ring,eRing,.82);
 }
 if(!paint&&uFc.w>.5){
  // Preserve distinct organic wood grain in hand-painted cel mode instead of washing to flat tone
  float stroke=smoothstep(.34,.74,vn(vec2(u*1.35+pSeed*7.,v*8.5+bend*1.8)));
  ring=mix(ring,stroke*.82+.10,uFc.w>1.5?.48:.30);
  s.alb*=mix(vec3(1.),vec3(1.12,1.04,.90),uFc.w>1.5?.28:.14);
 }
 if(craft){
  // The bake already puts the wood fiber along local u on every long face.
  // Width and centerline change slowly along the board, including tilted wood.
  float fade=craftDetail(foot,vec2(.78,5.6),distanceM);
  float across=abs(v);
  float curve=(vn(vec2(u*.90+pSeed*13.,pSeed*7.1))-.5)*.29;
  vec2 grainKnot=vec2(mix(.26,.71,h1),mix(.10,.32,h3));
  vec2 delta=vec2(u,across)-grainKnot;
  float eye=length(delta*vec2(.56,1.));
  float width=mix(3.1,5.6,vn(vec2(u*.63+pSeed*8.3,across*.45+7.9)));
  float flow=across+curve+.062*tanh(delta.y*13.)*exp2(-eye*10.);
  float brush=vn(vec2(u*.78,flow*width)+pSeed*21.7);
  float broken=smoothstep(.27,.77,vn(vec2(u*1.24,across*2.7)+pSeed*9.3));
  float knotRing=exp2(-abs(eye-.079)*36.)*step(.38,h2);
  float pigment=smoothstep(.31,.78,brush)*mix(.23,1.,broken)+knotRing*.42;
  if(isEndGrain){
   vec2 center=vec2(.10,.11)+(vec2(h1,h2)-.5)*.095;
   float radius=length((abs(uv)-center)*vec2(1.,.82));
   pigment=.5+.5*sin(radius*20.+vn(uv*2.1+pSeed*3.)*1.4);
   fade=craftDetail(foot,vec2(3.2),distanceM);
  }
  ring=clamp(.20+(pigment-.39)*.64*fade,.04,.66);
  // Amber undercoat with a restrained alternating warmth per true plank.
  float warmth=(h2-.5)*.105;
  s.alb*=vec3(1.16+warmth,1.065,.91-warmth)*(1.+(h3-.5)*.06);
 }else if(paint){
  float mark=paintMark(vec2(u,v+bend*.065),foot,vec2(.90,.14),pSeed,distanceM);
  if(isEndGrain){
   float radial=length(uv-vec2(h1,h2)*.15);
   float wave=(.5+.5*sin(radial*42.+bend*.7));
   mark=mix(mark,wave-.5,.72*(1.-smoothstep(.014,.045,fp))*(1.-smoothstep(6.,40.,distanceM)));
  }
  ring=clamp(.21+mark*.62+bend*.085,0.,1.);
  s.alb*=paintPigment(uv,pSeed,.13,vec3(1.22,1.055,.84));
 }
 float fibers=paint?0.:fbmL(vec2(u*2.8+pSeed*11.,v*48.+pSeed*29.),1.,fp,3);
 // B2: Sparse deterministic resinous pin-knot (non-uniformly placed per plank/member)
 vec2 knotCell=floor(vec2(u*.75+pSeed*11.3,v*2.6+pSeed*5.9));
 float knotChance=h21(knotCell+pSeed*71.3);
 vec2 knotCenter=vec2(.20+h21(knotCell+3.1)*.60,.25+h21(knotCell+7.7)*.50);
 vec2 kd=vec2((fract(u*.75+pSeed*11.3)-knotCenter.x)*.32,fract(v*2.6+pSeed*5.9)-knotCenter.y);
 float knot=exp(-dot(kd,kd)*190.)*step(.78,knotChance)*(isEndGrain?.25:1.);
 if(craft){
  float fade=craftDetail(foot,vec2(3.,5.5),distanceM);
  vec2 center=vec2(mix(.26,.71,h1),mix(.10,.32,h3));
  float radius=length((vec2(u,abs(v))-center)*vec2(.56,1.));
  knot=isEndGrain?0.:.46*step(.38,h2)*(1.-smoothstep(.012,.065,radius))*fade;
 }else if(paint)knot*=.68*(1.-smoothstep(.013,.040,fp));
 float chatter=paint?0.:sin(u*52.+pSeed*19.)*.012*(uFa.z>.5?clamp(.018/(fp*2.2),0.,1.):1.);
 float colorGrain=ring,colorKnot=knot,colorFiber=fibers;
#ifdef CREATIVE_WOOD_SWATCH
 if(uWoodSwatchMix>.5&&mod(floor((vSem.w+.5)/32.),2.)<.5){
  vec2 realWood=observedWood(uv,seed,isEndGrain,woodUvDx,woodUvDy);
  float blend=.90*realWood.y*(1.-smoothstep(14.,33.,length(uCam-vW)));
  colorGrain=mix(ring,clamp(.41+(realWood.x-.50)*1.75,.05,.83),blend);
  colorKnot*=1.-blend;
  colorFiber*=1.-blend;
 }
#endif
 vec3 earlyWood=s.alb*1.11;
 vec3 lateWood=s.alb*vec3(.70,.64,.57);
 s.alb=mix(earlyWood,lateWood,colorGrain*.80)*(1.+.075*colorFiber+chatter);
 s.alb=mix(s.alb,s.alb*vec3(.48,.39,.31),colorKnot*.68);
 // R2/B3: Backward-compatible wood craft finishes: 0=natural_grain(raw), 1=planed_varnish(legacy glossy), 2=planed(satin)
 if(fi==0){
  s.rough=clamp(mix(.68,.88,ring)+fibers*.05,.62,.92);
  s.spec=.036;
 }else if(fi==1){
  s.rough=clamp(mix(.18,.34,ring),.16,.38);
  s.spec=.082;
 }else{
  s.rough=clamp(mix(.46,.66,ring),.42,.70);
  s.spec=.050;
 }
 s.F0=vec3(s.spec);
 s.metal=0.;
 s.ao*=1.-knot*.20;
 if(uFa.y>.5){
  float hPlank=(solidPattern&&!isSubpart&&!craft)?(boardSeam-1.)*.0024*visSeam:0.;
  float hDepth=fi==0?.0016:(fi==1?.0005:.0010);
  s.h=hPlank+(ring-.5)*hDepth+fibers*(hDepth*.85)-knot*.0018;
 }
}

void creativeTileMat(inout S s,vec2 uv,float fp,float seed,float finishIdx,bool isSubpart,bool solidPattern,bool paint,vec2 foot,float distanceM){
 float bSeed=seed;
 float joint=1.,vis=0.;
 bool glazed=finishIdx>.5;
 if(solidPattern&&!isSubpart){
  // Solid panel legal running-bond terracotta brick texture (local-anchored)
  float tw=.45,th=.22,lw=.015;
  float row=floor(uv.y/th),fy=fract(uv.y/th);
  float off=mod(row,2.)*.5*tw;
  float col=floor((uv.x+off)/tw),fx=fract((uv.x+off)/tw);
  float dj=min(min(fx*tw,(1.-fx)*tw),min(fy*th,(1.-fy)*th));
  vis=uFa.z>.5?clamp(lw/(fp*1.7),0.,1.):1.;
  joint=smoothstep(0.,lw,dj);
  bSeed=h21(vec2(col,row)+vec2(seed*37.1,seed*19.7));
 }
 // C1/C2: Per-brick deterministic kiln firing variation (calibrated 3-8% value shift + subtle warm/cool mottling)
 float h1=h11(bSeed*47.3+2.1),h2=h11(bSeed*89.1+5.7),h3=h11(bSeed*131.7+9.3);
 float kilnVal=mix(.94,1.06,h1); // ~+-6% within calibrated 3-8% band
 vec3 kilnTint=vec3(1.+(h1-.5)*.10,1.+(h2-.5)*.07,1.+(h3-.5)*.08);
 float flash=(vn(uv*2.1+bSeed*17.)-.5)*.10;
 float grit=paint?paintMark(uv,foot,vec2(.32,.10),bSeed,distanceM):fbmL(uv+bSeed*13.,42.,fp,3);
 // Non-periodic sparse micro-pores (masked by low-freq patch, never regular grid)
 float poreMask=smoothstep(.52,.88,vn(uv*11.3+bSeed*19.7));
 float pores=paint?0.:smoothstep(.78,.94,vn(uv*64.+bSeed*41.))*poreMask;
 float wireCut=paint?0.:fbmL(vec2(uv.x*5.2+bSeed*7.,uv.y*42.),1.,fp,2);
 bool craft=paint&&craftLayer(2.);
 if(craft){
  // Each actual brick seed owns its kiln shade. A wash crosses the face
  // in local meters without drawing joints or bridging openings.
  float warm=(h2-.5)*.21;
  kilnVal=mix(.86,1.14,h1);
  kilnTint=vec3(1.24+warm,.98,.82-warm);
  vec2 q=uv*1.45+vec2(bSeed*19.1,bSeed*11.7);
  float fade=craftDetail(foot,vec2(2.15),distanceM);
  flash=(vn(q)-.5)*.16*fade;
  grit=(smoothstep(.28,.76,vn(q*1.54+6.7))-.5)*.34*fade;
 }else if(paint){
  kilnVal=mix(.85,1.14,h1);
  kilnTint*=paintPigment(uv,bSeed,.13,vec3(1.23,.94,.82));
 }
 vec3 brickCol=s.alb*kilnTint*kilnVal*(1.+flash+(paint?.14:.075)*grit+.028*wireCut-pores*.18);
 float faceRough=glazed?.20:mix(.76,.92,clamp(.5+.5*grit+pores*.4,0.,1.));
 if(craft)faceRough=glazed?.24:.84;
 if(solidPattern&&!isSubpart){
  vec3 mortarCol=mix(vec3(.62,.60,.56),s.alb*.46,.20)*(1.+.07*grit);
  float mMix=mix(1.,joint,vis*(uFa.y>.5?1.:.45));
  s.alb=mix(mortarCol,brickCol,mMix);
  s.rough=mix(.94,faceRough,mMix);
  s.spec=mix(.025,glazed?.08:.042,mMix);
  s.ao*=mix(.86,1.-pores*.16,mMix);
  if(uFa.y>.5)s.h=(joint-.85)*.0048*vis+(glazed?wireCut*.0005:(grit*.0018-pores*.0022+wireCut*.0007))*mMix;
 }else{
  // Real independent brick unit: ZERO fake internal mortar seams!
  s.alb=brickCol;
  s.rough=faceRough;
  s.spec=glazed?.08:.042;
  s.ao*=1.-pores*.16;
  if(uFa.y>.5)s.h=glazed?wireCut*.0005:(grit*.0018-pores*.0022+wireCut*.0007);
 }
 s.F0=vec3(s.spec);
 s.metal=0.;
}

#ifdef CREATIVE_STONE_SURFACE
// A distinct stone surface, not the old ceramic lattice. Broad chipped
// mineral patches and a few muted mineral inclusions, all metric & local.
void creativeStoneMat(inout S s,vec2 uv,float fp,float seed,float finishIdx,bool paint,vec2 foot,float distanceM){
 float coarse=fbmL(uv+seed*17.,3.8,fp,3);
 float grain=fbmL(uv+vec2(seed*9.,seed*23.),29.,fp,2);
 float inclusion=smoothstep(.41,.64,fbmL(uv+seed*31.,10.8,fp,3));
 float grainFade=1.-smoothstep(.018,.065,fp);
 bool roughStone=finishIdx<.5||finishIdx>1.5;
 float tone=(coarse-.5)*(roughStone?.29:.13)+(grain-.5)*.14*grainFade;
 vec3 mineral=mix(vec3(.90,.95,1.06),vec3(1.09,1.03,.91),clamp(coarse+.20*(seed-.5),0.,1.));
 s.alb=s.alb*mineral*(1.+tone-(.045+.07*grainFade)*inclusion);
 s.rough=roughStone?.95:.86;s.spec=roughStone?.022:.035;
 s.h=(coarse-.5)*.0028+(grain-.5)*.0008*grainFade;
 s.ao*=1.-.055*inclusion;
}
#endif
void creativeConcreteMat(inout S s,vec2 uv,float fp,float seed,float finishIdx,bool isSubpart,bool solidPattern,bool paint,vec2 foot,float distanceM){
 float h1=h11(seed*43.7+1.3),h2=h11(seed*83.9+4.9);
 float sand=paint?paintMark(uv,foot,vec2(.72,.26),seed,distanceM):fbmL(uv+seed*7.,46.,fp,3);
 float fineSand=paint?0.:fbmL(uv+seed*23.,110.,fp,2);
 float agg=paint?vn(uv*1.9+seed*7.)-.5:fbmL(uv+seed*3.,5.2,fp,3);
 // Fine architectural concrete pinholes / air-bubble bug-holes (scaled to real mm-cm range)
 float pores=paint?0.:smoothstep(.78,.93,vn(uv*72.+seed*19.))*smoothstep(.48,.86,vn(uv*15.+seed*11.));
 int fi=int(floor(finishIdx+.5));
 if(paint&&craftLayer(4.)){
  // Pigment belongs to the surface. Lighting alone applies time-of-day color.
  float wash=vn(uv*.79+vec2(seed*21.1,seed*9.3))-.5;
  float fade=craftDetail(foot,vec2(2.4,1.7),distanceM);
  vec2 q=uv*vec2(1.6,1.35)+vec2(seed*7.7,seed*19.);
  q.y+=(vn(q*.46+5.)-.5)*.55;
  float sweep=(smoothstep(.21,.76,vn(q))-.5)*fade;
  if(fi<2){
   s.alb*=vec3(1.24,1.24,1.13)*(1.+.23*wash+.20*sweep);
   sand=sweep;agg=wash;
  }else{
   bool plaster=fi==2;
   float tone=1.+wash*(plaster?.23:.090)+sweep*(plaster?.20:fi==3?.125:.055);
   s.alb*=tone*(plaster?vec3(1.20,1.16,1.04):vec3(1.10));
   s.rough=plaster?.79:fi==3?.73:fi==4?.44:.25;
   s.spec=plaster?.045:fi==3?.038:fi==4?.070:.115;
   s.F0=vec3(s.spec);
   if(uFa.y>.5)s.h=sweep*(plaster?.00085:.00020);
   return;
  }
 }else if(paint){
  s.alb*=paintPigment(uv,seed,.20,vec3(1.22,1.28,1.19));
  s.alb*=1.+.13*sand+.14*agg;
 }
 if(fi==0){
  // Raw sand-aggregate & micro-pore concrete
  s.alb*=(.94+.12*h1)*(1.+.085*agg+.075*sand+.04*fineSand-pores*.24);
  s.rough=clamp(.88+.06*sand+pores*.05,.78,.96);
  s.spec=.032;
  s.ao*=1.-pores*.20;
  if(uFa.y>.5)s.h=agg*.0014+sand*.0013+fineSand*.0006-pores*.0024;
 }else if(fi==1){
  // Architectural precast formwork concrete: batch tone + tie-rod dimples; ZERO fake grid on real precast sub-parts
  float seam=1.,vis=0.;
  if(solidPattern&&!isSubpart){
   float pw=1.1,ph=.8,lw=.016;
   vec2 f=fract(uv/vec2(pw,ph));
   float dj=min(min(f.x*pw,(1.-f.x)*pw),min(f.y*ph,(1.-f.y)*ph));
   vis=uFa.z>.5?clamp(lw/(fp*1.7),0.,1.):1.;
   seam=smoothstep(0.,lw,dj);
  }
  vec2 tc=fract((uv+vec2(.25,.20))/vec2(.55,.40))-.5;
  float tieR=length(tc*vec2(.55,.40));
  float tieHole=1.-smoothstep(.010,.018,tieR);
  float tieVis=uFa.z>.5?clamp(.015/(fp*1.8),0.,1.):1.;
  float th=tieHole*tieVis;
  s.alb*=(.93+.14*h1)*(1.+.06*agg+.04*sand-pores*.10-th*.30);
  s.alb*=mix(.78,1.,mix(1.,seam,vis));
  s.rough=clamp(.76+.05*sand,.68,.88);
  s.spec=.046;
  s.ao*=1.-th*.26-pores*.08;
  if(uFa.y>.5)s.h=(seam-1.)*.0038*vis+agg*.0010+sand*.0007-th*.0032-pores*.0012;
 }else if(fi==2){
  // Smooth steel-trowel plaster / skim coat
  float arc=fbmL(vec2(uv.x*2.6+seed*5.,uv.y*1.8+vn(uv*1.5+seed*3.)*.75),1.,fp,3);
  float dust=paint?0.:fbmL(uv+seed*11.,56.,fp,2);
  s.alb*=(.96+.08*h2)*(1.+.065*arc+.024*dust);
  s.rough=clamp(.65+.08*arc,.55,.76);
  s.spec=.054;
  if(uFa.y>.5)s.h=arc*.0010+dust*.00035;
 }else{
  // C4: Independently colored architectural paint: 3=matte, 4=satin, 5=semi-gloss
  // Subtle low-coverage roller stipple & gentle micro-wear (never overwrites user color)
  float stipple=paint?0.:fbmL(uv+seed*13.,74.,fp,2);
  float wave=fbmL(uv+seed*5.,3.4,fp,2);
  float wearMask=smoothstep(.72,.92,vn(uv*6.5+seed*29.))*smoothstep(.55,.85,vn(uv*1.9+seed*11.));
  s.alb*=(.98+.04*h1)*(1.+.018*wave+.020*stipple)*(1.-wearMask*.06);
  if(fi==3){s.rough=clamp(.78+wearMask*.06,.72,.88);s.spec=.038;}
  else if(fi==4){s.rough=clamp(.40+wearMask*.08,.34,.54);s.spec=.070;}
  else{s.rough=clamp(.16+wearMask*.10,.13,.32);s.spec=.115;}
  if(uFa.y>.5)s.h=wave*.00045+stipple*.00048-wearMask*.0003;
 }
 s.F0=vec3(s.spec);
 s.metal=0.;
}

void creativeMetalMat(inout S s,vec2 uv,float fp,float seed,float finishIdx,bool isSubpart,vec2 brushFootprint,bool paint,vec2 foot,float distanceM){
 float h1=h11(seed*59.3+2.7),h2=h11(seed*101.9+6.1);
 vec3 lotTint=vec3(1.+(h1-.5)*.05,1.+(h2-.5)*.04,1.-(h1-.5)*.05);
 s.alb*=lotTint;
 // D2: Keep sparse machining fleck frequency band-limited via metric UV footprint
 float fleckFade=uFa.z>.5?1.-smoothstep(.008,.040,fp):1.;
 float sparseFleck=paint?0.:(smoothstep(.76,.93,vn(uv*28.+seed*17.))-.5)*.06*fleckFade;
 if(paint)s.alb*=paintPigment(uv,seed,.075,vec3(.78,1.09,1.26));
 int fi=int(floor(finishIdx+.5));
 if(fi==0){
  // D1: Fine directional brushed architectural metal (broad soft anisotropic band)
  float streak=paint?paintMark(uv,foot,vec2(.85,.18),seed,distanceM):fbmL(vec2(uv.x*2.4+seed*9.,uv.y*138.+seed*17.),1.,uFc.w>.5?brushFootprint.x:fp,3);
  float micro=paint?0.:fbmL(vec2(uv.x*7.+seed*3.,uv.y*220.+seed*23.),1.,uFc.w>.5?brushFootprint.y:fp,2);
  s.alb*=.96+(paint?.16:.085)*streak+.03*micro+sparseFleck*.5;
  s.rough=clamp(.24+(paint?.13:.065)*streak,.17,.36);
  s.metal=.90;s.aniso=.84;s.spec=.54;
  if(uFa.y>.5)s.h=streak*.00075+micro*.00035;
 }else if(fi==1){
  // Bead-blasted satin matte metal (distinct from concrete via metal=.82 & soft broad F0)
  float peen=paint?paintMark(uv,foot,vec2(.40,.29),seed,distanceM):fbmL(uv+seed*11.,72.,fp,3);
  s.alb*=.96+.075*peen+sparseFleck;
  s.rough=clamp(.44+.05*peen,.38,.54);
  s.metal=.82;s.aniso=.04;s.spec=.34;
  if(uFa.y>.5)s.h=peen*.00075;
 }else if(fi==2){
  // Polished mirror-crisp architectural metal
  float swirl=paint?paintMark(uv,foot,vec2(.90,.33),seed,distanceM):fbmL(uv+seed*5.,14.,fp,2);
  s.alb*=.98+.035*swirl;
  s.rough=clamp(.08+.025*swirl,.05,.13);
  s.metal=.96;s.aniso=0.;s.spec=.84;
  if(uFa.y>.5)s.h=swirl*.0002;
 }else{
  // Industrial mill-rolled metal
  float roll=paint?paintMark(uv,foot,vec2(.78,.21),seed,distanceM):fbmL(vec2(uv.x*1.8+seed*7.,uv.y*22.+seed*13.),1.,fp,3);
  float scale=paint?0.:fbmL(uv+seed*19.,32.,fp,3);
  s.alb*=.92+.12*roll+.05*scale+sparseFleck;
  s.rough=clamp(.35+.09*roll,.24,.50);
  s.metal=.84;s.aniso=.48;s.spec=.42;
  if(uFa.y>.5)s.h=roll*.0011+scale*.00055;
 }
 s.F0=mix(vec3(.04),clamp(s.alb*1.20+vec3(.18),vec3(.20),vec3(.98)),s.metal);
 if(paint)s.F0=clamp(s.F0*vec3(.78,1.08,1.16),vec3(.04),vec3(.98));
}
`;

export const CITY_VS = /* glsl */`
attribute vec3 aCol;attribute vec2 aUv;attribute vec4 aSem;
varying vec3 vW;varying vec3 vN;varying vec3 vC;varying vec2 vUV;flat varying vec4 vSem;
#ifdef CREATIVE_LOG_SURFACE
attribute float aLogSurface;flat varying float vLogSurface;
#endif
void main(){
#ifdef CREATIVE_LOG_SURFACE
 vLogSurface=aLogSurface;
#endif
 vW=position;vN=normal;vC=aCol;vUV=aUv;vSem=aSem;
 gl_Position=projectionMatrix*viewMatrix*vec4(position,1.);
}
`;

export const CITY_INST_VS = /* glsl */`
attribute vec3 aCol;attribute vec2 aUv;attribute vec4 aSem;
attribute vec4 iA; // x, y, z, yaw
attribute vec4 iB; // sx, sy, sz, seed
attribute vec4 iC; // tintR, tintG, tintB, emisMult
varying vec3 vW;varying vec3 vN;varying vec3 vC;varying vec2 vUV;flat varying vec4 vSem;
void main(){
 float c=cos(iA.w),s=sin(iA.w);
 vec3 sp=position*iB.xyz;
 vec3 rp=vec3(c*sp.x+s*sp.z,sp.y,-s*sp.x+c*sp.z);
 vec3 sn=normalize(normal/max(iB.xyz,vec3(.01)));
 vec3 rn=normalize(vec3(c*sn.x+s*sn.z,sn.y,-s*sn.x+c*sn.z));
 vW=iA.xyz+rp;
 vN=rn;
 // If template marked tintable (aSem.w > 0.5), multiply by per-instance tint color
 vC=aSem.w>.5?iC.rgb:aCol;
 vUV=aUv;
 vSem=vec4(aSem.x,iB.w,aSem.z*iC.w,aSem.w);
 gl_Position=projectionMatrix*viewMatrix*vec4(vW,1.);
}
`;

// CELM-02: local metric wash and anisotropic marks, separate from the city light.
// Frequencies and role-dependent strength follow the approved palette prototype.
// Derivatives are supplied from main(), before branching on material identity.
const CREATIVE_PIGMENT = /* glsl */`
bool creativePaintEnabled(){
 return uCreativePaint>.5&&uFc.w>.5&&uFa.x>.5&&uProcTex>.5;
}
bool craftLayer(float bit){return mod(floor(uCreativeCraft/bit),2.)>.5;}
float craftDetail(vec2 foot,vec2 frequency,float distanceM){
 return (1.-smoothstep(5.,37.,distanceM))*(1.-smoothstep(.22,.61,length(foot*frequency)));
}
float paintMark(vec2 uv,vec2 footprint,vec2 size,float seed,float distanceM){
 vec2 q=uv/size+vec2(seed*12.7,seed*27.3);
 q.y+=.62*(vn(vec2(q.x*.85,q.y*.23)+9.1)-.5);
 float fade=(1.-smoothstep(6.,40.,distanceM))*(1.-smoothstep(.23,.67,length(footprint/size)));
 return (smoothstep(.22,.77,vn(q))-.5)*fade;
}
vec3 paintPigment(vec2 uv,float seed,float amp,vec3 roleTint){
 float wash=vn(uv*.65+vec2(seed*29.1,seed*13.4))*2.-1.;
 float warm=vn(uv*.4+vec2(13.7,-7.3)+seed*17.)*2.-1.;
 return roleTint*(1.+amp*(wash*vec3(1.,.9,1.)+warm*vec3(.25,0.,-.25)));
}
`;

export const CITY_FS = /* glsl */`
precision highp float;
varying vec3 vW;varying vec3 vN;varying vec3 vC;varying vec2 vUV;flat varying vec4 vSem;
${CITY_UNIFORMS}${NOISE}${CITY_LIGHTING}${CREATIVE_PIGMENT}${URBAN_PATTERNS}
#ifdef CREATIVE_LOG_SURFACE
flat varying float vLogSurface;
uniform float uRoundLogNormals,uLogSurfaceMaterial;
void logSurfaceFinish(inout S s,vec2 uv,float seed,vec2 foot,float distanceM,float finish){
 bool endFace=vLogSurface>1.5&&vLogSurface<2.5;
 bool side=vLogSurface<1.5;
 float value=dot(s.alb,vec3(.25,.65,.10));
 float warmth=smoothstep(.03,.22,vC.r-vC.g)*smoothstep(.08,.31,vC.r-vC.b);
 float soften=(side?.18:.12)+(side?.24:.13)*warmth;
 vec3 muted=mix(s.alb,vec3(value)*vec3(1.14,.96,.79),soften);
 float wideFiber=paintMark(uv,foot,vec2(.96,.18),seed,distanceM);
 float mantletone=.79+.11*(1.-warmth)+wideFiber*.085;
 float cuttone=endFace?.99:.935;
 s.alb=muted*(side?mantletone:cuttone);
 if(side&&finish<.5)s.h*=.62;
}
#endif
void main(){
 vec3 Ng=normalize(vN);
#ifdef CREATIVE_LOG_SURFACE
 vec3 surfaceCross=cross(dFdx(vW),dFdy(vW));
 roundedLogSide=uRoundLogNormals>.5&&vLogSurface>.5&&vLogSurface<1.5;
 logShadowNormal=Ng;
 if(roundedLogSide&&dot(surfaceCross,surfaceCross)>1e-20){
  vec3 face=normalize(surfaceCross);
  logShadowNormal=dot(face,Ng)<0.?-face:face;
 }
#endif
 float sem=floor(vSem.x+.5);
 float seed=vSem.y;
 float emis=vSem.z;
 float room=vSem.w;
 vec3 wp=vW;vec2 uv=vUV;
 float fp=max(length(dFdx(uv)),length(dFdy(uv)));
 S s;s.alb=vC;s.rough=.82;s.spec=.04;s.h=0.;s.ao=1.;s.emis=vec3(0.);s.metal=0.;s.aniso=0.;s.F0=vec3(-1.);
 vec3 N=Ng;
 // Differentiate before branching on the per-face material. Both signed
 // screen derivatives contribute to the across-grain footprint in cycles.
 vec2 brushFootprint=vec2(138.,220.)*length(vec2(dFdx(uv.y),dFdy(uv.y)));
 bool isCreative=room>=.5&&sem!=3.&&sem!=15.;
 float cCode=floor(room+.5);
 float cFinish=floor(mod(floor(cCode/2.),16.));
 bool cEndGrain=mod(floor(cCode/64.),2.)>.5;
 bool cSubpart=mod(floor(cCode/128.),2.)>.5;
 bool cSolidPat=mod(floor(cCode/256.),2.)>.5;
 bool paint=isCreative&&creativePaintEnabled();
 vec2 uvDx=dFdx(uv),uvDy=dFdy(uv);
 vec2 foot=sqrt(uvDx*uvDx+uvDy*uvDy);
#ifdef CREATIVE_WOOD_SWATCH
 woodUvDx=uvDx;
 woodUvDy=uvDy;
#endif
 float distanceM=paint?length(uCam-wp):0.;
 if(uFa.x>.5&&uProcTex>.5){
  if(sem<.5){if(isCreative)creativeConcreteMat(s,uv,fp,seed,cFinish,cSubpart,cSolidPat,paint,foot,distanceM);else concreteMat(s,wp,uv,fp);}
  else if(sem<1.5){
#ifdef CREATIVE_STONE_SURFACE
   if(isCreative&&mod(floor(cCode/512.),2.)>.5&&mod(cCode,2.)>.5)creativeStoneMat(s,uv,fp,seed,cFinish,paint,foot,distanceM);else
#endif
   if(isCreative)creativeTileMat(s,uv,fp,seed,cFinish,cSubpart,cSolidPat,paint,foot,distanceM);else claddingMat(s,wp,uv,fp);}
  else if(sem<2.5){if(isCreative)creativeMetalMat(s,uv,fp,seed,cFinish,cSubpart,brushFootprint,paint,foot,distanceM);else metalMat(s,wp,uv,fp);}
  else if(sem<3.5)glassMat(s,wp,uv,Ng,fp,seed,emis,room);
  else if(sem<4.5)spandrelMat(s,wp,uv,fp);
  else if(sem<5.5)asphaltMat(s,wp,uv,fp);
  else if(sem<6.5)sidewalkMat(s,wp,uv,fp);
  else if(sem<7.5)tactileMat(s,wp,uv,fp);
  else if(sem<8.5){ s.rough=.65;s.spec=.05; } // paint
  else if(sem<9.5){ // awning
   float st=step(.5,fract(uv.x*2.4));
   s.alb*=mix(.76,1.10,st);s.rough=.86;s.spec=.025;
  }else if(sem<10.5)signEmisMat(s,wp,uv,fp,seed,emis);
  else if(sem<11.5)lampEmisMat(s,wp,seed,emis);
  else if(sem<12.5)roofMembraneMat(s,wp,uv,fp);
  else if(sem<13.5){if(isCreative)creativeWoodMat(s,uv,fp,seed,cFinish,cSubpart,cSolidPat,cEndGrain,paint,foot,distanceM);else woodAccentMat(s,wp,uv,fp,seed);}
  else if(sem<14.5){ s.rough=.92;s.spec=.02; } // bark
  else vehicleBodyMat(s,wp,uv,fp);
 }else{
  s.alb=vC;
  if(sem>9.5&&sem<11.5&&uFb.z>.5)s.emis=vC*uLampOn*1.6;
  if(sem>2.5&&sem<3.5&&uFb.z>.5&&uFb.w>.5&&emis>.05)s.emis=vec3(1.,.8,.55)*emis*uLampOn;
 }
#ifdef CREATIVE_LOG_SURFACE
 if(uLogSurfaceMaterial>.5&&vLogSurface>.5&&isCreative&&sem==13.&&uFa.x>.5&&uProcTex>.5)
  logSurfaceFinish(s,uv,seed,foot,length(uCam-wp),cFinish);
#endif
 // B: Material-specific craft finish, in local metres. For natural wood
 // retain bark and end grain; only verified machined material gets tool marks.
 // Sparse, broad pigment changes rather than uniform scratches or black seams.
 if(paint&&uHandcraftB>.5){
  float fade=1.-smoothstep(9.,31.,distanceM);
  if(sem==13.){
   float bend=vn(vec2(uv.x*.8+seed*19.,uv.y*1.5+seed*5.));
   float broad=vn(vec2(uv.x*1.25+seed*8.,uv.y*4.8+bend*1.1));
   float ribbon=smoothstep(.42,.77,broad)-.30;
   float speck=smoothstep(.64,.88,vn(vec2(uv.x*3.4,uv.y*11.6)+seed*43.));
   float naturalMark=(ribbon*.32-speck*.14)*fade;
   // Fresh end-grain: painterly ring contrast and rare fine radial checks.
   // Never draw a check across the entire end or cut actual supporting geometry.
   if(cEndGrain){
    vec2 local=uv-vec2(.11,0.);
    float rr=length(local*vec2(1.,.90));
    float ripple=vn(local*13.3+seed*7.);
    float growth=.5+.5*sin(rr*88.+ripple*.95+seed*6.283);
    float cut=0.;
    float angle=h11(seed*119.7+3.1)*6.283;
    vec2 dir=vec2(cos(angle),sin(angle));
    float along=dot(local,dir),across=abs(dot(local,vec2(-dir.y,dir.x)));
    float thin=1.-smoothstep(.0007,.0035+fp,across);
    cut=step(.78,h11(seed*71.3+17.))*thin*smoothstep(.035,.055,along)*(1.-smoothstep(.085,.105,along));
    naturalMark=((growth-.5)*.15+(ripple-.5)*.10-cut*.20)*fade;
   }
   bool worked=cFinish>.5&&(cSolidPat||cSubpart);
#ifdef CREATIVE_LOG_SURFACE
   worked=worked&&vLogSurface<.5;
#endif
   if(worked&&!cEndGrain){
    vec2 q=vec2(uv.x*6.2,uv.y*2.3)+seed*41.;
    float rake=smoothstep(.64,.83,vn(q))*smoothstep(.56,.82,vn(q*.48+13.));
    naturalMark-=rake*.12*fade;
    s.h-=rake*.00065*fade;
   }
   s.alb*=vec3(1.+naturalMark,1.+naturalMark*.84,1.+naturalMark*.63);
  }else if(sem==1.&&cSubpart){
   float fired=vn(uv*4.7+vec2(seed*41.2,seed*13.3));
   float wash=vn(uv*2.4+vec2(seed*37.,seed*5.9))-.5;
   float d=(wash*.30+smoothstep(.64,.89,fired)*.15-.035)*fade;
   s.alb*=vec3(1.+d*.86,1.+d,1.+d*1.12);
   if(cFinish<.5)s.rough=clamp(s.rough+(fired-.5)*.07*fade,.65,.94);
  }
 }
 if(uFc.w>.5){
  // A2/A3 calibrated channel separation: keep creative material microstructure &
  // color variation readable instead of flattening toward uniform plastic blocks.
  float amount=uFc.w>1.5?.70:.35;
  float hSup=clamp(amount*uAblate.x,0.,0.95);
  float aFlat=clamp(amount*uAblate.y,0.,paint?.22:.95);
  s.h*=1.-hSup;
  if(isCreative||sem<2.5||sem==13.)s.alb=mix(s.alb,vC,aFlat);
 }
 float bf=uFa.z>.5?1.-smoothstep(.008,.045,fp):1.;
 if(uFa.y>.5&&abs(s.h)>1e-6)N=bumpN(Ng,wp,s.h*bf);
 vec3 col=shadeUrban(s,Ng,N,wp,uv);
 if(uFc.w>1.5&&uFa.x>.5&&(sem==2.||sem==3.)){
  // One broad, view-dependent sky glint across reflective materials.
  vec3 r=reflect(normalize(wp-uCam),Ng);
  float band=r.y+.19*r.x+.04*r.z;
  float shine=smoothstep(.035,.066,band)*(1.-smoothstep(.14,.23,band));
  col+=vec3(.055,.096,.11)*(1.-uNight)*shine*(sem==3.?1.:.46);
 }
 gl_FragColor=vec4(finishCol(col,wp),1.);
}
`;

// Real transparent architectural glass shader for creative panes (one shared ShaderMaterial).
// Supports centroid-positioned per-pane meshes for true back-to-front sorting in WebGL2.
// Honest boundary: non-intersecting panes with Schlick Fresnel sky/sun reflection; no physical refraction.
export const CREATIVE_GLASS_VS = /* glsl */`
attribute vec3 aCol;attribute vec2 aUv;attribute vec4 aSem;
varying vec3 vW;varying vec3 vN;varying vec3 vC;varying vec2 vUV;flat varying vec4 vSem;
void main(){
 vec4 wp=modelMatrix*vec4(position,1.);
 vW=wp.xyz;
 vN=normalize(mat3(modelMatrix)*normal);
 vC=aCol;vUV=aUv;vSem=aSem;
 gl_Position=projectionMatrix*viewMatrix*wp;
}
`;

export const CREATIVE_GLASS_FS = /* glsl */`
precision highp float;
varying vec3 vW;varying vec3 vN;varying vec3 vC;varying vec2 vUV;flat varying vec4 vSem;
${CITY_UNIFORMS}${NOISE}${CITY_LIGHTING}${CREATIVE_PIGMENT}
void main(){
 vec3 Ng=normalize(vN);
 vec3 wp=vW;vec2 uv=vUV;
 float seed=vSem.y;
 float cCode=floor(vSem.w+.5);
 int fi=vSem.w>=.5?int(floor(mod(floor(cCode/2.),16.))):0;
 vec3 N=Ng;
 if(uFa.y>.5){
  float wave=(vn(uv*.85+seed*13.)-.5)*.00065;
  N=bumpN(Ng,wp,wave);
 }
 vec3 V=normalize(uCam-wp);
 float ndv=max(dot(N,V),0.);
 // Architectural float-glass Schlick Fresnel (clean glass, zero smudges)
 float f0=fi==1?.068:(fi==2?.042:.048);
 float fres=f0+(1.-f0)*pow(1.-ndv,5.);
 vec3 R=reflect(-V,N);
 vec3 envR=skyEnv(R);
 vec3 H=normalize(uSunDir+V);
 float nh=max(dot(N,H),0.);
 float ndl=max(dot(N,uSunDir),0.);
 float sunGlint=pow(nh,180.)*1.85*uFa.w*step(.01,ndl);
 // Distinct glass tint/transmission profiles without mimicking opaque solid blue
 float baseAlpha=fi==1?.38:(fi==2?.18:.24);
 vec3 tint=fi==1?mix(vC,vec3(.22,.20,.18),.35):(fi==2?mix(vC,vec3(.78,.88,.90),.45):vC);
 if(creativePaintEnabled())tint*=paintPigment(uv,seed,.03,vec3(.96,1.015,1.07));
 vec3 hemi=mix(uGndCol,uSkyCol,N.y*.5+.5)*uAmbI;
 vec3 body=tint*(hemi*.55+uSunCol*ndl*.28*uFa.w);
 vec3 refl=envR*1.15+uSunCol*sunGlint;
 float celAmt=uFc.w>.5?(uFc.w>1.5?1.:.52):0.;
 float alpha=clamp(baseAlpha+fres*.56+min(sunGlint*.25,.22),.16,.88);
 vec3 col=mix(body,refl,clamp(fres*1.35+.24,0.,1.));
 if(celAmt>0.){
  // D3 (18:40/19:20 fix): bring hand-painted cel warmth & broad view-dependent sky glint
  // directly onto real manual transparent glass panes (day, dusk, and night).
  float band=R.y+.19*R.x+.04*R.z;
  float celGlint=smoothstep(.02,.075,band)*(1.-smoothstep(.15,.25,band))*uAblate.w;
  vec3 dayWash=vec3(.075,.125,.145);
  vec3 nightWash=vec3(.048,.072,.118);
  vec3 glintTint=mix(dayWash,nightWash,uNight);
  vec3 edgeRim=mix(vec3(.03,.045,.055),vec3(.025,.038,.065),uNight)*smoothstep(.35,.85,1.-ndv);
  float celNightGain=mix(.42,1.,1.-uNight);
  celGlint*=celNightGain;
  // Subtle crisp reflection band tint so cel_soft vs cel_crisp vs realistic differ across all 3 time presets
  vec3 celTint=mix(vec3(1.03,1.01,.96),vec3(.92,.97,1.08),uNight);
  col=mix(col,col*celTint,.32*celAmt)+glintTint*celGlint*celAmt*1.25+edgeRim*celAmt;
  alpha=clamp(alpha+celGlint*celAmt*.08,.16,.88);
 }
 gl_FragColor=vec4(finishCol(col,wp),alpha);
}
`;

// Urban street-tree canopy instanced shader (reuses finish BLOB pattern + urban night streetlight bounce)
export const CANOPY_VS = /* glsl */`
attribute vec4 iA; // x, y, z, radius
attribute vec4 iB; // sx, sy, sz, yaw
attribute vec4 iC; // r, g, b, unused
varying vec3 vW;varying vec3 vN;varying vec3 vCol;varying float vLy;
${NOISE}
void main(){
 vec3 p=position;
 float l=(vn3(p*2.4+iA.xyz*.65)-.5)*.30+(vn3(p*5.2+iA.zyx*1.2)-.5)*.14;
 vec3 sp=p*(1.+l)*iA.w*iB.xyz;
 float c=cos(iB.w),s=sin(iB.w);
 vec3 r=vec3(c*sp.x+s*sp.z,sp.y,-s*sp.x+c*sp.z);
 vec3 n0=normalize(p/max(iB.xyz,vec3(.2)));
 vec3 nr=vec3(c*n0.x+s*n0.z,n0.y,-s*n0.x+c*n0.z);
 vW=iA.xyz+r;vN=nr;vCol=iC.rgb;vLy=p.y;
 gl_Position=projectionMatrix*viewMatrix*vec4(vW,1.);
}
`;

export const CANOPY_FS = /* glsl */`
precision highp float;
varying vec3 vW;varying vec3 vN;varying vec3 vCol;varying float vLy;
${CITY_UNIFORMS}${NOISE}${CITY_LIGHTING}
void main(){
 vec3 Ng=normalize(vN);
 vec3 pn=vW*5.5;
 vec3 lfN=vec3(vn3(pn),vn3(pn+7.),vn3(pn+13.))-.5;
 vec3 N=normalize(Ng+lfN*.95);
 float sp=vn3(vW*9.)*.55+vn3(vW*20.)*.45;
 S s;
 s.alb=vCol*(.62+.58*sp);
 if(uFc.w>.5){
  float leaf=vn3(vW*2.3)*.70+vn3(vW*5.6)*.30;
  float lift=dot(Ng,uSunDir)*.4+vLy*.18;
  float fleck=smoothstep(.67,.77,leaf+lift);
  vec3 moss=mix(vec3(.034,.17,.107),vec3(.17,.37,.046),fleck);
  moss+=vec3(.14,.11,.018)*smoothstep(.97,1.04,leaf+lift);
  s.alb=mix(s.alb,moss,uFc.w>1.5?.70:.30);
 }
 s.rough=.84;s.spec=.025;s.h=0.;s.ao=mix(.42,1.,smoothstep(-1.,.6,vLy));s.emis=vec3(0.);s.metal=0.;s.aniso=0.;s.F0=vec3(-1.);
 vec3 col=shadeUrban(s,Ng,N,vW,vec2(0.));
 gl_FragColor=vec4(finishCol(col,vW),1.);
}
`;

// Urban sky dome (reuses finish SKY_VS and adds subtle megalopolis Tokyo urban horizon light pollution at night)
export const CITY_SKY_VS = SKY_VS;
export const CITY_SKY_FS = /* glsl */`
precision highp float;
varying vec2 vNdc;
uniform vec3 uCamR,uCamU,uCamF;uniform vec2 uTan;
${CITY_UNIFORMS}${NOISE}${SKY_BASE}
void main(){
 vec3 d=normalize(uCamF+vNdc.x*uTan.x*uCamR+vNdc.y*uTan.y*uCamU);
 float t=d.y;
 vec3 c=skyBase(t);
 if(t>0.){
  float sd=max(dot(d,uSunDir),0.);
  float day=1.-uNight;
  c+=uSunCol*(pow(sd,900.)*6.5+pow(sd,40.)*.09*day+pow(sd,6.)*.045*day)*(uMoon>.5?0.:1.);
  if(uMoon>.5){
   float md=pow(sd,2400.)*2.0+pow(sd,60.)*.035;
   c+=vec3(.78,.86,1.)*md;
   vec3 q=d*140.;vec3 cell=floor(q);float r=h31(cell);
   float star=step(.995,r)*(1.0 - smoothstep(0.,.55,length(fract(q)-.5)))*(.5+.5*sin(uTime*1.7+r*60.));
   c+=vec3(.88,.93,1.)*star*smoothstep(.12,.45,t)*1.1;
  }
  if(uNight<.92){
   vec2 cp=d.xz/(t+.30)*1.05+vec2(uTime*.010,0.);
   float cl=smoothstep(.52,.80,vn(cp*1.3)*.62+vn(cp*2.9)*.28+vn(cp*6.1)*.1);
   vec3 cc=mix(uHorCol*1.12,uSunCol*.22+uSkyCol*.48+vec3(.42),.5);
   c=mix(c,cc,cl*.44*smoothstep(.02,.28,t)*(1.-uNight));
  }
 }
 if(uFc.w>.5){
  // A1 (18:40 fix): continuous stylized cel sky from day through dusk and full night.
  vec3 daySky=mix(vec3(.88,1.28,1.30),vec3(.033,.34,.82),smoothstep(-.05,.24,t));
  vec3 nightSky=mix(vec3(.11,.15,.26),vec3(.025,.045,.11),smoothstep(-.05,.30,t));
  vec3 sky=mix(daySky,nightSky,uNight);
  vec2 q=d.xz/(max(t,0.)+.36)*3.25;
  float cloud=.57*vn(q)+.28*vn(q*2.3+19.)+.15*vn(q*5.4);
  vec3 dayCloud=mix(vec3(.75,.96,1.10),vec3(2.2,1.95,1.48),smoothstep(.56,.66,cloud));
  vec3 nightCloud=mix(vec3(.13,.17,.29),vec3(.28,.34,.52),smoothstep(.56,.66,cloud));
  vec3 cloudPaint=mix(dayCloud,nightCloud,uNight);
  sky=mix(sky,cloudPaint,smoothstep(.535,.561,cloud)*smoothstep(.012,.088,t));
  sky+=uSunCol*mix(.66,.22,uNight)*pow(max(dot(d,uSunDir),0.),18.);
  float skyBlend=mix(uFc.w>1.5?.96:.48,uFc.w>1.5?.52:.28,uNight);
  c=mix(c,sky,skyBlend);
 }
 float vig=1.-dot(vNdc,vNdc)*.07;
 vec3 x=c*vig*uExposure;
 x=clamp((x*(2.51*x+.03))/(x*(2.43*x+.59)+.14),0.,1.);
 gl_FragColor=vec4(pow(x,vec3(1./2.2)),1.);
}
`;
