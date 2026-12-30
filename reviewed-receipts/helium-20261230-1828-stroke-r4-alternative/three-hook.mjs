import {registerHooks} from 'node:module';
const base=new URL('./lane/web/vendor/three/',import.meta.url);
registerHooks({resolve(specifier,context,next){if(specifier==='three')return next(new URL('build/three.module.min.js',base).href,context);if(specifier.startsWith('three/addons/'))return next(new URL('examples/jsm/'+specifier.substring(13),base).href,context);return next(specifier,context)}});
