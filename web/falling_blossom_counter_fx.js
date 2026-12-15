import * as THREE from "three";

// Three curved counter-strokes and fluttering, notched petals in one batch.
// The stance stays close to the body. Only a mitigated hit opens a bright fan.
export function makeFallingBlossomAura() {
  const group = new THREE.Group();
  group.name = "falling-blossom-emotion-aura";
  const geometry = new THREE.BufferGeometry();
  const pos = [], indices = [];
  for (let i = 0; i < 30; ++i) {
    const rows = i < 3 ? 24 : 6;
    for (let j = 0; j <= rows; ++j) {
      const k = pos.length / 3;
      for (let side = -1; side <= 1; ++side) pos.push(side, j / rows, i);
      if (j < rows) indices.push(k,k+1,k+3,k+1,k+4,k+3,k+1,k+2,k+4,k+2,k+5,k+4);
    }
  }
  geometry.setAttribute("position", new THREE.Float32BufferAttribute(pos,3));
  geometry.setIndex(indices);
  const uniforms = { time:{value:0}, response:{value:0} };
  const material = new THREE.ShaderMaterial({
    transparent:true, depthWrite:false, side:THREE.DoubleSide, forceSinglePass:true,
    toneMapped:false, uniforms,
    vertexShader:`
      uniform float time, response;
      varying vec4 ink;
      void main(){
        float side=position.x, t=position.y, i=position.z;
        float seed=fract(i*.618034), sweep=sin(t*3.141593);
        float a, r, y;
        if(i<3.){
          // Tapered crescents sweep different elevations, not a bubble shield.
          a=i*2.0944+time*(1.7+.4*i)+t*(1.55+response);
          r=.67+.09*sweep+.29*response;
          y=.24+i*.66+.31*sin(a+i)+side*(.024+.096*response)*sweep;
          ink=vec4(mix(vec3(.11,.78,1.),vec3(1.),response+.32*sweep),sweep*(.58+.42*response));
        }else{
          float fall=fract(seed+time*(.39+.16*fract(i*.27)));
          a=2.4*i+time*(.9+seed)+.23*sin(8.*fall+i);
          float tilt=cos(i+time*4.);
          float w=side*(.044+.051*response)*sqrt(max(0.,sweep));
          float notch=(1.-abs(side))*smoothstep(.75,1.,t)*.25;
          float along=(t-.5-notch)*(.15+.20*response);
          r=.42+.31*fract(i*.71)+.13*sin(i+fall*6.)+w*tilt+response*(.24+.32*seed);
          y=.14+1.83*(1.-fall)+along*(.7+.30*tilt)+w;
          a+=w+along*tilt;
          vec3 tint=mix(vec3(.22,.85,1.),vec3(1.,.64,.78),step(.51,seed));
          ink=vec4(mix(tint,vec3(1.),.55*t+.4*response),smoothstep(0.,.14,min(fall,1.-fall)));
        }
        vec4 view=modelViewMatrix*vec4(r*cos(a),y,r*sin(a),1.);
        float eye=length(modelViewMatrix[3].xyz+modelViewMatrix[1].xyz*1.4);
        // Keep the reticle clean inside the wearer's own guard.
        float peripheral=smoothstep(.18,.54,length(view.xy)/max(.01,-view.z));
        ink.a*=mix(.32*peripheral,1.,smoothstep(1.,2.,eye));
        gl_Position=projectionMatrix*view;
      }`,
    fragmentShader:`
      varying vec4 ink;
      void main(){
        gl_FragColor=ink;
        #include <colorspace_fragment>
      }`
  });
  const mesh = new THREE.Mesh(geometry,material);
  mesh.frustumCulled = false;
  mesh.renderOrder = 7;
  group.add(mesh);
  group.userData = { uniforms, lastCounter:null };
  return group;
}

export function syncFallingBlossom(aura,actor,domainTime) {
  aura.position.fromArray(actor.pos);
  const h = actor.body_height ?? actor.eye_height * 1.12;
  aura.scale.setScalar(Number.isFinite(h) && h>0 ? h/2 : 1);
  const at=actor.blossom_counter_at, state=aura.userData;
  if (!Number.isFinite(at) || !Number.isFinite(domainTime) || at === state.lastCounter) return;
  state.lastCounter=at;
  const elapsed=domainTime-at;
  if (elapsed>=0 && elapsed<.21) state.uniforms.response.value=1-elapsed/.21;
}

export function advanceFallingBlossom(aura,dt) {
  const {time,response}=aura.userData.uniforms;
  time.value+=dt;
  response.value=Math.max(0,response.value-dt/.21);
}
