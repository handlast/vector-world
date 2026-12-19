// One reusable stroke batch for motion accents, the sword field, cords and
// actual sure-hit pillars. No lights, invisible collision meshes or timeouts.
import * as T from "three";
const MOVE = /^(?:arcane_impact|spatial_slash|adapted_shell_strike|agito_.*|rika_.*|iaido|return_cut|crescent|copied_cut|thin_ice|cursed_speech|pair_beam)$/;
const GOLD=0xffc669, IVORY=0xfffada, ROSE=0xe52d63, BLUE=0x65bfff, JADE=0x69f6ca;
const yAxis=new T.Vector3(0,1,0);

export class BondEffects {
  constructor(scene){
    this.scene=scene;
    this.node=new T.Object3D();
    this.dir=new T.Vector3();
    this.color=new T.Color();
    this._ladderContacts=[];
  }
  init(){
    const mesh=this.mesh=new T.InstancedMesh(new T.BoxGeometry(),
      new T.MeshBasicMaterial({toneMapped:false}), 768);
    mesh.name="combat-strokes";
    mesh.instanceMatrix.setUsage(T.DynamicDrawUsage);
    mesh.frustumCulled=false;
    this.scene.add(mesh);
    const ladderMesh=this.ladderMesh=new T.InstancedMesh(new T.BoxGeometry(),
      new T.MeshBasicMaterial({toneMapped:false}), 128);
    ladderMesh.name="jacobs-ladder-pillars";
    ladderMesh.instanceMatrix.setUsage(T.DynamicDrawUsage);
    ladderMesh.frustumCulled=false;
    ladderMesh.visible=false;
    this.scene.add(ladderMesh);
  }
  line(a,b,width,tint,targetMesh=this.mesh,cap=768){
    const {node,dir}=this;
    if(!targetMesh || targetMesh.count===cap || width<.003)return;
    dir.set(b[0]-a[0],b[1]-a[1],b[2]-a[2]);
    const length=dir.length();
    if(length<.001)return;
    node.position.set((a[0]+b[0])*.5,(a[1]+b[1])*.5,(a[2]+b[2])*.5);
    node.quaternion.setFromUnitVectors(yAxis,dir.multiplyScalar(1/length));
    node.scale.set(width,length+.003,width);
    node.updateMatrix();
    targetMesh.setMatrixAt(targetMesh.count,node.matrix);
    targetMesh.setColorAt(targetMesh.count++,this.color.setHex(tint));
  }
  circular(x,y,z,r,width,tint,start=0,sweep=2*Math.PI,count=30,slope=0){
    let prev;
    for(let i=0;i<=count;i++){
      const a=start+i*sweep/count;
      const next=[x+r*Math.cos(a),y+slope*Math.cos(a),z+r*Math.sin(a)];
      if(prev)this.line(prev,next,width,tint);
      prev=next;
    }
  }
  territory(domain,owner,actors){
    const [x,y,z]=domain.center, r=domain.radius, t=domain.age;
    const ground=y-1.5; // domain_shell_contact.ACTOR_POINT_HEIGHT
    const size=Math.min(1,.12+t*2.8,domain.remaining*4);
    const weight=Math.min(1,domain.barrier_hp/domain.max_barrier_hp+.33);
    this.circular(x,ground+.12,z,r*size,.052,GOLD,0,2*Math.PI,64);
    // A broken cord and paired rails travel around the shell. The volumes
    // remain open at eye height even while a second domain is on screen.
    for(let i=0;i<16;i++){
      const a=2*Math.PI*i/16;
      const site=(f,h,extent=.88)=>[x+Math.cos(a+f)*r*extent*size,ground+h*size,z+Math.sin(a+f)*r*extent*size];
      const top=7.2+2.5*Math.sin(i*1.8);
      this.line(site(0,0),site(0,top),.25*size,0x4c2745);
      this.line(site(.012,0),site(.012,top),.038*size,GOLD);
      this.line(site(-.075,top-.6),site(.075,top-.6),.13*size,IVORY);
      for(let n=0;n<10;n++){
        const pt=j=>site(j*Math.PI/80,4.2-1.4*Math.sin(Math.PI*j/10),.89);
        this.line(pt(n),pt(n+1),.094*size,domain.clashing&&n<3?GOLD:ROSE);
      }
      for(let n=0;n<6;n++){
        const arch=j=>site(0,5+17*Math.sin(Math.PI*j/12),.84*Math.cos(Math.PI*j/12));
        this.line(arch(n),arch(n+1),.026*weight,0xbe8982);
      }
    }
    for(const [i,sx,sy,sz] of owner.pair.swords){
      const hi=i===owner.pair.near, u=Math.sin(i*6.79)*.28, v=Math.cos(i*13.37)*.19;
      const at=(f,d=0)=>[sx+f*u+d,sy+f*size,sz+f*v];
      this.line(at(0),at(1.12),hi?.085:.043,hi?GOLD:IVORY);
      this.line(at(1.12,-.17),at(1.12,.17),.05,ROSE);
      this.line(at(1.14),at(1.46),.056,hi?IVORY:0x582745);
      if(hi)this.circular(sx,sy+.045,sz,.46+.035*Math.sin(t*5),.025,GOLD,0,2*Math.PI,14);
    }
    for(const target of actors){
      if(!domain.contacts?.includes(target.id))continue;
      const [tx,ty,tz]=target.pos;
      this._ladderContacts.push({
        domainId: domain.id,
        ownerId: domain.owner,
        targetId: target.id,
        position: [tx, ty, tz],
      });
      for(let i=0;i<7;i++){
        const d=t*4+i*2.39;
        this.line([tx+Math.sin(d)*.68,ty,tz+Math.cos(d)*.68],
          [tx+Math.sin(d)*.68,ty+11,tz+Math.cos(d)*.68],.052,i%2?GOLD:IVORY,this.ladderMesh,128);
      }
    }
  }
  accent(actor,owned){
    const cue=actor.combat_motion;
    if(!cue||!MOVE.test(cue.skill))return;
    const {skill:id,p,point,amount}=cue;
    const [x,y,z]=actor.pos,h=actor.body_height||2, chest=y+h*.63;
    const yellow=id==="arcane_impact"||id==="spatial_slash"||id==="adapted_shell_strike";
    const heal=id==="agito_deer_rct", shock=id==="agito_nue_lightning";
    const color=yellow?GOLD:heal?JADE:shock||id==="thin_ice"?BLUE:ROSE;
    if(yellow&&actor.body_breaks?.includes("arm_right"))return;
    if(cue.stage==="windup"||heal||id==="rika_link"){
      if(!owned)this.circular(x,y+.11,z,h*(.22+.31*p),.025,color,-p*3,Math.PI*1.7,21);
      if(heal||shock||id==="rika_link")for(let i=0;i<8;i++){
        const a=i*Math.PI/4+p*2;
        const pt=f=>[x+Math.sin(a+f)*h*.33,y+h*(p*.56+f),z+Math.cos(a+f)*h*.33];
        this.line(pt(0),pt(.23),.023,color);
      }
      return;
    }
    const dir=actor.yaw||0, fade=(1-p)**2;
    const ahead=(a,b,c)=>[x+Math.cos(dir)*a+Math.sin(dir)*c,chest+b,z-Math.sin(dir)*a+Math.cos(dir)*c];
    if(id==="pair_beam"&&point){
      const origin=ahead(.22*h,0,.4);
      const support=actor.preset==="rika";
      this.line(origin,point,(support?.11:.29)*fade,support?GOLD:IVORY);
      for(let i=0;i<3;i++){
        const arc=f=>{const a=i*2.1+f*9+5*p;return [
          x+(point[0]-x)*f+.24*Math.cos(a),
          chest+(point[1]-chest)*f+.24*Math.sin(a),
          z+(point[2]-z)*f+.21*Math.cos(a)];};
        for(let j=1;j<15;j++)this.line(arc(j/15),arc((j+1)/15),.055*fade,ROSE);
      }
    }else if(id==="cursed_speech"&&point){
      for(let k=1;k<=3;k++){
        const f=Math.min(1,p*1.9+k*.13);
        const circle=a=>[x+(point[0]-x)*f+Math.cos(dir)*Math.cos(a)*f,
          chest+(point[1]-chest)*f+Math.sin(a)*f,z+(point[2]-z)*f-Math.sin(dir)*Math.cos(a)*f];
        for(let j=0;j<22;j++)this.line(circle(j*Math.PI/11),circle((j+1)*Math.PI/11),.034*fade,k===2?ROSE:GOLD);
      }
    }else if(shock){
      for(let i=0;i<2;i++){
        let last=ahead((i?1:-1)*.19*h,.32*h,0);
        for(let n=1;n<10;n++){
          const next=ahead((i?1:-1)*(.14+.12*Math.sin(n*7+p*7))*h,.27*h+n*.21,.4*n);
          this.line(last,next,.055*fade,n%2?BLUE:IVORY);
          last=next;
        }
      }
    }else if(!owned){
      const count=id==="rika_claw"?3:1;
      for(let i=0;i<count;i++){
        let prev;
        for(let j=0;j<=16;j++){
          const a=-1.09+2.18*j/16+p*.59;
          const next=ahead(Math.sin(a)*h*.79,.17*Math.sin(a)*h+i*.14,Math.cos(a)*h*.83);
          if(prev)this.line(prev,next,.032*h*fade*Math.sin(Math.PI*j/17),color);
          prev=next;
        }
      }
    }
    // Only actual contacts get the target burst. A whiff retains its swing.
    if(amount>0 && point)for(let i=0;i<12;i++){
      const a=i*2.4;
      const hit=r=>[point[0]+r*Math.sin(a),point[1]+r*Math.cos(a),point[2]+r*Math.sin(3*a)];
      this.line(hit(.15+p*.83),hit(.39+p*1.5),.047*fade,i%3?color:IVORY);
    }
  }
  lane(c){
    const [x,y,z]=c.origin,[dx,dz]=c.direction;
    const slope=Number(c.slope)||0;
    const at=(d,s=0,h=0)=>[x+d*dx-s*dz,y+d*slope+h,z+d*dz+s*dx];
    if(c.age<.36){
      const alpha=1-c.age/.36;
      // The attack is instant. Chunk traversal is deferred structural work,
      // not a travelling projectile. Retire near sparks independently.
      for(const s of [-1,1]){
        this.line(at(2.1,s*.42,-.22),at(c.reach,s*.52),.065*alpha,ROSE);
        this.line(at(.86,s*.46,-.22),at(38,s*.08),.026*alpha,IVORY);
        this.line(at(3,s*.5),at(13,s*2.1,.16),.044*alpha,GOLD);
      }
    }
    for(const [u,v,h,age] of c.recent){
      const t=age/.23;
      for(let j=0;j<6;j++){
        const a=j*Math.PI/3+.5;
        const tip=d=>[u-dz*Math.cos(a)*d-dx*1.36,h+Math.sin(a)*d,v+dx*Math.cos(a)*d-dz*1.36];
        this.line(tip(t*1.4),tip(.88+t*1.55),.08*(1-t),j%2?GOLD:IVORY);
      }
    }
  }
  update(state,viewId){
    const domain=state?.domains?.find(d=>d.id==="authentic_mutual_love");
    const c=state?.course, lane=c?.origin&&(c.age<.36 || c.recent.length);
    this._ladderContacts=[];
    if(!lane&&!domain&&!state?.actors?.some(a=>MOVE.test(a.combat_motion?.skill))){
      if(this.mesh)this.mesh.visible=false;
      if(this.ladderMesh)this.ladderMesh.visible=false;
      return;
    }
    if(!this.mesh)this.init();
    this.mesh.count=0;
    if(this.ladderMesh)this.ladderMesh.count=0;
    if(lane)this.lane(c);
    const owner=domain&&state.actors.find(a=>a.id===domain.owner);
    if(owner?.pair)this.territory(domain,owner,state.actors);
    for(const actor of state.actors) this.accent(actor,actor.id===viewId);
    this.mesh.visible=!!this.mesh.count;
    this.mesh.instanceMatrix.needsUpdate=true;
    if(this.mesh.instanceColor)this.mesh.instanceColor.needsUpdate=true;
    if(this.ladderMesh){
      this.ladderMesh.visible=!!this.ladderMesh.count;
      this.ladderMesh.instanceMatrix.needsUpdate=true;
      if(this.ladderMesh.instanceColor)this.ladderMesh.instanceColor.needsUpdate=true;
    }
  }
  getJacobsLadderDiag(){
    const contacts=this._ladderContacts||[];
    return {
      mesh: this.ladderMesh||null,
      count: this.ladderMesh ? this.ladderMesh.count : 0,
      contacts: [...contacts],
      isolatedTargetOnly: Boolean(this.ladderMesh && contacts.length===1),
    };
  }
}
