from pathlib import Path
import re,json
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parent
src=root.parent/'creative-sound-joint-1'
exe=root.parent/'path/to/chromium'
html=(src/'out/Vector-World-Corner.html').read_text()
imports=re.search('<script type="importmap">.*?</script>',html,re.S)[0]
(root/'standalone-probe.html').write_text('<meta charset=utf-8>'+imports+'<button id=init>init</button><button id=go style="width:100px;height:100px">go</button><button id=mode>mute</button>')
with sync_playwright() as w:
 b=w.chromium.launch(executable_path=str(exe),headless=True,args=['--disable-background-networking'])
 p=b.new_page(viewport={'width':420,'height':300},has_touch=True)
 p.goto((root/'standalone-probe.html').as_uri())
 p.evaluate("""async()=>{const A=await import('corner/tools/creative_corner/placement_sound.mjs');const B=await import('corner/research/vw_636/manualPartTransaction.mjs');
 window.A=A;window.board=new B.ManualPartTransactionPort('corner');window.events=[];window.starts=[];window.oscs=[];window.contexts=[];window.Native=AudioContext;
 window.AudioContext=class extends Native{constructor(...args){super(...args);contexts.push(this);window.ctx=this;}};
 const start=OscillatorNode.prototype.start;OscillatorNode.prototype.start=function(...a){let x=start.apply(this,a);starts.push([performance.now(),this.context.state,board.revision]);oscs.push(this);return x};
 window.s=A.createPlacementSound(board,document.querySelector('#mode'));document.querySelector('#init').onclick=e=>s.activate(e);
 document.querySelector('#go').onclick=e=>{
  const idx=board.revision+1;
  const rec=board.create({id:'corner/rapid'+idx,role:'tile',color:0xdc6041,origin:[0,0],widthM:1.8,height:1.8,depthM:.18,baseY:.18,yawRad:0},{expectedRevision:board.revision});
  events.push([performance.now(),e.pointerType,e.isTrusted,rec.id,rec.version]);s.afterPlacement(rec,true);s.afterPlacement(rec,true);
 };
 document.querySelector('#mode').onclick=e=>s.toggle(e);
 }""")
 p.click('#init');p.wait_for_function('ctx.state==="running"')
 p.locator('#go').tap();p.locator('#go').click()
 z=p.evaluate('({events,starts,feedback:s.feedback(),actualBoard:board.list().map(x=>[x.id,x.version])})')
 print('actual board, trusted rapid two receipts, each replayed',json.dumps(z))
 assert len(z['events'])==2 and z['events'][1][0]-z['events'][0][0]<350 and len(z['starts'])==2 and z['feedback']['audioPlays']==2 and all(x[2] for x in z['events'])
 # User mode toggle while active sounds: close real context and release all scheduled voices.
 p.click('#mode');p.wait_for_function('contexts.every(c=>c.state==="closed")')
 z=p.evaluate('({feedback:s.feedback(),starts:starts.length,ctxs:contexts.map(c=>c.state),released:oscs.every(o=>o.onended===null)})')
 print('real context released on mute',json.dumps(z));assert z['feedback']['audioState']=='muted' and z['released'] and z['starts']==2
 p.click('#mode');p.wait_for_function('ctx.state==="running"')
 p.click('#go');p.evaluate('s.close();s.close()');p.wait_for_function('contexts.every(c=>c.state==="closed")');p.click('#init')
 z=p.evaluate('({feedback:s.feedback(),starts:starts.length,ctxs:contexts.map(c=>c.state),released:oscs.every(o=>o.onended===null)})')
 print('real context close no revive',json.dumps(z));assert z['feedback']['audioState']=='closed' and z['starts']==3 and z['released'] and len(z['ctxs'])==2
 # Independent numerical PCM mixing test, actual packed module.
 rows=p.evaluate("""async()=>{const out=[];for(const [label,n,role,seed,silent] of [['single',1,'tile',21,false],['32',32,'concrete',21,false],['32silent',32,'wood',21,true]]){let c=new OfflineAudioContext(1,14000,48000),m=A.createPlacementMixer(c);for(let i=0;i<n;i++)m.strike(role,seed);if(silent)m.silence();const a=(await c.startRendering()).getChannelData(0);out.push({label,peak:a.reduce((m,x)=>Math.max(m,Math.abs(x)),0),tail:a.slice(8000).reduce((m,x)=>Math.max(m,Math.abs(x)),0),finite:a.every(Number.isFinite)});m.dispose()}return out;}""")
 print('real offline mix',json.dumps(rows));assert all(x['finite'] and x['tail']==0 and x['peak']<=.25 for x in rows) and rows[1]['peak']>.23 and rows[2]['peak']==0
 b.close()
