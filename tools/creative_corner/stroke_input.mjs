// Own one captured pointer and the horizontal plane of its first real hit.
// Candidate display never swaps the authoritative mesh.
import {Plane,Vector3} from 'three';
import {createStrokeChord,strokeChordStep,rebaseStrokeOffset,projectResumedStroke,geometryFingerprint,visibleStrokeReceipt,assertPresentedStroke,directReleaseDecision} from './stroke_resume.mjs';
import {planRoomBrush} from './room_brush.mjs';
import {planTwigRow} from './twig_row.mjs';
import {planGesture} from './gesture.mjs';
import {planFloorDrag} from './direct_build.mjs';
import {readBeamSupport,planBeamSpan,previewFreeBeam,assertBeamCommittedGeometry,verifyBeamBearingAgainstGhost} from './beam_span.mjs';
import {
  editControlWall, planControlWall, proposeControlWall, straightenControlWall,
} from './control_point_preview.mjs';
import {bakeCreativeParts,MAX_BOARD_CHILDREN} from './creative_material_consumer.mjs';
import {buildManualPartFromSpec} from '../../research/vw_636/manualPartTransaction.mjs';

export function bindStrokeInput({on,canvas,camera,controls,board,marker,markerOutline,previewGood,previewBad,
  enabled,ready,options,hit,surfaceFromHit,mouseOnCanvas,rayAt,ray,clearPlacement,draw,tell,
  sound,legacyUV,publish,controlSettings,controlUI,readBake,floorSupport,bakeParts=bakeCreativeParts,fps=()=>false,beforeQueuedInput=()=>{}}){
  let stroke=null, frame=0,lastRelease=null,queued=null;
  function signature(){
    const r=canvas.getBoundingClientRect();
    camera.updateMatrixWorld();
    return [r.x,r.y,r.width,r.height,...camera.matrixWorld.elements,...camera.projectionMatrix.elements].join('/');
  }
  function live(g){
    if(!enabled()||!ready()||g.revision!==board.revision||g.head!==board.historyHead||g.view!==signature())return false;
    if(g.host.kind!=='platform'&&board.get(g.host.id)!==g.hostRecord)return false;
    if(g.direct==='beam'&&g.boardBake!==readBake())return false;
    // Everything the visible B geometry depends on belongs to this draft.
    return !(g.experimental||['twig','room'].includes(g.direct))||Object.entries(options()).every(([key,value])=>g.initialOptions[key]===value);
  }
  function discardQueued(){
    const q=queued;queued=null;
    if(q)try{if(canvas.hasPointerCapture(q.id))canvas.releasePointerCapture(q.id);}catch{}
  }
  function release(keepQueued=false){
    const g=stroke;
    stroke=null;
    if(frame)cancelAnimationFrame(frame);
    frame=0;
    const retain=keepQueued&&queued?.id===g?.id;
    if(!keepQueued)discardQueued();
    if(!g)return;
    controls.enabled=g.controlsEnabled;
    try{if(!retain&&canvas.hasPointerCapture(g.id))canvas.releasePointerCapture(g.id);}catch{}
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
    if(/^BEAM_/.test(err.message)){
      if(/SECOND_SUPPORT|DISTINCT_SUPPORTS|SUPPORT_REQUIRED|REAL_TOP_REQUIRED|UNKNOWN_OR_FORGED/.test(err.message))return '请拖到另一根真实支撑顶面';
      if(/LEVEL|ELEVATION/.test(err.message))return '横梁两端需同一高度';
      if(/BEARING|OUTSIDE_(AABB|ORIENTED)/.test(err.message))return '支点太靠边 · 拖至顶部中央';
      if(/INTERSECTION|CLEARANCE/.test(err.message))return '横梁会与已有实体相交';
      if(/STALE/.test(err.message))return '支撑或场景已改变 · 请重新拖';
      if(/LENGTH/.test(err.message))return '需要至少40厘米的跨度';
      if(/BUDGET/.test(err.message))return '横梁超过构件预算';
      return '此顶面或截面暂不支持双支点横梁';
    }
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
    if(g.direct==='beam')return planBeamSpan(board,g.boardBake,{host:g.host,pointXZ:g.samples[0]},g.beamEnd,g.options,g.revision);
    if(g.direct==='room')return {...planRoomBrush(g.samples,{...g.options,boardChildren:g.boardBake.totalChildren,support:spec=>floorSupport(spec,g.host,'room')}),points:[g.samples[0],g.samples.at(-1)]};
    if(g.direct==='twig')return {...planTwigRow(g.samples,{...g.options,boardChildren:g.boardBake.totalChildren,support:spec=>floorSupport(spec,g.host)}),points:g.samples.slice()};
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
    let plan,coarse=false,blocked=false,beamReason=null;
    try{plan=strokePlan(g,'preview');}
    catch(err){
      if(g.direct==='beam'){
        plan=previewFreeBeam(g.samples[0],g.samples.at(-1),g.options,g.boardBake);
        blocked=true;beamReason=err.message;
      }else{
      if(!allowCoarse||!err.specs||err.specs.length>256)throw err;
      coarse=true;
      blocked=err.code!=='PREVIEW_BUDGET_EXCEEDED';
      plan=err;
      }
    }
    const parts=coarse?plan.specs.map(({logJoint,...spec})=>buildManualPartFromSpec({...spec,construction:'solid'})):plan.newParts;
    const next=bakeParts(parts,{owner:'corner_stroke_preview',legacyManualUv:legacyUV()});
    if(g.direct==='beam'&&!blocked){try{verifyBeamBearingAgainstGhost(plan,g.boardBake,next.geometry);}catch(err){blocked=true;beamReason=err.message;}}
    marker.geometry.dispose();
    marker.geometry=next.geometry;
    marker.material=blocked?previewBad:previewGood;
    marker.visible=true;
    if(['floor','beam'].includes(g.direct)){
      markerOutline.box.setFromBufferAttribute(next.geometry.attributes.position);
      markerOutline.material.color.setHex(blocked?0xd4544d:0x407d5c);
      markerOutline.visible=true;
    }
    g.plan=['twig','room'].includes(g.direct)?{...plan,triangles:next.geometry.index.count/3}:plan;
    g.previewStale=false;
    g.previewReason=beamReason;
    return {plan,coarse,blocked};
  }
  function preview(){
    frame=0;
    const g=stroke;
    if(!g)return;
    if(!live(g))return cancel();
    g.plan=null;g.visibleEvidence=null;
    g.previewStale=false;
    g.previewReason=null;
    try{
      const {plan,coarse,blocked}=bakePreview(g,!g.experimental&&!['twig','room'].includes(g.direct));
      const count=(plan.complete===false?'至少 ':'')+plan.newChildren;
      const next=g.experimental&&g.adjust?'松手后拖点调整':'松开建造';
      if(g.direct==='beam')tell(blocked?rejectReason({message:g.previewReason}):'两端真实接触 · 松手放梁 · Esc取消',blocked);
      else if(g.direct==='room')tell(plan.spanX.toFixed(1)+' × '+plan.spanZ.toFixed(1)+' 米 · 四面真实墙体 · 松手建造');
      else if(g.direct==='twig')tell(plan.specs.length+' 根木枝 · 松手建造 · Esc 取消');
      else if(g.direct)tell(g.adjust?'松手后拖动尺寸手柄':'松手建造 · 滚轮改厚 · Esc 取消');
      else tell(blocked?rejectReason(plan):(coarse?'简化虚影 · ':'')+plan.specs.length+' 段 · '+count+' 子件 · '+next,blocked);
    }catch(err){
      g.previewReason=err.code??err.message;
      g.previewStale=marker.visible;
      if(marker.visible)marker.material=previewBad;
      if(['floor','beam'].includes(g.direct)&&markerOutline.visible)markerOutline.material.color.setHex(0xd4544d);
      tell(rejectReason(err)+(g.previewStale?' · 红色为上次有效虚影，当前不能建造':''),true);
    }
    const worldDraw=draw();
    if(worldDraw&&g.directRelease&&g.plan&&!g.previewStale&&marker.visible&&marker.material===previewGood){
      try{g.visibleEvidence={geometry:marker.geometry,receipt:visibleStrokeReceipt(g.plan,marker.geometry)};}catch{}
    }
  }
  function begin(e,buffered=false){
    if(!enabled(e))return;
    e.preventDefault();e.stopImmediatePropagation();
    if(stroke)return;
    if(!e.isTrusted||!e.isPrimary||e.button!==0||e.buttons!==1||!ready()||!mouseOnCanvas(e))return;
    const config=options();
    const {experimental,adjust,direct}=controlSettings(e);
    let first,host;
    if(direct==='beam'){
      try{first=hit(e);host=surfaceFromHit(first);}catch{return tell('此面不是合法的横梁支点',true);}
    }else{first=hit(e);host=surfaceFromHit(first);}
    if(!host)return tell('请从平台或构件的水平顶面起笔',true);
    if(direct==='beam'){
      try{readBeamSupport(board,readBake(),host,[first.point.x,first.point.z],board.revision);}
      catch(err){tell(rejectReason(err),true);return;}
    }
    const ordinary=!experimental&&!direct;
    const directRelease=!ordinary&&direct!=='beam'&&!(experimental&&adjust&&direct!=='twig');
    if(!(config.height>0&&config.depthM>0))return tell('请输入有效高度和厚度',true);
    const {x,z}=first.point;
    stroke={id:e.pointerId,type:e.pointerType,host,hostRecord:host.kind==='member'?board.get(host.id):null,
      experimental,adjust,direct,ordinary,directRelease,chord:createStrokeChord(e.pointerId,{fps:ordinary&&fps(),pointerType:e.pointerType}),offset:[0,0],resumeTime:0,initialOptions:config,boardBake:readBake(),phase:'drawing',
      plane:new Plane(new Vector3(0,1,0),-host.topY),samples:[[x,z]],view:signature(),
      head:board.historyHead,revision:board.revision,controlsEnabled:controls.enabled,
      cursor:{clientX:e.clientX,clientY:e.clientY},
      options:{...config,parts:board.list().map(r=>r.part),baseY:host.topY}};
    controls.enabled=false;
    if(!buffered)try{canvas.setPointerCapture(e.pointerId);if(!canvas.hasPointerCapture(e.pointerId))return cancel();}
    catch{return cancel();}
    sound.activate(e);
    if(direct==='beam')tell('从当前支点拖到另一根柱或墙的同高顶面');
    else if(direct==='room')tell('拖出小屋范围 · 松开建四面墙');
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
    const raw=pointAt(g,e);
    const [x,z]=g.chord.eligible?projectResumedStroke(raw,g.offset):raw;
    const last=g.samples.at(-1);
    if(g.direct==='beam'){
      // Real second pointer hit, never the old first-hit plane or a nearest
      // AABB; plane point is only the red no-support visual preview.
      g.samples[1]=[x,z];g.beamEnd=null;
      try{const h=hit(e),host=surfaceFromHit(h);if(host?.kind==='member')g.beamEnd={host,pointXZ:[h.point.x,h.point.z]};}catch{}
      return;
    }
    if(Math.hypot(last[0]-x,last[1]-z)<=1e-5)return;
    if(['floor','room'].includes(g.direct))g.samples[1]=[x,z];
    else g.samples.push([x,z]);
    if(g.samples.length>4096)throw Error('GESTURE_SAMPLE_LIMIT');
  }
  function finish(g,visiblePlan=null){
    let draft,next,records,receipt,handoff;
    try{
      const plan=visiblePlan??strokePlan(g,'commit');
      draft=board.previewCreateBatch(plan.specs,{expectedRevision:g.revision,expectedHead:g.head});
      if(visiblePlan){
        assertPresentedStroke(g.presented,plan,marker.geometry,draft.parts);receipt={...g.presented,points:plan.points,specs:plan.specs,revisionBefore:g.revision,emptyBefore:!g.options.parts.length};
      }
      next=bakeParts([...g.options.parts,...draft.parts],{legacyManualUv:legacyUV()});
      if(next.totalChildren!==plan.totalChildren||!live(g))throw Error('STALE_CANDIDATE');
      if(g.direct==='beam'){
        if(!receipt)throw Error('BEAM_MISSING_VISIBLE_RECEIPT');
        const checked=assertBeamCommittedGeometry(marker.geometry,next,plan.specs[0].id);
        receipt={...receipt,beamGeometry:checked,supports:plan.supports,coverage:plan.coverage,actualBearing:verifyBeamBearingAgainstGhost(plan,g.boardBake,marker.geometry)};
      }
      const fullHash=receipt?geometryFingerprint(next.geometry):null;
      if(receipt?.emptyBefore&&receipt.ghostHash!==fullHash)throw Error('STALE_PRESENTED_STROKE');
      handoff=queued;release(!!handoff);
      records=draft.commit();
      if(receipt){const {key,parts,...visible}=receipt;lastRelease={...visible,committedIds:records.map(r=>r.id),revisionAfter:board.revision,fullGeometryHash:fullHash,sameEmptyGeometry:receipt.emptyBefore?receipt.ghostHash===fullHash:null};}
    }catch(err){
      draft?.cancel();
      next?.geometry.dispose();
      release();
      tell(rejectReason(err)+' · 未提交',true);
      draw();
      return;
    }
    publish(records,next,g.direct,g.options,{revisionBefore:g.revision,start:[...g.samples[0]]});
    if(handoff&&queued===handoff)replayQueued(handoff);
  }
  function replayQueued(q){
    queued=null;
    if(q.view!==signature()||!ready()||(!q.ended&&!canvas.hasPointerCapture(q.id))){
      try{if(canvas.hasPointerCapture(q.id))canvas.releasePointerCapture(q.id);}catch{}
      tell('下一笔的视图或输入已改变 · 未建造',true);return;
    }
    beforeQueuedInput();
    begin(q.down,true);
    if(!stroke||stroke.id!==q.id){try{if(canvas.hasPointerCapture(q.id))canvas.releasePointerCapture(q.id);}catch{}return;}
    // These are the original trusted input events received under a real
    // captured owner, not dispatched synthetic events. A fast full second
    // press/release is legal even after native capture was implicitly lost.
    for(const e of q.events){if(stroke?.phase!=='drawing')break;sample(e,false,true);}
    if(stroke?.phase==='drawing'&&!canvas.hasPointerCapture(q.id))cancel();
  }
  function presentFinalStroke(g,finalPlan=null){
    // Do not append a release sample and silently publish unseen geometry.
    // Use the exact final validated full plan, display its real geometry now,
    // and hold that receipt for the single transaction on the next frame.
    if(frame)cancelAnimationFrame(frame);frame=0;
    try{
      if(!live(g))throw Error('STALE_CANDIDATE');
      const plan=finalPlan??strokePlan(g,'commit');
      const next=bakeParts(plan.newParts,{owner:'corner_stroke_preview',legacyManualUv:legacyUV()});
      if(next.totalChildren!==plan.newChildren){next.geometry.dispose();throw Error('STALE_CANDIDATE');}
      if(g.direct==='beam'){try{verifyBeamBearingAgainstGhost(plan,g.boardBake,next.geometry);}catch(err){next.geometry.dispose();throw err;}}
      marker.geometry.dispose();marker.geometry=next.geometry;marker.material=previewGood;marker.visible=true;
      g.plan=plan;g.previewStale=false;g.previewReason=null;
      g.presented=visibleStrokeReceipt(plan,marker.geometry);
      if(['floor','beam'].includes(g.direct)){markerOutline.box.setFromBufferAttribute(next.geometry.attributes.position);markerOutline.material.color.setHex(0x407d5c);markerOutline.visible=true;}
      g.phase='released';
      tell(g.direct==='beam'?'两端真实接触 · 确认横梁':plan.specs.length+' 段 · '+plan.newChildren+' 真实子件 · 确认建造');
      if(!draw())throw Error('FINAL_GHOST_NOT_DRAWN');
      frame=requestAnimationFrame(()=>{
        frame=0;
        if(stroke!==g)return;
        if(!live(g))return cancel('最后确认前源或视图已变 · 未建造');
        // The intervening animation frame presents the actual final ghost.
        // The following frame may consume only this unchanged receipt.
        if(!draw())return cancel('最后虚影未显示 · 未建造');
        frame=requestAnimationFrame(()=>{
          frame=0;
          if(stroke!==g)return;
          if(!live(g))return cancel('最后确认前源或视图已变 · 未建造');
          finish(g,plan);
        });
      });
    }catch(err){cancel(rejectReason(err)+' · 未提交');}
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
    const points=g?.direct==='beam'?g.plan?.points:g?.direct==='floor'?(g.corners??g.plan?.points):wall?.points;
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
  function sample(e,authorizedFallback=false,buffered=false){
    if(!enabled(e))return;
    e.stopImmediatePropagation();
    const g=stroke,up=e.type==='pointerup';
    if(!g||g.phase!=='drawing'||e.pointerId!==g.id)return;
    if(g.observing){
      if(up||!(e.buttons&1))cancel();
      return;
    }
    if(!e.isTrusted||!e.isPrimary||e.pointerType!==g.type||(!canvas.hasPointerCapture(g.id)&&!buffered&&!(authorizedFallback&&g.chord.eligible)))return cancel();
    if(!live(g))return cancel('构件或工作视图已变，拖绘取消');
    if(up?e.button!==0||e.buttons!==0:e.buttons!==1)return cancel('按键状态已变，拖绘取消');
    try{
      if(!up)for(const point of e.getCoalescedEvents?.()??[])if(!g.resumeTime||point.timeStamp>=g.resumeTime)append(g,point);
      append(g,e);
      g.cursor={clientX:e.clientX,clientY:e.clientY};
    }catch{return cancel('已离开工作区或路径过长，拖绘取消');}
    if(up){
      if((g.direct||g.ordinary)&&!mouseOnCanvas(e))return cancel('已松手在工具区 · 未建造');
      if(g.experimental&&g.adjust&&g.direct!=='twig')stage(g);
      else if(g.ordinary||g.direct==='beam')presentFinalStroke(g);
      else if(g.directRelease){
        try{
          const plan=strokePlan(g,'commit');
          if(directReleaseDecision(g.visibleEvidence,plan,marker.geometry,{visible:marker.visible,valid:marker.material===previewGood,stale:g.previewStale})==='commit'){
            g.presented=g.visibleEvidence.receipt;finish(g,plan);
          }else presentFinalStroke(g,plan);
        }catch(err){cancel(rejectReason(err)+' · 未提交');}
      }else finish(g);
    }
    else if(!frame)frame=requestAnimationFrame(preview);
  }
  on(window,'pointerdown',e=>{
    if(!stroke||!['drawing','released'].includes(stroke.phase))return;
    if(stroke.phase==='drawing'&&stroke.chord.eligible&&e.isTrusted&&e.pointerId===stroke.id&&e.button===2&&e.buttons===3)return;
    if(stroke.phase==='released'&&stroke.directRelease&&!queued&&e.isTrusted&&e.isPrimary&&e.button===0&&e.buttons===1&&enabled(e)&&ready()&&mouseOnCanvas(e)){
      e.preventDefault();e.stopImmediatePropagation();
      try{canvas.setPointerCapture(e.pointerId);if(!canvas.hasPointerCapture(e.pointerId))throw Error('CAPTURE');
        queued={id:e.pointerId,type:e.pointerType,down:e,view:signature(),events:[],ended:false};
      }catch{tell('下一笔没有获得输入所有权 · 请重拖',true);}
      return;
    }
    e.preventDefault();e.stopImmediatePropagation();
    cancel('多点操作，拖绘取消');
  },true);
  for(const type of ['pointermove','pointerup'])on(window,type,e=>{
    const q=queued;if(!q||q.ended||e.pointerId!==q.id)return;
    e.preventDefault();e.stopImmediatePropagation();
    if(!e.isTrusted||!e.isPrimary||e.pointerType!==q.type||!canvas.hasPointerCapture(q.id)||
       (type==='pointerup'?(e.button!==0||e.buttons!==0):e.buttons!==1)||q.events.length>=4096){discardQueued();return;}
    q.events.push(e);if(type==='pointerup')q.ended=true;
  },true);
  for(const type of ['pointercancel','lostpointercapture'])on(window,type,e=>{
    if(queued&&!queued.ended&&e.isTrusted&&queued.id===e.pointerId)discardQueued();
  },true);
  function chordEvent(kind,e){
    const g=stroke;
    if(!g?.chord.eligible)return 'ignore';
    const a=strokeChordStep(g.chord,{kind,trusted:!!e?.isTrusted,pointerId:e?.pointerId,buttons:e?.buttons,button:e?.button});
    g.chord=a.state;return a.action;
  }
  // Install after firstPerson's window capture listeners. Right-look owns
  // observation; the original trusted wall owner sees only resumed L motion.
  function installChordFallback(){
    on(window,'pointermove',e=>{
      if(stroke?.phase!=='drawing'||!stroke.chord.fallback)return;
      const action=chordEvent('move',e);
      if(action==='move')sample(e,true);
      else if(action==='cancel'&&stroke?.id===e.pointerId)cancel('原左键已释放或按键异常 · 未建造');
    },true);
    on(window,'pointerup',e=>{
      if(stroke?.phase!=='drawing'||!stroke.chord.fallback)return;
      const action=chordEvent('release',e);
      if(action==='commit')sample(e,true);
      else if(action==='cancel')cancel('释放顺序异常 · 未建造');
    },true);
    on(window,'pointercancel',e=>{
      if(stroke?.phase==='drawing'&&stroke.chord.fallback&&stroke.id===e.pointerId&&e.isTrusted)cancel();
    },true);
    on(window,'pointerout',e=>{
      if(stroke?.phase==='drawing'&&stroke.chord.fallback&&stroke.id===e.pointerId&&e.isTrusted&&!e.relatedTarget)cancel('已离开画面 · 未建造');
    },true);
  }
  on(canvas,'pointerdown',begin,true);
  on(canvas,'pointermove',sample,true);
  on(canvas,'pointerup',sample,true);
  for(const event of ['pointercancel','lostpointercapture']){
    on(canvas,event,e=>{
      if(stroke?.phase!=='drawing'||stroke.id!==e.pointerId)return;
      e.stopImmediatePropagation();
      // Right-over-left observation can drop capture in Chromium. Resume may
      // reacquire it only while the same trusted contact still holds left.
      if(stroke.chord.eligible){
        if(event==='lostpointercapture'&&chordEvent('lost',e)==='hold'&&live(stroke))return;
        return cancel();
      }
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
  return {cancel,renderControls,installChordFallback,observe(event){
    const g=stroke;
    if(!g)return;
    if(g.direct==='beam')return cancel('视角已变化 · 横梁未建造');
    if(g.phase==='drawing'){
      if(g.chord.eligible){
        if(event){
          const action=chordEvent('observe',event);
          if(action==='cancel')return cancel('按键状态异常 · 未建造');
          if(action==='pause')g.observing=true;
        }
      }else g.observing=true;
    }
    g.view=signature();
  },pan(cursor, defer=false){
    const g=stroke;
    if(!g)return false;
    if(g.direct==='beam'){cancel('视角已变化 · 横梁未建造');return true;}
    if(g.phase==='draft'||g.phase==='released'){g.view=signature();draw();return true;}
    if(g.observing&&g.chord.eligible){
      if(!cursor?.isTrusted||chordEvent('resume',cursor)!=='rebase')return cancel('原左键未持续按住 · 未建造');
      g.view=signature();
      try{
        if(!live(g)||!mouseOnCanvas(cursor))throw Error('OUTSIDE_CANVAS');
        g.offset=rebaseStrokeOffset(g.samples.at(-1),pointAt(g,cursor));
        g.resumeTime=cursor.timeStamp;g.cursor={clientX:cursor.clientX,clientY:cursor.clientY};g.observing=false;
        tell('已恢复原墙末端 · 继续拖绘');draw();return true;
      }catch{return cancel('观察后画笔离开工作区 · 未建造');}
    }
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
      code:p?.code??g?.previewReason??null,previewStale:!!g?.previewStale,captured:!!g&&canvas.hasPointerCapture(g.id),
      chord:g?.chord.eligible?{phase:g.chord.phase,fallback:g.chord.fallback,pointerId:g.id,offset:[...g.offset]}:null,
      presented:g?.presented?{hash:g.presented.planHash,ghostHash:g.presented.ghostHash,segments:g.presented.segments,children:g.presented.children,triangles:g.presented.triangles}:null,lastRelease};
  }};
}
