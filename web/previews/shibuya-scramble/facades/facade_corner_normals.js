import {Float32BufferAttribute} from "three";

// Keep the exact baked extrusion, including holes. Record the distance along
// each XZ wall and its two neighboring corner normals, not smoothed vertices.
export function attachFacadeCornerNormals(geometry, rings) {
  const position=geometry.getAttribute("position"), normal=geometry.getAttribute("normal");
  const unwrapped=rings.map(ring=>ring.map((a,i)=>{
    const b=ring[(i+1)%ring.length], dx=b[0]-a[0], dz=b[1]-a[1];
    const span=Math.hypot(dx,dz);
    return span<1e-6 ? null : {a,span,x:dx/span,z:dz/span};
  }).filter(Boolean));
  const edges=unwrapped.flatMap(ring=>ring.map((e,i)=>({
    ...e, before:ring[(i+ring.length-1)%ring.length], after:ring[(i+1)%ring.length],
  })));
  const range=new Float32Array(position.count*2), turns=new Float32Array(position.count*4);
  for(let i=0;i<position.count;i+=3) {
    if(Math.abs(normal.getY(i))>.5) continue;
    const mx=(position.getX(i)+position.getX(i+1)+position.getX(i+2))/3;
    const mz=(position.getZ(i)+position.getZ(i+1)+position.getZ(i+2))/3;
    const u=(edge,x,z)=>(x-edge.a[0])*edge.x+(z-edge.a[1])*edge.z;
    const dist=edge=>{
      const t=Math.min(edge.span,Math.max(0,u(edge,mx,mz)));
      return (mx-edge.a[0]-t*edge.x)**2+(mz-edge.a[1]-t*edge.z)**2;
    };
    let nearest=null,best=Infinity;
    for(const e of edges) {
      const d=dist(e);
      if(d<best){best=d;nearest=e;}
    }
    if(!nearest || best>1e-5) continue;
    const nx=normal.getX(i),nz=normal.getZ(i);
    const sign=(nx*nearest.z-nz*nearest.x)>=0?1:-1;
    function bisector(e){
      const x=nx+sign*e.z,z=nz-sign*e.x,h=Math.hypot(x,z);
      return h>.15?[x/h,z/h]:[nx,nz];
    }
    const before=bisector(nearest.before), after=bisector(nearest.after);
    for(let j=i;j<i+3;j++){
      range.set([u(nearest,position.getX(j),position.getZ(j)),nearest.span],j*2);
      turns.set([...before,...after],j*4);
    }
  }
  geometry.setAttribute("facadeEdgeRange",new Float32BufferAttribute(range,2));
  geometry.setAttribute("facadeCornerTurns",new Float32BufferAttribute(turns,4));
  return geometry;
}
