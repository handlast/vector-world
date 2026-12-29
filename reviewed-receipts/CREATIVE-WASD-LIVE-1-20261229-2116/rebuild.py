from pathlib import Path
import re,json,base64,os,difflib,hashlib
root=Path(__file__).parent
old=(root/'Vector-World-Corner-WASD.html').read_text()
assert hashlib.sha256(old.encode()).hexdigest()=='f60cdb2516cbeb8dd5924481fdc41c7d23cebb33d297eb05bfcded9c607f266a'
m=re.search(r'<script type="importmap">(.*?)</script>',old,re.S)
imports=json.loads(m[1])['imports'];patches=[]
def transform(name,fn):
 k='corner/tools/creative_corner/'+name
 data=imports[k]; prefix='data:text/javascript;base64,'
 a=base64.b64decode(data[len(prefix):]).decode()
 # Reconstruct canonical import specifiers of app modules from the known packer.
 def unpack(s):
  def sub(m):
   q,path=m.groups()
   if path=='web/vendor/three/build/three.module.min.js': target='three'
   else:
    target=os.path.relpath(path,'tools/creative_corner')
    if not target.startswith('.'):target='./'+target
   return q+target+q
  return re.sub(r'(["\'])corner/([^"\']+)\1',sub,s)
 b=fn(a);assert b!=a,name
 imports[k]=prefix+base64.b64encode(b.encode()).decode()
 path='tools/creative_corner/'+name
 for kind,src in [('base',unpack(a)),('candidate',unpack(b))]:
  out=root/kind/path;out.parent.mkdir(parents=True,exist_ok=True);out.write_text(src)
 patches.append((path,unpack(a),unpack(b)))
def camera(s):
 return s.replace('CAMERA_SPEED_MPS = 4','CAMERA_SPEED_MPS = 8').replace('requestFrame=fn=>requestAnimationFrame(fn)', 'pointerNavigation=()=>false,onPan=()=>{},\n  requestFrame=fn=>requestAnimationFrame(fn)').replace('const held=new Set(),pointers=new Set();','const held=new Set(),pointers=new Map();').replace('return !closed&&!doc.hidden&&!pointers.size&&controls.enabled&&canNavigate()&&','const shared=pointers.size===1&&pointerNavigation(pointers.values().next().value);\n    return !closed&&!doc.hidden&&(!pointers.size||shared)&&(controls.enabled||shared)&&canNavigate()&&').replace('controls.update();','controls.update();\n      onPan();').replace("on(win,'pointerdown',e=>{clear();pointers.add(e.pointerId);},true);","on(win,'pointerdown',e=>{pointers.set(e.pointerId,e);if(pointers.size!==1||!pointerNavigation(e))clear();},true);")
def stroke(s):
 return s.replace('head:board.historyHead,revision:board.revision,controlsEnabled:controls.enabled,','head:board.historyHead,revision:board.revision,controlsEnabled:controls.enabled,\n      cursor:{clientX:e.clientX,clientY:e.clientY},').replace("if(!mouseOnCanvas(e))throw Error('OUTSIDE_CANVAS');","const r=canvas.getBoundingClientRect();\n    if(e.clientX<r.left||e.clientX>=r.right||e.clientY<r.top||e.clientY>=r.bottom)throw Error('OUTSIDE_CANVAS');").replace('if(last[0]!==p.x||last[1]!==p.z)g.samples.push([p.x,p.z]);','if(Math.hypot(last[0]-p.x,last[1]-p.z)>1e-5)g.samples.push([p.x,p.z]);').replace('      append(g,e);','      append(g,e);\n      g.cursor={clientX:e.clientX,clientY:e.clientY};').replace('return {cancel,read(){','return {cancel,pan(){\n    const g=stroke;\n    if(!g)return false;\n    // Only the authorized keyboard-camera translation may refresh this view\n    // signature. The held screen cursor is reprojected onto its original plane.\n    g.view=signature();\n    if(!live(g)){cancel();return true;}\n    try{append(g,g.cursor);}catch{cancel(\'镜头移动使画笔离开工作区，拖绘取消\');return true;}\n    if(frame)cancelAnimationFrame(frame);\n    preview();\n    return true;\n  },read(){')
def app(s):
 return s.replace("function viewChanged(){if(placing&&!cameraMode){refreshPlacement();}draw();}","function viewChanged(){if(stroke.read().active)return;if(placing&&!cameraMode){refreshPlacement();}draw();}").replace("canNavigate:()=>!closed&&!pointer&&!resizing", "pointerNavigation:e=>e.pointerType==='mouse'&&e.target===canvas&&\n    (e.button===0||e.button===2)&&!resizing&&!move.enabled&&!rotationOpen,\n  onPan:()=>{pointer=null;stroke.pan();},\n  canNavigate:()=>!closed&&!resizing").replace("!stroke.read().active&&!adoptedSuggestion", "!adoptedSuggestion").replace("WASD 移动视角 · 选择构件开始建造","WASD 移动视角（可同时拖绘） · 选择构件开始建造").replace("按住拖出墙线 · 选原木画竖栏 · 松开建造 · Esc 取消","按住拖出墙线 · WASD 同时移动视角 · 松开建造 · Esc 取消").replace("    cancel();\n    selected=last.id;\n    refresh(null,next);","    // Release already ended the captured stroke; keep the draw tool armed\n    // so the next press can begin an independent stroke without another click.\n    selected=last.id;\n    refresh(null,next);").replace("tell('已建造 '+records.length+' 段 · 一次撤销整笔');","tell('已建造 '+records.length+' 段 · 可继续连绘 · 一次撤销整笔');")
transform('camera_keyboard.mjs',camera);transform('stroke_input.mjs',stroke);transform('app.mjs',app)
new=old[:m.start(1)]+json.dumps({'imports':imports},ensure_ascii=False,separators=(',',':'))+old[m.end(1):]
prev='WASD 移动视角 · 鼠标拖动旋转'
nxt='WASD 移动视角（8米/秒，可同时拖绘） · 鼠标拖动旋转'
assert prev in new
new=new.replace(prev,nxt)
# Header hint is one line, surrounded by ordinary HTML. Locate exact line number in
# source by subtracting the generated LICENSE comment block and using known 137.
a=next(line for line in old.splitlines() if prev in line)
b=a.replace(prev,nxt)
def diff(reverse=False):
 parts=[]
 for path,a,b in patches:
  if reverse:a,b=b,a
  parts.append('diff --git a/'+path+' b/'+path+'\n'+''.join(difflib.unified_diff(a.splitlines(True),b.splitlines(True),'a/'+path,'b/'+path,n=3)))
 path='tools/creative_corner/index.html'
 x,y=(b_hint,a_hint) if reverse else (a_hint,b_hint)
 lines=old.splitlines();i=lines.index(a_hint);ctx='\n'.join(' '+ln for ln in lines[i-3:i]);after='\n'.join(' '+ln for ln in lines[i+1:i+4]);parts.append('diff --git a/'+path+' b/'+path+'\n--- a/'+path+'\n+++ b/'+path+'\n@@ -134,7 +134,7 @@\n'+ctx+'\n-'+x+'\n+'+y+'\n'+after+'\n')
 return ''.join(parts)
a_hint,b_hint=a,b
(root/'forward.patch').write_text(diff())
(root/'reverse.patch').write_text(diff(True))
(root/'Vector-World-Corner-Live.html').write_text(new)
print(len(new.encode()),hashlib.sha256(new.encode()).hexdigest(),len(imports))
