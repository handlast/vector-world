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
struct S{vec3 alb;float rough;float spec;float h;float ao;vec3 emis;float metal;};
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
 float t=clamp(d.y*.5+.5,0.,1.);
 vec3 c=mix(uHorCol,uSkyCol,smoothstep(.5,.95,t));
 c=mix(uGndCol*.85,c,smoothstep(.38,.52,t));
 float horBand=exp(-abs(d.y)*6.5)*uNight;
 c+=uUrbanGlow*horBand*1.45;
 c+=uSunCol*pow(max(dot(d,uSunDir),0.),48.)*(uMoon>.5?.04:.14);
 return c;}
float sunShadow(vec3 wp,vec3 Ng,float ndl){
 vec3 p=wp+Ng*uShTexel*1.55+uSunDir*uShTexel*.55;
 vec3 q=vec3(dot(p,uShU),dot(p,uShV),dot(p,uSunDir));
 vec3 uv=(q-uShMin)*uShScale;
 if(uv.x<=0.||uv.y<=0.||uv.x>=1.||uv.y>=1.)return 1.;
 float tx=1./float(textureSize(uShadow,0).x);
 float bias=(uShTexel*1.10+uShTexel*2.05*(1.-clamp(ndl,0.,1.)))*uShScale.z;
 float rot=ign(gl_FragCoord.xy)*6.2832;
 float v=0.;
 for(int i=0;i<6;i++){
  vec2 o=vogel(i,6,rot)*tx*2.4;
  float d=textureLod(uShadow,uv.xy+o,0.).r;
  v+=step(d,uv.z+bias);
 }
 return v/6.;}
float volAO(vec3 wp,vec3 Ng){
 if(uFb.y<.5)return 1.;
 vec3 b=wp-uAOMin;
 float o=.46*texture(uAO,(b+Ng*1.4)*uAOInv).r+.34*texture(uAO,(b+Ng*3.2)*uAOInv).r+.20*texture(uAO,(b+Ng*6.0)*uAOInv).r;
 float up=.55*texture(uAO,(b+vec3(0.,2.2,0.)+Ng*.8)*uAOInv).r+.45*texture(uAO,(b+vec3(0.,6.5,0.)+Ng*.8)*uAOInv).r;
 float baseGrime=smoothstep(2.4,0.0,wp.y)*(1.-abs(Ng.y))*.26;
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
vec3 shadeUrban(S s,vec3 Ng,vec3 N,vec3 wp){
 vec3 V=normalize(uCam-wp);
 float ndl=dot(N,uSunDir),ndg=dot(Ng,uSunDir);
 float sh=1.;
 if(uFa.w>.5&&uFb.x>.5&&ndg>-.1)sh=sunShadow(wp,Ng,ndg);
 float sunT=max(ndl,0.)*sh*uFa.w;
 float aov=volAO(wp,Ng);
 vec3 hemi=mix(uGndCol,uSkyCol,N.y*.5+.5)*uAmbI*(uFa.w>.5?1.:1.42);
 // Subtle warm-cool urban canyon bounce so dark night facades read crisply
 vec3 canyonFill=uUrbanGlow*(.28+.32*(1.-abs(N.y)))*uNight;
 vec3 lf=urbanLightField(wp,N);
 vec3 loc=localLights(wp,N,V,s.rough,s.spec);
 vec3 diff=uSunCol*sunT*mix(.66,1.,aov)+(hemi+canyonFill)*aov+lf;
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
 vec3 col=s.alb*diff*s.ao*(1.-s.metal*.82)+s.alb*loc*(1.-s.metal*.65);
 vec3 H=normalize(uSunDir+V);
 float nh=max(dot(N,H),0.);
 float sp=pow(nh,mix(8.,200.,1.-s.rough))*(1.-s.rough);
 col+=uSunCol*sp*s.spec*sunT*mix(1.,s.alb.r*2.8+.25,s.metal);
 vec3 R=reflect(-V,N);
 float fr=s.spec+(1.-s.spec)*pow(1.-max(dot(N,V),0.),5.);
 vec3 envR=skyEnv(R);
 // Ground & wet road reflections pick up nearby urban light field softly
 if(uFb.z>.5&&uLampOn>.01&&Ng.y>.7&&uWetness>.05){
  vec2 ruv=(wp.xz+R.xz*2.8-uLFRect.xy)/uLFRect.zw;
  if(ruv.x>0.&&ruv.x<1.&&ruv.y>0.&&ruv.y<1.){
   envR+=texture(uLightField,ruv).rgb*uLampOn*uWetness*1.15;
  }
 }
 col+=envR*fr*(1.-s.rough)*aov*mix(vec3(1.),s.alb*1.75,s.metal);
 return col+s.emis;}
vec3 finishCol(vec3 col,vec3 wp){
 if(uFc.z>.5){
  float d=max(0.,length(uCam-wp)-26.);
  float f=1.-exp(-d*uFogDen*exp(-max(wp.y,0.)*.018));
  col=mix(col,uFogCol,clamp(f,0.,.78));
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
 float gr=smoothstep(2.2,.2,wp.y)*(.45+.55*vn(vec2(uv.x*1.6,wp.y*1.4)));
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
 float stud=smoothstep(.34,.18,length(f));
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
 S s;s.alb=vC;s.rough=.82;s.spec=.04;s.h=0.;s.ao=1.;s.emis=vec3(0.);s.metal=0.;
 vec3 N=Ng;
 if(uFa.x>.5){
  if(sem<.5)concreteMat(s,wp,uv,fp);
  else if(sem<1.5)claddingMat(s,wp,uv,fp);
  else if(sem<2.5)metalMat(s,wp,uv,fp);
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
  else if(sem<13.5)woodAccentMat(s,wp,uv,fp,seed);
  else if(sem<14.5){ s.rough=.92;s.spec=.02; } // bark
  else vehicleBodyMat(s,wp,uv,fp);
 }else{
  s.alb=vC;
  if(sem>9.5&&sem<11.5&&uFb.z>.5)s.emis=vC*uLampOn*1.6;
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
 vec3 N=normalize(Ng+lfN*.95);
 float sp=vn3(vW*9.)*.55+vn3(vW*20.)*.45;
 S s;
 s.alb=vCol*(.62+.58*sp);
 s.rough=.84;s.spec=.025;s.h=0.;s.ao=mix(.42,1.,smoothstep(-1.,.6,vLy));s.emis=vec3(0.);s.metal=0.;
 vec3 col=shadeUrban(s,Ng,N,vW);
 gl_FragColor=vec4(finishCol(col,vW),1.);
}
`;

// Urban sky dome (reuses finish SKY_VS and adds subtle megalopolis Tokyo urban horizon light pollution at night)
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
 // Megalopolis urban night sky glow near horizon
 float horGlow=exp(-abs(t)*5.2)*uNight;
 c+=uUrbanGlow*horGlow*1.35;
 if(t>0.){
  float sd=max(dot(d,uSunDir),0.);
  float day=1.-uNight;
  c+=uSunCol*(pow(sd,900.)*6.5+pow(sd,40.)*.09*day+pow(sd,6.)*.045*day)*(uMoon>.5?0.:1.);
  if(uMoon>.5){
   float md=pow(sd,2400.)*2.0+pow(sd,60.)*.035;
   c+=vec3(.78,.86,1.)*md;
   vec3 q=d*140.;vec3 cell=floor(q);float r=h31(cell);
   float star=step(.995,r)*smoothstep(.55,0.,length(fract(q)-.5))*(.5+.5*sin(uTime*1.7+r*60.));
   c+=vec3(.88,.93,1.)*star*smoothstep(.12,.45,t)*1.1;
  }
  if(uNight<.92){
   vec2 cp=d.xz/(t+.30)*1.05+vec2(uTime*.010,0.);
   float cl=smoothstep(.52,.80,vn(cp*1.3)*.62+vn(cp*2.9)*.28+vn(cp*6.1)*.1);
   vec3 cc=mix(uHorCol*1.12,uSunCol*.22+uSkyCol*.48+vec3(.42),.5);
   c=mix(c,cc,cl*.44*smoothstep(.02,.28,t)*(1.-uNight));
  }
 }
 float vig=1.-dot(vNdc,vNdc)*.07;
 vec3 x=c*vig*uExposure;
 x=clamp((x*(2.51*x+.03))/(x*(2.43*x+.59)+.14),0.,1.);
 gl_FragColor=vec4(pow(x,vec3(1./2.2)),1.);
}
`;
