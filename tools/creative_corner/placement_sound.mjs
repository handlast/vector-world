// Original CREATIVE-FEEDBACK-1 profiles. The board calls brick "tile".
// waveform, Hz from/to, duration (ms), gain, pitch and duration variation.
const profiles = new Map([
  ['wood',     ['triangle',165, 62,115,.16,.06,.08]],
  ['tile',     ['square',  340,120, 68,.11,.05,.07]],
  ['concrete', ['sine',    118, 38,135,.18,.04,.06]],
  ['metal',    ['sine',    880,510, 95,.10,.05,.05]],
  ['glass',    ['sine',   1480,1120,105,.09,.04,.05]],
  // Original short mineral tap: brighter initial transient, muted quick decay.
  ['stone',    ['triangle',465,94,82,.145,.04,.08]]
]);
function jitter(seed,salt) {
  let h=(Math.imul(seed^0x9e3779b9,0x85ebca6b)+Math.imul(salt^0xc2b2ae35,0x27d4eb2f))|0;
  h^=h>>>16;
  h=Math.imul(h,0x7feb352d)|0;
  h^=h>>>15;
  return (h>>>0)/0xffffffff*2-1;
}

// One bus for both modes. Unity through ±0.19, smooth knee, bounded even
// for coherent voices. An odd table size maps silence to exact zero.
export function createPlacementMixer(ctx) {
  const bus=ctx.createWaveShaper(), voices=new Set();
  bus.curve=Float32Array.from({length:2049},(_,i)=>{
    const x=i/1024-1;
    return Math.abs(x)<=.19 ? x : Math.sign(x)*(.19+.05*Math.tanh((Math.abs(x)-.19)/.05));
  });
  bus.connect(ctx.destination);
  function strike(role,seed) {
    const profile=profiles.get(role);
    const osc=ctx.createOscillator(), gain=ctx.createGain(), t=ctx.currentTime;
    function release(){
      voices.delete(release);
      osc.onended=null;
      try { osc.stop(); } catch {}
      osc.disconnect();
      gain.disconnect();
    }
    try {
      let duration=.12;
      if (profile) {
        const [wave,start,end,ms,peak,pitchVar,timeVar]=profile;
        const pitch=1+jitter(seed,17)*pitchVar;
        duration=Number((ms*(1+jitter(seed,31)*timeVar)).toFixed(2))/1000;
        osc.type=wave;
        osc.frequency.setValueAtTime(Number((start*pitch).toFixed(2)),t);
        osc.frequency.exponentialRampToValueAtTime(Number((end*pitch).toFixed(2)),t+duration);
        gain.gain.setValueAtTime(.0001,t);
        gain.gain.linearRampToValueAtTime(peak,t+.008);
        gain.gain.exponentialRampToValueAtTime(.0001,t+duration);
      } else {
        osc.type='triangle';
        osc.frequency.setValueAtTime(140,t);
        osc.frequency.exponentialRampToValueAtTime(42,t+.08);
        gain.gain.setValueAtTime(.001,t);
        gain.gain.linearRampToValueAtTime(.13,t+.007);
        gain.gain.exponentialRampToValueAtTime(.0001,t+.115);
      }
      if (voices.size>=16) voices.values().next().value();
      osc.connect(gain);
      gain.connect(bus);
      osc.onended=release;
      voices.add(release);
      osc.start(t);
      osc.stop(t+duration);
    } catch (error) {
      release();
      throw error;
    }
  }
  function silence(){ for (const release of voices) release(); }
  return {strike,silence,dispose(){silence();bus.disconnect();}};
}

export function createPlacementSound(board,button) {
  let ctx, mixer, pending, closed=false, muted=false, unavailable=false;
  let lastVersion=board.revision, plays=0,lastRole=null,armed=false;
  function display(failed=false) {
    if (closed) return;
    unavailable=failed;
    button.textContent=muted?'声音：关闭':failed?'声音不可用':'声音：开启';
    button.setAttribute('aria-pressed',String(muted));
  }
  function cancelResume() {
    clearTimeout(pending);
    pending=null;
  }
  function dispose() {
    cancelResume();
    const old=ctx;
    ctx=null;
    try { mixer?.dispose(); } catch {}
    mixer=null;
    if (old) {
      old.onstatechange=null;
      try { old.close().catch(()=>{}); } catch {}
    }
  }
  // Warm up from the actual interaction. No placement is ever saved for
  // resume, including when the browser never resolves its promise.
  function activate(event) {
    if (closed || muted || !event.isTrusted || pending!=null) return;
    armed=true;
    try {
      if (!ctx) {
        const C=window.AudioContext||window.webkitAudioContext;
        ctx=new C();
        mixer=createPlacementMixer(ctx);
        ctx.onstatechange=()=>{
          if (closed || !ctx) return;
          if (ctx.state!=='running') mixer.silence();
          display(ctx.state!=='running');
        };
      }
      if (ctx.state==='running') return display();
      if (ctx.state==='closed') return display(true);
      mixer.silence();
      display(true);
      const current=ctx;
      function finish(ok) {
        if (current!==ctx || closed || pending!==timer) return;
        cancelResume();
        if (!ok || ctx.state!=='running') dispose();
        display(!ctx);
      }
      const timer=pending=setTimeout(()=>finish(false),150);
      ctx.resume().then(()=>finish(true),()=>finish(false));
    } catch {
      dispose();
      display(true);
    }
  }
  function afterPlacement(receipt,material) {
    // addInstance returns the immutable ledger record, with version equal
    // to the new board revision. Undo never rewinds this sequence.
    if (closed || !receipt || receipt.version<=lastVersion ||
        receipt.version!==board.revision || !board.has(receipt.id) || board.get(receipt.id)!==receipt) return;
    lastVersion=receipt.version;
    if (muted || !armed || !ctx || ctx.state!=='running'||globalThis.document?.hidden) return;
    try {
      mixer.strike(material ? receipt.part.role : null,receipt.version);
      plays++;lastRole=material?receipt.part.role:'generic';
      display();
    } catch {
      dispose();
      display(true);
    }
  }
  function toggle(event) {
    if (closed) return;
    muted=!muted;
    if (muted) {armed=false;dispose();}
    display();
    if (!muted) activate(event);
  }
  function feedback() {
    return {audioPlays:plays,audioRole:lastRole,audioState:closed?'closed':muted?'muted':
      ctx?.state??(unavailable?'unavailable':'not-started')};
  }
  return {activate,afterPlacement,toggle,feedback,quiet(){armed=false;mixer?.silence();},close(){closed=true;armed=false;dispose();}};
}
