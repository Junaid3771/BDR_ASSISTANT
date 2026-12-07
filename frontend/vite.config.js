import {defineConfig} from 'vite';
import {createRequire} from 'node:module';
import path from 'node:path';
import fs from 'node:fs';
// Resolve dependency files with Node to avoid esbuild scanning inaccessible
// Windows ancestor directories outside this checkout.
const localDependencies={name:'workspace-dependencies',setup(build){
  build.onResolve({filter:/.*/},args=>{
    if(args.path.startsWith('browser-external:'))return;
    try {return {path:createRequire(path.join(args.resolveDir || import.meta.dirname,'package.json')).resolve(args.path)};} catch {return;}
  });
  build.onLoad({filter:/node_modules.*\.js$/},args=>({contents:fs.readFileSync(args.path,'utf8'),loader:'js',resolveDir:path.dirname(args.path)}));
}};
const proxy=Object.fromEntries(['/api','/auth','/conversations','/assistant','/health'].map(p=>[p,{target:'http://127.0.0.1:8080',changeOrigin:false}]));
export default defineConfig({root:import.meta.dirname,esbuild:{tsconfigRaw:{}},optimizeDeps:{noDiscovery:true,include:['react','react-dom/client','react/jsx-dev-runtime'],esbuildOptions:{absWorkingDir:import.meta.dirname,tsconfigRaw:{},plugins:[localDependencies]}},server:{proxy,fs:{strict:true,allow:[import.meta.dirname]},watch:{usePolling:true,interval:500}},preview:{proxy}});
