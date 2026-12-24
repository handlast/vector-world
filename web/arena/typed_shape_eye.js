// Inspection of one original Three.js world pass. All geometry is in metres, Y up.
// opt-in, bounded; no new render pass, damage, camera writes, pixel reads or game mutation.
import {CITY_OUTER_CELL_WIDTH} from "../city_floor_layout.js";
const bytes = s => new TextEncoder().encode(JSON.stringify(s)).length;
const xyz=(a,i)=>[a.getX(i),a.getY(i),a.getZ(i)];
const limits=(r)=>r===undefined || (Array.isArray(r)&&r.length===6&&r.every(Number.isFinite)&&r.slice(0,3).every((v,i)=>v<=r[i+3]));
const hits=(r,c,e)=>!r || c.every((v,i)=>v+e[i]>=r[i]&&v-e[i]<=r[i+3]);
function ext(size,yaw) {
  const c=Math.abs(Math.cos(yaw)),s=Math.abs(Math.sin(yaw)),[w,h,d]=size;
  return [(w*c+d*s)/2,h/2,(w*s+d*c)/2];
}
export function readBatch(mesh,kind,engine,{region,owner,member,column,maxItems=256}={}) {
  const g=mesh.geometry,a=g.attributes, u=mesh.material.uniforms;
  const records=[];let matched=0,unknown=0;
  // region is an inclusive broad-phase box (not an exact oriented overlap test).
  const pass=(oid,mid)=> (owner===undefined || owner===oid) && (member===undefined||member===mid);
  const put=r=>{matched++; if(records.length<maxItems) records.push(r);};
  if(kind==='fracture'){
    // Each record is an actual triangle, not one parent-slot bounding cube.
    const begin=g.drawRange.start, end=Math.min(a.position.count,begin+g.drawRange.count);
    for(let j=begin;j+2<end;j+=3){
      if(!pass(null,null)) continue;
      const vertices=[];
      for(let i=j;i<j+3;i++){
        const center=xyz(a.instancePos,i), local=xyz(a.position,i), scale=a.instanceColorScale.getW(i)*u.uMaxScale.value;
        if(!scale) break;
        const k=a.instanceFrame?.getX(i)??0, b=u.uBuildingFrame?.value;
        if(k&&!b)break;
        const f=a.instanceOuterFloor?.getX(i)??0, flat=u.uFlattenGround?.value>.5;
        const wide=flat&&f>.5?(f>=1.5?11.9:CITY_OUTER_CELL_WIDTH):scale;
        const v=[local[0]*wide,local[1]*scale*(flat&&(f>.5||(center[1]<.45&&center[1]>-.35))?.28:1),local[2]*wide];
        vertices.push(v.map((l,t)=>center[t]+(k?v.reduce((n,p,m)=>n+p*b[k*9+3*m+t],0):l)));
      }
      if(vertices.length!==3){unknown++;continue;}
      if(region && [0,1,2].some(k=>vertices.every(v=>v[k]<region[k])||vertices.every(v=>v[k]>region[k+3])))continue;
      put({type:'triangle',index:j/3,vertices,owner:null,member:null,identity:'frame-local'});
    }
    return {records,matched,unknown};
  }
  for(let i=0;i<g.instanceCount;i++){
    let c,size,yaw=0,oid=null,mid=null;
    if(kind==='box'){
      const row=engine.boxRows?.[i]; if(!row){unknown++;continue;}
      [oid,mid]=row; if(!pass(oid,mid)) continue;
      c=xyz(a.instancePos,i); size=xyz(a.instanceBox,i); yaw=a.instanceBox.getW(i);
      if (![...c,...size,yaw].every((v,k)=>v===Math.fround(row[2+k])) ||
          a.instanceMaterial.getX(i)!==row[9]) {unknown++;continue;}
    }else{
      if(!pass(oid,mid))continue;
      const scale=a.instanceColorScale.getW(i)*u.uMaxScale.value;
      if(!(scale>.001)) continue;
      // Once an unrestricted sample is full, count eligibles without allocating 15k centres.
      if(records.length>=maxItems&&!region&&!column&&(!a.instanceFrame||u.uBuildingFrame?.value)){matched++;continue;}
      c=xyz(a.instancePos,i);
      const f=a.instanceOuterFloor.getX(i),flat=u.uFlattenGround.value>.5;
      const wide=flat&&f>.5?(f>=1.5?11.9:CITY_OUTER_CELL_WIDTH):scale;
      size=[wide,flat&&(f>.5||(c[1]<.45&&c[1]>-.35))?scale*.28:scale,wide];
      const k=a.instanceFrame?.getX(i)??0,basis=u.uBuildingFrame?.value;
      if(k){if(!basis){unknown++;continue;} yaw=Math.atan2(basis[9*k+6],basis[9*k+8]);}
    }
    if(region&&!hits(region,c,ext(size,yaw)))continue;
    if(column){
      // Inverse of the shader's yaw. Axis-aligned broad bounds are insufficient at doors.
      const x=column[0]-c[0],z=column[1]-c[2],co=Math.cos(yaw),si=Math.sin(yaw);
      if(Math.abs(co*x-si*z)>size[0]/2 || Math.abs(si*x+co*z)>size[2]/2)continue;
    }
    if(records.length>=maxItems){matched++;continue;}
    put({type:kind==='box'?'upright-box':(size[0]===size[1]&&size[1]===size[2]?'cube':'flattened-cell'),
      center:c,size,yaw,faceY:[c[1]-size[1]/2,c[1]+size[1]/2],owner:oid,member:mid,material:a.instanceMaterial.getX(i),index:i});
  }
  return {records,matched,unknown};
}
export function page(frame,{cursor=0,maxBytes=4096}={}){
  if(!Number.isInteger(cursor)||cursor<0||cursor>frame.records.length||!Number.isInteger(maxBytes)||maxBytes<1024||maxBytes>65536) throw Error('cursor or byte budget out of range');
  const {records,...meta}=frame,r={...meta,records:[],next:null};
  if(bytes(r)>maxBytes)throw Error('budget too small for frame metadata');
  for(let i=cursor;i<records.length;i++){
    r.records.push(records[i]);r.next=i+1<records.length?i+1:null;
    if(bytes(r)>maxBytes){r.records.pop();r.next=i;if(!r.records.length)throw Error('budget too small for one record');break;}
  }
  if(bytes(r)>maxBytes)throw Error('index exceeded budget'); return r;
}
export function makeShapeEye(engine){
  let waiting=null,last=null,serial=0,drawSerial=0,restore=[];
  return {
    capture(opts={}){
      if(waiting)return Promise.reject(Error('inspection already pending'));
      const {kind='box',region,column,owner,member,maxItems=256}=opts;
      if(!['box','scalar','fracture'].includes(kind)||!limits(region)||(column!==undefined && (kind==='fracture'||!Array.isArray(column)||column.length!==2||!column.every(Number.isFinite)))||![owner,member].every(v=>v===undefined||typeof v==='string'&&v.length<=128)||!Number.isInteger(maxItems)||maxItems<1||maxItems>1024)return Promise.reject(Error('invalid shape query'));
      return new Promise((resolve,reject)=>{
        const q={kind,region:region?.slice(),column:column?.slice(),owner,member,maxItems,resolve,reject};
        q.timer=setTimeout(()=>{if(waiting===q){waiting=null;reject(Error('no original world render in 10s'));}},10000);waiting=q;
      });
    },
    begin(scene,camera){
      drawSerial++;if(!waiting)return;
      const q=waiting, mesh=q.kind==='box'?engine.boxBatch?.meshes[0]?.mesh:q.kind==='scalar'?engine.envLayer.fillMesh:engine.envLayer.detached?.mesh;
      const clock=performance.now();q.frame={id:++serial,draw:drawSerial,scene,wireUpdates:engine.stats?.binaryFrames??null,seq:engine.boxSequence??null,revision:engine.boxRevision??null,
        camera:{pos:camera.position.toArray(),quat:camera.quaternion.toArray(),fov:camera.fov,aspect:camera.aspect},
        kind:q.kind,column:q.column??null,unit:'m;Y-up;yaw rad +Z to +X',batch:mesh?'not_observed':'unavailable',claim:'batch-only; not individual visibility',
        pixels:'unknown',occlusion:'unknown',support:'unknown',walkability:'unknown',roomLayout:'unknown',
        matched:0,invalid:0,truncated:false,records:[],cpuMs:0};
      if(mesh){
        const prior=mesh.onAfterRender;
        mesh.onAfterRender=function(renderer,sc,cam,...rest){
          prior.call(this,renderer,sc,cam,...rest);
          if(cam!==camera||q.frame.batch==='submitted')return;
          const start=performance.now();
          let v;try{v=readBatch(mesh,q.kind,engine,q);}catch{q.frame.batch='unsupported_geometry';return;}
          Object.assign(q.frame,{batch:'submitted',matched:v.matched,invalid:v.unknown,truncated:v.matched>v.records.length,records:v.records,cpuMs:performance.now()-start});
        };
        restore.push(()=>{mesh.onAfterRender=prior;});
      }
      q.frame.cpuMs=performance.now()-clock;
    },
    end(ok=true){
      if(!waiting?.frame)return;
      const q=waiting;for(const fn of restore)fn();restore=[];waiting=null;clearTimeout(q.timer);
      if(!ok){q.reject(Error('world render failed'));return;} last=q.frame; q.resolve(last.id);
    },
    read(id,opts){if(!last||last.id!==id)throw Error('expired or unknown capture ID');return structuredClone(page(last,opts));}
  };
}
