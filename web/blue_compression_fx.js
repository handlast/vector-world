import * as THREE from "three";
import { makeOrbStreams } from "./limitless_orb_streams.js";
import { makeLimitlessSolidCore } from "./limitless_solid_core.js";

// Presentation of an authoritative Blue carrier only. No rubble meshes, target
// coordinates, physics, contacts or inferred flight. World surfaces still occlude it.
export function makeBlueCompression(field=false) {
  const root=new THREE.Group();root.name=field?"limitless-blue-field":"limitless-blue-flight";
  const mat=new THREE.ShaderMaterial({
    uniforms:{uTime:{value:0},uFocus:{value:0},uReach:{value:1}},
    transparent:true,depthTest:true,depthWrite:false,side:THREE.DoubleSide,
    vertexShader:`
      uniform float uReach;
      varying vec2 q;
      void main(){
        q=position.xy;
        vec4 centre=modelViewMatrix*vec4(0.,0.,0.,1.);
        vec2 scale=vec2(length(modelMatrix[0].xyz),length(modelMatrix[1].xyz));
        // Physical-radius billboard anchored at its real depth, not an overlay.
        centre.xy+=q*scale*1.10*uReach;
        gl_Position=projectionMatrix*centre;
      }`,
    fragmentShader:`
      varying vec2 q;uniform float uTime,uFocus,uReach;
      float hash(float n){return fract(sin(n*12.9898+4.14)*437.5453);}
      float sdSeg(vec2 p,vec2 a,vec2 b){
        vec2 ab=b-a;return length(p-a-ab*clamp(dot(p-a,ab)/dot(ab,ab),0.,1.));
      }
      void main(){
        // Unequal fixed branches with broken bent paths. Their illuminated
        // streaks travel inward, while the place they feed remains motionless.
        vec2 p=q;float t=uTime;float r=length(p);float aa=max(fwidth(r),.0012);
        float acute=0.,ink=0.,filament=0.,tipFlash=0.;
        for(int i=0;i<12;i++){
          float fi=float(i);float a=fi*2.399963+(.21*hash(fi+4.)-.105);
          vec2 n=vec2(cos(a),sin(a)),v=vec2(-n.y,n.x);
          float s=hash(fi+1.);float reach=.29+.68*s*s;
          float bend=(hash(fi+8.)-.5)*.24;
          float phase=fract(t*(.57+.14*s)+.23*fi);
          float wave=1.-smoothstep(.025,.19,abs(r/reach-(1.-phase)));
          float force=1.+.09*uFocus;
          vec2 mid=n*(reach*.49)+v*(bend+.012*sin(t*2.7+fi));
          vec2 elbow=n*(reach*.73)-v*bend*.30;
          vec2 end=n*reach+v*bend*.15;
          float line=min(sdSeg(p,n*.045,mid),min(sdSeg(p,mid,elbow),sdSeg(p,elbow,end)));
          float u=clamp(r/reach,0.,1.);
          float width=(.014+.071*(1.-u)*(1.-u))*(.65+s*.62)*force;
          float mask=1.-smoothstep(width-aa,width+aa,line);
          acute=max(acute,mask);
          ink=max(ink, (1.-smoothstep(width*.75,width*3.3+aa,line))*(1.-u*.55));
          filament=max(filament,mask*(.29+.71*wave)*(1.-u*.30));
          // Intermittent inset white marks occupy only the compression front.
          tipFlash=max(tipFlash,(1.-smoothstep(width*.12,width*.42+aa,line))*wave*(1.-u));
        }
        float a=atan(p.y,p.x);
        float facets=.13+.023*cos(a*3.-.7)+.018*sin(a*7.+.5)+.012*cos(a*13.);
        float face=1.-smoothstep(facets-aa,facets+aa,r);
        float soft=.22*exp(-9.*r*r)*(1.-smoothstep(.50,1.,r));
        float cover=max(max(acute*.78,ink*.67),max(face,soft));
        if(cover<.014)discard;
        vec3 color=mix(vec3(.012,.027,.20),vec3(.015,.10,.86),ink);
        color=mix(color,vec3(.07,.46,1.),filament);
        color=mix(color,vec3(.73,.94,1.),tipFlash*.91);
        float centre=(1.-smoothstep(.020,facets,r))*.80;
        color=mix(color,mix(vec3(.21,.63,1.),vec3(.87,.96,1.),centre),face);
        gl_FragColor=vec4(color,cover);
      }`
  });
  // The actual hot footprint is deliberately much smaller than the influence
  // radius. Leave the solid/visible edges of captured geometry readable.
  const core=new THREE.Mesh(new THREE.PlaneGeometry(2.12,2.12),mat);
  core.name="cobalt-gravity-compression";core.frustumCulled=false;root.add(core);
  const sphere=makeLimitlessSolidCore("blue",.63);
  const streams=makeOrbStreams("blue");
  root.add(sphere,streams);
  return {root,core,sphere,streams,kind:"blue",field,elapsed:0,reach:1,rate:1};
}
export function updateBlueCompression(flow) {
  const u=flow.core.material.uniforms;
  u.uTime.value=flow.elapsed*flow.rate;
  flow.sphere.material.uniforms.time.value=u.uTime.value;
  flow.streams.material.uniforms.time.value=u.uTime.value;
  flow.streams.rotation.y=u.uTime.value*.42;
  u.uFocus.value=THREE.MathUtils.clamp((flow.rate-1)/.44,0,1);
  u.uReach.value=THREE.MathUtils.clamp(flow.reach,.40,1.22);
}
