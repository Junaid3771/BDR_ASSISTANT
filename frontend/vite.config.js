import {defineConfig} from 'vite';
const proxy=Object.fromEntries(['/api','/auth','/conversations','/assistant','/health'].map(p=>[p,{target:'http://127.0.0.1:8080',changeOrigin:false}]));
export default defineConfig({server:{proxy},preview:{proxy}});
