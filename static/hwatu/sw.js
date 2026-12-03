self.addEventListener('install',e=>self.skipWaiting());
self.addEventListener('activate',e=>self.clients.claim());
self.addEventListener('fetch',e=>{});
self.addEventListener('push',e=>{let d={};try{d=e.data.json()}catch(x){d={title:'저승화투',body:e.data?e.data.text():''}}
 e.waitUntil(self.registration.showNotification(d.title||'저승화투',{body:d.body||'',icon:'/hwatu/icon-192.png',badge:'/hwatu/icon-192.png',tag:'hwduel',renotify:true,vibrate:[200,100,200],data:{url:d.url||'/hwatu/duel.html'}}))});
self.addEventListener('notificationclick',e=>{e.notification.close();const u=(e.notification.data&&e.notification.data.url)||'/hwatu/duel.html';
 e.waitUntil(clients.matchAll({type:'window',includeUncontrolled:true}).then(cs=>{for(const c of cs){if(c.url.includes('/hwatu/duel.html')&&'focus' in c){c.navigate&&c.navigate(u);return c.focus()}}return clients.openWindow(u)}))});
