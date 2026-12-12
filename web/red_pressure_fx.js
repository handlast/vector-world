import * as T from "three";
import { makeOrbStreams } from "./limitless_orb_streams.js";
import { makeLimitlessSolidCore } from "./limitless_solid_core.js";

// Stylized in-game pressure front, +Z points along the observed shot.
export function makeRedPressure() {
  const geom=new T.BufferGeometry();
  geom.setAttribute("position",new T.Float32BufferAttribute([
    -.88,0,-2.1, .88,0,-2.1, .88,0,.90, -.88,0,.90,
    0,-.88,-2.1, 0,.88,-2.1, 0,.88,.90, 0,-.88,.90,
  ],3));
  geom.setAttribute("uv",new T.Float32BufferAttribute([0,0,1,0,1,1,0,1,0,0,1,0,1,1,0,1],2));
  geom.setIndex([0,1,2,0,2,3,4,5,6,4,6,7]);
  const material=new T.ShaderMaterial({
    uniforms:{uTime:{value:0}}, depthTest:true,depthWrite:false,
    transparent:true, side:T.DoubleSide, blending:T.AdditiveBlending,toneMapped:false,
    vertexShader:`varying vec2 st;
      void main(){st=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
    fragmentShader:`
      varying vec2 st;uniform float uTime;
      void main(){
        float z=st.y;
        float x=st.x*2.-1.;
        float envelope=smoothstep(.03,.40,z)*(1.-smoothstep(.80,1.,z));
        float beam=.06+.16*sin(z*3.14159);
        float center=exp(-abs(x)/beam)*envelope;
        float cap=exp(-pow((x*.72)/.26,2.)-pow((z-.76)/.10,2.))*.30;
        float marker=fract(z*6.+uTime*12.);
        float shock=exp(-abs(z-.51+.52*pow(abs(x),1.25)+.08*marker)*44.)
          *smoothstep(.13,.34,abs(x))*(1.-smoothstep(.55,.99,abs(x)));
        float arc=sin(z*18.+uTime*28.)*.06+sin(z*57.-uTime*46.)*.024;
        float flicker=.57+.43*sin(z*41.-uTime*39.);
        float bolt=exp(-abs(abs(x)-.29+arc)*71.)*envelope*flicker;
        vec3 color=vec3(1.45,.021,.043)*(center+shock*.65+bolt*.9)
          +vec3(1.,.51,.36)*(cap*.73+center*.085);
        float alpha=clamp(.72*center+cap*.47+shock*.68+bolt*.85,0.,.84);
        gl_FragColor=vec4(color,alpha);
      }`,
  });
  const mesh=new T.Mesh(geom,material);
  mesh.name="red-white-pressure-bolt";
  const sphere=makeLimitlessSolidCore("red",.52);
  const streams=makeOrbStreams("red");
  mesh.add(sphere,streams);mesh.userData.sphere=sphere;mesh.userData.streams=streams;
  return mesh;
}
