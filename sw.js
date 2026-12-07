/* Static shell plus a bounded cache for derived medical images only. */
'use strict';
const PREFIX="wmu-course-portal-", NAME=PREFIX+"20261207-author-notice-3a9c06e87021", IMAGES=NAME+'-images';
const BASE=new URL(self.registration.scope), INDEX=new URL('index.html',BASE).href;
const FILES=["./", "index.html", "./styles.css?v=20261207-author-notice-3a9c06e87021", "./maintenance.css?v=20261207-author-notice-3a9c06e87021", "./vendor/axios-1.21.0.min.js", "./vendor/authing-web-5.1.22.js", "./auth-config.js?v=20261207-author-notice-3a9c06e87021", "./auth.js?v=20261207-author-notice-3a9c06e87021", "./site-links.js?v=20261207-author-notice-3a9c06e87021", "./courses.js?v=20261207-author-notice-3a9c06e87021", "./medical-library.css?v=20261207-author-notice-3a9c06e87021", "./medical-library-config.js?v=20261207-author-notice-3a9c06e87021", "./medical-library.js?v=20261207-author-notice-3a9c06e87021", "./author-notice.css?v=20261207-author-notice-3a9c06e87021", "./author-notice.js?v=20261207-author-notice-3a9c06e87021", "./app.js?v=20261207-author-notice-3a9c06e87021", "./pwa.js?v=20261207-author-notice-3a9c06e87021", "./icons/icon-32.png?v=20261207-author-notice-3a9c06e87021", "./icons/icon-192.png?v=20261207-author-notice-3a9c06e87021", "./icons/apple-touch-icon-20261127.png?v=20261207-author-notice-3a9c06e87021", "./manifest.webmanifest?v=20261207-author-notice-3a9c06e87021", "icons/icon-192.png", "icons/disease-biology.png", "icons/regional-anatomy.png"].map(path=>new URL(path,BASE).href), STATIC=new Set(FILES);
const MAX_IMAGES=60, MAX_BYTES=32*1024*1024, MAX_AGE=7*24*60*60*1000;
self.addEventListener('install',event=>event.waitUntil(caches.open(NAME).then(cache=>cache.addAll(FILES))));
self.addEventListener('activate',event=>event.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(key=>key.startsWith(PREFIX)&&key!==NAME&&key!==IMAGES).map(key=>caches.delete(key)))).then(()=>self.clients.claim())));
self.addEventListener('message',event=>{if(event.data?.type==='SKIP_WAITING')self.skipWaiting();});
async function storeImage(cache,request,response){
 const blob=await response.blob();if(blob.size>3*1024*1024)return;
 const headers=new Headers(response.headers);headers.set('x-study-bytes',String(blob.size));headers.set('x-study-cached-at',String(Date.now()));
 await cache.put(request,new Response(blob,{status:response.status,statusText:response.statusText,headers}));
 const keys=await cache.keys();let total=0;const sizes=[];
 for(const key of keys){const value=await cache.match(key);const size=Number(value?.headers.get('x-study-bytes'))||0;sizes.push(size);total+=size;}
 while(keys.length>MAX_IMAGES||total>MAX_BYTES){const key=keys.shift();total-=sizes.shift()||0;await cache.delete(key);}
}
self.addEventListener('fetch',event=>{
 const request=event.request,url=new URL(request.url);
 if(request.method!=='GET'||url.origin!==BASE.origin||request.headers.has('authorization'))return;
 const navigation=request.mode==='navigate'&&(url.pathname===BASE.pathname||url.pathname===new URL('index.html',BASE).pathname);
 if(navigation&&!url.search){
  event.respondWith((async()=>{const cache=await caches.open(NAME);try{const response=await fetch(request,{signal:AbortSignal.timeout(8000)});if(response.ok)await cache.put(INDEX,response.clone());return response.ok?response:await cache.match(INDEX)||response;}catch{return await cache.match(INDEX)||new Response('当前离线，页面尚未缓存。请联网后重试。',{status:503,headers:{'Content-Type':'text/plain;charset=utf-8'}});}})());return;
 }
 if((url.pathname.startsWith(new URL('optimized/',BASE).pathname)&&url.pathname.endsWith('.webp'))||(url.pathname.startsWith(new URL('histology/assets/',BASE).pathname)&&/\.(?:webp|jpg)$/.test(url.pathname))){
  event.respondWith((async()=>{const cache=await caches.open(IMAGES),saved=await cache.match(request);if(saved&&Date.now()-Number(saved.headers.get('x-study-cached-at'))<MAX_AGE)return saved;const response=await fetch(request);if(response.ok)await storeImage(cache,request,response.clone()).catch(()=>{});return response;})());return;
 }
 if(url.pathname.startsWith(new URL('histology/data/',BASE).pathname)&&url.pathname.endsWith('.json')){event.respondWith((async()=>{const cache=await caches.open(NAME);try{const response=await fetch(request);if(response.ok)await cache.put(request,response.clone());return response;}catch{return await cache.match(request)||new Response('{}',{status:503,headers:{'Content-Type':'application/json'}});}})());return;}
 if(STATIC.has(url.href))event.respondWith(caches.open(NAME).then(async cache=>{const saved=await cache.match(request);if(saved)return saved;const response=await fetch(request);if(response.ok)await cache.put(request,response.clone()).catch(()=>{});return response;}));
});
