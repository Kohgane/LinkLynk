/* majak — 오프라인 캐시 + 알림 */
const V='majak@5',PRE=["/majak/", "/majak/race.html", "/majak/race.js?v=2", "/hwatu/appopen.js?v=1", "/majak/kgad.js", "/majak/bg.jpg", "/majak/manifest.json", "/majak/icon-192.png", "/majak/icon-512.png", "/hwatu/fx.js", "/kg/acct.js?v=2"],HOME='/majak/';
self.addEventListener('install',e=>{e.waitUntil(caches.open(V).then(c=>Promise.all(PRE.map(u=>fetch(u,{cache:'reload'}).then(r=>r.ok&&c.put(u,r)).catch(()=>{})))).then(()=>self.skipWaiting()))});
self.addEventListener('activate',e=>{e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k!==V&&(k.startsWith(V.split('@')[0]+'@')||k==='majak-v1')).map(k=>caches.delete(k)))).then(()=>self.clients.claim()))});
const SKIP=/\/api\/|pagead|googlesyndication|doubleclick|adservice|tosspayments|google-analytics|googletagmanager/;
function put(req,res){if(res&&(res.ok||res.type==='opaque')){const c=res.clone();caches.open(V).then(x=>x.put(req,c)).catch(()=>{})}return res}
self.addEventListener('fetch',e=>{const r=e.request;if(r.method!=='GET')return;const u=new URL(r.url);if(SKIP.test(r.url))return;
 const same=u.origin===location.origin,font=/fonts\.(googleapis|gstatic)\.com$/.test(u.hostname);if(!same&&!font)return;
 if(r.mode==='navigate'||(same&&/\.html?$|\/$/.test(u.pathname))){
  e.respondWith(new Promise(res=>{let done=false;const t=setTimeout(()=>{caches.match(r,{ignoreSearch:true}).then(m=>{if(m&&!done){done=true;res(m)}})},3500);
   fetch(r).then(x=>{put(r,x.clone());if(!done){done=true;clearTimeout(t);res(x)}}).catch(()=>caches.match(r,{ignoreSearch:true}).then(m=>m||caches.match(HOME)).then(m=>{if(!done){done=true;clearTimeout(t);res(m||new Response('<meta charset=utf-8><body style="background:#111;color:#ddd;font:16px sans-serif;padding:40px">오프라인 — 한 번 온라인으로 열어 두면 다음부터 오프라인에서도 열립니다.',{headers:{'Content-Type':'text/html; charset=utf-8'}}))}}))}));return}
 e.respondWith(caches.match(r).then(m=>{const net=fetch(r).then(x=>put(r,x)).catch(()=>m);return m||net}))});
self.addEventListener('push',e=>{let d={};try{d=e.data.json()}catch(x){d={title:'저승마작',body:e.data?e.data.text():''}}
 e.waitUntil(self.registration.showNotification(d.title||'저승마작',{body:d.body||'',icon:'/majak/icon-192.png',badge:'/majak/icon-192.png',tag:'mjrace',renotify:true,vibrate:[200,100,200],data:{url:d.url||'/majak/race.html'}}))});
self.addEventListener('notificationclick',e=>{e.notification.close();const u=(e.notification.data&&e.notification.data.url)||'/majak/race.html';
 e.waitUntil(clients.matchAll({type:'window',includeUncontrolled:true}).then(cs=>{for(const c of cs){if(c.url.includes('/majak')&&'focus' in c){c.navigate&&c.navigate(u);return c.focus()}}return clients.openWindow(u)}))});
