import * as T from '../vendor/three.module.min.js';
export function makeKit(p, unit=1.8/38) {
  const shared=new T.MeshStandardMaterial({vertexColors:true,roughness:.93,metalness:0});
const faces=[
  [[1,0,0],[0,1,0],[0,0,1]], [[-1,0,0],[0,0,1],[0,1,0]],
  [[0,1,0],[0,0,1],[1,0,0]], [[0,-1,0],[1,0,0],[0,0,1]],
  [[0,0,1],[1,0,0],[0,1,0]], [[0,0,-1],[0,1,0],[1,0,0]]
];
const key=(x,y,z)=>[x,y,z].join(',');
function part(parent,name,o,build){
  const cells=new Map();
  function box(x0,x1,y0,y1,z0,z1,c){
    for(let y=y0;y<y1;y++)for(let z=z0;z<z1;z++)for(let x=x0;x<x1;x++)
      cells.set(key(x,y,z),{at:[x,y,z],c:typeof c==='function'?c(x,y,z):c});
  }
  build(box);
  const pos=[],nor=[],rgb=[],idx=[];
  for(const {at,c} of cells.values())for(const [n,u,v] of faces){
    if(cells.has(key(...at.map((l,i)=>l+n[i]))))continue;
    const i=pos.length/3, cl=new T.Color(p[c]);
    for(const [a,b] of [[-1,-1],[1,-1],[1,1],[-1,1]]){
      pos.push(...at.map((l,k)=>(l+.5+n[k]*.5+a*u[k]*.5+b*v[k]*.5)*unit));
      nor.push(...n);rgb.push(cl.r,cl.g,cl.b);
    }
    idx.push(i,i+1,i+2,i,i+2,i+3);
  }
  const g=new T.BufferGeometry();
  for(const [name,array] of [['position',pos],['normal',nor],['color',rgb]])
    g.setAttribute(name,new T.Float32BufferAttribute(array,3));
  g.setIndex(idx);
  const pivot=new T.Group();pivot.name=name;pivot.position.set(...o.map(x=>x*unit));
  const mesh=new T.Mesh(g,shared);mesh.name=name+'_voxel';mesh.castShadow=true;pivot.add(mesh);parent.add(pivot);
  return pivot;
}

return {T,part,unit};
}
