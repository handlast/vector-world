// Urban shaders reusing NOISE, SKY_VS, and the lighting/ACES/shadow/AO math of ../finish/shaders.mjs.
// One shared ShaderMaterial family handles all static block batches & instanced urban props.
import { NOISE, SKY_VS } from '../finish/shaders.mjs';

export const CITY_UNIFORMS = /* glsl */`
uniform vec3 uCam; uniform float uTime;
uniform vec3 uSunDir,uSunCol,uSkyCol,uHorCol,uGndCol,uFogCol,uUrbanGlow;
uniform float uFogDen,uExposure,uNight,uAmbI,uLampOn,uSignOn,uWetness,uMoon;
uniform vec4 uFa; // x mat, y detail, z lod, w sun
uniform vec4 uFb; // x shadow, y ao, z lights, w interior
uniform vec4 uFc; // x street, y props, z sky/fog, w unused
uniform sampler2D uShadow; uniform vec3 uShU,uShV,uShMin,uShScale; uniform float uShTexel;
uniform highp sampler3D uAO; uniform vec3 uAOMin,uAOInv;
uniform sampler2D uLightField; uniform vec4 uLFRect;
uniform float uLCount; uniform vec4 uLP[16]; uniform vec4 uLC[16];
`;

const CITY_LIGHTING = /* glsl */`
struct S{vec3 alb;float rough;float spec;float h;float ao;vec3 emis;float metal;vec3 reflTint;};
float fbmL(vec2 p,float f0,float fp,int octs){
 float s=0.,a=.5,f=f0;
 for(int i=0;i<4;i++){ if(i>=octs)break;
  float fade=uFa.z>.5?1.-smoothstep(.18,.46,fp*f):1.;
  s+=a*fade*(vn(p*f)-.5); f*=2.07;a*=.5;}
 return s*2.;}
vec3 bumpN(vec3 n,vec3 p,float h){
 vec3 dpdx=dFdx(p),dpdy=dFdy(p);float dhx=dFdx(h),dhy=dFdy(h);
 vec3 r1=cross(dpdy,n),r2=cross(n,dpdx);float det=dot(dpdx,r1);
 if(abs(det)<1e-8)return n;
 vec3 g=sign(det)*(dhx*r1+dhy*r2);return normalize(abs(det)*n-g);}
vec3 skyEnv(vec3 d,float rough){
 float y=clamp(d.y,-1.,1.);
 float day=1.-uNight;
 vec3 sky=mix(uHorCol,uSkyCol,pow(clamp(y,0.,1.),.52));
 // Soft broad clouds in daytime reflections so glass and metal read alive
 if(y>.02&&day>.05){
  vec2 cp=d.xz/(y+.38)*1.15;
  float cl=smoothstep(.48,.78,vn(cp*1.3)*.65+vn(cp*2.8)*.35);
  vec3 cc=mix(uHorCol*1.12,uSunCol*.18+uSkyCol*.40+vec3(.48),.55);
  sky=mix(sky,cc,cl*.42*smoothstep(.02,.24,y)*day*(1.-rough*.75));
 }
 // C1-continuous reflected Tokyo urban canyon skyline band (zero horizon seam at y=0)
 float az=atan(d.z,d.x);
 float tower=.04+smoothstep(.42,.74,h11(floor(az*9.5)+13.))*.15+smoothstep(.55,.88,h11(floor(az*21.)+5.))*.08;
 float edge=0.045+rough*.16;
 float belowSkyline=1.-smoothstep(tower-edge,tower+edge,y);
 vec3 cityWall=mix(uGndCol*1.12+uHorCol*.22,uUrbanGlow*.90+vec3(.016,.022,.038),uNight);
 // Reflected warm/cool city light ribbons in dusk & night skyscraper silhouettes
 if(uLampOn>.02){
  float winRow=smoothstep(.42,.72,sin(y*64.+floor(az*14.)*1.7)*.5+.5);
  float winCol=step(.58,h21(vec2(floor(az*18.),floor(y*26.))));
  vec3 cGlow=mix(vec3(.32,.68,1.0),vec3(1.0,.66,.30),h11(floor(az*18.)*3.1));
  cityWall+=cGlow*winRow*winCol*uLampOn*(1.-rough*.85)*(.38*smoothstep(-.22,.16,y)*belowSkyline);
 }
 vec3 lower=mix(cityWall,uGndCol*.72,smoothstep(.04,-.42,y));
 vec3 c=mix(sky,lower,belowSkyline*mix(.82,1.,smoothstep(.05,-.05,y)));
 float horBand=exp(-abs(y)*mix(7.0,2.6,rough));
 c+=uUrbanGlow*horBand*uNight*1.65;
 c+=uHorCol*horBand*day*.16*(1.-rough*.6);
 float sd=max(dot(d,uSunDir),0.);
 float sunPow=mix(96.,14.,rough);
 c+=uSunCol*pow(sd,sunPow)*(uMoon>.5?.06:.22)*(1.-rough*.65);
 return c;}
float sunShadow(vec3 wp,vec3 Ng,float ndl){
 vec3 p=wp+Ng*uShTexel*1.12+uSunDir*uShTexel*.38;
 vec3 q=vec3(dot(p,uShU),dot(p,uShV),dot(p,uSunDir));
 vec3 uv=(q-uShMin)*uShScale;
 if(uv.x<=0.||uv.y<=0.||uv.x>=1.||uv.y>=1.)return 1.;
 float tx=1./float(textureSize(uShadow,0).x);
 float bias=(uShTexel*.92+uShTexel*1.48*(1.-clamp(ndl,0.,1.)))*uShScale.z;
 float eps=max(uShTexel*.70*uShScale.z,1e-4);
 float rot=ign(gl_FragCoord.xy)*6.2832;
 float v=0.;
 for(int i=0;i<8;i++){
  vec2 o=vogel(i,8,rot)*tx*1.52;
  float d=textureLod(uShadow,uv.xy+o,0.).r;
  v+=smoothstep(-eps,eps,uv.z+bias-d);
 }
 return v/8.;}
float volAO(vec3 wp,vec3 Ng){
 if(uFb.y<.5)return 1.;
 vec3 b=wp-uAOMin;
 float o=.48*texture(uAO,(b+Ng*1.25)*uAOInv).r+.32*texture(uAO,(b+Ng*2.9)*uAOInv).r+.20*texture(uAO,(b+Ng*5.8)*uAOInv).r;
 float up=.56*texture(uAO,(b+vec3(0.,2.0,0.)+Ng*.7)*uAOInv).r+.44*texture(uAO,(b+vec3(0.,6.2,0.)+Ng*.7)*uAOInv).r;
 float baseGrime=smoothstep(1.9,0.0,wp.y)*(1.-abs(Ng.y))*.30;
 // Architectural soffit occlusion under cantilevered balconies, lintels, and awnings
 float soffit=smoothstep(-.25,-.85,Ng.y)*.28;
 return clamp((1.-.60*o)*(1.-.36*up*max(.35,1.-Ng.y*.5))*(1.-baseGrime)*(1.-soffit),.22,1.);}
vec3 urbanLightField(vec3 wp,vec3 N){
 if(uFb.z<.5||uLampOn<.005)return vec3(0.);
 vec2 luv=(wp.xz-uLFRect.xy)/uLFRect.zw;
 if(luv.x<0.||luv.x>1.||luv.y<0.||luv.y>1.)return vec3(0.);
 vec4 lf=texture(uLightField,luv);
 // Sculpted street-level light spill: bright pools on horizontal roads/sidewalks,
 // restrained grounded warmth on lower walls fading cleanly into upper canyon shadow
 float roadMask=smoothstep(.45,.90,N.y);
 float hFade=exp(-max(wp.y-.35,0.)*mix(.148,.060,roadMask));
 float upW=mix(.26,.92,clamp(N.y*.5+.5,0.,1.));
 vec3 facadeWash=lf.rgb*lf.a*exp(-max(wp.y-1.6,0.)*.080)*.12*(1.-abs(N.y));
 return (lf.rgb*hFade*upW*mix(.46,.86,roadMask)+facadeWash)*uLampOn;}
vec3 localLights(vec3 wp,vec3 N,vec3 V,float rough,float spec){
 if(uFb.z<.5||uLampOn<.005)return vec3(0.);
 vec3 acc=vec3(0.);
 float a2=max(.004,rough*rough*rough*rough);
 for(int i=0;i<16;i++){
  if(float(i)>=uLCount)break;
  vec3 lp=uLP[i].xyz;
  vec3 d=lp-wp;
  float d2=dot(d,d);
  if(d2>420.)continue;
  d2=max(d2,.22);
  vec3 L=d*inversesqrt(d2);
  float nd=max(dot(N,L),0.);
  float att=uLP[i].w/(d2*.18+1.20);
  vec3 col=uLC[i].rgb*uLampOn*att;
  acc+=col*nd*.54;
  vec3 H=normalize(L+V);
  float nh=max(dot(N,H),0.);
  float dn=nh*nh*(a2-1.)+1.;
  float ggx=min(a2/(3.14159*dn*dn+1e-4),.45/max(rough*rough,.02));
  acc+=col*ggx*nd*spec*.42;
 }
 return acc;}
vec3 shadeUrban(S s,vec3 Ng,vec3 N,vec3 wp){
 vec3 V=normalize(uCam-wp);
 float ndl=dot(N,uSunDir),ndg=dot(Ng,uSunDir);
 float sh=1.;
 if(uFa.w>.5&&uFb.x>.5&&ndg>-.1)sh=sunShadow(wp,Ng,ndg);
 float sunT=max(ndl,0.)*sh*uFa.w;
 float aov=volAO(wp,Ng);
 // Calibrate diffuse hemisphere bounce directly from untouched preset uniforms:
 // keep crisp blue sky in IBL reflections while preventing overly cyan concrete shadows in daylight
 float skyL=dot(uSkyCol,vec3(.2126,.7152,.0722));
 vec3 diffSky=mix(vec3(skyL),uSkyCol,mix(.62,.92,uNight));
 vec3 diffGnd=uGndCol*mix(vec3(1.38,1.28,1.16),vec3(1.),uNight);
 vec3 hemi=mix(diffGnd,diffSky,N.y*.5+.5)*uAmbI*mix(.88,.84,uNight)*(uFa.w>.5?1.:1.42);
 // Warm opposing-facade canyon inter-reflection in daytime
 vec3 warmBounce=vec3(1.06,.97,.86)*uSunCol*(.062+.038*max(0.,-ndg))*(1.-abs(N.y))*(1.-uNight)*uFa.w;
 // Subtle cool-indigo urban canyon fill at night so silhouettes stay readable
 vec3 canyonFill=uUrbanGlow*(.22+.24*(1.-abs(N.y)))*uNight;
 vec3 lf=urbanLightField(wp,N);
 vec3 loc=localLights(wp,N,V,s.rough,s.spec);
 vec3 diff=uSunCol*sunT*mix(.72,1.,aov)+(hemi+warmBounce+canyonFill)*aov+lf;
 vec3 col=s.alb*diff*s.ao*(1.-s.metal*.86)+s.alb*loc*(1.-s.metal*.70);
 // Normalized GGX microfacet specular + conductor/dielectric Schlick Fresnel
 vec3 H=normalize(uSunDir+V);
 float nh=max(dot(N,H),0.);
 float nv=max(dot(N,V),.001);
 float a2=max(.003,s.rough*s.rough*s.rough*s.rough);
 float dn=nh*nh*(a2-1.)+1.;
 float ggxD=min(a2/(3.14159*dn*dn+1e-4),24.);
 vec3 F0=mix(vec3(s.spec),s.alb*1.35,s.metal);
 vec3 F=F0+(vec3(1.)-F0)*pow(1.-nv,5.);
 col+=uSunCol*F*ggxD*.16*sunT;
 vec3 R=reflect(-V,N);
 vec3 envR=skyEnv(R,s.rough);
 // Wet road & sidewalk reflections sample the real 2D urban light field
 if(uFb.z>.5&&uLampOn>.01&&Ng.y>.7&&uWetness>.05){
  vec2 ruv=(wp.xz+R.xz*2.6-uLFRect.xy)/uLFRect.zw;
  if(ruv.x>0.&&ruv.x<1.&&ruv.y>0.&&ruv.y<1.){
   envR+=texture(uLightField,ruv).rgb*uLampOn*uWetness*1.25;
  }
 }
 float envSpec=(1.-s.rough*s.rough)*mix(.88,1.25,s.metal);
 col+=envR*F*envSpec*mix(.45,1.,aov)*s.reflTint;
 return col+s.emis;}
vec3 finishCol(vec3 col,vec3 wp){
 if(uFc.z>.5){
  float d=max(0.,length(uCam-wp)-28.);
  float f=1.-exp(-d*uFogDen*exp(-max(wp.y,0.)*.018));
  col=mix(col,uFogCol,clamp(f,0.,.76));
 }
 vec3 x=col*uExposure;
 x=clamp((x*(2.51*x+.03))/(x*(2.43*x+.59)+.14),0.,1.);
 return pow(x,vec3(1./2.2));}
`;

const URBAN_PATTERNS = /* glsl */`
void concreteMat(inout S s,vec3 wp,vec2 uv,vec3 Ng,float fp){
 // Refined Japanese architectural precast / uchippanashi concrete:
 // calm architectural modules (3.6m x 1.65m), tight tonal coherence (no checkerboard),
 // crisp horizontal formwork lift reveals, close-range P-cone dimples, mineral grain.
 float pw=3.6,ph=1.65;
 vec2 cell=floor(uv/vec2(pw,ph));
 vec2 f=fract(uv/vec2(pw,ph));
 float dx=min(f.x,1.-f.x)*pw,dy=min(f.y,1.-f.y)*ph;
 float lw=.014;
 float vis=uFa.z>.5?clamp(lw/(fp*1.9),0.,1.):1.;
 float seamH=smoothstep(0.,lw,dy);
 float seamV=smoothstep(0.,lw*.85,dx);
 float seam=min(seamH,mix(1.,seamV,.60));
 // Subtle close-range formwork P-cone tie dimples (faded cleanly beyond ~14m)
 vec2 tie=abs(f-.5)-vec2(.30,.28);
 float tieD=length(tie*vec2(pw,ph));
 float tieVis=uFa.z>.5?(1.-smoothstep(.008,.024,fp))*(1.-abs(Ng.y)):(1.-abs(Ng.y));
 float tieHole=1.-smoothstep(.018,.032,tieD);
 float rnd=h21(cell+3.7);
 float broad=vn3(wp*.14)-.5;
 float g=fbmL(uv,7.5,fp,3);
 s.alb*=(.97+.06*rnd)*(1.+.075*broad+.026*g);
 s.alb*=mix(.84,1.,mix(1.,seam,vis*(uFa.y>.5?1.:.30)));
 s.alb*=1.-tieHole*tieVis*.14;
 // Subtle rainwater streak & grounded street-level capillary splashback
 float drip=smoothstep(.52,.92,vn(vec2(uv.x*.95,wp.y*.16+2.1)))*(1.-abs(Ng.y));
 s.alb*=1.-drip*.048;
 float gr=smoothstep(2.0,.15,wp.y)*(1.-abs(Ng.y))*(.50+.50*vn(vec2(uv.x*1.4,wp.y*1.2)));
 s.alb*=mix(vec3(1.),vec3(.78,.78,.77),gr*.36);
 if(Ng.y>.7)s.alb*=.92+.06*broad;
 if(uFa.y>.5)s.h=(seam-.85)*.0040*vis-tieHole*tieVis*.0022+g*.0010;
 s.rough=clamp(.85-.07*broad+.04*g,.76,.94);
 s.spec=.042;}

void claddingMat(inout S s,vec3 wp,vec2 uv,vec3 Ng,float fp){
 // Refined Tokyo architectural ceramic border tile & dressed stone cladding:
 // tight firing/quarry tonal harmony (+-4.5%, zero Minecraft cobblestone jitter),
 // crisp horizontal-dominant mortar shadow + hairline vertical joint + satin ceramic glaze sheen.
 float tw=.58,th=.24;
 float row=floor(uv.y/th),fy=fract(uv.y/th);
 float off=mod(row,3.)*(tw/3.);
 float col=floor((uv.x+off)/tw),fx=fract((uv.x+off)/tw);
 float dx=min(fx,1.-fx)*tw,dy=min(fy,1.-fy)*th;
 float lw=.010;
 float vis=uFa.z>.5?clamp(lw/(fp*2.0),0.,1.):1.;
 float jH=smoothstep(0.,lw,dy);
 float jV=smoothstep(0.,lw*.85,dx);
 float joint=min(jH,mix(1.,jV,.72));
 float rnd=h21(vec2(col,row)+9.1);
 float broad=vn3(wp*.18)-.5;
 vec3 tc=s.alb*(.955+.09*rnd)*(1.+.065*broad);
 tc*=mix(vec3(.985,.99,1.01),vec3(1.015,1.00,.985),h21(vec2(col,row)+27.4));
 s.alb=mix(tc*.80,tc,mix(.96,joint,vis*(uFa.y>.5?1.:.30)));
 float gr=smoothstep(1.8,.1,wp.y)*(1.-abs(Ng.y))*.26;
 s.alb*=1.-gr;
 float g=fbmL(uv,11.,fp,2);
 if(uFa.y>.5){
  float tileSlope=(fy-.5)*.0009*vis;
  s.h=(joint-.82)*.0034*vis+tileSlope+g*.0006;
 }
 s.rough=clamp(.46+.10*(rnd-.5)+.06*(1.-joint),.36,.64);
 s.spec=.078;}

void metalMat(inout S s,vec3 wp,vec2 uv,float fp){
 // Anodized Tokyo architectural aluminum & structural steel (aligned to real bake LONG_AXIS aUv.x)
 float brush=fbmL(vec2(uv.x*1.6,uv.y*20.),1.,fp,2);
 float broad=vn3(wp*.45)-.5;
 s.alb*=1.+.07*broad+.035*brush;
 if(uFa.y>.5)s.h=brush*.0005;
 s.rough=clamp(.30+.06*broad-.03*brush,.20,.44);
 s.spec=.42;s.metal=.78;}

void spandrelMat(inout S s,vec3 wp,vec2 uv,float fp){
 // Back-painted architectural spandrel glass & satin laminated balcony guards
 float pw=2.4;
 float fx=fract(uv.x/pw);
 float dx=min(fx,1.-fx)*pw;
 float vis=uFa.z>.5?clamp(.010/(fp*1.9),0.,1.):1.;
 float seam=smoothstep(0.,.010,dx);
 float broad=vn3(wp*.20)-.5;
 s.alb*=(1.+.05*broad)*mix(.86,1.,mix(1.,seam,vis));
 if(uFa.y>.5){
  float w=(vn(uv*.55)-.5)*.0009;
  s.h=(seam-.85)*.0022*vis+w;
 }
 s.rough=.16;s.spec=.22;s.metal=.14;}

void glassMat(inout S s,vec3 wp,vec2 uv,vec3 Ng,float fp,float seed,float emis,float warmBias){
 // Physical Low-E architectural glazing + wrap-free 3D parallax interior mapping:
 // zero extra textures, zero geometry changes, strictly driven by real wp/Ng/aUv/aSem.
 vec3 V=normalize(uCam-wp);
 vec3 T=abs(Ng.y)>.9?vec3(1.,0.,0.):normalize(vec3(Ng.z,0.,-Ng.x));
 vec3 B=normalize(cross(Ng,T));
 // Subtle per-bay glass thermal pillow warp & tilt so adjacent panes reflect distinct sky slices
 float paneBow=sin(uv.x*2.15+seed*6.28)*sin(uv.y*1.85+seed*4.1);
 vec3 rDir=normalize(reflect(-V,normalize(Ng+(T*(h11(seed*17.3)-.5)+B*(h11(seed*29.1)-.5))*.042)));
 vec3 baseTint=mix(vec3(.04,.075,.10),s.alb*.34,.55);
 s.alb=baseTint;
 s.rough=.065;s.spec=.28;s.metal=.08;
 s.reflTint=vec3(.88,.95,1.02);

 if(uFb.w>.5){
  // Wrap-free 3D parallax room projection (works cleanly across all floor heights 2.9m..5.5m!)
  float rx=dot(-V,T),ry=dot(-V,B),rz=max(-dot(-V,Ng),.20);
  float bayW=2.45;
  float depth=1.75+h11(seed*43.1)*1.10;
  float locX=fract(uv.x/bayW+seed*.37);
  float tx=rx>0.?(1.-locX)*bayW/max(rx,1e-4):locX*bayW/max(-rx,1e-4);
  float tz=depth/rz;
  // Project ceiling strictly above upward rays and floor strictly below downward rays (zero mid-pane wrap!)
  float ceilH=1.05+h11(seed*19.3)*.45;
  float floorH=1.15+h11(seed*23.7)*.45;
  float ty=ry>0.?ceilH/max(ry,1e-4):floorH/max(-ry,1e-4);
  float tHit=min(tz,min(tx,ty));
  vec3 hit=vec3(locX*bayW+rx*tHit,ry*tHit,rz*tHit);
  float isCeil=step(ty,min(tx,tz))*step(0.,ry);
  float isFloor=step(ty,min(tx,tz))*step(ry,0.);
  float isBack=step(tz,min(tx,ty));
  float depthFade=clamp(1.-hit.z*.22,.36,1.);

  // Ceiling LED troffer grid (offices) vs warm downlights (mansion/shops)
  vec2 cf=fract(vec2(hit.x*.78+seed*3.1,hit.z*.88+seed*1.7));
  float troffer=smoothstep(.16,.24,cf.x)*smoothstep(.84,.76,cf.x)*smoothstep(.20,.30,cf.y)*smoothstep(.80,.70,cf.y);
  float downlight=smoothstep(.34,.10,length(cf-.5));
  float fixture=mix(troffer,downlight,warmBias);

  // Back wall & side partition architectural depth + lower furniture/desk silhouette
  float hNorm=clamp((hit.y+floorH)/(ceilH+floorH),0.,1.);
  float furnBand=smoothstep(.36,.18,hNorm)*(.42+.58*step(.46,vn(vec2(hit.x*1.5+seed*13.,1.2))));
  float backWall=(.44+.48*smoothstep(.14,.86,hNorm))*(1.-.50*furnBand);
  float sideWall=.30+.36*smoothstep(.12,.84,hNorm);
  float ceilShade=.48+1.15*fixture;
  float floorShade=.20+.18*smoothstep(depth,0.,hit.z);
  float roomLum=isCeil*ceilShade+isFloor*floorShade+isBack*backWall+(1.-isCeil-isFloor-isBack)*sideWall;
  roomLum*=depthFade;

  // Per-room translucent curtain / shade variation (soft, zero harsh scanline flicker)
  float shadeRoll=h11(seed*71.9);
  float shadeAmt=shadeRoll>.58?(.25+.35*h11(seed*53.3)):0.;
  float blindTex=.90+.10*smoothstep(.25,.75,sin(uv.y*20.+seed*9.)*.5+.5);
  float blindVis=uFa.z>.5?1.-smoothstep(.018,.06,fp):1.;
  float blindMod=mix(1.,mix(.72,.78*blindTex,blindVis),shadeAmt);

  // Daytime subtle interior depth beneath crisp Fresnel sky reflection
  float nv=max(dot(Ng,V),0.);
  float seeIn=pow(nv,1.35);
  vec3 dayInterior=mix(vec3(.025,.036,.048),vec3(.12,.14,.16),roomLum*blindMod)*(1.-uNight*.75);
  s.alb=mix(baseTint,dayInterior,seeIn*.72);

  // Night / dusk lit 3D room interiors
  if(uFb.z>.5&&uLampOn>.01&&emis>.05){
   vec3 warmCol=vec3(1.00,.64,.30);
   vec3 neutralWarm=vec3(1.00,.82,.58);
   vec3 coolOffice=vec3(.68,.84,1.00);
   vec3 roomCol=mix(coolOffice,mix(neutralWarm,warmCol,.65),warmBias);
   float accent=step(.84,h11(seed*97.3));
   roomCol=mix(roomCol,vec3(1.00,.74,.40),accent*.45);
   vec3 roomEmit=roomCol*mix(roomLum,roomLum*.78+.22,shadeAmt*blindTex);
   roomEmit+=mix(vec3(.88,.94,1.0),vec3(1.0,.88,.66),warmBias)*isCeil*fixture*1.05*(1.-shadeAmt*.65);
   float occ=emis*uLampOn;
   s.emis+=roomEmit*occ*mix(.68,1.08,seeIn);
  }
 }
 float nv2=max(dot(Ng,V),.001);
 float glassFres=.055+.945*pow(1.-nv2,4.5);
 s.emis+=skyEnv(rDir,.06)*glassFres*.24*(1.-uNight*.35);
 if(uFa.y>.5){
  s.h=paneBow*.0014+(vn(uv*.65+seed*11.)-.5)*.0005;
 }
}

void asphaltMat(inout S s,vec3 wp,vec2 uv,float fp){
 float g1=fbmL(wp.xz,5.5,fp,3);
 float g2=fbmL(wp.xz,22.,fp,2);
 float wear=smoothstep(.22,.82,vn(wp.xz*.16+4.2));
 float track=smoothstep(.35,.85,sin(wp.x*1.15)*sin(wp.x*1.15))*smoothstep(.25,.75,sin(wp.z*.12)*.5+.5);
 s.alb*=(.86+.22*wear)*(1.+.06*g1+.035*g2)*(1.-.06*track);
 float puddle=smoothstep(.44,.76,vn(wp.xz*.24+1.7)+.22*g1)*uWetness;
 s.rough=mix(.84-.10*track,.14,puddle);
 s.spec=mix(.045,.20,puddle);
 if(uFa.y>.5)s.h=(g1*.0024+g2*.0010)*(1.-puddle*.82);}

void sidewalkMat(inout S s,vec3 wp,vec2 uv,float fp){
 // Refined Tokyo honed granite/concrete pedestrian pavers (+-4.5% tight harmony, zero checkerboard)
 float sz=.60;
 vec2 f=fract(wp.xz/sz),cid=floor(wp.xz/sz);
 float dj=min(min(f.x,1.-f.x),min(f.y,1.-f.y))*sz;
 float lw=.009;
 float vis=uFa.z>.5?clamp(lw/(fp*1.9),0.,1.):1.;
 float gap=smoothstep(0.,lw,dj);
 float rnd=h21(cid+5.3);
 float broad=vn(wp.xz*.14)-.5;
 s.alb*=(.955+.09*rnd)*(1.+.06*broad)*mix(.84,1.,mix(.95,gap,vis*(uFa.y>.5?1.:.30)));
 float damp=smoothstep(.50,.82,vn(wp.xz*.30+9.))*uWetness*.62;
 s.rough=mix(.78,.24,damp);
 s.spec=mix(.04,.14,damp);
 if(uFa.y>.5)s.h=(gap-.82)*.0028*vis+fbmL(wp.xz,10.,fp,2)*.0010;}

void tactileMat(inout S s,vec3 wp,vec2 uv,float fp){
 float p=.075;
 vec2 f=fract(wp.xz/p)-.5;
 float stud=smoothstep(.34,.18,length(f));
 float vis=uFa.z>.5?clamp(p/(fp*3.5),0.,1.):1.;
 s.alb*=mix(.94,1.06,stud*vis);
 if(uFa.y>.5)s.h=stud*.005*vis;
 s.rough=.64;s.spec=.06;}

void signEmisMat(inout S s,vec3 wp,vec2 uv,vec3 Ng,float fp,float seed,float emis){
 // Modern Tokyo architectural signage, LED vision displays & acrylic sode-kanban:
 // large-scale editorial graphic design in world-meter space (no tiled receipt strips, no lava noise),
 // relying on the real 3D metal frame members as the bezel, with glossy acrylic clearcoat reflections.
 vec3 brand=s.alb;
 float style=h11(seed*37.7);
 // Large non-repetitive poster canvas scale (5.6m x 7.2m) + deterministic offset per sign member
 vec2 q=vec2(uv.x/5.6+h11(seed*13.1),uv.y/7.2+h11(seed*29.3));
 vec2 cell=fract(q);
 float aa=max(fp*.35,.006);

 // Bold modern Japanese editorial poster geometry:
 // 1. Sleek diagonal tonal sweep across the display
 float diag=smoothstep(.38-aa,.62+aa,cell.x*.65+cell.y*.55);
 // 2. Single bold architectural geometric emblem / graphic disc
 float disc=1.-smoothstep(.19-aa,.19+aa,length((cell-vec2(.50,.56))*vec2(1.,1.15)));
 float ring=smoothstep(.25-aa,.25+aa,length((cell-vec2(.50,.56))*vec2(1.,1.15)))
          *(1.-smoothstep(.28-aa,.28+aa,length((cell-vec2(.50,.56))*vec2(1.,1.15))));
 // 3. Clean restrained typographic headline bar (one crisp horizontal or vertical graphic mark)
 float barH=smoothstep(.02,.04,abs(cell.y-.22));
 float barW=smoothstep(.18,.22,cell.x)*(1.-smoothstep(.78,.82,cell.x));
 float headline=(1.-barH)*barW;
 float subLine=(1.-smoothstep(.008,.018,abs(cell.y-.15)))*smoothstep(.24,.28,cell.x)*(1.-smoothstep(.64,.68,cell.x));
 // Subtle LED louver / diffuser micro-sheen at close range (fades cleanly at distance)
 float ledPitch=1.-.04*smoothstep(.3,.7,sin(uv.y*48.)*.5+.5)*(uFa.z>.5?1.-smoothstep(.006,.022,fp):1.);

 vec3 paper=vec3(.92,.91,.88);
 vec3 obsidian=vec3(.045,.060,.095);
 vec3 graphic;
 if(style<.36){
  // Clean Ginza/Aoyama minimalist backlit ivory lightbox with bold brand emblem & dark bar
  vec3 bg=mix(paper*.94,paper*1.02,diag);
  graphic=mix(bg,brand*.95,disc*.90);
  graphic=mix(graphic,obsidian,max(headline*.88,subLine*.65));
  graphic=mix(graphic,brand,ring*.85);
 }else if(style<.74){
  // Sleek Shibuya dark-glass LED vision screen with luminous brand-hue gradient & crisp white graphic
  vec3 bg=mix(obsidian+brand*.14,obsidian*1.4+brand*.52,diag);
  graphic=mix(bg,brand*1.18+vec3(.05),disc*.88);
  graphic=mix(graphic,paper,max(headline*.92,max(subLine*.72,ring*.85)));
 }else{
  // Saturated Tokyo brand-color acrylic fascia / sode-kanban with clean dark band & bright cream mark
  vec3 bg=mix(brand*.76,brand*1.08,diag);
  graphic=mix(bg,paper,max(disc*.82,headline*.90));
  graphic=mix(graphic,obsidian,subLine*.78);
 }
 graphic*=ledPitch;
 // Smooth LOD simplification at long range
 float detailFade=uFa.z>.5?1.-smoothstep(.06,.22,fp):1.;
 vec3 farTone=style<.36?mix(paper*.84,brand*.78,.28):mix(obsidian+brand*.38,brand*.86,style<.74?.35:.85);
 graphic=mix(farTone,graphic,detailFade);

 float on=uFb.z>.5?uSignOn*max(emis,.65):0.;
 // Daytime: glossy laminated editorial sign; Night: crisp backlit diffuser without whiteout
 s.alb=mix(graphic*.68,graphic*.26,clamp(on,0.,1.));
 s.rough=.14;s.spec=.24;s.metal=.05;
 if(on>.01){
  s.emis=graphic*on*1.18;
 }
}

void lampEmisMat(inout S s,vec3 wp,float seed,float emis){
 float on=uFb.z>.5?max(uLampOn,.10)*max(emis,.5):0.;
 float pulse=wp.y>30.?(0.32+0.68*smoothstep(-0.2,0.5,sin(uTime*2.4+seed*12.))):1.0;
 vec3 c=s.alb;
 s.alb=c*.30;
 s.rough=.18;s.spec=.22;
 if(on>.01)s.emis=c*2.8*on*pulse+vec3(.12,.10,.08)*on*pulse;}

void roofMembraneMat(inout S s,vec3 wp,vec2 uv,float fp){
 // Tokyo elastomeric waterproof roof membrane: calm wide sheet laps (2.4m), subtle weathering
 float g=fbmL(wp.xz,2.4,fp,3);
 float broad=vn(wp.xz*.12)-.5;
 float dx=min(fract(wp.x/2.4),1.-fract(wp.x/2.4))*2.4;
 float vis=uFa.z>.5?clamp(.016/(fp*1.9),0.,1.):1.;
 float seam=smoothstep(0.,.016,dx);
 s.alb*=(.92+.12*broad+.06*g)*mix(.93,1.,mix(1.,seam,vis));
 s.rough=clamp(.82+.08*broad,.72,.92);s.spec=.035;
 if(uFa.y>.5)s.h=(seam-.85)*.0015*vis+g*.0016;}

void woodAccentMat(inout S s,vec3 wp,vec2 uv,float fp,float seed){
 // Warm Japanese cedar (sugi) soffit & architectural timber boards (long-axis aligned aUv.x)
 float bw=.18;
 float bIdx=floor(uv.y/bw),bf=fract(uv.y/bw);
 float dj=min(bf,1.-bf)*bw;
 float vis=uFa.z>.5?clamp(.007/(fp*2.0),0.,1.):1.;
 float seam=smoothstep(0.,.007,dj);
 float grain=fbmL(vec2(uv.x*1.8+bIdx*3.7,uv.y*14.),1.,fp,3);
 float tone=.94+.12*h11(bIdx*11.3+seed*7.);
 s.alb*=tone*(.93+.14*grain)*mix(.80,1.,mix(.95,seam,vis));
 s.rough=.54;s.spec=.075;
 if(uFa.y>.5)s.h=(seam-.82)*.0024*vis+grain*.0009;}

void vehicleBodyMat(inout S s,vec3 wp,vec2 uv,float fp){
 // Clearcoat automotive lacquer with crisp sky & night-street reflections
 s.rough=.14;s.spec=.30;s.metal=.42;
 float g=fbmL(uv,6.,fp,2);
 s.alb*=1.+.025*g;}
`;

export const CITY_VS = /* glsl */`
attribute vec3 aCol;attribute vec2 aUv;attribute vec4 aSem;
varying vec3 vW;varying vec3 vN;varying vec3 vC;varying vec2 vUV;flat varying vec4 vSem;
void main(){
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

export const CITY_FS = /* glsl */`
precision highp float;
varying vec3 vW;varying vec3 vN;varying vec3 vC;varying vec2 vUV;flat varying vec4 vSem;
${CITY_UNIFORMS}${NOISE}${CITY_LIGHTING}${URBAN_PATTERNS}
void main(){
 vec3 Ng=normalize(vN);
 float sem=floor(vSem.x+.5);
 float seed=vSem.y;
 float emis=vSem.z;
 float room=vSem.w;
 vec3 wp=vW;vec2 uv=vUV;
 float fp=max(length(dFdx(uv)),length(dFdy(uv)));
 S s;s.alb=vC;s.rough=.82;s.spec=.04;s.h=0.;s.ao=1.;s.emis=vec3(0.);s.metal=0.;s.reflTint=vec3(1.);
 vec3 N=Ng;
 if(uFa.x>.5){
  if(sem<.5)concreteMat(s,wp,uv,Ng,fp);
  else if(sem<1.5)claddingMat(s,wp,uv,Ng,fp);
  else if(sem<2.5)metalMat(s,wp,uv,fp);
  else if(sem<3.5)glassMat(s,wp,uv,Ng,fp,seed,emis,room);
  else if(sem<4.5)spandrelMat(s,wp,uv,fp);
  else if(sem<5.5)asphaltMat(s,wp,uv,fp);
  else if(sem<6.5)sidewalkMat(s,wp,uv,fp);
  else if(sem<7.5)tactileMat(s,wp,uv,fp);
  else if(sem<8.5){
   // Thermoplastic road markings with subtle aggregate wear
   float wear=.90+.10*vn(wp.xz*5.5);
   s.alb*=wear;s.rough=.58;s.spec=.06;
  }else if(sem<9.5){ // woven shopfront canvas awning
   float st=smoothstep(.44,.56,fract(uv.x*2.2));
   float weave=fbmL(uv*18.,1.,fp,2);
   s.alb*=mix(.84,1.06,st)*(1.+.04*weave);
   if(uFa.y>.5)s.h=sin(uv.x*13.8)*.0022+weave*.0006;
   s.rough=.88;s.spec=.025;
  }else if(sem<10.5)signEmisMat(s,wp,uv,Ng,fp,seed,emis);
  else if(sem<11.5)lampEmisMat(s,wp,seed,emis);
  else if(sem<12.5)roofMembraneMat(s,wp,uv,fp);
  else if(sem<13.5)woodAccentMat(s,wp,uv,fp,seed);
  else if(sem<14.5){ // organic street-tree bark
   float b=fbmL(vec2(uv.x*10.,uv.y*2.5),1.,fp,3);
   s.alb*=.88+.22*b;
   if(uFa.y>.5)s.h=b*.003;
   s.rough=.92;s.spec=.02;
  }else vehicleBodyMat(s,wp,uv,fp);
 }else{
  s.alb=vC;
  if(sem>9.5&&sem<11.5&&uFb.z>.5)s.emis=vC*uLampOn*1.4;
  if(sem>2.5&&sem<3.5&&uFb.z>.5&&uFb.w>.5&&emis>.05)s.emis=vec3(1.,.8,.55)*emis*uLampOn;
 }
 float bf=uFa.z>.5?1.-smoothstep(.008,.045,fp):1.;
 if(uFa.y>.5&&abs(s.h)>1e-6)N=bumpN(Ng,wp,s.h*bf);
 vec3 col=shadeUrban(s,Ng,N,wp);
 gl_FragColor=vec4(finishCol(col,wp),1.);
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
 vec3 N=normalize(Ng+lfN*.88);
 float sp=vn3(vW*8.5)*.55+vn3(vW*19.)*.45;
 S s;
 vec3 leafCol=mix(vCol*vec3(.78,.86,.80),vCol*vec3(1.12,1.08,.88),smoothstep(-.4,.7,vLy));
 s.alb=leafCol*(.68+.48*sp);
 s.rough=.82;s.spec=.03;s.h=0.;s.ao=mix(.36,1.,smoothstep(-1.,.55,vLy));s.emis=vec3(0.);s.metal=0.;s.reflTint=vec3(1.);
 vec3 col=shadeUrban(s,Ng,N,vW);
 gl_FragColor=vec4(finishCol(col,vW),1.);
}
`;

// Urban sky dome (reuses finish SKY_VS and adds realistic Tokyo light-polluted night horizon glow)
export const CITY_SKY_VS = SKY_VS;
export const CITY_SKY_FS = /* glsl */`
precision highp float;
varying vec2 vNdc;
uniform vec3 uCamR,uCamU,uCamF;uniform vec2 uTan;
${CITY_UNIFORMS}${NOISE}
void main(){
 vec3 d=normalize(uCamF+vNdc.x*uTan.x*uCamR+vNdc.y*uTan.y*uCamU);
 float t=d.y;
 vec3 c=mix(uHorCol,uSkyCol,pow(clamp(t,0.,1.),.48));
 vec3 below=mix(uHorCol,uGndCol*.85+uSkyCol*.25,smoothstep(0.,-.35,t));
 c=t>=0.?c:below;
 // Megalopolis urban night sky glow near horizon (warm-indigo Tokyo haze)
 float horGlow=exp(-abs(t)*4.6)*uNight;
 c+=(uUrbanGlow*1.35+vec3(.028,.020,.024))*horGlow;
 if(t>0.){
  float sd=max(dot(d,uSunDir),0.);
  float day=1.-uNight;
  c+=uSunCol*(pow(sd,900.)*6.5+pow(sd,40.)*.09*day+pow(sd,6.)*.045*day)*(uMoon>.5?0.:1.);
  if(uMoon>.5){
   float md=pow(sd,2400.)*2.2+pow(sd,60.)*.04;
   c+=vec3(.78,.86,1.)*md;
   // Delicate high-altitude stars dimmed by Tokyo urban light pollution (no chunky polka dots)
   vec3 q=d*320.;vec3 cell=floor(q);float r=h31(cell);
   float star=step(.9965,r)*smoothstep(.24,0.,length(fract(q)-.5))*(.55+.45*sin(uTime*1.7+r*60.));
   c+=vec3(.84,.90,1.)*star*smoothstep(.26,.62,t)*.45;
  }
  if(uNight<.92){
   vec2 cp=d.xz/(t+.30)*1.05+vec2(uTime*.010,0.);
   float cl=smoothstep(.52,.80,vn(cp*1.3)*.62+vn(cp*2.9)*.28+vn(cp*6.1)*.1);
   vec3 cc=mix(uHorCol*1.12,uSunCol*.20+uSkyCol*.44+vec3(.44),.52);
   c=mix(c,cc,cl*.40*smoothstep(.02,.28,t)*(1.-uNight));
  }
 }
 float vig=1.-dot(vNdc,vNdc)*.06;
 vec3 x=c*vig*uExposure;
 x=clamp((x*(2.51*x+.03))/(x*(2.43*x+.59)+.14),0.,1.);
 gl_FragColor=vec4(pow(x,vec3(1./2.2)),1.);
}
`;
