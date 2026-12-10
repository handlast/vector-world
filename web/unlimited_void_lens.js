// A finite, world-anchored visual volume. The core writes scene depth; the
// transmissive annulus refracts the real opaque pass (streets and characters
// behind it). No fullscreen shader and no singularity gameplay or damage.
import * as THREE from "three";
export function makeVoidLens(){
  const root=new THREE.Group();root.name="void-spatial-lens";root.visible=false;
  const horizon=new THREE.Mesh(new THREE.SphereGeometry(1,44,28),
    new THREE.MeshBasicMaterial({color:0x080b17,depthWrite:true,depthTest:true,toneMapped:false}));
  horizon.name="void-event-horizon";root.add(horizon);
  const plane=new THREE.Group();plane.rotation.set(.44,.32,-.22);root.add(plane);
  const glass=new THREE.Mesh(new THREE.TorusGeometry(1.09,.16,10,72),new THREE.MeshPhysicalMaterial({
    color:0xd3e0fb,transmission:1,ior:1.7,thickness:1.8,roughness:.08,
    clearcoat:.08,depthWrite:false,depthTest:true,side:THREE.FrontSide
  }));glass.name="void-world-lensing-rim";plane.add(glass);
  // Tilted world-space accretion ribbon with a true front and back: moving
  // sideways reveals the bright back arc disappearing behind the opaque core.
  const xyz=[],color=[],ids=[];
  for(let j=0;j<4;j++)for(let i=0;i<=112;i++){
    const a=i*Math.PI*2/112,r=1.13+j*.16;
    const wave=.11*Math.sin(2*a+.7*j)+.07*Math.cos(4*a+j);
    const light=.2+.8*(.5+.5*Math.sin(a+.7+j*.03))**2;
    for(const side of [-1,1]){
      const rr=r+side*(j===0?.035:.016)*(.75+.25*Math.sin(3*a+j));
      xyz.push(rr*1.58*Math.cos(a),wave+.09*Math.sin(a),rr*Math.sin(a));
      color.push(.11+light*.46,.24+light*.56,.5+light*.5);
    }
    if(i!==112){const x=j*226+i*2;ids.push(x,x+1,x+2,x+1,x+3,x+2);}
  }
  const geom=new THREE.BufferGeometry();geom.setAttribute('position',new THREE.Float32BufferAttribute(xyz,3));
  geom.setAttribute('color',new THREE.Float32BufferAttribute(color,3));geom.setIndex(ids);
  const disk=new THREE.Mesh(geom,new THREE.MeshBasicMaterial({vertexColors:true,side:THREE.DoubleSide,
    depthWrite:true,depthTest:true,toneMapped:false}));disk.name="void-accretion-volume";disk.rotation.x=.20;plane.add(disk);
  return root;
}
