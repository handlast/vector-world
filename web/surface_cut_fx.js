import * as THREE from "three";
import { CUT_ROWS, FILL_FRAGMENT } from "./vector_renderer.js";

const finitePoint = (p) => Array.isArray(p) && p.length === 3 && p.every(Number.isFinite);
const validPoly = p => Array.isArray(p) && p.length >= 3 && p.length <= 20 && p.every(finitePoint);
const DEPTH = .27;
const MOUTH_OFFSET = .016;

export function cutVertices(polygons) {
  const vertices = [];
  for (const polygon of Object.values(polygons ?? {}).slice(0, 24)) {
    if (!validPoly(polygon)) continue;
    for (let j = 1; j < polygon.length - 1; j++) vertices.push(...polygon[0], ...polygon[j], ...polygon[j + 1]);
  }
  return vertices;
}

export function buildGouge(polygon, normal, stone = new THREE.Color(.48, .39, .26), shape = {}) {
  const n = new THREE.Vector3(...normal).normalize();
  const mouth = polygon.map(p => new THREE.Vector3(...p).addScaledVector(n, -MOUTH_OFFSET + .001));
  const center = new THREE.Vector3();
  for (const p of mouth) center.add(p);
  center.multiplyScalar(1 / mouth.length);
  const round = shape.profile === "crater";
  const depth = Number.isFinite(shape.depth) ? THREE.MathUtils.clamp(shape.depth, .04, .75) : DEPTH;
  const floor = mouth.map(p => p.clone().lerp(center, round ? .42 : .24).addScaledVector(n, -depth));
  const positions = [], colors = [];
  const floorColor = stone.clone().multiplyScalar(.43).lerp(new THREE.Color(.22,.13,.076), .28);
  const lip = stone.clone().multiplyScalar(1.2).lerp(new THREE.Color(.96,.83,.65), .37);
  const light = new THREE.Vector3(.46, .84, .29).normalize();
  const push = (p, c) => { positions.push(p.x,p.y,p.z); colors.push(c.r,c.g,c.b); };
  for (let j=1; j+1<floor.length; j++) {
    push(floor[0],floorColor); push(floor[j],floorColor); push(floor[j+1],floorColor);
  }
  for (let j=0; j<mouth.length; j++) {
    const k=(j+1)%mouth.length;
    const edgeNormal=mouth[k].clone().sub(mouth[j]).cross(n).normalize();
    const lit=Math.max(0,edgeNormal.dot(light));
    const edge=lip.clone().multiplyScalar(.64 + .62*lit);
    const inner=floorColor.clone().lerp(lip,.15+.27*lit);
    push(mouth[j],edge); push(mouth[k],edge); push(floor[k],inner);
    push(mouth[j],edge); push(floor[k],inner); push(floor[j],inner);
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.Float32BufferAttribute(positions,3));
  geometry.setAttribute("color", new THREE.Float32BufferAttribute(colors,3));
  return geometry;
}

const cross2 = (a,b,p) => (b.x-a.x)*(p.y-a.y)-(b.y-a.y)*(p.x-a.x);
function splitHalf(poly, a, b, sign, inside) {
  const out=[];
  for(let j=0;j<poly.length;j++){
    const p=poly[j],q=poly[(j+1)%poly.length];
    const d=sign*cross2(a,b,p),e=sign*cross2(a,b,q);
    const keepP=inside?d>=0:d<=0,keepQ=inside?e>=0:e<=0;
    if(keepP) out.push(p);
    if(keepP!==keepQ) out.push(p.clone().lerp(q,d/(d-e)));
  }
  return out;
}
export function subtractTriangle(polygon, triangle) {
  let rest=polygon;
  const sign=Math.sign(cross2(...triangle));
  if(!sign) return [polygon];
  const kept=[];
  for(let i=0;i<3 && rest.length>=3;i++){
    const a=triangle[i],b=triangle[(i+1)%3];
    const outside=splitHalf(rest,a,b,sign,false);
    if(outside.length>=3 && Math.abs(THREE.ShapeUtils.area(outside))>1e-7) kept.push(outside);
    rest=splitHalf(rest,a,b,sign,true);
  }
  return kept;
}

export function buildOpenedCell(center,half,rows) {
  const verts=[], norms=[];
  for(let axis=0;axis<3;axis++){
    const u=(axis+1)%3, v=(axis+2)%3;
    for(const sign of [-1,1]){
      const x0=center[u]-half[u],x1=center[u]+half[u];
      const y0=center[v]-half[v],y1=center[v]+half[v];
      let polygons=[[[x0,y0],[x1,y0],[x1,y1],[x0,y1]].map(p=>new THREE.Vector2(...p))];
      for(const {cut, polygon} of rows){
        if(cut.normal[axis]!==sign) continue;
        const projected=polygon.map(q=>new THREE.Vector2(q[u],q[v]));
        const triangles=THREE.ShapeUtils.triangulateShape(projected,[]);
        for(const ids of triangles) polygons=polygons.flatMap(p=>subtractTriangle(p,ids.map(i=>projected[i])));
      }
      for(const p of polygons){
        const normal=[0,0,0]; normal[axis]=sign;
        for(let j=1;j+1<p.length;j++){
          for(const k of (sign===1?[0,j,j+1]:[0,j+1,j])){
            const dest=[0,0,0];
            dest[axis]=center[axis]+sign*half[axis];
            dest[u]=p[k].x;dest[v]=p[k].y;
            verts.push(...dest); norms.push(...normal);
          }
        }
      }
    }
  }
  const geom=new THREE.BufferGeometry();
  geom.setAttribute("position",new THREE.Float32BufferAttribute(verts,3));
  geom.setAttribute("normal",new THREE.Float32BufferAttribute(norms,3));
  return geom;
}
const OPENED_CELL_VERTEX=`
  uniform vec3 uBodyColor;
  varying vec3 vNormalWorld;
  varying vec3 vColor;
  varying vec3 vWorldPos;
  varying float vVisible;
  void main(){
    vNormalWorld=normal;
    vWorldPos=position;
    vColor=uBodyColor;
    vVisible=1.0;
    gl_Position=projectionMatrix*viewMatrix*vec4(position,1.0);
  }`;

export class SurfaceCutFx {
  constructor(scene, envLayer) {
    this.scene = scene;
    this.layer = envLayer;
    this.marks = new Map();
    this.signature = "";
    this.lastSlots = null;
    this.touched = new Set();
    this.bodies = new Map();
  }

  refresh(cuts, now = performance.now()) {
    const layer=this.layer;
    const rows=[];
    const perCell=new Map();
    const signatureParts=[];
    for (const cut of (cuts ?? []).slice(-48).reverse()) {
      if (!Number.isSafeInteger(cut.id) || !finitePoint(cut.normal)) continue;
      for (const [idx, polygon] of Object.entries(cut.polygons ?? {}).slice(0,24)) {
        const id=Number(idx);
        if (rows.length >= CUT_ROWS || !Number.isSafeInteger(id) || id<0 ||
          id>=layer.geometry.instanceCount || layer.colorArray[id*4+3]===0 || !validPoly(polygon)) continue;
        const existing=perCell.get(id) ?? 0;
        if(existing>=2) continue;
        perCell.set(id,existing+1);
        rows.push({cut,id,polygon,slot:existing});
        signatureParts.push(cut.id+":"+id);
      }
    }
    const signature=signatureParts.join(",");
    if(this.signature===signature && this.lastSlots===layer.wallCutSlots) return;
    this.signature=signature;
    this.lastSlots=layer.wallCutSlots;
    for(const id of this.touched) {
      layer.wallCutSlots[id*2]=0; layer.wallCutSlots[id*2+1]=0;
    }
    this.touched=new Set(rows.map(row=>row.id));
    const wanted=new Set();
    const grouped=new Map();
    rows.forEach(({cut,id,polygon,slot}) => {
      const key=cut.id+":"+id;
      wanted.add(key);
      if(!grouped.has(id)) grouped.set(id,[]);
      grouped.get(id).push({cut,polygon});
      layer.wallCutSlots[id*2+slot]=1;
      const n=cut.normal;
      if(this.marks.has(key)) return;
      const c=layer.colorArray;
      const stone=new THREE.Color(c[id*4]/255,c[id*4+1]/255,c[id*4+2]/255);
      const mesh=new THREE.Mesh(buildGouge(polygon,n,stone,cut),new THREE.MeshBasicMaterial({
        vertexColors:true, side:THREE.DoubleSide, toneMapped:false,
      }));
      mesh.name="dismantle-carved-wall-groove";
      this.scene.add(mesh);
      this.marks.set(key,{mesh,born:now});
    });
    layer.wallCutAttr.needsUpdate = true;
    for (const [id, body] of this.bodies){
      if(grouped.has(id)) continue;
      this.scene.remove(body.mesh);body.mesh.geometry.dispose();body.mesh.material.dispose();this.bodies.delete(id);
    }
    for (const [id,cutsForCell] of grouped) {
      const next=cutsForCell.map(x=>x.cut.id).join(",");
      const previous=this.bodies.get(id);
      if(previous?.key===next) continue;
      if(previous){this.scene.remove(previous.mesh);previous.mesh.geometry.dispose();previous.mesh.material.dispose();}
      const center=Array.from(layer.posArray.subarray(id*3,id*3+3));
      const h=layer.colorArray[id*4+3] * layer.maxScale / 510;
      const half=[h,center[1]>-.35 && center[1]<.45 ? h*.28 : h,h];
      const c=layer.colorArray;
      const stone=new THREE.Color(c[id*4]/255,c[id*4+1]/255,c[id*4+2]/255);
      const material=new THREE.ShaderMaterial({
        vertexShader:OPENED_CELL_VERTEX, fragmentShader:FILL_FRAGMENT,
        uniforms:{...layer.fillMaterial.uniforms,uBodyColor:{value:stone}},
      });
      const mesh=new THREE.Mesh(buildOpenedCell(center,half,cutsForCell),material);
      mesh.name="dismantle-opened-wall-cell";
      mesh.renderOrder=1;
      this.scene.add(mesh);
      this.bodies.set(id,{mesh,key:next});
    }
    for(const key of this.marks.keys()) if(!wanted.has(key)) this.remove(key);
  }

  sync(cuts, now=performance.now()) {
    this.cuts=cuts ?? [];
    this.refresh(this.cuts,now);
  }

  update(now=performance.now()){
    if(this.lastSlots!==this.layer.wallCutSlots) this.refresh(this.cuts,now);
    for(const {mesh,born} of this.marks.values()){
      const flash=Math.max(0,1-(now-born)/90)*.28;
      mesh.material.color.setRGB(1+flash,1+flash*.55,1+flash*.3);
    }
  }

  remove(key) {
    const mark=this.marks.get(key);
    if(!mark) return;
    this.scene.remove(mark.mesh);
    mark.mesh.geometry.dispose();
    mark.mesh.material.dispose();
    this.marks.delete(key);
  }

  clear() { this.sync([]); }
}
