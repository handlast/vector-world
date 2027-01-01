// Own one captured pointer and the horizontal plane of its first real hit.
// Candidate display never swaps the authoritative mesh.
import {Plane,Vector3} from 'three';
import {planRoomBrush} from './room_brush.mjs';
import {planTwigRow} from './twig_row.mjs';
import {planGesture} from './gesture.mjs';
import {planFloorDrag} from './direct_build.mjs';
import {
  editControlWall, planControlWall, proposeControlWall, straightenControlWall,
} from './control_point_preview.mjs';
import {bakeCreativeParts,MAX_BOARD_CHILDREN} from './creative_material_consumer.mjs';
import {buildManualPartFromSpec} from '../../research/vw_636/manualPartTransaction.mjs';

export function bindStrokeInput({on,canvas,camera,controls,board,marker,markerOutline,previewGood,previewBad,
  enabled,ready,options,hit,surfaceFromHit,mouseOnCanvas,rayAt,ray,clearPlacement,draw,tell,
  sound,legacyUV,publish,controlSettings,controlUI,readBake,floorSupport,bakeParts=bakeCreativeParts}){
  let stroke=null, frame=0;
  function signature(){
    const r=canvas.getBoundingClientRect();
    camera.updateMatrixWorld();
    return [r.x,r.y,r.width,r.height,...camera.matrixWorld.elements,...camera.projectionMatrix.elements].join('/');
  }
  function live(g){
    if(!enabled()||!ready()||g.revision!==board.revision||g.head!==board.historyHead||g.view!==signature())return false;
    if(g.host.kind!=='platform'&&board.get(g.host.id)!==g.hostRecord)return false;
    // Everything the visible B geometry depends on belongs to this draft.
    return !(g.experimental||['twig','room'].includes(g.direct))||Object.entries(options()).every(([key,value])=>g.initialOptions[key]===value);
  }
  function release(){
    const g=stroke;
    stroke=null;
    if(frame)cancelAnimationFrame(frame);
    frame=0;
    if(!g)return;
    controls.enabled=g.controlsEnabled;
    try{if(canvas.hasPointerCapture(g.id))canvas.releasePointerCapture(g.id);}catch{}
    if(g.handle){
      const {element,id}=g.handle;
      if(element.hasPointerCapture(id))element.releasePointerCapture(id);
    }
    clearPlacement();
  }
  function cancel(message='已取消拖绘，构件未变'){
    if(!stroke)return;
    release();
    tell(message);
    draw();
  }
  function rejectReason(err){
    if(err.message==='FLOOR_SUPPORT')return '这笔必须留在同一块水平支撑上';
    if(err.message==='ROOM_TOO_SHORT')return '拖出至少 1.6×1.6 米的小屋范围';
    if(err.message==='TWIG_LENGTH')return '继续拖动，至少画出两根细枝';
    if(err.message==='CONTROL_SUGGEST_CLOSE')return '接近闭合 · 可改画直线或单折墙，本实验暂不建造闭环';
    if(err.message==='CONTROL_ONE_CORNER')return '可试画直线或只留一个折角';
    if(err.message==='CONTROL_USE_STRAIGHTEN')return '折角与端点共线 · 可点「拉直」';
    if(err.message==='CONTROL_OUTSIDE_PLATFORM')return '控制点需留在建造平台范围内';
    if(err.code==='BOARD_BUDGET_EXCEEDED')return '子件超过上限 '+MAX_BOARD_CHILDREN+'，无法建造';
    if(err.message.includes('BUDGET'))return '构法超出子件上限，请缩短路径或降低高度';
    if(/INTERSECTION|BACKTRACK|LOOP/.test(err.message))return '路径相交或折返，请重新拖绘';
    if(/LENGTH|SHORT|TWO_POINTS/.test(err.message))return '继续拖动，最短一段 5 厘米';
    return '无法建造，请检查路径、尺寸和构法';
  }
  function strokePlan(g,mode){
    if(g.direct==='room')return planRoomBrush(g.samples,{...g.options,boardChildren:g.boardBake.totalChildren,support:spec=>floorSupport(spec,g.host)});
    if(g.direct==='twig')return planTwigRow(g.samples,{...g.options,boardChildren:g.boardBake.totalChildren,support:spec=>floorSupport(spec,g.host)});
    return g.experimental?controlPlan(g,mode):planGesture(g.samples,{...g.options,mode});
  }
  function controlPlan(g,mode){
    if(g.direct==='floor'){
      return planFloorDrag(g.corners??[g.samples[0],g.samples.at(-1)],g.options,g.boardBake,spec=>floorSupport(spec,g.host));
    }
    const wall=g.wall??proposeControlWall(g.samples,g.options);
    const plan=planControlWall(wall,g.options,mode);
    g.lastWall=wall;
    return plan;
  }
  function bakePreview(g,allowCoarse){
    let plan,coarse=false,blocked=false;
    try{plan=strokePlan(g,'preview');}
    catch(err){
      if(!allowCoarse||!err.specs||err.specs.length>256)throw err;
      coarse=true;
      blocked=err.code!=='PREVIEW_BUDGET_EXCEEDED';
      plan=err;
    }
    const parts=coarse?plan.specs.map(spec=>buildManualPartFromSpec({...spec,construction:'solid'})):plan.newParts;
    const next=bakeParts(parts,{owner:'corner_stroke_preview',legacyManualUv:legacyUV()});
    marker.geometry.dispose();
    marker.geometry=next.geometry;
    marker.material=blocked?previewBad:previewGood;
    marker.visible=true;
    if(g.direct==='floor'){
      markerOutline.box.setFromBufferAttribute(next.geometry.attributes.position);
      markerOutline.material.color.setHex(0x407d5c);
      markerOutline.visible=true;
    }
    g.plan=['twig','room'].includes(g.direct)?{...plan,triangles:next.geometry.index.count/3}:plan;
    g.previewStale=false;
    g.previewReason=null;
    return {plan,coarse,blocked};
  }
  function preview(){
    frame=0;
    const g=stroke;
    if(!g)return;
    if(!live(g))return cancel();
    g.plan=null;
    g.previewStale=false;
    g.previewReason=null;
    try{
      const {plan,coarse,blocked}=bakePreview(g,!g.experimental&&!['twig','room'].includes(g.direct));
      const count=(plan.complete===false?'至少 ':'')+plan.newChildren;
      const next=g.experimental&&g.adjust?'松手后拖点调整':'松开建造';
      if(g.direct==='room')tell(plan.spanX.toFixed(1)+' × '+plan.spanZ.toFixed(1)+' 米 · 四面真实墙体 · 松手建造');
      else if(g.direct==='twig')tell(plan.specs.length+' 根木枝 · 松手建造 · Esc 取消');
      else if(g.direct)tell(g.adjust?'松手后拖动尺寸手柄':'松手建造 · 滚轮改厚 · Esc 取消');
      else tell(blocked?rejectReason(plan):(coarse?'简化虚影 · ':'')+plan.specs.length+' 段 · '+count+' 子件 · '+next,blocked);
    }catch(err){
      g.previewReason=err.code??err.message;
      g.previewStale=marker.visible;
      if(marker.visible)marker.material=previewBad;
      if(g.direct==='floor'&&markerOutline.visible)markerOutline.material.color.setHex(0xd4544d);
      tell(rejectReason(err)+(g.previewStale?' · 红色为上次有效虚影，当前不能建造':''),true);
    }
    draw();
  }
  function begin(e){
    if(!enabled(e))return;
    e.preventDefault();e.stopImmediatePropagation();
    if(!e.isTrusted||!e.isPrimary||e.button!==0||e.buttons!==1||!ready()||!mouseOnCanvas(e))return;
    const first=hit(e),host=surfaceFromHit(first);
    if(!host)return tell('请从平台或构件的水平顶面起笔',true);
    const config=options();
    const {experimental,adjust,direct}=controlSettings(e);
    if(!(config.height>0&&config.depthM>0))return tell('请输入有效高度和厚度',true);
    const {x,z}=first.point;
    stroke={id:e.pointerId,type:e.pointerType,host,hostRecord:host.kind==='member'?board.get(host.id):null,
      experimental,adjust,direct,initialOptions:config,boardBake:readBake(),phase:'drawing',
      plane:new Plane(new Vector3(0,1,0),-host.topY),samples:[[x,z]],view:signature(),
      head:board.historyHead,revision:board.revision,controlsEnabled:controls.enabled,
      cursor:{clientX:e.clientX,clientY:e.clientY},
      options:{...config,parts:board.list().map(r=>r.part),baseY:host.topY}};
    controls.enabled=false;
    try{canvas.setPointerCapture(e.pointerId);if(!canvas.hasPointerCapture(e.pointerId))return cancel();}
    catch{return cancel();}
    sound.activate(e);
    if(direct==='room')tell('拖出小屋范围 · 松开建四面墙');
    else if(direct==='twig')tell('沿顶面拖画 · 细枝随路径预览 · 松开建造');
    else if(direct)tell('拖出轮廓 · 滚轮改厚 · '+(adjust?'松手后可拖手柄':'松手建造'));
    else tell(experimental&&adjust?'沿顶面拖绘 · 松手后拖点调整 · Esc 取消':'沿顶面拖绘 · 松开建造 · Esc 取消');
  }
  function pointAt(g,e){
    const r=canvas.getBoundingClientRect();
    if(e.clientX<r.left||e.clientX>=r.right||e.clientY<r.top||e.clientY>=r.bottom)throw Error('OUTSIDE_CANVAS');
    rayAt(e);
    const p=ray.ray.intersectPlane(g.plane,new Vector3());
    if(!p||Math.max(Math.abs(p.x),Math.abs(p.z))>5.00001)throw Error('OUTSIDE_PLATFORM');
    return [p.x,p.z];
  }
  function append(g,e){
    const [x,z]=pointAt(g,e);
    const last=g.samples.at(-1);
    if(Math.hypot(last[0]-x,last[1]-z)<=1e-5)return;
    if(['floor','room'].includes(g.direct))g.samples[1]=[x,z];
    else g.samples.push([x,z]);
    if(g.samples.length>4096)throw Error('GESTURE_SAMPLE_LIMIT');
  }
  function finish(g){
    let draft,next,records;
    try{
      const plan=strokePlan(g,'commit');
      draft=board.previewCreateBatch(plan.specs,{expectedRevision:g.revision,expectedHead:g.head});
      next=bakeParts([...g.options.parts,...draft.parts],{legacyManualUv:legacyUV()});
      if(next.totalChildren!==plan.totalChildren||!live(g))throw Error('STALE_CANDIDATE');
      release();
      records=draft.commit();
    }catch(err){
      draft?.cancel();
      next?.geometry.dispose();
      release();
      tell(rejectReason(err)+' · 未提交',true);
      draw();
      return;
    }
    publish(records,next,g.direct,g.options);
  }
  function stage(g){
    try{
      // Show the actual final projection before enabling editing. The draft
      // keeps the same source, host and options, then drops its raw samples.
      if(g.direct==='floor')g.corners=[g.samples[0],g.samples.at(-1)];
      else g.wall=proposeControlWall(g.samples,g.options);
      bakePreview(g,false);
      if(!live(g))throw Error('STALE_CANDIDATE');
    }catch(err){return cancel(rejectReason(err)+' · 未提交');}
    g.phase='draft';
    g.samples=[];
    if(frame)cancelAnimationFrame(frame);
    frame=0;
    controls.enabled=g.controlsEnabled;
    if(canvas.hasPointerCapture(g.id))canvas.releasePointerCapture(g.id);
    tell(g.direct?'拖动手柄改尺寸 · 点「建造」提交整笔':'拖动控制点调整 · 点「建造」提交一次');
    draw();
  }
  function changeDraft(g,change){
    const prior={wall:g.wall,corners:g.corners,options:g.options};
    Object.assign(g,change);
    try{
      bakePreview(g,false);
      tell('尺寸已更新 · 点「建造」提交一次');
      draw();
    }catch(err){
      Object.assign(g,prior);
      tell(rejectReason(err)+' · 保留上次有效虚影',true);
    }
  }
  function changeWall(g,wall){changeDraft(g,{wall});}
  function readable(plan,isFloor){
    const size=plan.specs[0];
    const n=v=>v.toFixed(2);
    if(isFloor)return n(size.widthM)+' × '+n(size.depthM)+' m · 厚 '+n(size.height)+' m';
    const length=plan.specs.reduce((sum,spec)=>sum+spec.widthM,0);
    return '长 '+n(length)+' m · 高 '+n(size.height)+' m · 厚 '+n(size.depthM)+' m';
  }
  function renderControls(project,screenBounds){
    const g=stroke;
    const draft=g?.phase==='draft';
    const wall=g?.experimental&&!g.previewStale?g.wall??g.lastWall:null;
    const points=g?.direct==='floor'?(g.corners??g.plan?.points):wall?.points;
    const active=!!g?.direct&&!!g.plan;
    controlUI.actions.hidden=!draft;
    controlUI.straighten.hidden=g?.wall?.points.length!==3;
    const leaders=[...controlUI.leaders.children];
    const fixedHandle=g?.handle;
    const taken=fixedHandle?[fixedHandle.screen]:[];
    const bounds=screenBounds();
    function position(element,screen,allowShift,leader){
      leader.style.display='none';
      element.hidden=true;
      if(!screen&&fixedHandle?.element!==element)return;
      function show(x,y){
        element.style.left=x+'px';element.style.top=y+'px';element.hidden=false;
        if(!screen)return;
        const d=Math.hypot(screen.x-x,screen.y-y);
        if(d<=13)return;
        const line=leader.querySelector('line'),dot=leader.querySelector('circle');
        line.setAttribute('x1',screen.x);line.setAttribute('y1',screen.y);
        line.setAttribute('x2',x+(screen.x-x)*9/d);line.setAttribute('y2',y+(screen.y-y)*9/d);
        dot.setAttribute('cx',screen.x);dot.setAttribute('cy',screen.y);
        leader.style.display='';
      }
      if(fixedHandle?.element===element){show(fixedHandle.screen.x,fixedHandle.screen.y);return;}
      const offsets=allowShift?[[0,0],[0,-52],[52,0],[-52,0],[0,52],[52,-52],[-52,-52]]:[[0,0]];
      for(const [dx,dy] of offsets){
        const x=screen.x+dx,y=screen.y+dy;
        if(x<24||y<24||x>innerWidth-24||y>innerHeight-24)continue;
        if(taken.some(p=>Math.abs(p.x-x)<47&&Math.abs(p.y-y)<47))continue;
        if(bounds.some(r=>x+22>r.left&&x-22<r.right&&y+22>r.top&&y-22<r.bottom))continue;
        taken.push({x,y});
        show(x,y);
        return;
      }
    }
    if(g?.direct==='wall'&&draft&&points?.[0]){
      const top=project(points[0],g.host.topY+g.options.height);
      const foot=project(points[0],g.host.topY+.2);
      const unit=project(points[0],g.host.topY+1.2);
      g.heightScale=foot&&unit?Math.max(14,Math.hypot(foot.x-unit.x,foot.y-unit.y)):40;
      position(controlUI.height,top??foot,true,leaders[0]);
    }else{controlUI.height.hidden=true;leaders[0].style.display='none';}
    for(const [index,element] of controlUI.handles.entries()){
      const point=points?.[index];
      element.dataset.editable=String(draft);
      position(element,point&&project(point,g.host.topY+.025),draft,leaders[index+1]);
    }
    const readout=controlUI.readout;
    readout.hidden=!active;
    if(active){
      readout.textContent=g.direct==='room'?g.plan.spanX.toFixed(1)+' × '+g.plan.spanZ.toFixed(1)+' 米':g.direct==='twig'?g.plan.specs.length+' 根独立木枝':readable(g.plan,g.direct==='floor');
      const pin=project(points?.at(-1)??g.samples.at(-1),g.host.topY+.08);
      if(pin){
        const w=readout.offsetWidth/2,h=readout.offsetHeight/2;
        const obstacles=[...bounds,...taken.map(({x,y})=>({left:x-25,right:x+25,top:y-25,bottom:y+25}))];
        const offsets=[[w+35,-34],[-w-35,-34],[0,-96],[w+35,34],[-w-35,34],[0,45],[0,-145]];
        const safe=offsets.map(([dx,dy])=>[pin.x+dx,pin.y+dy]).find(([x,y])=>
          x-w>5&&x+w<innerWidth-5&&y-h>5&&y+h<innerHeight-5&&
          obstacles.every(r=>x+w+5<r.left||x-w-5>r.right||y+h+5<r.top||y-h-5>r.bottom));
        if(safe){
          readout.style.left=safe[0]+'px';
          readout.style.top=safe[1]+'px';
        }else readout.hidden=true;
      }else readout.hidden=true;
    }
  }
  for(const [index,element] of [...controlUI.handles,controlUI.height].entries()){
    const heightHandle=element===controlUI.height;
    on(element,'pointerdown',event=>{
      const g=stroke;
      if(g?.phase!=='draft'||!live(g)||g.handle||!event.isTrusted||!event.isPrimary||event.button!==0)return;
      event.preventDefault();
      try{
        const point=heightHandle?null:pointAt(g,event);
        g.handle={element,id:event.pointerId,point,clientY:event.clientY,scale:g.heightScale,
          screen:{x:parseFloat(element.style.left),y:parseFloat(element.style.top)},
          original:{wall:g.wall,corners:g.corners,options:g.options}};
        element.setPointerCapture(event.pointerId);
      }catch{g.handle=null;}
    });
    function move(event){
      const g=stroke,h=g?.handle;
      if(h?.id!==event.pointerId||h.element!==element||!event.isTrusted||!live(g))return;
      try{
        if(heightHandle){
          const height=Math.round(Math.max(.05,Math.min(20,h.original.options.height+(h.clientY-event.clientY)/h.scale))*100)/100;
          changeDraft(g,{options:{...g.options,height}});
        }else{
          const raw=pointAt(g,event);
          const from=(h.original.corners??h.original.wall.points)[index];
          const point=from.map((v,axis)=>v+raw[axis]-h.point[axis]);
          if(g.direct==='floor')changeDraft(g,{corners:g.corners.map((p,i)=>i===index?point:p)});
          else changeWall(g,editControlWall(g.wall,index,point));
        }
      }catch(err){tell(rejectReason(err)+' · 保留上次有效虚影',true);}
    }
    on(element,'pointermove',move);
    on(element,'pointerup',event=>{
      if(stroke?.handle?.id!==event.pointerId)return;
      move(event);
      stroke.handle=null;
    });
    for(const name of ['pointercancel','lostpointercapture']){
      on(element,name,event=>{
        const g=stroke;
        if(g?.handle?.id!==event.pointerId)return;
        const original=g.handle.original;
        g.handle=null;
        if(live(g))changeDraft(g,original);
      });
    }
  }
  // Capture the wheel only for the owning, live mouse draw. Orbit keeps its
  // original zoom for the rest of the page and before/after the gesture.
  on(window,'wheel',event=>{
    const g=stroke;
    if(!g?.direct||g.phase!=='drawing'||g.type!=='mouse'||g.observing||!event.isTrusted||
       !event.deltaY||event.target!==canvas||!canvas.hasPointerCapture(g.id)||!live(g))return;
    event.preventDefault();
    event.stopImmediatePropagation();
    const floor=g.direct==='floor',key=floor?'height':'depthM';
    const value=g.options[key]+(event.deltaY<0?.02:-.02);
    g.options={...g.options,[key]:Math.round(Math.max(.03,Math.min(floor?.8:1.2,value))*100)/100};
    if(!frame)frame=requestAnimationFrame(preview);
  },{capture:true,passive:false});
  on(controlUI.commit,'click',event=>{
    if(!event.isTrusted||stroke?.phase!=='draft'||stroke.handle)return;
    if(!live(stroke))return cancel();
    finish(stroke);
  });
  on(controlUI.cancel,'click',()=>cancel());
  on(controlUI.straighten,'click',event=>{
    if(!event.isTrusted||stroke?.phase!=='draft'||stroke.handle||!live(stroke))return;
    changeWall(stroke,straightenControlWall(stroke.wall));
  });
  function sample(e){
    if(!enabled(e))return;
    e.stopImmediatePropagation();
    const g=stroke,up=e.type==='pointerup';
    if(!g||g.phase!=='drawing'||e.pointerId!==g.id)return;
    if(g.observing){
      if(up||!(e.buttons&1))cancel();
      return;
    }
    if(!e.isTrusted||!e.isPrimary||e.pointerType!==g.type||!canvas.hasPointerCapture(g.id))return cancel();
    if(!live(g))return cancel('构件或工作视图已变，拖绘取消');
    if(up?e.button!==0||e.buttons!==0:e.buttons!==1)return cancel('按键状态已变，拖绘取消');
    try{
      if(!up)for(const point of e.getCoalescedEvents?.()??[])append(g,point);
      append(g,e);
      g.cursor={clientX:e.clientX,clientY:e.clientY};
    }catch{return cancel('已离开工作区或路径过长，拖绘取消');}
    if(up){
      if(g.direct&&!mouseOnCanvas(e))return cancel('已松手在工具区 · 未建造');
      if(g.experimental&&g.adjust&&g.direct!=='twig')stage(g);
      else finish(g);
    }
    else if(!frame)frame=requestAnimationFrame(preview);
  }
  on(window,'pointerdown',e=>{
    if(stroke?.phase!=='drawing')return;
    e.preventDefault();e.stopImmediatePropagation();
    cancel('多点操作，拖绘取消');
  },true);
  on(canvas,'pointerdown',begin,true);
  on(canvas,'pointermove',sample,true);
  on(canvas,'pointerup',sample,true);
  for(const event of ['pointercancel','lostpointercapture']){
    on(canvas,event,e=>{
      if(stroke?.phase!=='drawing'||stroke.id!==e.pointerId)return;
      e.stopImmediatePropagation();
      // Right-over-left observation can drop capture in Chromium. Resume may
      // reacquire it only while the same trusted contact still holds left.
      if(event==='lostpointercapture'&&e.isTrusted&&(e.buttons&1)){
        if(stroke.observing)return;
        if(stroke.recoverCapture){
          stroke.recoverCapture=false;
          try{
            canvas.setPointerCapture(stroke.id);
            if(canvas.hasPointerCapture(stroke.id))return;
          }catch{}
        }
      }
      cancel();
    },true);
  }
  on(window,'resize',()=>cancel(),true);
  on(window,'pagehide',()=>cancel());
  on(document,'visibilitychange',()=>{if(document.hidden)cancel();});
  return {cancel,renderControls,observe(){
    if(stroke){
      if(stroke.phase==='drawing')stroke.observing=true;
      stroke.view=signature();
    }
  },pan(cursor, defer=false){
    const g=stroke;
    if(!g)return false;
    if(g.phase==='draft'){g.view=signature();draw();return true;}
    if(g.observing){
      if(!cursor?.isTrusted || !(cursor.buttons&1))return cancel();
      try{
        canvas.setPointerCapture(g.id);
        if(!canvas.hasPointerCapture(g.id))return cancel();
      }catch{return cancel();}
      g.observing=false;
      g.recoverCapture=true;
    }
    // The held screen cursor is reprojected onto its original plane after
    // keyboard translation or a completed observation gesture.
    g.view=signature();
    if(!live(g)){cancel();return true;}
    try{
      if(cursor && !mouseOnCanvas(cursor))throw Error('OUTSIDE_CANVAS');
      const point=cursor??g.cursor;
      append(g,point);
      if(cursor)g.cursor={clientX:cursor.clientX,clientY:cursor.clientY};
    }catch{cancel('镜头移动使画笔离开工作区，拖绘取消');return true;}
    if(defer){
      if(!frame)frame=requestAnimationFrame(preview);
    }else{
      if(frame)cancelAnimationFrame(frame);
      preview();
    }
    return true;
  },read(){
    const g=stroke,p=g?.plan;
    return {active:!!g,phase:g?.phase??null,experimental:!!g?.experimental,
      direct:g?.direct??null,dimensions:g?.direct&&p?(g.direct==='room'?p.spanX.toFixed(1)+' × '+p.spanZ.toFixed(1)+' 米':g.direct==='twig'?p.specs.length+' 根独立木枝':readable(p,g.direct==='floor')):null,
      controlPoints:g?.experimental?(g.corners??g.wall?.points??g.lastWall?.points??p?.points??[]):[],visible:!!g&&marker.visible,samples:g?.samples.length??0,
      points:p?.points??[],segmentCount:p?.specs.length??0,newChildren:p?.newChildren??0,
      totalChildren:p?.totalChildren??0,triangles:p?.triangles??0,host:g?{...g.host}:null,
      code:p?.code??g?.previewReason??null,previewStale:!!g?.previewStale,captured:!!g&&canvas.hasPointerCapture(g.id)};
  }};
}
