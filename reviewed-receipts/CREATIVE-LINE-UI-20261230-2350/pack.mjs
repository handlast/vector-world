import {SourceTextModule} from 'node:vm';
import {readFileSync,writeFileSync} from 'node:fs';
import {join,dirname} from 'node:path';
const imports={};
function include(path){
 const name='corner/'+path;
 if(Object.hasOwn(imports,name))return name;
 imports[name]=null;
 let s=readFileSync(path,'utf8');
 for(const {specifier} of new SourceTextModule(s).moduleRequests){
  const f=include(specifier==='three'?'web/vendor/three/build/three.module.min.js':join(dirname(path),specifier));
  for(const q of ['"',"'"])s=s.replaceAll(q+specifier+q,q+f+q)
 }
 imports[name]='data:text/javascript;base64,'+Buffer.from(s).toString('base64');return name
}
const entry=include('tools/creative_corner/app.mjs');
const html=readFileSync('tools/creative_corner/index.html','utf8').replace(/<script type="importmap">.*?<\/script>/,()=>'<!--\n'+['LICENSE','web/vendor/three/LICENSE'].map(f=>readFileSync(f,'utf8')).join('\n')+'\n-->\n<script type="importmap">'+JSON.stringify({imports})+'</script>').replace('<script type="module" src="./app.mjs"></script>','<script type="module">import "'+entry+'";</script>');
writeFileSync(process.argv[2],html)
