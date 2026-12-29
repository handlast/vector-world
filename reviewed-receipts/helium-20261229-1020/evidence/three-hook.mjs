import { registerHooks } from 'node:module';
import { pathToFileURL } from 'node:url';
const path=process.env.VW_CHECKOUT+'/web/vendor/three/build/three.module.min.js';
registerHooks({resolve(specifier,context,next){if(specifier==='three')return {url:pathToFileURL(path).href,shortCircuit:true};return next(specifier,context);}});
