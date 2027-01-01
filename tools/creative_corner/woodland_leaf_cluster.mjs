// One bounded, opaque leaf cluster shared by all near broadleaf instances.
// Each lobe has a rounded outline, a low crown and a closed underside.
import {BufferGeometry,Float32BufferAttribute} from 'three';
import {unit} from '../../web/tw-buildings/finish/rng.mjs';

const TAU=Math.PI*2;
const rim=[
  [0,0],[.25,.80],[.64,.97],[.94,.49],[.98,-.40],[.67,-.93],[.27,-.82],
];

export function woodlandLeafCluster(){
  const points=[],colors=[],indices=[];
  const vertex=(p,shade)=>{
    points.push(...p);
    colors.push(shade,shade*.996,shade*.958);
  };
  // The rim goes clockwise in XZ, giving the two surfaces opposite winding.
  function folded(rim,top,bottom,shade){
    const base=points.length/3,n=rim.length;
    rim.forEach(p=>vertex(p,shade));
    vertex(top,Math.min(1,shade+.070));
    vertex(bottom,shade*.86);
    for(let j=0;j<n;j++){
      const next=(j+1)%n;
      indices.push(base+n,base+j,base+next,base+n+1,base+next,base+j);
    }
  }

  // A pinched, irregular inner mass anchors the branches. The foliage
  // beyond it is formed by separate lobes with small true gaps between tips.
  const core=Array.from({length:9},(_,j)=>{
    const a=-TAU*j/9,s=.52+.083*unit('woodland-fold','core',j);
    return [Math.cos(a)*s,-.10+.12*unit('woodland-fold','rim',j),Math.sin(a)*s];
  });
  folded(core,[.07,.61,-.02],[-.08,-.67,.06],.80);

  // Offset the strata and vary lobe tilt and silhouette to keep the crown
  // irregular without losing the original seeded instance placement.
  const tiers=[
    {count:5,phase:.14,baseY:-.34,rise:-.05,reaches:.90,width:.41},
    {count:4,phase:.78,baseY:.03,rise:.33,reaches:.99,width:.44},
    {count:3,phase:2.17,baseY:.41,rise:.42,reaches:.72,width:.37},
  ];
  tiers.forEach(({count,phase,baseY,rise,reaches,width},tier)=>{
    for(let j=0;j<count;j++){
      const rand=key=>unit('woodland-fold',tier,j,key);
      const a=phase+TAU*j/count+(rand('angle')-.5)*.43;
      const dx=Math.cos(a),dz=Math.sin(a);
      const size=reaches*(.90+.14*rand('radius'));
      const start=.18+.14*rand('root'),side=width*(.78+.29*rand('width'));
      const lift=baseY+(rand('height')-.5)*.17,bank=(rand('bank')-.5)*.20;
      const skew=(rand('asymmetry')-.5)*.22;
      const project=(along,across,y=0)=>{
        const radius=start+(size-start)*along,lateral=across*side;
        return [dx*radius-dz*lateral,lift+rise*along+bank*across+y,dz*radius+dx*lateral];
      };
      const blade=rim.map(([u,v])=>project(u,v+skew*u,Math.sin(Math.PI*u)*.018));
      const tone=.74+tier*.052+rand('pigment')*.075;
      folded(blade,project(.55,.55*skew,.052+rand('crease')*.028),project(.49,.49*skew,-.072),tone);
    }
  });
  const geometry=new BufferGeometry();
  geometry.setAttribute('position',new Float32BufferAttribute(points,3));
  geometry.setAttribute('color',new Float32BufferAttribute(colors,3));
  geometry.setIndex(indices);
  geometry.computeVertexNormals();
  geometry.computeBoundingSphere();
  return geometry;
}
