// Blueprint presets use the shared editable canonical vector-part constructor.
// These are initial values, not restrictions on material, shape dimensions or orientation.
export const catalog = Object.freeze([
  {id:'wall',label:'墙板',buttonId:'add',widthM:1.8,height:1.8,depthM:.18,role:'tile',path:'M3 4h18v16H3zM3 12h18M12 4v8M8 12v8'},
  {id:'slab',label:'地/顶板',buttonId:'add-slab',widthM:2.4,height:.18,depthM:2.4,role:'concrete',path:'m2 11 10-6 10 6-10 6zM2 11v4l10 6 10-6v-4M12 17v4'},
  {id:'post',label:'立柱',buttonId:'add-post',widthM:.28,height:2.4,depthM:.28,role:'wood',path:'m8 5 4-2 4 2-4 2zM8 5v14l4 2 4-2V5M12 7v14'},
  {id:'beam',label:'横梁',buttonId:'add-beam',widthM:2.4,height:.3,depthM:.3,role:'wood',path:'m2 10 16-4 4 4-16 4zM2 10v5l4 4 16-4v-5M6 14v5'},
  {id:'glass',label:'玻璃板',buttonId:'add-glass',widthM:1.8,height:1.6,depthM:.04,role:'glass',path:'m4 5 13-2v16l-13 2zM17 3l3 2v16l-3-2M7 13l7-7m-7 11 7-7'},
  {id:'raw-log',label:'木桩',buttonId:'add-raw-log',widthM:.38,height:1.65,depthM:.34,role:'wood',path:'M4 7c0-4 16-4 16 0v10c0 4-16 4-16 0zM4 7c0 4 16 4 16 0M8 13v4m8-5v3M9 7c0-2 6-2 6 0s-6 2-6 0z'},
  {id:'twig-row',label:'枝栏',buttonId:'draw-twig-row',widthM:.12,height:.90,depthM:.12,role:'wood',path:'M5 20 6 6m0 6-3-3m8 11 1-17m0 7 3-4m3 14 1-12m0 5 3-3'},
  {id:'wood-table',label:'小木桌',buttonId:'add-wood-table',widthM:1.10,height:.72,depthM:.68,role:'wood',path:'M3 7h18v4H3zM5 11v9m14-9v9M8 11v6m8-6v6'},
  {id:'wood-stool',label:'矮木凳',buttonId:'add-wood-stool',widthM:.42,height:.16,depthM:.36,role:'wood',path:'M5 9l9-4 5 4-9 4zM5 9v3l5 4 9-4V9M6 13v6m4-3v6m8-9v5'},
  {id:'desk-book',label:'小书',buttonId:'add-desk-book',widthM:.22,height:.04,depthM:.16,role:'wood',path:'M4 7 16 4 20 15 8 20zM4 7v3L8 23l12-4v-4M8 8l7-2 2 6-7 2z'},
].map(Object.freeze));
export function mountCatalog(root, onSelect, on, woodToolsRoot=root) {
  for (const item of catalog) {
    const button=document.createElement('button');
    button.id=item.buttonId;button.dataset.toolId=item.id;button.className='tool blueprint';
    button.setAttribute('aria-pressed','false');
    button.title=(item.id==='twig-row'?'拖绘':'放置')+item.label;button.setAttribute('aria-label',button.title);
    button.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+item.path+'"/></svg><span>'+item.label+'</span>';
    on(button,'click',()=>onSelect(item));
    (item.id==='raw-log'||item.id==='twig-row'||item.id==='wood-table'||item.id==='wood-stool'||item.id==='desk-book'?woodToolsRoot:root).append(button);
  }
}
