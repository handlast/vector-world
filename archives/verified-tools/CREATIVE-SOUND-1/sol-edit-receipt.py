from pathlib import Path
from playwright.sync_api import sync_playwright
import json
root=Path(__file__).resolve().parent
exe=root.parent/'path/to/chromium'
with sync_playwright() as w:
 b=w.chromium.launch(executable_path=str(exe),headless=True,args=['--disable-background-networking'])
 p=b.new_page();p.goto((root/'standalone-probe.html').as_uri())
 p.evaluate("""async()=>{const A=await import('corner/tools/creative_corner/placement_sound.mjs');const {ManualPartTransactionPort}=await import('corner/research/vw_636/manualPartTransaction.mjs');
 window.board=new ManualPartTransactionPort('corner');
 window.s=A.createPlacementSound(board,document.querySelector('#mode'));document.querySelector('#init').onclick=e=>s.activate(e);
 window.starts=0;const start=OscillatorNode.prototype.start;OscillatorNode.prototype.start=function(...a){const v=start.apply(this,a);starts++;return v};
 window.results=[];document.querySelector('#go').onclick=()=>{
 const r=board.create({id:'corner/a',role:'wood',color:0x909090,origin:[0,0],widthM:1.8,height:1.8,depthM:.18,baseY:.18,yawRad:0},{expectedRevision:board.revision});s.afterPlacement(r,true);
 const move=board.move(r.id,{dxM:1,dzM:0,dyM:0},{expectedRevision:board.revision,expectedVersion:r.version});
 s.afterPlacement(move,true);results.push({createVersion:r.version,moveVersion:move.version,moveOp:move.op??null,moveReceiptEqualsCurrent:move===board.get(r.id),actualOrigin:move.part.origin,starts,feedback:s.feedback()});};}""")
 p.click('#init');p.wait_for_function("s.feedback().audioState==='running'")
 p.click('#go')
 result=p.evaluate('results');print(json.dumps(result))
 assert result[0]['starts']==2 and result[0]['moveReceiptEqualsCurrent'] and result[0]['moveVersion']==2
 b.close()
