// DomainManager snapshots describe the world, not whether a player actually saw it.
// Old development replays predate "type"; only their two known fields get a fallback.
const legacyType = Object.freeze({unlimited_void:"closed_barrier", malevolent_shrine:"open_barrier"});
export function barrierType(domain) { return domain?.type ?? legacyType[domain?.id]; }
export function presentationKind(domain) {
  const type=barrierType(domain);
  if(type==="closed_barrier") return domain.id==="unlimited_void" ? "void" : "shell";
  return type==="open_barrier" && domain.id==="malevolent_shrine" ? "shrine" : null;
}
export function instanceKey(d) { return d.owner+":"+d.id+":"+(d.opened_at??0); }
export function domainName(d) { return d?.display_name || d?.id || ""; }
export function clashPair(items) {
  let active=(Array.isArray(items)?items:[]).filter(d=>d?.clashing===true && d.remaining>0);
  const assigned=active.filter(d=>d.side==="A" || d.side==="B");
  if(assigned.length){
    if(assigned.length!==2 || assigned[0].side===assigned[1].side)return [];
    active=assigned;
  }
  if(active.length!==2 || active[0].owner===active[1].owner)return [];
  // Server-reported participant identity; closed opponent is on the left in
  // the existing red/cyan clash artwork, regardless of who opened first.
  const left=active.find(d=>barrierType(d)==="closed_barrier") ?? active.find(d=>d.side==="A") ?? active[0];
  return [left,active.find(d=>d!==left)];
}
