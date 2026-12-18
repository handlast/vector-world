import * as THREE from "three";

export const SHRINE_FORM_TIME=.62;
const phase=(x,a,b)=>THREE.MathUtils.smoothstep(x,a,b);

// The physical model never changes height. A fragment reveal condenses it
// out of thin, ground-anchored streams; no transparent copy of the shrine.
export function attachShrineFormation(body){
  const reveal={value:0}, fracture={value:0};
  for(const obj of body.children){
    const m=obj.material;
    m.customProgramCacheKey=()=>"shrine-cracked-condense-v2";
    m.onBeforeCompile=shader=>{
      shader.uniforms.condense=reveal;
      shader.uniforms.fracture=fracture;
      shader.vertexShader="varying vec3 shrineLocal;\n"+shader.vertexShader.replace(
        "#include <begin_vertex>","#include <begin_vertex>\nshrineLocal=position;");
      shader.fragmentShader="uniform float condense,fracture; varying vec3 shrineLocal;\n"+
        shader.fragmentShader.replace("#include <color_fragment>",`
          #include <color_fragment>
          if(fracture>.01){
            // Local coordinates are shared across roof, beams and all faces.
            vec3 cell=shrineLocal*.44;
            cell+=.18*sin(cell.yzx*3.)+.045*sin(cell.zxy*11.);
            vec3 seams=abs(fract(cell)-.5);
            float gap=min(seams.x,min(seams.y,seams.z));
            float activeCrack=smoothstep(.4,1.,fracture+.24*sin(cell.x+cell.y));
            float width=activeCrack*.013;
            float heat=1.-smoothstep(width,width+clamp(fwidth(gap),.003,.025),gap);
            diffuseColor.rgb=mix(diffuseColor.rgb,vec3(2.5,.19,.026),activeCrack*heat);
            if(gap<width*.45)discard;
          }
          if(condense<.999){
            vec3 q=floor(shrineLocal*8.);
            float n=fract(sin(dot(q,vec3(12.9898,78.233,36.176)))*43758.5453);
            // The roof and maw silhouette begin resolving, then beams and bone.
            float detail=.14+.49*n+.16*abs(shrineLocal.x)*.18+
              .085*abs(shrineLocal.y-3.9);
            if(detail>condense)discard;
            diffuseColor.rgb=mix(diffuseColor.rgb,vec3(.34,.021,.042),
              .45*(1.-smoothstep(0.,.42,condense-detail)));
          }`);
    };
  }
  body.userData.condense=reveal;
  body.userData.fracture=fracture;
}

export function makeShrineFog(){
  const g=new THREE.PlaneGeometry(1,1,24,2);
  const mat=new THREE.ShaderMaterial({
    side:THREE.DoubleSide,transparent:true,forceSinglePass:true,depthTest:true,
    depthWrite:false,toneMapped:false,blending:THREE.NormalBlending,
    uniforms:{age:{value:0}},
    vertexShader:`varying vec2 p; void main(){p=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
    fragmentShader:`
      varying vec2 p; uniform float age;
      float h(vec2 v){return fract(sin(dot(v,vec2(127.1,311.7)))*43758.5453);}
      float n(vec2 v){vec2 i=floor(v),f=fract(v);f=f*f*(3.-2.*f);
        return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1)),f.x),f.y);}
      void main(){
        float r=p.x, y=2.*p.y-1.;
        float current=3.*n(vec2(r*4.-age*8.,y*.8))+2.6*n(vec2(r*11.-age*12.,y*2.));
        float core=exp(-3.5*abs(y+(current-2.8)*.19));
        float edges=smoothstep(0.,.18,r)*(1.-smoothstep(.70,1.,r));
        float tongues=smoothstep(1.65,3.86,current);
        float life=smoothstep(0.,.09,age)*(1.-smoothstep(.40,.76,age));
        float opacity=core*edges*life*(.26+.47*tongues);
        vec3 color=mix(vec3(.13,.009,.023),vec3(.83,.073,.075),tongues*tongues);
        gl_FragColor=vec4(color,opacity);
        #include <colorspace_fragment>
      }`,
  });
  const fog=new THREE.Group();fog.name="shrine-red-mist-formation";
  // Mat and geometry shared by six depth-tested flat ribbons, not a screen effect.
  for(let i=0;i<6;i++){const b=new THREE.Mesh(g,mat);b.renderOrder=4+i*.01;fog.add(b);}
  fog.userData.material=mat;
  return fog;
}
export function advanceShrineFormation(body,fog,age){
  body.visible=age>=.13;
  body.userData.condense.value=phase(age,.13,SHRINE_FORM_TIME);
  fog.visible=age<.78;
  if(!fog.visible)return;
  fog.userData.material.uniforms.age.value=age;
  const pull=phase(age,.10,.58),after=phase(age,.48,.78);
  for(const [i,b] of fog.children.entries()){
    const side=i%2?1:-1, layer=Math.floor(i/2);
    b.position.set(side*(5.7-4.7*pull+after*3.6), .47+layer*.62+2.8*pull*(1-after), (layer-1)*2.6);
    b.rotation.set(-.13+layer*.26,side*(.13+layer*.32),side*(.05+.16*pull));
    b.scale.set(9.6-3.3*pull+after*3.2,1.2+layer*.34+.95*pull,1);
  }
}
