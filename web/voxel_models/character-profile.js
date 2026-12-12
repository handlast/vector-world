export function applyCharacterProfile(T, source, {kind,height,clearance=0,chains=[],targetHeads=null,heightExclusions=[]}){
  if(!['humanoid','creature'].includes(kind) || !(Number.isFinite(height)&&height>0) ||
    !(Number.isFinite(clearance)&&clearance>=0)) throw Error('Invalid character profile');
  if(!Array.isArray(chains)|| (kind==='creature' && !chains.length)) throw Error('Creature joint chains must be declared');
  const standard=kind==='humanoid'?['L','R'].flatMap(side=>[
    ['Hips','Thigh_'+side,'Shin_'+side,'Foot_'+side],
    ['Torso','UpperArm_'+side,'Forearm_'+side,'Hand_'+side]
  ]):[];
  for(const chain of [...standard,...chains]){
    if(!Array.isArray(chain)||chain.length<2) throw Error('Invalid joint chain');
    for(let i=0;i<chain.length;i++){
      const p=source.getObjectByName(chain[i]);
      if(!p || (i>0 && p.parent?.name!==chain[i-1])) throw Error('Invalid joint edge: '+chain.slice(Math.max(0,i-1),i+1).join(' > '));
    }
  }
  if(!Array.isArray(heightExclusions)||!heightExclusions.every(n=>source.getObjectByName(n)))
    throw Error('Invalid height exclusion');
  source.updateMatrixWorld(true);
  const bb=new T.Box3(), excluded=new Set(heightExclusions);
  function bounds(node){
    if(excluded.has(node.name))return;
    if(node.isMesh)bb.union(new T.Box3().setFromObject(node,true));
    for(const child of node.children)bounds(child);
  }
  bounds(source);
  const span=bb.max.y-bb.min.y;
  if(!Number.isFinite(span)||span<=0) throw Error('Invalid model bounds');
  let heads=null;
  if(kind==='humanoid'){
    const head=source.getObjectByName('Head');
    if(!head)throw Error('Humanoid head not found');
    const hb=new T.Box3().setFromObject(head,true);heads=span/(hb.max.y-hb.min.y);
    const audition=targetHeads!==null;
    if(audition && (!Number.isFinite(targetHeads)||targetHeads<3.5||targetHeads>7.5))
      throw Error('Invalid head-count target');
    if(!Number.isFinite(heads)||heads<3.5||
      (audition?Math.abs(heads-targetHeads)>.15:heads>5.5))
      throw Error('Humanoid head-count rule: '+heads);
  }
  const s=height/span, group=new T.Group();group.name=source.name+'_Profile';
  // The offset and uniform scale are on a named child joint so the skeletal
  // conversion preserves the true bind-time axes and pivot positions.
  const stature=new T.Group();stature.name='Stature';
  stature.scale.setScalar(s);stature.position.y=clearance-s*bb.min.y;
  group.add(stature);stature.add(source);
  group.userData.characterProfile={kind,height,clearance,heads,heightExclusions};return group;
}
