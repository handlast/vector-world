import {readFileSync,writeFileSync} from 'node:fs';
import {dirname,join} from 'node:path';
import {SourceTextModule} from 'node:vm';
const read=f=>readFileSync(f,'utf8'), imports={};
const dir='tools/creative_corner/', entry=dir+'app.mjs';
function include(path) {
  const name='corner/'+path;
  if (imports[name]) return name;
  let s=read(path);
  for(const {specifier} of new SourceTextModule(s).moduleRequests) {
    const absolute=specifier==='three'?'web/vendor/three/build/three.module.min.js':join(dirname(path),specifier);
    const full=include(absolute);
    for (const q of ['"',"'"]) s=s.replaceAll(q+specifier+q,q+full+q);
  }
  for (const m of new SourceTextModule(s).moduleRequests) if(!imports[m.specifier]) throw Error(m.specifier);
  imports[name]='data:text/javascript;base64,'+Buffer.from(s).toString('base64');
  return name;
}
const script=include(entry);
const notices=['LICENSE','web/vendor/three/LICENSE'].map(f=>read(f)).join('\n');
const html=read(dir+'index.html').replace(/<script type="importmap">.*?<\/script>/,
  '<!--\n'+notices+'\n-->\n<script type="importmap">'+JSON.stringify({imports})+'</script>')
  .replace('<script type="module" src="./app.mjs"></script>','<script type="module">import "'+script+'";</script>');
writeFileSync(process.env.O+'/Vector-World-Corner-Trim.html',html.replace('<html lang="zh-CN">','<html lang="zh-CN" data-facade="trim">'));
if (Object.keys(imports).some(x=>x.includes('node:'))) throw Error('not browser compatible');
console.log(Object.keys(imports).length,readFileSync(process.env.O+'/Vector-World-Corner-Trim.html').length);
