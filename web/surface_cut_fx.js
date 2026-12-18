import * as THREE from "three";

const CUT_ROWS = 128;
const finitePoint = (p) => Array.isArray(p) && p.length === 3 && p.every(Number.isFinite);
const validPoly = (p) => Array.isArray(p) && p.length >= 3 && p.length <= 20 && p.every(finitePoint);
const DEPTH = 0.27;
const MOUTH_OFFSET = 0.016;

export function cutVertices(polygons) {
  const vertices = [];
  for (const polygon of Object.values(polygons ?? {}).slice(0, 24)) {
    if (!validPoly(polygon)) continue;
    for (let j = 1; j < polygon.length - 1; j++) vertices.push(...polygon[0], ...polygon[j], ...polygon[j + 1]);
  }
  return vertices;
}

export function buildGouge(polygon, normal, stone = new THREE.Color(0.48, 0.39, 0.26), shape = {}) {
  const n = new THREE.Vector3(...normal).normalize();
  const mouth = polygon.map((p) => new THREE.Vector3(...p).addScaledVector(n, MOUTH_OFFSET));
  const center = new THREE.Vector3();
  for (const p of mouth) center.add(p);
  center.multiplyScalar(1 / mouth.length);
  const round = shape.profile === "crater";
  const depth = Number.isFinite(shape.depth) ? THREE.MathUtils.clamp(shape.depth, 0.04, 0.75) : DEPTH;
  const floor = mouth.map((p) => p.clone().lerp(center, round ? 0.42 : 0.24).addScaledVector(n, -depth * 0.22));
  const positions = [];
  const colors = [];
  const floorColor = stone.clone().multiplyScalar(0.32).lerp(new THREE.Color(0.16, 0.09, 0.06), 0.38);
  const lip = stone.clone().multiplyScalar(1.15).lerp(new THREE.Color(0.95, 0.82, 0.65), 0.34);
  const light = new THREE.Vector3(0.46, 0.84, 0.29).normalize();
  const push = (p, c) => { positions.push(p.x, p.y, p.z); colors.push(c.r, c.g, c.b); };
  for (let j = 1; j + 1 < floor.length; j++) {
    push(floor[0], floorColor); push(floor[j], floorColor); push(floor[j + 1], floorColor);
  }
  for (let j = 0; j < mouth.length; j++) {
    const k = (j + 1) % mouth.length;
    const edgeNormal = mouth[k].clone().sub(mouth[j]).cross(n).normalize();
    const lit = Math.max(0, edgeNormal.dot(light));
    const edge = lip.clone().multiplyScalar(0.64 + 0.62 * lit);
    const inner = floorColor.clone().lerp(lip, 0.15 + 0.27 * lit);
    push(mouth[j], edge); push(mouth[k], edge); push(floor[k], inner);
    push(mouth[j], edge); push(floor[k], inner); push(floor[j], inner);
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  geometry.setAttribute("color", new THREE.Float32BufferAttribute(colors, 3));
  return geometry;
}

// A pristine survey facade sits slightly in front of / behind the voxel
// collision face. Project the contact only onto its own live survey mesh.
// Split at bends, never draw in air outside the surveyed frontage.
// Clip in the authoritative contact plane, then project each piece onto
// ONE survey triangle. Merely projecting vertices draws a chord which gets
// hidden behind a convex corner. No ray tests against unrelated buildings.
function projectFaces(survey,layer,id,points,n) {
  if (!layer.surveyCovered?.[id]) return [points];
  const proxy=survey?.buildings?.[survey.index.owner[id]];
  if (!proxy?.visible) return [];
  const g=proxy.geometry;
  const attr=g.attributes.position;
  const at=i=>new THREE.Vector3().fromBufferAttribute(attr,g.index ? g.index.getX(i) : i);
  const result=[];
  for (let i=0;i+2<(g.index?.count ?? attr.count) && result.length<8;i+=3) {
    const tri=[at(i),at(i+1),at(i+2)];
    const face=new THREE.Plane().setFromCoplanarPoints(...tri);
    const cos=face.normal.dot(n);
    if (cos<.22) continue;
    let poly=points;
    for (let k=0;k<3 && poly.length>=3;k++) {
      const a=tri[k], inward=tri[(k+1)%3].clone().sub(a).cross(n).negate();
      const plane=new THREE.Plane().setFromNormalAndCoplanarPoint(inward,a);
      const next=[];
      for (let j=0;j<poly.length;j++) {
        const p=poly[j], q=poly[(j+1)%poly.length];
        const d=plane.distanceToPoint(p), e=plane.distanceToPoint(q);
        if (d>=0) next.push(p);
        if ((d>=0)!==(e>=0)) next.push(p.clone().lerp(q,d/(d-e)));
      }
      poly=next;
    }
    if (poly.length<3 || poly.some(p=>Math.abs(face.distanceToPoint(p))>1.7*cos)) continue;
    result.push(poly.map(p=>p.clone().addScaledVector(n,.012-face.distanceToPoint(p)/cos)));
  }
  return result;
}

// All corner returns of one hit share the same ignition time. Only the
// clipped, surviving faces are inked. No free-floating camera-space flash.
const cutMaterial = () => new THREE.ShaderMaterial({
  side: THREE.DoubleSide, polygonOffset:true, polygonOffsetFactor:-1, polygonOffsetUnits:-1,
  uniforms:{now:{value:0}},
  vertexShader:`
    attribute vec3 stone;
    attribute vec3 scoring;
    varying vec3 color, edge;
    void main(){
      color=stone; edge=scoring;
      gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);
    }`,
  fragmentShader:`
    uniform float now;
    varying vec3 color, edge;
    void main(){
      vec3 ink=color;
      if (edge.z >= 3.) {
        // A single moving cut across the entire rim, not a flashing tile
        // per voxel. It cools into matte carbon with a chipped stone edge.
        float along=edge.z-3.;
        float t=now-edge.x-.105*along;
        if(t<0.) discard;
        float notch=abs(fract(along*11.0+.16)-.5);
        float chip=abs(fract(along*29.0)-.5);
        float lip=.49+.29*notch+.13*chip;
        float heat=1.-smoothstep(.055,.38,t);
        float tip=1.-smoothstep(.006,.048,t);
        float y=edge.y;
        float aa=clamp(fwidth(y),.016,.24);
        if(y>lip+.08+.19*heat) discard;
        float steel=smoothstep(lip-.16-aa,lip+aa,y);
        float core=1.-smoothstep(.02,.22+aa,y);
        ink=mix(vec3(.009,.004,.009),color*.75+.095,steel);
        vec3 ember=mix(vec3(.35,.002,.005),vec3(1.,.014,.005),1.-steel);
        ember+=vec3(.52,.18,.05)*core;
        ink=mix(ink,ember,heat);
        ink=mix(ink,vec3(1.8,1.42,1.04),tip*(.55+.45*core));
      } else if (edge.z > .5) {
        float heat=1.-smoothstep(.03,.31,now-edge.x);
        float dist=abs(edge.y);
        float width=max(.03,fwidth(dist));
        if (edge.z<1.5 && dist>.32+heat*.29) discard;
        float rim=smoothstep(.19-width,.31+width,dist);
        float core=1.-smoothstep(.03,.22+width,dist);
        ink=mix(vec3(.005,.004,.01),color*.81+.065,rim);
        ink=mix(ink,vec3(1.,.004,.009)+vec3(.3,.27,.12)*core,heat);
      }
      gl_FragColor=vec4(ink,1.);
      #include <colorspace_fragment>
    }`,
});

export class SurfaceCutFx {
  constructor(scene, envLayer, survey=null) {
    this.layer=envLayer;
    this.survey=survey;
    this.marks=new Map();
    this.signature="";
    this.mesh=new THREE.Mesh(new THREE.BufferGeometry(),cutMaterial());
    this.mesh.name="cell-clipped-cut-sections";
    this.mesh.frustumCulled=false;
    this.mesh.renderOrder=12;
    this.sparks=new THREE.Points(new THREE.BufferGeometry(),new THREE.PointsMaterial({
      color:0xffbf77, size:.063, transparent:true, depthWrite:false, toneMapped:false,
    }));
    this.sparks.geometry.setAttribute("position",new THREE.BufferAttribute(new Float32Array(24),3));
    this.sparks.frustumCulled=false;
    this.mesh.visible=this.sparks.visible=false;
    (envLayer.group ?? scene).add(this.mesh,this.sparks);
    this.chips=[];
    this.highWater=-1;
  }

  sync(cuts, now=performance.now()) {
    const layer=this.layer, rows=[], counts=new Map();
    for (const cut of (cuts ?? []).slice(-48).reverse()) {
      if (!Number.isSafeInteger(cut.id) || !finitePoint(cut.normal)) continue;
      const polygons=Object.entries(cut.polygons ?? {}).slice(0,24).filter(([,poly])=>validPoly(poly));
      for (const [idx,polygon] of polygons) {
        const id=Number(idx);
        if (rows.length>=CUT_ROWS || !Number.isSafeInteger(id) || id<0 ||
            id>=layer.geometry.instanceCount || !layer.colorArray[id*4+3]) continue;
        // Damage JSON arrives before its binary frame. A return cannot
        // exist on the previous intact proxy; wait for its live VEC1 face.
        if ((cut.profile==="section" || cut.profile==="shrine_rim") && layer.surveyCovered?.[id]) continue;
        if ((counts.get(id) ?? 0)>=2) continue;
        counts.set(id,(counts.get(id) ?? 0)+1);
        const key=[cut.id,cut.profile,...cut.normal,id].join(":");
        rows.push({key,cut,id,polygon});
      }
    }
    const signature=rows.map(r=>r.key+":"+!!layer.surveyCovered?.[r.id]).join(",");
    if (this.signature===signature) return;
    this.signature=signature;
    const marks=new Map(), positions=[], colors=[], scoring=[], chips=[];
    const guides=new Map();
    let newest=this.highWater;
    for (const {key,cut,id,polygon} of rows) {
      const n=new THREE.Vector3(...cut.normal);
      const source=polygon.map(p=>new THREE.Vector3(...p));
      const patches=projectFaces(this.survey,layer,id,source,n);
      if (!patches.length) continue;
      const born=this.marks.get(key)?.born ?? (cut.id>this.highWater ? now : now-500);
      const stone=new THREE.Color().fromArray(layer.colorArray,4*id).multiplyScalar(1/255);
      marks.set(key,{born});
      const blade=cut.profile==="blade", rim=cut.profile==="shrine_rim";
      const section=cut.profile==="section" || rim;
      if (rim && !guides.has(cut)) {
        const axis=n.x ? "z" : "x";
        const band=Object.values(cut.polygons).slice(0,24).filter(validPoly)
          .flatMap(poly=>poly.map(p=>p[n.x ? 2 : 0]));
        const lo=Math.min(...band), hi=Math.max(...band);
        const reverse=(cut.id%2)===0;
        guides.set(cut,{axis,origin:reverse ? hi : lo,span:(reverse ? -1 : 1)*Math.max(.01,hi-lo)});
      }
      for (const shown of patches) {
        if (!blade && !section) {
          const g=buildGouge(shown.map(p=>p.toArray()),cut.normal,stone,cut);
          positions.push(...g.attributes.position.array);
          colors.push(...g.attributes.color.array);
          for (let i=0;i<g.attributes.position.count;++i) scoring.push(0,0,0);
          g.dispose();
          continue;
        }
        newest=Math.max(newest,cut.id);
        // The same cross coordinate on both sides of a cell seam; never narrow
        // the authoritative blade footprint or recentre a surviving fragment.
        if (blade && !guides.has(cut)) {
          const u=new THREE.Vector3().crossVectors(new THREE.Vector3(0,1,0),n);
          if (!u.lengthSq()) u.set(1,0,0);
          const v=new THREE.Vector3().crossVectors(n,u.applyAxisAngle(n,Math.PI/10));
          const band=Object.values(cut.polygons).slice(0,24).filter(validPoly)
            .flatMap(poly=>poly.map(p=>v.dot(new THREE.Vector3(...p))));
          const lo=Math.min(...band), hi=Math.max(...band);
          guides.set(cut,{v,center:(lo+hi)*.5,scale:Math.max(.04,(hi-lo)*.5)});
        }
        const guide=guides.get(cut);
        const across=shown.map((p,i)=>section ? (i<2?0:1) : (guide.v.dot(p)-guide.center)/guide.scale);
        for (let j=1;j+1<shown.length;j++) {
          for (const k of [0,j,j+1]) {
            positions.push(...shown[k].toArray());
            colors.push(...stone.toArray());
            const along=rim ? (shown[k][guide.axis]-guide.origin)/guide.span : 0;
            scoring.push(born*.001,across[k],rim ? 3+along : section ? 2 : 1);
          }
        }
        if (cut.id>this.highWater && chips.length<8) {
          const origin=shown.reduce((a,p)=>a.add(p),new THREE.Vector3()).multiplyScalar(1/shown.length);
          const drift=new THREE.Vector3().crossVectors(n,new THREE.Vector3(0,1,0));
          const velocity=n.clone().multiplyScalar(1.2+(id%7)*.29).addScaledVector(drift,(id%5-2)*.65);
          velocity.y+=1.6+(id%3)*.74;
          chips.push({origin,velocity});
        }
      }
    }
    this.highWater=newest;
    this.marks=marks;
    this.mesh.visible=positions.length>0;
    this.mesh.geometry.dispose();
    const g=this.mesh.geometry=new THREE.BufferGeometry();
    for (const [name,array] of [["position",positions],["stone",colors],["scoring",scoring]])
      g.setAttribute(name,new THREE.Float32BufferAttribute(array,3));
    if (chips.length || !marks.size) {
      this.chips=chips;
      this.born=now;
    }
    this.update(now);
  }

  update(now=performance.now()) {
    this.mesh.material.uniforms.now.value=now*.001;
    const t=(now-this.born)*.001;
    this.sparks.visible=this.chips.length>0 && t<.24;
    if (!this.sparks.visible) return;
    const pos=this.sparks.geometry.attributes.position;
    this.chips.forEach(({origin:o,velocity:v},i)=>pos.setXYZ(i,o.x+v.x*t,o.y+v.y*t-8*t*t,o.z+v.z*t));
    pos.needsUpdate=true;
    this.sparks.geometry.setDrawRange(0,this.chips.length);
    this.sparks.material.opacity=Math.max(0,1-t/.24);
  }
  clear() {
    this.sync([]);
    this.highWater=-1;
  }
}
