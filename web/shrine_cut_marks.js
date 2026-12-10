// Actual points cut in the last 0.65 s server pulse, not a field-wide damage overlay.
import * as THREE from "three";
const valid=p=>Array.isArray(p)&&p.length===3&&p.every(Number.isFinite);
const LIFE=.22;
export class ShrineCutMarks{
  constructor(root){
    this.root=root;this.owners=new Map();this.seen=new Map();
  }
  drop(key){
    const view=this.owners.get(key);if(!view)return;
    view.removeFromParent();view.geometry.dispose();view.material.dispose();this.owners.delete(key);
  }
  sync(items){
    const live=new Set();
    for(const d of items??[]){
      if(d.id!=="malevolent_shrine"||!valid(d.center)||!(d.remaining>0))continue;
      const k=d.owner+":"+d.opened_at;live.add(k);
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
        const tris=[[-1.2,0],[0,.16],[1.25,0],[-1.2,0],[1.25,0],[0,-.05]];
        for(let j=0;j<tris.length;j++)add(P(...tris[j]),j<3?[.10,.012,.026]:[1.,.73,.64]);
      }
      if(!points.length||this.owners.size>=4)continue;
      const g=new THREE.BufferGeometry();
      g.setAttribute("position",new THREE.Float32BufferAttribute(points,3));
      g.setAttribute("color",new THREE.Float32BufferAttribute(colors,3));
      const v=new THREE.Mesh(g,new THREE.MeshBasicMaterial({vertexColors:true,side:THREE.DoubleSide,
        transparent:true,depthWrite:false,depthTest:true,polygonOffset:true,polygonOffsetFactor:-1}));
      v.name="authoritative-shrine-surface-cuts";v.userData.age=0;this.root.add(v);this.owners.set(k,v);
    }
    for(const key of this.seen.keys())if(!live.has(key)){this.seen.delete(key);this.drop(key);}
  }
  update(dt){for(const [k,v] of this.owners){v.userData.age+=dt;v.material.opacity=Math.max(0,1-v.userData.age/LIFE);if(v.userData.age>=LIFE)this.drop(k);}}
  clear(){for(const k of this.owners.keys())this.drop(k);this.seen.clear();}
}
