from joint import *
import base64,re
with sync_playwright() as pw:
 b=browser(pw)
 p,e=page(b,False)
 p.evaluate("""()=>{window.rec=[];let s=OscillatorNode.prototype.start, f=AudioParam.prototype.setValueAtTime;AudioParam.prototype.setValueAtTime=function(v,t){this._rootV=v;return f.call(this,v,t)};OscillatorNode.prototype.start=function(...args){let r=s.apply(this,args);rec.push([m.board.revision,m.board.get(m.selected).part.role,this.type,this.frequency._rootV,this.context.state]);return r}}""")
 district(p,17); p.click('#material-sound'); menu(p,False); stage(p)
 rows=p.evaluate('rec');print('actual seed17 commits',rows,flush=True)
 assert len(rows)==5 and [r[1] for r in rows]==['wood','tile','concrete','metal','glass'] and len({r[3] for r in rows})==5
 assert all(r[-1]=='running' for r in rows) and p.evaluate('m.getAppearanceFeedback().audioPlays')==5
 cur=snap(p,'actual-on')
 menu(p,True);p.click('#material-sound');menu(p,False)
 assert p.evaluate('m.getAppearanceFeedback().audioPlays')==5
 compare(cur,snap(p,'mode-return'))
 p.click('#undo')
 assert p.evaluate('m.getAppearanceFeedback().audioPlays')==5
 print('PASS real seed 17 five commits, mode switch exact geometry/pixels, undo silent',flush=True)
 assert not e,e
 b.close()
