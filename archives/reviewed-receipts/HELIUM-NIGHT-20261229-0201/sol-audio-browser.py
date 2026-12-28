from pathlib import Path
import json
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parent
src=root.parent/'helium-night-20261229-receipts/lane3/tools/creative_corner/creative_audio_motion_slice.mjs'
exe=root.parent/'path/to/chromium'
(root/'audio-probe.html').write_text('<html><button id="start">prepare audio</button></html>')
with sync_playwright() as w:
 b=w.chromium.launch(executable_path=str(exe),headless=True,args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
 p=b.new_page();p.goto((root/'audio-probe.html').as_uri())
 p.evaluate("""async source=>{window.A=await import(URL.createObjectURL(new Blob([source],{type:'text/javascript'})));
 document.querySelector('#start').onclick=async()=>{window.ctx=new AudioContext();await ctx.resume();window.live=true};}""",src.read_text())
 p.click('#start');p.wait_for_function('window.live')
 print('browser',b.version)
 # Suspend a real context, then pass it into the new dispatcher exactly through its public factory.
 out=p.evaluate("""async()=>{await ctx.suspend();let d=A.createAudioFeedbackDispatcher({audioContextFactory:()=>ctx});let unlocked=d.unlockByGesture();
 const t={id:'genuine-committed-one',material:'wood',kind:'commitPlacement',committed:true,source:'click',timestampMs:1000};
 const one=d.onTransaction(t),again=d.onTransaction(t);
 const report={actualContextState:ctx.state,nominal:unlocked,one,again,stats:d.getStats(),currentTime:ctx.currentTime};await ctx.close();return report;}""")
 assert out['actualContextState']=='suspended' and out['nominal']=='running' and out['one']['fired'] and out['again']['fired'] and out['stats']['playedCount']==2,out
 print('real context suspended falsely running and same commit twice',json.dumps(out,ensure_ascii=False))
 # Real synthesis via software OfflineAudioContext. New dispatcher produces actual oscillator
 # and gain output; no speaker, no music, no external sound files.
 data=p.evaluate("""async()=>{const rows=[];
 const hex=a=>Array.from(a).map(x=>x.toString(16).padStart(2,'0')).join('');
 for(const material of ['wood','brick','concrete','metal','glass']){let c=new OfflineAudioContext(1,12000,48000);let d=A.createAudioFeedbackDispatcher({audioContextFactory:()=>c});d.unlockByGesture();
 const status=d.onTransaction({material,kind:'commitPlacement',committed:true,source:'click',timestampMs:1000,seed:19});
 let buffer=await c.startRendering(),a=buffer.getChannelData(0),nonzero=a.map(x=>Math.abs(x)>1e-4?1:0).reduce((x,y)=>x+y,0);
 rows.push({material,sha:hex(new Uint8Array(await crypto.subtle.digest('SHA-256',a.buffer))),peak:a.reduce((m,x)=>Math.max(m,Math.abs(x)),0),nonzero,stat:status.record});}
 return rows;}""")
 assert len(set(x['sha'] for x in data))==5 and all(x['nonzero']>0 and x['peak']<=.25 for x in data)
 print('real browser offline PCM',json.dumps(data,ensure_ascii=False))
 # Combined gain is not bounded by per-event peak ceiling.
 mix=p.evaluate("""async()=>{let c=new OfflineAudioContext(1,12000,48000),d=A.createAudioFeedbackDispatcher({audioContextFactory:()=>c});d.unlockByGesture();const t={material:'concrete',kind:'commitPlacement',committed:true,source:'click',timestampMs:1000,seed:1};let stats=d.onBatchCommit(Array(4).fill(t),1000);let a=(await c.startRendering()).getChannelData(0);return{peak:a.reduce((m,x)=>Math.max(m,Math.abs(x)),0),scheduled:stats.scheduled,stats:d.getStats()}}""")
 print('batch total peak exceeds individual ceiling',json.dumps(mix));assert mix['peak']>.25
 b.close()
