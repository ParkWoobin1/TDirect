"use strict";
const VERSION="__JLPT_BUILD_ID__";
const PREFIX="jlpt-n2-pwa-";
const CACHE=PREFIX+VERSION;
const ROOT=new URL("./",self.registration.scope);
const assets=["index.html","manifest.webmanifest","icon-192.png","icon-512.png","apple-touch-icon.png","daily-lessons.json"];
self.addEventListener("install",event=>{
 event.waitUntil((async()=>{
  const cache=await caches.open(CACHE);
  await Promise.all(assets.map(async path=>{
   const url=new URL(path,ROOT);const res=await fetch(url,{cache:"reload"});
   if(!res.ok)throw new Error("Offline asset unavailable: "+path);
   await cache.put(url,res);
  }));
  await self.skipWaiting();
 })());
});
self.addEventListener("activate",event=>{
 event.waitUntil((async()=>{for(const key of await caches.keys())if(key.startsWith(PREFIX)&&key!==CACHE)await caches.delete(key);await self.clients.claim();})());
});
self.addEventListener("fetch",event=>{
 const req=event.request,u=new URL(req.url);
 if(req.method!=="GET"||u.origin!==ROOT.origin||!u.pathname.startsWith(ROOT.pathname))return;
 if(u.pathname===new URL("version.json",ROOT).pathname){event.respondWith(fetch(req,{cache:"no-store"}));return;}
 if(u.pathname===new URL("daily-lessons.json",ROOT).pathname){
  event.respondWith((async()=>{const cache=await caches.open(CACHE);try{const res=await fetch(req,{cache:"no-store"});if(!res.ok)throw Error("Daily data unavailable");await cache.put(new URL("daily-lessons.json",ROOT),res.clone());return res;}catch(e){return (await cache.match(new URL("daily-lessons.json",ROOT)))||Response.error();}})());return;
 }
 if(req.mode==="navigate"&&(u.pathname===ROOT.pathname||u.pathname===new URL("index.html",ROOT).pathname)){
  event.respondWith((async()=>{const cache=await caches.open(CACHE);try{
   const res=await fetch(req,{cache:"no-store"});
   if(!res.ok)throw Error("Navigation unavailable");
   const html=await res.clone().text();
   if(html.includes('name="jlpt-build"'))await cache.put(new URL("index.html",ROOT),res.clone());
   return res;
  }catch(e){return (await cache.match(new URL("index.html",ROOT)))||Response.error();}})());return;
 }
 if(assets.some(path=>u.pathname===new URL(path,ROOT).pathname)){
  event.respondWith((async()=>{const cache=await caches.open(CACHE);return (await cache.match(u))||fetch(req);})());
 }
});
