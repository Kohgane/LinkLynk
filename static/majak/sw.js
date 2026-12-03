const C='majak-v1';
self.addEventListener('install',e=>{e.waitUntil(caches.open(C).then(c=>c.addAll(['/majak','/majak/bg.jpg','/majak/icon-192.png'])));self.skipWaiting();});
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k!==C).map(k=>caches.delete(k))))));
self.addEventListener('fetch',e=>{e.respondWith(fetch(e.request).catch(()=>caches.match(e.request)));});self.addEventListener('push',e=>{let d={};try{d=e.data.json()}catch(x){d={title:'저승마작',body:e.data?e.data.text():''}}
 e.waitUntil(self.registration.showNotification(d.title||'저승마작',{body:d.body||'',icon:'/majak/icon-192.png',badge:'/majak/icon-192.png',tag:'mjrace',renotify:true,vibrate:[200,100,200],data:{url:d.url||'/majak/race.html'}}))});
self.addEventListener('notificationclick',e=>{e.notification.close();const u=(e.notification.data&&e.notification.data.url)||'/majak/race.html';
 e.waitUntil(clients.matchAll({type:'window',includeUncontrolled:true}).then(cs=>{for(const c of cs){if(c.url.includes('/majak')&&'focus' in c){c.navigate&&c.navigate(u);return c.focus()}}return clients.openWindow(u)}))});
