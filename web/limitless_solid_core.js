import * as THREE from "three";

// Solid, depth-writing silhouette. Lights and ribbons may wrap it but not
// substitute for its volume. Both palettes share the same optical rules.
export function makeLimitlessSolidCore(kind, radius) {
  const isRed=kind==="red";
  const mat=new THREE.ShaderMaterial({
    uniforms:{time:{value:0},hot:{value:isRed?1:0}},
    toneMapped:false,depthTest:true,depthWrite:true,
    vertexShader:`
      varying vec3 normalView,toEye,local;
      void main(){
        vec4 q=modelViewMatrix*vec4(position,1.);
        normalView=normalize(normalMatrix*normal);
        toEye=-q.xyz;local=normal;
        gl_Position=projectionMatrix*q;
      }`,
    fragmentShader:`
      uniform float time,hot;
      varying vec3 normalView,toEye,local;
      float agit(vec3 p){
        return sin(dot(p,vec3(5.6,-6.8,4.2))+.85*sin(p.z*7.+p.x*3.))
          +.63*sin(dot(p,vec3(-8.5,3.4,9.1))-.8*sin(p.y*10.+p.z*5.))
          +.31*sin(dot(p,vec3(13.3,14.0,-6.2)));
      }
      void main(){
        vec3 n=normalize(normalView), v=normalize(local);
        float facing=max(0.,dot(n,normalize(toEye)));
        vec3 q=v+vec3(.10*sin(time*2.),.13*time,-.10*time);
        float storm=agit(q);
        float split=agit(q*1.70+vec3(.8,-.6,.3))*.25;
        if(hot<.5){
          // Ink-blue centre, ragged outer bloom. No static ceramic highlight.
          float limb=(1.-smoothstep(.07,.61,facing));
          float ridge=smoothstep(.33,1.17,storm+split);
          float opening=smoothstep(.89,1.72,storm);
          float tissue=pow(max(0.,.5+.5*sin(storm*4.+split*3.-time*5.)),8.);
          vec3 ink=mix(vec3(.005,.012,.065),vec3(.015,.043,.24),ridge*.68);
          vec3 cobalt=mix(vec3(.023,.22,.94),vec3(.025,.63,1.),opening);
          vec3 col=mix(ink,cobalt,clamp(limb*(.35+.61*ridge)+tissue*.30,0.,1.));
          col+=vec3(.26,.58,.90)*opening*limb*.70;
          gl_FragColor=vec4(col,1.);
        }else{
          // Hot forward pressure face. Dark pockets keep the sphere readable
          // from the sides, while the active skin crawls toward the wake.
          float nose=smoothstep(-.58,.78,v.z);
          float shell=smoothstep(-.69,.96,storm+split);
          float ridge=pow(.5+.5*sin(storm*3.7+v.z*7.-time*13.),8.);
          float heat=clamp((.22+.66*nose)*shell+ridge*.32,0.,1.);
          vec3 col=mix(vec3(.22,.004,.029),vec3(1.,.055,.115),smoothstep(.04,.48,heat));
          col=mix(col,vec3(1.08,.83,.60),smoothstep(.50,.92,heat));
          col+=vec3(1.,.19,.17)*(1.-smoothstep(.06,.27,facing))*(.16+.24*shell);
          gl_FragColor=vec4(col,1.);
        }
      }`,
  });
  const mesh=new THREE.Mesh(new THREE.SphereGeometry(radius,32,20),mat);
  mesh.name=kind+"-solid-energy-sphere";
  return mesh;
}
