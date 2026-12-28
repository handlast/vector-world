import {registerHooks} from 'node:module';const three=new URL('file://'+process.cwd()+'/web/vendor/three/build/three.module.min.js').href;
registerHooks({resolve(specifier,context,next){if(specifier==='three')return {url:three,shortCircuit:true};return next(specifier,context);}});
