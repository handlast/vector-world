from joint import *
import sys
mode=sys.argv[1]
with sync_playwright() as pw:
 b=browser(pw);p,err=page(b,mode=='old')
 print(b.version,mode)
 p.evaluate("""()=>{
 window.events=[];window.pcm=[];window.trusted=[];
 document.addEventListener('pointerup',e=>{if(e.target.tagName==='CANVAS')trusted.push([e.isTrusted,e.pointerType])},true)
 const connect=AudioNode.prototype.connect;
 AudioNode.prototype.connect=function(to,...rest){
 if(to===this.context.destination){
 const c=this.context, tap=c.createScriptProcessor(1024,1,1);
 window.tap=tap;tap.onaudioprocess=e=>{let a=e.inputBuffer.getChannelData(0),peak=Math.max(...a.map(Math.abs));if(peak>0)pcm.push([events.length,peak,a.filter(x=>x!==0).length])};
 connect.call(this,tap);connect.call(tap,to);
 }
 return connect.call(this,to,...rest)
 };
 let set=AudioParam.prototype.setValueAtTime,exp=AudioParam.prototype.exponentialRampToValueAtTime;
 AudioParam.prototype.setValueAtTime=function(v,t){this.v=v;return set.call(this,v,t)};
 AudioParam.prototype.exponentialRampToValueAtTime=function(v,t){this.end=v;return exp.call(this,v,t)};
 const start=OscillatorNode.prototype.start;
 OscillatorNode.prototype.start=function(...args){let result=start.apply(this,args);window.ctx=this.context;
 events.push([m.board.revision,m.board.get(m.selected).part.role,this.type,this.frequency.v,this.frequency.end,ctx.state]);return result}
 }""")
 if mode=='on':
  menu(p);p.click('#material-sound');menu(p,False)
 stage(p)
 p.wait_for_timeout(450)
 data=p.evaluate('({events,pcm,trusted,feedback:m.getAppearanceFeedback()})')
 print(data)
 (OUT/(mode+'-trace.json')).write_text(json.dumps(data))
 assert len(data['events'])==5 and all(t==[True,'mouse'] for t in data['trusted'])
 assert data['feedback']['audioPlays']==5 and all(x[-1]=='running' for x in data['events'])
 assert [x[1] for x in data['events']]==[c[0] for c in cases]
 if mode=='on':
  assert [x[2] for x in data['events']]==['triangle','square','sine','sine','sine']
  assert all(abs(x[3]/hz-1)<.061 for x,hz in zip(data['events'],[165,340,118,880,1480]))
 else:assert all(x[2:5]==['triangle',140,42] for x in data['events'])
 k=snap(p,mode)
 if mode!='old':assert json.loads((OUT/'old.json').read_text())==k
 assert set(x[0] for x in data['pcm'] if 0<x[1]<=.25)==set(range(1,6)) and max(x[1] for x in data['pcm'])<=.25
 assert not err,err
 print('PASS',mode,'offline',err)
 b.close()
