// A read-only display of a committed server snapshot. Never infer damage or a
// skill from inputs, a director event for another actor, or elapsed client time.
const count = x => Number.isSafeInteger(x) && x >= 0;
const key = x => typeof x === "string" && x.trim().length > 0;
const amount = x => typeof x === "number" && Number.isFinite(x) && x >= 0;
const tiers = new Map(Object.entries({light:"轻击", heavy:"重击", guarded:"被格挡", guard_break:"破防", crit:"暴击", kill:"击倒"}));
export function createObserver(){
  let conn, round, scene, tick, actor, high, last;
  function clear(){ actor=null; high=null; last=null; }
  function reset(){ conn=round=scene=tick=null; clear(); }
  reset();
  return {reset, frame(s,id){
    const e=s?.combat_session;
    if(!e || !count(e.conn) || e.conn===0 || !count(e.round) || e.round===0 || !key(s.scene_id) || !count(s.tick)) {clear();return null;}
    if(conn!==null && e.conn!==conn) return null; // new socket explicitly resets
    if(round!==null && (e.round<round || (e.round===round && (scene!==s.scene_id || s.tick<tick)))) return null;
    if(round!==e.round){clear(); conn=e.conn;round=e.round;scene=s.scene_id;}
    tick=s.tick;
    const rows=Array.isArray(s.actors) && key(id) ? s.actors.filter(a=>a?.id===id && a.player_controlled===true) : [];
    if(rows.length!==1){clear();return null;}
    const a=rows[0],h=a.fps_hit,c=a.fps_contact;
    const n=h===null ? 0 : count(h?.seq) && h.seq>0 ? h.seq : null;
    if(actor!==id){clear();actor=id;high=n;}
    if(n!==null && (high===null || n>high)){
      const fresh=high!==null; high=n;
      if(fresh && c && c.seq===n && c.tier===h.tier && tiers.has(c.tier) && c.source===id && key(c.target) && c.target!==id)
        last={seq:n,source:id,target:c.target,tier:c.tier};
      else last=null;
    }
    const charge=a.slash_charge, wind=a.skill_windup, chant=s.director?.chant;
    const phases=[];
    if(key(charge?.skill) && amount(charge.progress) && charge.progress<=1) phases.push("蓄力 "+charge.skill);
    if(key(a.pair_windup?.skill) && amount(a.pair_windup.remaining) && a.pair_windup.remaining>0) phases.push("前摇 "+a.pair_windup.skill);
    if(key(wind?.skill) && key(wind.id) && amount(wind.remaining) && wind.remaining>0) phases.push("前摇 "+wind.skill);
    if(chant?.caster_id===id && key(chant.skill) && chant.id!=null && chant.released===false) phases.push("吟唱 "+chant.skill);
    const cooldowns=[];
    for(const table of [a.gojo_technique?.cooldowns,a.pair?.cooldowns]){
      if(!table || typeof table!=="object" || Array.isArray(table))continue;
      for(const [k,v] of Object.entries(table)) if(key(k) && amount(v))cooldowns.push([k,v]);
    }
    return {hit:last,phases,cooldowns};
  }};
}
export function mountCombatReadout(doc){
  const obs=createObserver(),out=doc.createElement("output");
  out.style.cssText="position:fixed;left:1em;bottom:5em;max-width:80vw;color:white;background:#10141ddd;padding:4px 7px;z-index:20;font:13px sans-serif;pointer-events:none";
  out.hidden=true;doc.body.append(out);
  return {reset(){obs.reset();out.hidden=true;out.textContent="";},frame(s,id){
    const v=obs.frame(s,id);
    out.hidden=!v;
    if(!v)return;
    const hit=v.hit ? tiers.get(v.hit.tier)+" → "+v.hit.target+" (#"+v.hit.seq+")" : "无记录";
    const line="上次确认接触："+hit+" ｜ 动作："+(v.phases.join(" / ")||"未报告")+" ｜ 已报告冷却："+(v.cooldowns.map(([k,t])=>k+" "+t.toFixed(1)+"s").join(" / ")||"未知");
    if(out.textContent!==line)out.textContent=line;
  }};
}
