/* 초대 링크로 들어왔을 때 — 앱이 깔려 있으면 앱으로 바로 넘긴다.
   <script src="/hwatu/appopen.js" data-pkg="app.jeoseunghwatu.twa" data-scheme="kghwatu" data-name="저승화투"></script>
   안드로이드: intent:// (앱 있으면 앱, 없으면 이 웹으로 다시 → &web=1)
   아이폰: kghwatu://open?u=… (앱 있으면 앱, 없으면 그대로 웹) */
(function(){
 var me=document.currentScript,PKG=me.getAttribute('data-pkg'),SCH=me.getAttribute('data-scheme'),NAME=me.getAttribute('data-name')||'앱';
 var q=new URLSearchParams(location.search);if(!q.get('r'))return;
 var ua=navigator.userAgent||'',and=/Android/i.test(ua),ios=/iPhone|iPad|iPod/i.test(ua)||(/Macintosh/.test(ua)&&navigator.maxTouchPoints>1);
 var inApp=false;try{if(document.referrer.indexOf('android-app://')===0)sessionStorage.setItem('kg_inapp','1');inApp=sessionStorage.getItem('kg_inapp')==='1'}catch(e){}
 if(window.webkit&&window.webkit.messageHandlers&&window.webkit.messageHandlers.kg)inApp=true;            // 아이폰 앱 껍데기
 try{if(matchMedia('(display-mode: standalone)').matches||matchMedia('(display-mode: fullscreen)').matches)inApp=true}catch(e){}
 if(inApp||(!and&&!ios))return;
 var web=q.get('web')==='1';q.delete('web');
 var clean=location.origin+location.pathname+'?'+q.toString();
 var back=clean+'&web=1';
 function intentUrl(){return 'intent://'+location.host+location.pathname+'?'+q.toString()+'#Intent;scheme=https;package='+PKG+';S.browser_fallback_url='+encodeURIComponent(back)+';end'}
 function schemeUrl(){return SCH+'://open?u='+encodeURIComponent(clean)}
 function go(){if(and)location.href=intentUrl();else if(ios&&SCH)location.href=schemeUrl()}
 var kakao=/KAKAOTALK|NAVER\(inapp|Line\/|Instagram|FBAN|FBAV|DaumApps/i.test(ua);
 /* 웹으로 돌아온 게 아니면 바로 한 번 시도 — 안드로이드는 앱 없으면 저절로 웹으로 돌아오고, 아이폰은 메신저 안 브라우저에서만(사파리는 '주소가 잘못됐다' 창이 떠서) */
 if(!web&&(and||(ios&&SCH&&kakao)))setTimeout(go,60);
 var css=document.createElement('style');css.textContent='#kgOpen{position:fixed;left:50%;transform:translateX(-50%);bottom:calc(14px + env(safe-area-inset-bottom,0px));z-index:9800;display:flex;gap:8px;align-items:center;padding:8px 8px 8px 14px;border-radius:999px;background:linear-gradient(180deg,#2a2030,#17121c);border:1px solid #d8b46a;box-shadow:0 10px 30px #000a;font:700 13px "Noto Sans KR",system-ui,sans-serif;color:#efe6d2;max-width:calc(100vw - 24px)}#kgOpen button{width:auto!important;padding:8px 14px!important;font:900 13px "Noto Sans KR",sans-serif!important;border-radius:999px!important;border:none!important;background:linear-gradient(180deg,#f3dfa6,#c9a24b)!important;color:#1a1410!important}#kgOpen i{font-style:normal;color:#8a8070;cursor:pointer;padding:0 6px;font-size:16px}';
 document.head.appendChild(css);
 function bar(){var b=document.createElement('div');b.id='kgOpen';b.innerHTML='<span>📱 '+NAME+' 앱이 있으면</span><button type="button">앱으로 열기</button><i title="닫기">×</i>';
  document.body.appendChild(b);b.querySelector('button').onclick=go;b.querySelector('i').onclick=function(){b.remove()}}
 if(document.body)bar();else document.addEventListener('DOMContentLoaded',bar);
})();
