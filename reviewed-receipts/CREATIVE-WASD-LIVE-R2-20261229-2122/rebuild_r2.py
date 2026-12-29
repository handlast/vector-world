from pathlib import Path
import re,json,base64,os,difflib,hashlib
root=Path(__file__).parent
old=(root.parent/'Vector-World-Corner-Live.html').read_text()
assert hashlib.sha256(old.encode()).hexdigest()=='1c35f3e16a463932c2cce5c9a4a0b26abdcbc21a7a26457e8c288f8bc154cb18'
m=re.search(r'<script type="importmap">(.*?)</script>',old,re.S);d=json.loads(m[1])
key='corner/tools/creative_corner/gesture.mjs';prefix='data:text/javascript;base64,'
a=base64.b64decode(d['imports'][key][len(prefix):]).decode()
helper='''// Pointer samples can describe small, valid changes of direction finer than
// the 5cm geometric segment contract. Remove only interior vertices adjacent
// to a short edge; never discard the actual start or release point. Select the
// least disruptive removal by point-to-segment distance. Raw and simplified
// topology are checked before this step and again after it, so tiny turns do
// not hide actual crossings, foldbacks or degenerate closed loops.
function collapseShortSegments(points) {
  const out=points.slice();
  for(let i=0;i<out.length-1;){
    if(Math.hypot(out[i+1][0]-out[i][0],out[i+1][1]-out[i][1])>=MIN_SEG_M-1e-9){i++;continue;}
    const choices=[i,i+1].filter(j=>j>0&&j<out.length-1);
    if(!choices.length)throw Error('SEGMENT_TOO_SHORT');
    const cost=j=>perpDist(out[j],out[j-1],out[j+1]);
    const drop=choices.reduce((best,j)=>cost(j)<cost(best)?j:best);
    out.splice(drop,1);
    // A removal can create a new short neighbour; recheck its predecessor.
    i=Math.max(0,drop-1);
  }
  return out;
}

'''
b=a.replace("const equal = (a, b)",helper+"const equal = (a, b)")
b=b.replace("  const points=simplifyDP(path,simplifyTolM);\n  checkTopology(points);\n  return points;","  const simplified=simplifyDP(path,simplifyTolM);\n  checkTopology(simplified);\n  const points=collapseShortSegments(simplified);\n  checkTopology(points);\n  return points;")
assert b!=a and 'collapseShortSegments(simplified)' in b
d['imports'][key]=prefix+base64.b64encode(b.encode()).decode()
strokeKey='corner/tools/creative_corner/stroke_input.mjs'
sa=base64.b64decode(d['imports'][strokeKey][len(prefix):]).decode()
sb=sa.replace('    clearPlacement();\n    g.plan=null;', '    // Keep the last rendered shape available as a red invalid preview when\n    // current samples temporarily cannot form legal geometry. Release still\n    // recomputes and validates the *current* samples rather than this shape.\n    g.plan=null;\n    g.previewStale=false;\n    g.previewReason=null;')
sb=sb.replace("    }catch(err){tell(rejectReason(err),true);}","    }catch(err){\n      g.previewReason=err.code??err.message;\n      g.previewStale=marker.visible;\n      if(marker.visible)marker.material=previewBad;\n      tell(rejectReason(err)+(g.previewStale?' · 红色为上次有效虚影，当前不能建造':''),true);\n    }")
sb=sb.replace("      code:p?.code??null,captured:", "      code:p?.code??g?.previewReason??null,previewStale:!!g?.previewStale,captured:")
assert sb!=sa and 'previewStale' in sb
d['imports'][strokeKey]=prefix+base64.b64encode(sb.encode()).decode()
new=old[:m.start(1)]+json.dumps(d,separators=(',',':'))+old[m.end(1):]
(root/'Vector-World-Corner-Live-R2.html').write_text(new)
def unpack(s):
 def sub(m):
  q,path=m.groups();target=os.path.relpath(path,'tools/creative_corner')
  if path=='web/vendor/three/build/three.module.min.js':target='three'
  elif not target.startswith('.'):target='./'+target
  return q+target+q
 return re.sub(r'(["\'])corner/([^"\']+)\1',sub,s)
changes=[('tools/creative_corner/gesture.mjs',unpack(a),unpack(b)),('tools/creative_corner/stroke_input.mjs',unpack(sa),unpack(sb))]
for path,a,b in changes:
 for kind,s in [('base',a),('candidate',b)]: (root/kind/path).write_text(s)
for rev,name in [(False,'forward.patch'),(True,'reverse.patch')]:
 patches=[]
 for path,a,b in changes:
  x,y=(b,a) if rev else (a,b)
  patches.append('diff --git a/'+path+' b/'+path+'\n'+''.join(difflib.unified_diff(x.splitlines(True),y.splitlines(True),'a/'+path,'b/'+path,n=3)))
 (root/name).write_text(''.join(patches))
print('R2',len(new.encode()),hashlib.sha256(new.encode()).hexdigest())
