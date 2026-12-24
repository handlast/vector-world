// GLSL for the finishing renderer. Only 4 draw calls in the full path: sky, building+props mesh, grass, blobs.
export const NOISE = /* glsl */`
float h11(float p){p=fract(p*.1031);p*=p+33.33;p*=p+p;return fract(p);}
float h21(vec2 p){vec3 q=fract(vec3(p.xyx)*.1031);q+=dot(q,q.yzx+33.33);return fract((q.x+q.y)*q.z);}
vec2 h22(vec2 p){vec3 q=fract(vec3(p.xyx)*vec3(.1031,.1030,.0973));q+=dot(q,q.yzx+33.33);return fract((q.xx+q.yz)*q.zy);}
float h31(vec3 p){p=fract(p*.1031);p+=dot(p,p.zyx+31.32);return fract((p.x+p.y)*p.z);}
float vn(vec2 p){vec2 i=floor(p),f=fract(p);vec2 u=f*f*(3.-2.*f);
 return mix(mix(h21(i),h21(i+vec2(1.,0.)),u.x),mix(h21(i+vec2(0.,1.)),h21(i+vec2(1.,1.)),u.x),u.y);}
float vn3(vec3 p){vec3 i=floor(p),f=fract(p);vec3 u=f*f*(3.-2.*f);
 return mix(mix(mix(h31(i),h31(i+vec3(1.,0.,0.)),u.x),mix(h31(i+vec3(0.,1.,0.)),h31(i+vec3(1.,1.,0.)),u.x),u.y),
            mix(mix(h31(i+vec3(0.,0.,1.)),h31(i+vec3(1.,0.,1.)),u.x),mix(h31(i+vec3(0.,1.,1.)),h31(i+vec3(1.,1.,1.)),u.x),u.y),u.z);}
float ign(vec2 p){return fract(52.9829189*fract(dot(p,vec2(.06711056,.00583715))));}
vec2 vogel(int i,int n,float phi){float r=sqrt((float(i)+.5)/float(n));float th=float(i)*2.39996323+phi;return r*vec2(cos(th),sin(th));}
`;

export const UNIFORMS = /* glsl */`
uniform vec3 uCam; uniform float uTime;
uniform vec3 uSunDir,uSunCol,uSkyCol,uHorCol,uGndCol,uFogCol;
uniform float uFogDen,uExposure,uNight,uAmbI,uLampOn,uWindowDay,uMoon;
uniform vec4 uFa; // x mat, y detail, z lod, w sun
uniform vec4 uFb; // x shadow, y ao, z lights, w interior
uniform vec4 uFc; // x land, y water, z fog/sky
uniform sampler2D uShadow; uniform vec3 uShU,uShV,uShMin,uShScale; uniform float uShTexel;
uniform highp sampler3D uAO; uniform vec3 uAOMin,uAOInv;
uniform sampler2D uLand; uniform vec4 uLandRect;
uniform float uLCount; uniform vec4 uLP[16]; uniform vec4 uLN[16];
uniform float uRoomN; uniform vec3 uRoomMin[3]; uniform vec3 uRoomMax[3];
`;

export const LIGHTING = /* glsl */`
struct S{vec3 alb;float rough;float spec;float h;float ao;vec3 emis;float metal;};
float lodOn(){return uFa.z;}
float fbmL(vec2 p,float f0,float fp,int octs){
 float s=0.,a=.5,f=f0;
 for(int i=0;i<5;i++){ if(i>=octs)break;
  float fade=uFa.z>.5?1.-smoothstep(.20,.5,fp*f):1.;
  s+=a*fade*(vn(p*f)-.5); f*=2.07;a*=.5;}
 return s*2.;}
vec3 bumpN(vec3 n,vec3 p,float h){
 vec3 dpdx=dFdx(p),dpdy=dFdy(p);float dhx=dFdx(h),dhy=dFdy(h);
 vec3 r1=cross(dpdy,n),r2=cross(n,dpdx);float det=dot(dpdx,r1);
 vec3 g=sign(det)*(dhx*r1+dhy*r2);return normalize(abs(det)*n-g);}
vec3 skyEnv(vec3 d){
 float t=clamp(d.y*.5+.5,0.,1.);
 vec3 c=mix(uHorCol,uSkyCol,smoothstep(.5,.95,t));
 c=mix(uGndCol*.8,c,smoothstep(.40,.52,t));
 c+=uSunCol*pow(max(dot(d,uSunDir),0.),48.)*(uMoon>.5?.04:.14);
 return c;}
float roomMask(vec3 p){
 float m=0.;
 for(int i=0;i<3;i++){ if(float(i)>=uRoomN)break;
  vec3 a=p-(uRoomMin[i]-.03),b=(uRoomMax[i]+.03)-p;
  m=max(m,step(0.,min(min(a.x,a.y),min(min(a.z,b.x),min(b.y,b.z)))));}
 return m;}
float sunShadow(vec3 wp,vec3 Ng,float ndl){
 vec3 p=wp+Ng*uShTexel*1.65+uSunDir*uShTexel*.55;
 vec3 q=vec3(dot(p,uShU),dot(p,uShV),dot(p,uSunDir));
 vec3 uv=(q-uShMin)*uShScale;
 if(uv.x<=0.||uv.y<=0.||uv.x>=1.||uv.y>=1.)return 1.;
 float tx=1./float(textureSize(uShadow,0).x);
 float bias=(uShTexel*1.15+uShTexel*2.15*(1.-clamp(ndl,0.,1.)))*uShScale.z;
 float rot=ign(gl_FragCoord.xy)*6.2832;
 float bs=0.,bn=0.;
 for(int i=0;i<4;i++){vec2 o=vogel(i,4,rot)*tx*10.5;float d=textureLod(uShadow,uv.xy+o,0.).r;if(d>uv.z+bias){bs+=d;bn+=1.;}}
 if(bn<.5)return 1.;
 float dz=(bs/bn-uv.z)/uShScale.z;
 float rad=clamp(dz*.042/uShTexel,1.0,6.5);
 float v=0.;
 for(int i=0;i<8;i++){vec2 o=vogel(i,8,rot+1.3)*tx*rad;float d=textureLod(uShadow,uv.xy+o,0.).r;v+=step(d,uv.z+bias);}
 return v/8.;}
float volAO(vec3 wp,vec3 Ng){
 if(uFb.y<.5)return 1.;
 vec3 b=wp-uAOMin;
 float o=.48*texture(uAO,(b+Ng*.28)*uAOInv).r+.32*texture(uAO,(b+Ng*.64)*uAOInv).r+.20*texture(uAO,(b+Ng*1.2)*uAOInv).r;
 float up=.55*texture(uAO,(b+vec3(0.,.52,0.)+Ng*.16)*uAOInv).r+.45*texture(uAO,(b+vec3(0.,1.30,0.)+Ng*.16)*uAOInv).r;
 return clamp((1.-.84*o)*(1.-.42*up*max(.35,1.-Ng.y*.5)),.12,1.);}
vec3 localLights(vec3 wp,vec3 N,float inR){
 if(uFb.z<.5||(uLampOn<.001&&(inR<.5||uWindowDay<.001)))return vec3(0.);
 vec3 acc=vec3(0.);
 vec3 lamp=vec3(1.,.55,.22);
 for(int i=0;i<16;i++){ if(float(i)>=uLCount)break;
  vec3 c=uLP[i].xyz;
  vec3 d=c-wp;float d2=dot(d,d);
  if(inR<.5&&d2>42.)continue;
  d2=max(d2,.0004);
  vec3 o=uLN[i].xyz;float kind=uLN[i].w,size=uLP[i].w;
  vec3 Ld=d*inversesqrt(d2);
  float side=dot(wp-c,o),nd=max(dot(N,Ld),0.);
  if(kind<1.5){
   if(inR>.5&&side<.08){
    float att=size/(d2*3.14+.65);
    acc+=mix(uSkyCol,uHorCol,.45)*uWindowDay*att*nd*.95;
    if(uLampOn>.001){
     vec3 lp=c-o*.95+vec3(0.,.35,0.);vec3 dl=lp-wp;float e2=max(dot(dl,dl),.04);
     acc+=lamp*uLampOn*max(dot(N,dl*inversesqrt(e2)),0.)*1.75/(e2*.36+.50);
    }
   }else if(side>.0&&uLampOn>.001){
    float cone=smoothstep(.08,.78,dot(-Ld,o));
    acc+=lamp*uLampOn*cone*nd*size*1.45/(d2+.70);
   }
  }else if(uLampOn>.001){
   float fl=.93+.07*sin(uTime*8.5+float(i)*2.3)*sin(uTime*5.1+float(i));
   acc+=vec3(1.,.64,.28)*uLampOn*fl*nd*1.70/(d2*.85+.10);
  }
 }
 return acc;}
vec3 shadeEx(S s,vec3 Ng,vec3 N,vec3 wp,float useRoom,out float shOut){
 vec3 V=normalize(uCam-wp);
 float inR=(useRoom>.5&&uFb.w>.5)?roomMask(wp):0.;
 float ndl=dot(N,uSunDir),ndg=dot(Ng,uSunDir);
 float sh=1.;
 if(uFa.w>.5&&uFb.x>.5&&ndg>-.1)sh=sunShadow(wp,Ng,ndg);
 shOut=sh;
 float sunT=max(ndl,0.)*sh*uFa.w;
 float aov=volAO(wp,Ng);
 vec3 hemi=mix(uGndCol,uSkyCol,N.y*.5+.5)*uAmbI*(uFa.w>.5?1.:1.45);
 // Subtle warm-cool separation in shadow side so shadowed plaster/stone stays luminous, not dead grey
 vec3 warmFill=vec3(1.04,.98,.90)*uGndCol*uSunCol*.14*(1.-abs(N.y))*uFa.w;
 float roomAmb=mix(1.,.052,inR);
 vec3 loc=localLights(wp,N,inR);
 vec3 diff=uSunCol*sunT*mix(.64,1.,aov)+(hemi*roomAmb+warmFill*roomAmb)*aov+loc;
 // Warm darkened wood/plaster inside rooms during day so doorways feel deep and cozy
 vec3 baseAlb=mix(s.alb,s.alb*vec3(.82,.74,.64),inR*(1.-uLampOn*.5));
 vec3 col=baseAlb*diff*s.ao*(1.-s.metal*.85);
 vec3 H=normalize(uSunDir+V);float nh=max(dot(N,H),0.);
 float sp=pow(nh,mix(8.,220.,1.-s.rough))*(1.-s.rough);
 col+=uSunCol*sp*s.spec*sunT*mix(1.,s.alb.r*3.+.2,s.metal);
 vec3 R=reflect(-V,N);float fr=s.spec+(1.-s.spec)*pow(1.-max(dot(N,V),0.),5.);
 col+=skyEnv(R)*fr*(1.-s.rough)*aov*roomAmb*mix(vec3(1.),s.alb*1.8,s.metal);
 return col+s.emis;}
vec3 shade(S s,vec3 Ng,vec3 N,vec3 wp){float sh;return shadeEx(s,Ng,N,wp,1.,sh);}
vec3 finishCol(vec3 col,vec3 wp){
 if(uFc.z>.5){float d=max(0.,length(uCam-wp)-22.);float f=1.-exp(-d*uFogDen*exp(-max(wp.y,0.)*.03));col=mix(col,uFogCol,clamp(f,0.,.82));}
 vec3 x=col*uExposure;
 x=clamp((x*(2.51*x+.03))/(x*(2.43*x+.59)+.14),0.,1.);
 return pow(x,vec3(1./2.2));}
`;

const BUILDING_PATTERNS = /* glsl */`
void plaster(inout S s,vec3 wp,vec2 uv,float fp){
 float lowf=vn3(wp*.42)*.55+vn3(wp*1.15+9.)*.30+vn3(wp*2.6+2.)*.15-.5;
 vec3 tint=mix(vec3(.96,.985,1.03),vec3(1.045,.985,.91),vn3(wp*.22+4.));
 s.alb*=tint*(1.+.18*lowf);
 float g=fbmL(uv,4.5,fp,4);
 if(uFa.y>.5){ s.alb*=1.+.055*g; s.h=((vn(uv*1.5)*.6+vn(uv*3.6)*.4)-.5)*.0038+g*.0016; }
 float gr=smoothstep(1.18,.48,wp.y)*(.50+.50*vn(vec2(uv.x*2.6,wp.y*2.0)));
 s.alb*=mix(vec3(1.),vec3(.62,.64,.52),gr*.52);
 s.rough=.93;s.spec=.025;}
void stoneWall(inout S s,vec3 wp,vec2 uv,float fp){
 float ch=.24;float yy=uv.y+.010*sin(uv.x*1.6);
 float row=floor(yy/ch),fy=fract(yy/ch);
 float len=.48+.42*h11(row*7.13);
 float off=h11(row*3.71)*len;
 float xx=(uv.x+off)/len,cid=floor(xx),fx=fract(xx);
 float rnd=h21(vec2(cid,row)),rn2=h21(vec2(row,cid)+3.7);
 float dj=min(min(fx*len,(1.-fx)*len),min(fy*ch,(1.-fy)*ch));
 float lw=.026;
 float vis=uFa.z>.5?clamp(lw/(fp*1.55),0.,1.):1.;
 float joint=smoothstep(.0,lw,dj);
 vec3 stoneC=s.alb*(.78+.38*rnd)*vec3(1.+.08*(rn2-.5),1.+.02*(rn2-.5),1.-.09*(rn2-.5));
 float lowf=vn3(wp*.55)-.5;stoneC*=1.+.16*lowf;
 vec3 mortar=s.alb*vec3(.66,.64,.58);
 vec3 mean=mix(mortar,stoneC,.86);
 vec3 c=mix(mortar,stoneC,joint);
 s.alb=mix(mean,c,vis*(uFa.y>.5?1.:.4));
 float face=fbmL(uv,12.,fp,3);
 s.alb*=1.+.055*face*vis;
 if(uFa.y>.5)s.h=(joint*(.7+.3*smoothstep(.0,.08,dj))-.7)*.015*vis+face*.0032+(rnd-.5)*.0028;
 float gr=smoothstep(1.25,.48,wp.y);
 s.alb*=mix(vec3(1.),vec3(.56,.62,.48),gr*.52*(.6+.4*vn(vec2(uv.x*2.4,wp.y*2.))));
 s.rough=.88;s.spec=.035;}
void dressed(inout S s,vec3 wp,vec2 uv,float fp){
 float lowf=vn3(wp*.75+1.)-.5;s.alb*=1.+.14*lowf;
 float g=fbmL(uv,9.,fp,3);s.alb*=1.+.05*g;
 if(uFa.y>.5)s.h=g*.0020;
 s.alb*=mix(1.,.78,smoothstep(.92,.48,wp.y)*.58);
 s.rough=.84;s.spec=.04;}
void woodGrain(inout S s,vec3 wp,vec2 uv,float fp,float seed,float paint){
 vec2 q=vec2(uv.x*1.3+seed*37.,uv.y*20.);
 float warp=vn(vec2(q.x*.7,uv.y*3.))*1.5;
 float rings=.5+.5*sin((uv.y*32.+warp*2.8+seed*9.)*1.);
 float g=fbmL(vec2(uv.x*1.8+seed*21.,uv.y*28.),1.,fp,4);
 float k=mix(1.,.22,paint);
 s.alb*=1.+k*(.28*g+.15*(rings-.5));
 float lowf=vn3(wp*.85+seed*5.)-.5;s.alb*=1.+.16*lowf;
 float wear=smoothstep(.56,.90,vn(uv*vec2(3.,13.)+seed*5.));
 s.alb=mix(s.alb,s.alb*vec3(.76,.72,.68),wear*.24*(1.-paint));
 if(uFa.y>.5)s.h=(g*.0015+(rings-.5)*.0009)*mix(1.,.4,paint);
 s.rough=mix(.82,.64,paint);s.spec=mix(.03,.055,paint);}
void shutterLouver(inout S s,vec3 wp,vec2 uv,float fp,float seed,vec3 Ng){
 // Horizontal louver slats along uv.y (vertical axis on shutter face) with smooth LOD fade to prevent moire
 float pitch=.058;float p=fract(uv.y/pitch);
 float tri=p<.78?p/.78:(1.-p)/.22;
 float vis=uFa.z>.5?clamp(pitch/(fp*4.6),0.,1.):1.;
 float g=fbmL(uv,11.,fp,3);
 vec3 wood=vec3(.18,.12,.075);
 float chip=smoothstep(.64,.88,vn(uv*vec2(9.,20.)+seed*9.)+.10*g);
 s.alb=mix(s.alb,wood,clamp(chip*.30,0.,1.)*vis);
 // Soft louver crease darkening + subtle top-slat highlight
 s.alb*=mix(1.,(.72+.32*tri)*(1.-.28*smoothstep(.82,1.,p)),vis);
 s.alb*=1.+.05*g+.10*(vn3(wp*1.4+seed*3.)-.5);
 if(uFa.y>.5&&abs(Ng.y)<.5)s.h=tri*.0050*vis+g*.0010;
 s.rough=.72;s.spec=.05;}
void tileRoof(inout S s,vec3 wp,vec2 uv,float fp,vec3 Ng,bool cap){
 float P=.30,W=cap?.30:.21;
 float c=cap?0.:floor(uv.y/P),t=cap?.5:fract(uv.y/P);
 float rowOff=cap?0.:h11(c*1.7+3.)*W;
 float cx=(uv.x+rowOff)/W,col=floor(cx),fx=fract(cx);
 float rnd=h21(vec2(col,c)),rn2=h21(vec2(c,col)+11.);
 float tv=uFa.z>.5?clamp(.014/(fp*1.6),0.,1.):1.;
 // Warm handcrafted clay variation: ochre / burnt terracotta / sienna
 vec3 tc=s.alb*(.78+.40*rnd)*mix(vec3(.92,.96,1.02),vec3(1.12,.94,.80),rn2);
 float lowf=vn3(wp*.48+7.)-.5;tc*=1.+.18*lowf;
 float gj=smoothstep(.0,.08,fx)*smoothstep(.0,.08,1.-fx);
 float lipAO=mix(1.,.74,smoothstep(.80,1.,t));
 float pan=.5-.5*cos(6.2832*fx);
 vec3 mean=s.alb*mix(1.,.92,.35);
 vec3 shaded=tc*mix(.70,1.,gj)*lipAO;
 float moss=smoothstep(.60,.86,vn(uv*vec2(.85,.75)+3.));
 vec3 mossC=vec3(.075,.115,.035)*(.7+.6*rnd);
 shaded=mix(shaded,mossC,moss*.30*mix(1.,gj,.75));
 float fade=uFa.y>.5?tv:.4;
 s.alb=mix(mean*(1.+.18*lowf),shaded,fade);
 float g=fbmL(uv,15.,fp,3);
 if(uFa.y>.5)s.h=(pan*.0092-(1.-gj)*.0036+(rnd-.5)*.0022+g*.0010)*tv;
 s.rough=.64;s.spec=.045;}
void metalPart(inout S s,vec3 wp,vec2 uv,float fp){
 float g=fbmL(uv,18.,fp,3);float lowf=vn3(wp*3.)-.5;
 s.alb*=1.+.22*lowf+.08*g;
 s.alb=mix(s.alb,vec3(.06,.12,.10),smoothstep(.62,.9,vn3(wp*5.+2.))*.32);
 s.rough=.44;s.spec=.32;s.metal=.52;
 if(uFa.y>.5)s.h=g*.0008;}
void cellular(vec2 p,out float f1,out float f2,out vec2 id){
 vec2 ip=floor(p),fp=fract(p);f1=8.;f2=8.;id=vec2(0.);
 for(int j=-1;j<=1;j++)for(int i=-1;i<=1;i++){
  vec2 g=vec2(float(i),float(j));vec2 o=h22(ip+g);
  float d=length(g+o*.86+.07-fp);
  if(d<f1){f2=f1;f1=d;id=ip+g;}else if(d<f2)f2=d;}}
void groundTop(inout S s,vec3 wp,float fp,float sem){
 vec2 warp=(vec2(vn(wp.xz*2.1),vn(wp.xz*2.1+5.3))-.5)*.30+(vec2(vn(wp.xz*5.8),vn(wp.xz*5.8+9.))-.5)*.08;
 vec2 luv=(wp.xz+warp-uLandRect.xy)/uLandRect.zw;
 vec4 Lm=texture(uLand,luv);
 vec4 L0=texture(uLand,(wp.xz-uLandRect.xy)/uLandRect.zw);
 float stoneM=max(max(Lm.g,Lm.b),Lm.a);
 float st=smoothstep(.42,.58,stoneM);
 float wet=smoothstep(.10,.50,L0.r)*(1.-st);
 vec3 base=s.alb;
 float clump=fbmL(wp.xz,2.4,fp,5);
 float lushN=vn(wp.xz*.52+3.)+.42*clump;
 // True linear PBR meadow greens (rich sunlit olive-emerald, never pastel mint)
 vec3 gA=vec3(.032,.078,.014),gB=vec3(.088,.148,.030);
 vec3 grass=mix(gA,gB,smoothstep(.22,.82,lushN));
 grass=mix(grass,base*vec3(.52,.62,.32),.22);
 float blade=uFa.y>.5?(vn(wp.xz*vec2(44.,48.))*.5+vn(wp.xz*vec2(98.,88.))*.5):.5;
 float bv=uFa.z>.5?clamp(.02/(fp*2.),0.,1.):1.;
 grass*=1.+.22*(blade-.5)*bv+.18*clump;
 float flw=step(.94,h21(floor(wp.xz*9.)))*smoothstep(.58,.18,length(fract(wp.xz*9.)-.5))*bv*step(.56,vn(wp.xz*.6+8.));
 grass=mix(grass,vec3(.78,.68,.38),flw*.65);
 vec3 dirt=vec3(.088,.056,.032)*(.78+.44*vn(wp.xz*7.5));
 float band=smoothstep(.12,.40,stoneM)*(1.-st);
 vec3 gcol=mix(grass,dirt,clamp(band*1.12+wet*.55,0.,1.));
 gcol*=1.-.38*wet;
 // Organic flagstones with recessed mossy mortar
 float f1,f2;vec2 id;cellular(wp.xz/.58+vn(wp.xz*.9)*.28,f1,f2,id);
 float edge=(f2-f1)*.58;
 float lw=.046;float jv=uFa.z>.5?clamp(lw/(fp*1.75),0.,1.):1.;
 float gap=smoothstep(.0,lw,edge);
 float r1=h21(id+3.1),r2=h21(id.yx+7.7);
 vec3 stoneBase=base*(Lm.b>Lm.g?vec3(.72,.70,.68):vec3(.82,.77,.69));
 vec3 sc=stoneBase*(.76+.42*r1)*vec3(1.+.06*(r2-.5),1.,1.-.07*(r2-.5));
 sc*=1.+.14*(vn3(wp*.8)-.5);
 vec3 gapC=mix(vec3(.048,.075,.024),sc*.38,.42);
 vec3 stoneC=mix(gapC,sc,mix(.88,gap,jv));
 float barsM=Lm.a;float bar=step(.5,fract(wp.x*9.))*smoothstep(.0,.15,fract(wp.x*9.))*smoothstep(.0,.15,1.-fract(wp.x*9.));
 vec3 grate=vec3(.045,.048,.052)*mix(.55,1.,bar);
 stoneC=mix(stoneC,grate,smoothstep(.35,.65,barsM));
 s.alb=mix(gcol,stoneC,st);
 if(uFa.y>.5)s.h=mix(clump*.010+(blade-.5)*.0036*bv,(gap-.7)*.012*jv+(r1-.5)*.0028,st);
 s.rough=mix(.95,.80,st);s.spec=mix(.02,.045,st);
 if(wet>0.)s.rough=mix(s.rough,.52,wet);}
void groundSide(inout S s,vec3 wp,vec2 uv,float fp,float sem){
 float y=wp.y;
 if(sem<7.5){
  vec3 soil=vec3(.095,.058,.032)*(.68+.64*vn(vec2(uv.x*2.4,y*9.)));
  float strata=smoothstep(.45,.56,vn(vec2(uv.x*.85,y*15.)));soil*=1.-.26*strata;
  float lip=smoothstep(.40,.465,y);
  vec3 g=vec3(.045,.098,.020)*(.8+.4*vn(vec2(uv.x*14.,y*20.)));
  s.alb=mix(soil,g,lip);s.rough=.96;s.spec=.01;
  if(uFa.y>.5)s.h=(vn(vec2(uv.x*8.,y*14.))-.5)*.010;
 }else{ stoneWall(s,wp,uv,fp); }}
`;

export const BUILDING_VS = /* glsl */`
attribute vec3 aCol;attribute vec2 aUv;attribute vec4 aSem;
varying vec3 vW;varying vec3 vN;varying vec3 vC;varying vec2 vUV;flat varying vec4 vSem;
void main(){vW=position;vN=normal;vC=aCol;vUV=aUv;vSem=aSem;gl_Position=projectionMatrix*viewMatrix*vec4(position,1.);}
`;

export const BUILDING_FS = /* glsl */`
precision highp float;
varying vec3 vW;varying vec3 vN;varying vec3 vC;varying vec2 vUV;flat varying vec4 vSem;
${UNIFORMS}${NOISE}${LIGHTING}${BUILDING_PATTERNS}
vec3 waterShade(vec3 wp,vec3 Ng,float fp){
 float t=uTime;
 vec2 q=wp.xz;
 vec2 w1=vec2(vn(q*3.4+vec2(t*.18,t*.11)),vn(q*3.4+vec2(7.3-t*.13,t*.18)));
 vec2 w2=vec2(vn(q*8.6+vec2(-t*.32,t*.24)),vn(q*8.6+vec2(3.1,t*.29)));
 float fade=uFa.z>.5?1.-smoothstep(.01,.05,fp):1.;
 vec2 g=((w1-.5)*.11+(w2-.5)*.055*fade)*(uFc.y>.5?1.:0.);
 vec3 n=normalize(vec3(g.x,1.,g.y));
 vec3 V=normalize(uCam-wp);
 float fr=.025+.72*pow(1.-max(dot(n,V),0.),4.5);
 vec3 R=reflect(-V,n);
 vec2 luv=(wp.xz-uLandRect.xy)/uLandRect.zw;
 float w=texture(uLand,luv).r;
 float shore=smoothstep(.48,.86,w);
 vec3 deep=vec3(.012,.048,.062),shal=vec3(.052,.152,.138);
 vec3 body=mix(shal,deep,shore);
 body=mix(body,vec3(.045,.085,.045),smoothstep(.2,.9,vn(q*1.3+4.))*.25);
 float aov=volAO(wp,vec3(0.,1.,0.));
 float sh=(uFa.w>.5&&uFb.x>.5)?sunShadow(wp,vec3(0.,1.,0.),dot(vec3(0.,1.,0.),uSunDir)):1.;
 vec3 lit=body*(uSunCol*.42*sh*uFa.w+mix(uGndCol,uSkyCol,.72)*uAmbI)*aov;
 vec3 refl=skyEnv(R)*(.42+.58*sh)*(uMoon>.5?.62:.92);
 vec3 H=normalize(uSunDir+V);
 float glint=pow(max(dot(n,H),0.),280.)*sh*uFa.w*(uMoon>.5?.45:2.4);
 vec3 col=mix(lit,refl,fr)+uSunCol*glint;
 // Warm reflections of real semantic opening/lantern lights on night/dusk water
 vec3 locSpec=vec3(0.);
 if(uFb.z>.5&&uLampOn>.01){
  for(int i=0;i<16;i++){ if(float(i)>=uLCount)break;
   vec3 lp=uLP[i].xyz;vec3 d=lp-wp;float d2=max(dot(d,d),.25);vec3 L=d*inversesqrt(d2);
   vec3 Hw=normalize(L+V);float sp=pow(max(dot(n,Hw),0.),42.);
   locSpec+=vec3(1.,.60,.24)*uLampOn*sp*(uLN[i].w>1.5?1.1:.65)/(d2*.35+.8);
  }
 }
 col+=locSpec+localLights(wp,n,0.)*vec3(.08,.12,.11);
 float foam=smoothstep(.48,.57,w)*(1.-smoothstep(.57,.72,w));
 float fn=vn(q*9.5+vec2(t*.35,-t*.28))*.6+vn(q*22.-t*.45)*.4;
 vec3 foamCol=mix(vec3(.62,.68,.66),vec3(.24,.30,.38),uNight)*(.35+.65*sh*uFa.w+.25);
 col=mix(col,foamCol,foam*smoothstep(.38,.72,fn)*.48);
 return col;}
void main(){
 vec3 Ng=normalize(vN);
 float sem=vSem.x+.5;sem=floor(sem);
 float seed=vSem.y;
 vec3 wp=vW;vec2 uv=vUV;
 float fp=max(length(dFdx(uv)),length(dFdy(uv)));
 S s;s.alb=vC;s.rough=.85;s.spec=.04;s.h=0.;s.ao=1.;s.emis=vec3(0.);s.metal=0.;
 vec3 N=Ng;
 if(uFa.x>.5){
  if(sem<.5)plaster(s,wp,uv,fp);
  else if(sem<1.5)stoneWall(s,wp,uv,fp);
  else if(sem<2.5)woodGrain(s,wp,uv,fp,seed,0.);
  else if(sem<3.5){
   if(Ng.y<-.3){S w2=s;w2.alb=vec3(.13,.085,.052);woodGrain(w2,wp,uv,fp,seed,0.);s=w2;s.alb*=.72;}
   else tileRoof(s,wp,uv,fp,Ng,false);}
  else if(sem<4.5)woodGrain(s,wp,uv,fp,seed,.75);
  else if(sem<5.5)shutterLouver(s,wp,uv,fp,seed,Ng);
  else if(sem<6.5)metalPart(s,wp,uv,fp);
  else if(sem<8.5){
   if(Ng.y>.5){ if(uFc.x>.5)groundTop(s,wp,fp,sem); else { s.rough=.9;s.spec=.02; } }
   else groundSide(s,wp,uv,fp,sem);}
  else if(sem<9.5){ s.alb=vec3(.03,.07,.075); }
  else if(sem<10.5)dressed(s,wp,uv,fp);
  else if(sem<11.5)tileRoof(s,wp,uv,fp,Ng,true);
  else if(sem<12.5)woodGrain(s,wp,uv,fp,seed,.85);
  else { s.alb=vec3(.04,.03,.02); s.emis=vec3(1.,.64,.26)*(uLampOn*3.6+.14); s.rough=.3;s.spec=.1; }
 }else{
  s.alb=vC; if(sem>12.5){ s.emis=vec3(1.,.64,.26)*(uLampOn*3.6+.14); }
 }
 float bf=uFa.z>.5?1.-smoothstep(.008,.035,fp):1.;
 if(uFa.y>.5&&abs(s.h)>1e-6)N=bumpN(Ng,wp,s.h*bf);
 vec3 col;
 if(sem>8.5&&sem<9.5&&Ng.y>.5&&uFc.y>.5){ col=waterShade(wp,Ng,fp); }
 else col=shade(s,Ng,N,wp);
 gl_FragColor=vec4(finishCol(col,wp),1.);
}
`;

// ---------------- instanced grass tufts / reeds ----------------
export const GRASS_VS = /* glsl */`
attribute vec4 iA;attribute vec4 iB;attribute vec3 aNrm;
uniform float uTime;
varying vec3 vW;varying vec3 vN;varying float vH;varying float vTint;varying float vType;
void main(){
 float c=cos(iA.w),s=sin(iA.w);
 vec3 p=position;
 float hh=iB.x,ww=iB.y;
 float hf=p.y;
 p.y*=hh;p.xz*=ww;
 float sw=sin(uTime*1.5+iA.x*.8+iA.z*.65)*.55+sin(uTime*2.6+iA.z*1.4+iA.x*.5)*.25;
 float amp=hf*hf*hh*(iB.w>.5?.10:.16);
 p.x+=amp*sw;p.z+=amp*sw*.5;
 vec3 r=vec3(c*p.x+s*p.z,p.y,-s*p.x+c*p.z);
 vec3 nr=vec3(c*aNrm.x+s*aNrm.z,aNrm.y,-s*aNrm.x+c*aNrm.z);
 vW=iA.xyz+r;vN=nr;vH=hf;vTint=iB.z;vType=iB.w;
 gl_Position=projectionMatrix*viewMatrix*vec4(vW,1.);}
`;
export const GRASS_FS = /* glsl */`
precision highp float;
varying vec3 vW;varying vec3 vN;varying float vH;varying float vTint;varying float vType;
${UNIFORMS}${NOISE}${LIGHTING}
void main(){
 vec3 up=vec3(0.,1.,0.);
 vec3 Ng=normalize(vN);if(!gl_FrontFacing)Ng=-Ng;
 vec3 N=normalize(mix(Ng,up,.55));
 vec3 lo=vType>.5?vec3(.032,.058,.014):vec3(.020,.052,.009);
 vec3 hi=vType>.5?vec3(.19,.20,.068):vec3(.115,.205,.038);
 vec3 alb=mix(lo,hi,smoothstep(.0,1.,vH))*(.76+.46*vTint)*mix(vec3(.92,1.,.88),vec3(1.14,1.02,.70),vn(vW.xz*.45)*.8);
 S s;s.alb=alb;s.rough=.9;s.spec=.025;s.h=0.;s.ao=mix(.38,1.,vH);s.emis=vec3(0.);s.metal=0.;
 float sh;
 vec3 col=shadeEx(s,up,N,vW,0.,sh);
 float back=max(dot(-Ng,uSunDir),0.);
 col+=alb*uSunCol*back*sh*uFa.w*.42*vH;
 gl_FragColor=vec4(finishCol(col,vW),1.);
}
`;

// ---------------- instanced soft volumes: bushes, canopies, ivy, rocks, flowers ----------------
export const BLOB_VS = /* glsl */`
attribute vec4 iA;attribute vec4 iB;attribute vec4 iC;
varying vec3 vW;varying vec3 vN;varying vec3 vCol;varying float vType;varying float vLy;varying vec3 vCenter;
${NOISE}
void main(){
 float type=iC.w;
 vec3 p=position;
 float lump=type<.5||(type>2.5&&type<3.5)?.38:(type<1.5?.28:(type>3.5?.26:.06));
 float l=(vn3(p*2.3+iA.xyz*.82)-.5)*lump+(vn3(p*5.4+iA.zyx*1.35)-.5)*lump*.48;
 vec3 q=p*(1.+l);
 vec3 sp=q*iA.w*iB.xyz;
 float c=cos(iB.w),s=sin(iB.w);
 vec3 r=vec3(c*sp.x+s*sp.z,sp.y,-s*sp.x+c*sp.z);
 vec3 n0=normalize(p/max(iB.xyz,vec3(.2)));
 vec3 nr=vec3(c*n0.x+s*n0.z,n0.y,-s*n0.x+c*n0.z);
 vW=iA.xyz+r;vN=nr;vCol=iC.rgb;vType=type;vLy=p.y;vCenter=iA.xyz;
 gl_Position=projectionMatrix*viewMatrix*vec4(vW,1.);}
`;
export const BLOB_FS = /* glsl */`
precision highp float;
varying vec3 vW;varying vec3 vN;varying vec3 vCol;varying float vType;varying float vLy;varying vec3 vCenter;
${UNIFORMS}${NOISE}${LIGHTING}
void main(){
 vec3 Ng=normalize(vN);
 vec3 N=Ng;
 S s;s.alb=vCol;s.rough=.85;s.spec=.025;s.h=0.;s.ao=1.;s.emis=vec3(0.);s.metal=0.;
 float ty=vType;
 if(ty<1.5&&ty>.5){
  // River rocks: mottled granite/limestone with mossy crown
  float g=vn3(vW*6.5)*.6+vn3(vW*18.)*.4;
  s.alb=vCol*(.72+.54*g);
  float moss=smoothstep(.48,.86,Ng.y)*smoothstep(.42,.74,vn3(vW*3.2+2.));
  s.alb=mix(s.alb,vec3(.048,.085,.022),moss*.72);
  N=normalize(Ng+(vec3(vn3(vW*8.5),vn3(vW*8.5+5.),vn3(vW*8.5+11.))-.5)*.65);
  s.rough=.90;s.spec=.035;
 }else if(ty>1.5&&ty<2.5){
  // Blossoms / wildflowers
  s.alb=vCol;s.emis=vCol*.06*(1.-uNight*.7);s.rough=.72;
 }else{
  // Painterly Tiny Glade leaf clusters: mottled sunlit tips + deep forest-shade hollows
  vec3 pn=vW*7.5;
  vec3 lfN=vec3(vn3(pn),vn3(pn+7.),vn3(pn+13.))-.5;
  N=normalize(Ng+lfN*1.15);
  float sp=vn3(vW*11.)*.55+vn3(vW*25.)*.45;
  float leafTip=smoothstep(.35,.78,sp)*smoothstep(-.15,.85,vLy);
  vec3 shadeTint=vec3(.62,.78,.68);
  vec3 sunTip=vec3(1.38,1.22,.68);
  s.alb=vCol*(.56+.68*sp)*mix(shadeTint,sunTip,leafTip*.75);
  s.ao=mix(.34,1.,smoothstep(-1.,.58,vLy));
  s.rough=.82;s.spec=.03;
 }
 float sh;
 vec3 col=shadeEx(s,Ng,N,vW,0.,sh);
 if(!(ty<1.5&&ty>.5)&&!(ty>1.5&&ty<2.5)){
  float back=max(dot(-N,uSunDir),0.);
  col+=s.alb*uSunCol*back*sh*uFa.w*.34;
 }
 gl_FragColor=vec4(finishCol(col,vW),1.);
}
`;

// ---------------- sky dome (drawn last at far depth: only uncovered pixels are shaded) ----------------
export const SKY_VS = /* glsl */`
varying vec2 vNdc;
void main(){vNdc=position.xy;gl_Position=vec4(position.xy,1.,1.);}
`;
export const SKY_FS = /* glsl */`
precision highp float;
varying vec2 vNdc;
uniform vec3 uCamR,uCamU,uCamF;uniform vec2 uTan;
${UNIFORMS}${NOISE}
void main(){
 vec3 d=normalize(uCamF+vNdc.x*uTan.x*uCamR+vNdc.y*uTan.y*uCamU);
 float t=d.y;
 vec3 c=mix(uHorCol,uSkyCol,pow(clamp(t,0.,1.),.48));
 // Clean atmospheric backdrop below horizon (soft blue-sage mist in day, muted twilight in dusk, deep indigo at night)
 vec3 lowMist=mix(uHorCol*.72,uSkyCol*.52+uGndCol*.48,.58);
 vec3 deepLow=mix(uSkyCol*.36+uGndCol*.38,uHorCol*.34,.35);
 vec3 below=mix(uHorCol,lowMist,smoothstep(.0,-.12,t));
 below=mix(below,deepLow,smoothstep(-.10,-.58,t));
 c=t>=0.?c:below;
 if(t>0.){
  float sd=max(dot(d,uSunDir),0.);
  float day=1.-uNight;
  c+=uSunCol*(pow(sd,900.)*7.+pow(sd,40.)*.09*day+pow(sd,6.)*.045*day)*(uMoon>.5?0.:1.);
  if(uMoon>.5){
   float md=pow(sd,2600.)*2.2+pow(sd,60.)*.035;
   c+=vec3(.75,.85,1.)*md;
   vec3 q=d*140.;vec3 cell=floor(q);float r=h31(cell);
   float star=step(.9935,r)*smoothstep(.55,.0,length(fract(q)-.5))*(.5+.5*sin(uTime*1.7+r*60.));
   c+=vec3(.9,.95,1.)*star*smoothstep(.02,.25,t)*1.6;
  }
  if(uNight<.9){
   vec2 cp=d.xz/(t+.28)*1.1+vec2(uTime*.012,0.);
   float cl=smoothstep(.50,.78,vn(cp*1.3)*.62+vn(cp*2.9)*.28+vn(cp*6.1)*.1);
   vec3 cc=mix(uHorCol*1.12,uSunCol*.24+uSkyCol*.5+vec3(.45),.5);
   c=mix(c,cc,cl*.50*smoothstep(.02,.28,t)*(1.-uNight));
  }
 }
 // Subtle radial framing vignette so the architecture stays the focal point
 float vig=1.-dot(vNdc,vNdc)*.08;
 vec3 x=c*vig*uExposure;
 x=clamp((x*(2.51*x+.03))/(x*(2.43*x+.59)+.14),0.,1.);
 gl_FragColor=vec4(pow(x,vec3(1./2.2)),1.);
}
`;
