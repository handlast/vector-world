import {registerHooks} from 'node:module';const three=new URL('./checkout/web/vendor/three/build/three.module.min.js',import.meta.url).href;
registerHooks({resolve(specifier,context,next){if(specifier==='three')return {url:three,shortCircuit:true};return next(specifier,context);}});
