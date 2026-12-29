# Independent evidence reproduction: set VW_CANDIDATE_CHECKOUT, VW_THREE_HOOK,
# VW_CHROME, VW_CANDIDATE_HTML as applicable. Environment paths normalized.
R="${VW_CANDIDATE_CHECKOUT:?set VW_CANDIDATE_CHECKOUT}"; VW_CHECKOUT="$R" node --import "$VW_THREE_HOOK" --input-type=module - "$R" <<'JS'
const root=process.argv[2];
const {ManualPartTransactionPort:P}=await import(root+'/research/vw_636/manualPartTransaction.mjs');
const {restoreMaterialAnchorBatch:r}=await import(root+'/tools/creative_corner/material_anchor.mjs');
const {bakeCreativeParts:b}=await import(root+'/tools/creative_corner/creative_material_consumer.mjs');
const spec={id:'sol/a',role:'wood',color:0x888888,origin:[0,0],widthM:2,height:1.6,depthM:.12,construction:'solid'};
const p=new P('sol'); let after, error;
try{r(p,[spec,{...spec,id:'sol/b',construction:'unknownRecipe'}],{expectedRevision:p.revision});after={rev:p.revision,records:p.list().length};b(p.list().map(x=>x.part));}catch(e){error=e.message}
let observedRollback;
const m=new P('sol');const earlier=m.create({...spec,id:'sol/older'});const rootHead=m.historyHead,initialRev=m.revision;
const proxy={copy:m.copy.bind(m),get:m.get.bind(m),has:m.has.bind(m),get revision(){return m.revision},get historyHead(){return m.historyHead},create(s,opt){if(s.id.endsWith('/b'))throw Error('injected_second_write');return m.create(s,opt)},undo:m.undo.bind(m),isRetired:m.isRetired.bind(m)};
try {r(proxy,[spec,{...spec,id:'sol/b'}]);}catch(e){observedRollback={error:e.message,initialRev,revision:m.revision,headRestored:rootHead===m.historyHead,earlierRestored:m.get('sol/older')===earlier,records:m.list().length,idRetired:m.isRetired('sol/a')}}
console.log(JSON.stringify({after,error,observedRollback},null,2))
JS
