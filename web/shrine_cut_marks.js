// Actual contacts in the last bounded server pulse, not a field-wide damage overlay.
import * as THREE from "three";
const valid=p=>Array.isArray(p)&&p.length===3&&p.every(Number.isFinite);
const LIFE=.22;
// A separate thin field current, never an impact marker. One pooled draw
// and no contact geometry. It is allowed only while the live Shrine is cutting.
const WIND_COUNT=16;
function fieldCurrent(){
  const geometry=new THREE.BufferGeometry();
  for(const label of ["position","color"]){
    geometry.setAttribute(label,new THREE.BufferAttribute(new Float32Array(WIND_COUNT*6),3)
      .setUsage(THREE.DynamicDrawUsage));
  }
  const line=new THREE.LineSegments(geometry,new THREE.LineBasicMaterial({
    vertexColors:true,depthTest:true,depthWrite:false,transparent:true,opacity:.87,
  }));
  line.name="shrine-field-current";
  line.frustumCulled=false;
  line.visible=false;
  return line;
}
function drawFieldCurrent(line,dt){
  const u=line.userData;u.time=(u.time??0)+dt;
  if(!u.enabled){line.visible=false;return;}
  line.visible=true;
  const pos=line.geometry.attributes.position.array,col=line.geometry.attributes.color.array;
  const R=Math.min(26,u.radius*.72), density=Math.min(1,R/12);
  for(let i=0;i<WIND_COUNT;i++){
    const t=(u.time*(1.9+i%4*.31)+(i*.61803398)%1)%1;
    const tick=Math.floor(u.time*(1.9+i%4*.31)+(i*.61803398)%1);
    const a=i*2.39996+tick*.801, r=R*(.31+(i%9)*.068);
    const x=u.center[0]+Math.cos(a)*r,z=u.center[2]+Math.sin(a)*r;
    const y=u.center[1]+(.48+(i%6)*1.13)*density;
    const dx=Math.cos(a+.50),dz=Math.sin(a+.50),slope=(i%2?1:-1)*.38;
    const extent=(1.4+(i%5)*.48)*density;
    for(let end=0;end<2;end++){
      const n=(i*2+end)*3, l=(2.4*t-1.2+end*1.7-.85)*extent;
      pos[n]=x+dx*l;pos[n+1]=y+slope*l;pos[n+2]=z+dz*l;
      const life=Math.max(0,1-Math.abs(t-.43)*2.35)*(end?.93:.49);
      col[n]=life;col[n+1]=life*.89;col[n+2]=life*.82;
    }
  }
  line.geometry.attributes.position.needsUpdate=true;
  line.geometry.attributes.color.needsUpdate=true;
}
export class ShrineCutMarks{
  constructor(root){
    this.root=root;this.owners=new Map();this.seen=new Map();this.winds=new Map();
  }
  drop(key){
    const view=this.owners.get(key);if(!view)return;
    view.removeFromParent();view.geometry.dispose();view.material.dispose();this.owners.delete(key);
  }
  dropWind(key){
    const line=this.winds.get(key);if(!line)return;
    line.removeFromParent();line.geometry.dispose();line.material.dispose();this.winds.delete(key);
  }
  sync(items){
    const live=new Set();
    for(const d of items??[]){
      if(d.id!=="malevolent_shrine"||!valid(d.center)||!(d.remaining>0))continue;
      const k=d.owner+":"+d.opened_at;live.add(k);
      const active=!d.clashing && d.terrain_slashes?.applied>0;
      let wind=this.winds.get(k);
      if(active&&!wind){wind=fieldCurrent();this.root.add(wind);this.winds.set(k,wind);}
      if(wind){Object.assign(wind.userData,{enabled:active,center:d.center,radius:d.radius});
        if(!active)wind.visible=false;
      }
      const e=d.environment_cut, first=!this.seen.has(k),last=this.seen.get(k)||0;
      this.seen.set(k,last);
      if(!e||!Number.isSafeInteger(e.pulse)||e.pulse<=last)continue;
      this.seen.set(k,e.pulse);
      // Reconnecting mid-domain must never replay a stale cut.
      if(first||!Number.isFinite(e.at)||!Number.isFinite(d.age)||!Number.isFinite(d.opened_at)
          ||d.opened_at+d.age-e.at>LIFE||!Array.isArray(e.contacts))continue;
      this.drop(k); const points=[], colors=[];
      const add=(v,c)=>{points.push(...v);colors.push(...c);};
      for(const [i,p] of e.contacts.filter(valid).slice(0,4).entries()){
        const a=(i*1.738+e.pulse*2.39996);
        const x=Math.cos(a),z=Math.sin(a),y=.35+.38*(i%2);
        const P=(l,w)=>[p[0]+l*x-w*z,p[1]+.11+l*y+w*.42,p[2]+l*z+w*x];
        // Tapered dark incision beside a single chalk-white cutting edge.
        // Short, local to the material, depth-tested; never caster-to-screen rays.
        const tris=[[-3.4,0],[0,.12],[3.7,0],[-3.4,0],[3.7,0],[0,-.041]];
        for(let j=0;j<tris.length;j++)add(P(...tris[j]),j<3?[.36,.025,.032]:[1.,.92,.84]);
      }
      if(!points.length||this.owners.size>=4)continue;
      const g=new THREE.BufferGeometry();
      g.setAttribute("position",new THREE.Float32BufferAttribute(points,3));
      g.setAttribute("color",new THREE.Float32BufferAttribute(colors,3));
      const v=new THREE.Mesh(g,new THREE.MeshBasicMaterial({vertexColors:true,side:THREE.DoubleSide,
        transparent:true,depthWrite:false,depthTest:true,polygonOffset:true,polygonOffsetFactor:-1}));
      v.name="authoritative-shrine-surface-cuts";v.userData.age=0;this.root.add(v);this.owners.set(k,v);
    }
    for(const key of this.seen.keys())if(!live.has(key)){this.seen.delete(key);this.drop(key);this.dropWind(key);}
  }
  update(dt){for(const line of this.winds.values())drawFieldCurrent(line,dt);for(const [k,v] of this.owners){v.userData.age+=dt;v.material.opacity=Math.max(0,1-v.userData.age/LIFE);if(v.userData.age>=LIFE)this.drop(k);}}
  clear(){for(const k of this.owners.keys())this.drop(k);for(const k of this.winds.keys())this.dropWind(k);this.seen.clear();}
}
