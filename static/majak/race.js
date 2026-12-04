/* 저승마작 속도 대결 — /majak/?race=CODE 일 때만 켜진다. 같은 씨앗으로 같은 판, 진행률을 서버에 올리고 남들 진행을 위에 띄운다. */
(function(){
 const q=new URLSearchParams(location.search),CODE=(q.get('race')||'').toUpperCase().replace(/[^A-Z0-9]/g,'');if(!CODE)return;
 let TOK='';try{TOK=localStorage.getItem('hd_t_'+CODE)||''}catch(e){}
 if(!TOK){location.replace('/majak/race.html?r='+CODE);return}
 const api=async(p,b)=>{try{const r=await fetch(p,b?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)}:{cache:'no-store'});return await r.json()}catch(e){return{ok:false}}};
 const css=document.createElement('style');css.textContent=`#rcBar{position:fixed;left:0;right:0;top:0;z-index:9000;padding:calc(env(safe-area-inset-top,0px) + 4px) max(10px,env(safe-area-inset-right)) 6px max(10px,env(safe-area-inset-left));background:linear-gradient(#0b0d10f0,#0b0d10c0);display:flex;flex-direction:column;gap:3px;font:12px "Noto Sans KR",system-ui,sans-serif;color:#c3cec8;pointer-events:none}
#rcBar .r{display:flex;align-items:center;gap:6px}#rcBar .n{width:76px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}#rcBar .r.me .n{color:#f3dfa6;font-weight:900}
#rcBar .b{flex:1;height:7px;border-radius:4px;background:#ffffff14;overflow:hidden}#rcBar .b i{display:block;height:100%;background:linear-gradient(90deg,#2fa58c,#7fe8d0);transition:width .6s}#rcBar .r.me .b i{background:linear-gradient(90deg,#c9a24b,#f3dfa6)}
#rcBar .p{width:42px;text-align:right;font-weight:700}
#rcOv{position:fixed;inset:0;z-index:9500;background:#05070acc;display:flex;align-items:center;justify-content:center;flex-direction:column;gap:14px;color:#e9efe9;font:16px "Noto Sans KR",system-ui,sans-serif;text-align:center;padding:24px}
#rcOv .big{font:900 72px "Noto Sans KR",sans-serif;color:#f3dfa6}#rcOv .t{font:700 22px "Gowun Batang",serif;color:#f3dfa6}#rcOv ol{text-align:left;line-height:2;margin:0;padding-left:22px}
#rcOv button{font:900 16px "Noto Sans KR",sans-serif;padding:13px 26px;border-radius:12px;border:1px solid #5fd0b6;background:linear-gradient(180deg,#2fa58c,#1d7563);color:#fff}`;document.head.appendChild(css);
 if(!window.KGFX){const fs=document.createElement('script');fs.src='/hwatu/fx.js';document.head.appendChild(fs)}
 const FX=()=>window.KGFX;let myRank=0,doneSeen={},mile=0,lastTick=-1;
 function watch(v){const F=FX();if(!F||!started)return;const P=v.players.slice().sort((a,b)=>(b.done!=null?2-b.done/1e5:b.prog)-(a.done!=null?2-a.done/1e5:a.prog));const rk=P.findIndex(p=>p.i===v.me)+1;
  if(myRank&&!finished&&rk!==myRank){if(rk<myRank)F.stamp('추월!','win',rk+'등');else{const by=P[rk-2];F.stamp('추월당함','lose',by?String(by.name):'');F.shake()}}myRank=rk;
  v.players.forEach(p=>{if(p.i!==v.me&&p.done!=null&&p.done<9999&&!doneSeen[p.i]){doneSeen[p.i]=1;if(!finished){F.stamp('🏁 '+String(p.name),'lose','먼저 완주');F.shake()}}});
  const m=myProg();if(m>=.5&&mile<1){mile=1;F.stamp('반 왔다','tie',Math.round(m*100)+'%')}else if(m>=.85&&mile<2){mile=2;F.stamp('막판!','win','조금만 더')}}
 const bar=document.createElement('div');bar.id='rcBar';document.body.appendChild(bar);
 const ov=document.createElement('div');ov.id='rcOv';ov.innerHTML='<div class="t">판 받는 중…</div>';document.body.appendChild(ov);
 try{document.getElementById('intro').classList.remove('on')}catch(e){}
 const mul=a=>function(){a|=0;a=a+0x6D2B79F5|0;let t=Math.imul(a^a>>>15,1|a);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296};
 let V=null,started=false,finished=false,me=-1;
 const fmt=s=>s>=9999?'포기':(s/60|0)+':'+String(Math.round(s%60)).padStart(2,'0');
 function bars(v){me=v.me;const P=v.players.slice().sort((a,b)=>b.prog-a.prog);bar.innerHTML=P.map(p=>'<div class="r'+(p.i===v.me?' me':'')+'"><span class="n">'+(p.ai?'🤖':'')+String(p.name).replace(/[<>&]/g,'')+'</span><span class="b"><i style="width:'+Math.round(p.prog*100)+'%"></i></span><span class="p">'+(p.done!=null?(p.done>=9999?'포기':'🏁'+fmt(p.done)):Math.round(p.prog*100)+'%')+'</span></div>').join('')}
 function myProg(){try{return tiles.length?tiles.filter(t=>t.gone).length/tiles.length:0}catch(e){return 0}}
 function begin(v){if(started)return;started=true;
  try{lv=v.lv;D=DIFF['j3']}catch(e){}
  const _deal=window.deal;window.deal=function(pos,l){const R=Math.random;Math.random=mul(v.seed);try{return _deal(pos,l)}finally{Math.random=R}};
  window.win=function(){finish()};
  start();document.body.style.paddingTop=(bar.offsetHeight)+'px';const F=FX();if(F){F.stamp('출발!','big');}}
 async function finish(){if(finished)return;finished=true;try{clearInterval(timer)}catch(e){}
  const j=await api('/api/hwatu/room/'+CODE+'/act',{t:TOK,a:'done'});if(j.v){V=j.v;bars(j.v)}result()}
 function result(){if(!V)return;const P=V.players.slice().sort((a,b)=>(a.done==null?1e9:a.done)-(b.done==null?1e9:b.done));
  const rank=P.findIndex(p=>p.i===V.me)+1,over=V.phase==='over';
  const F=FX();if(F&&!result.done){result.done=1;if(rank===1&&P[0].done!=null){F.stamp('1등','big','🏆');F.coins(null,null,24)}else{F.ink();F.stamp(rank+'등','lose','다음엔 잡는다')}}
  ov.style.display='flex';ov.innerHTML='<div class="t">'+(rank===1&&P[0].done!=null?'🏆 1등! 차사들이 고개를 숙였다':rank+'등으로 들어왔다')+'</div><ol>'+P.map(p=>'<li>'+(p.ai?'🤖 ':'')+String(p.name).replace(/[<>&]/g,'')+(p.i===V.me?' (나)':'')+' — '+(p.done!=null?fmt(p.done):'달리는 중…')+'</li>').join('')+'</ol>'+(over?'':'<div style="color:#7f8a86;font-size:13px">다른 사람들 완주 기다리는 중…</div>')+'<button id="rcBack">방으로 돌아가기</button>';
  document.getElementById('rcBack').onclick=()=>location.href='/majak/race.html?r='+CODE}
 let last=0;
 async function loop(){const now=Date.now();let j;
  if(started&&!finished&&now-last>1400){last=now;j=await api('/api/hwatu/room/'+CODE+'/act',{t:TOK,a:'prog',v:myProg()})}
  else j=await api('/api/hwatu/room/'+CODE+'?t='+encodeURIComponent(TOK));
  if(j&&j.v){V=j.v;bars(V);try{watch(V)}catch(e){}
   if(V.phase==='run'&&!started){const wait=(V.t0-V.now)*1000;if(wait>200){const sec=Math.ceil(wait/1000);ov.innerHTML='<div class="t">같은 판으로 '+V.players.length+'명 출발</div><div class="big">'+sec+'</div>';if(sec!==lastTick){lastTick=sec;const F=FX();if(F){F.tone(523,.15,'square',.05);F.buzz(40)}}}else{ov.style.display='none';begin(V)}}
   else if(V.phase!=='run'&&!started){location.replace('/majak/race.html?r='+CODE);return}
   if(finished)result()}
  setTimeout(loop,started&&!finished?700:400)}
 window.addEventListener('pagehide',()=>{if(started&&!finished)navigator.sendBeacon&&navigator.sendBeacon('/api/hwatu/room/'+CODE+'/act',new Blob([JSON.stringify({t:TOK,a:'prog',v:myProg()})],{type:'application/json'}))});
 loop();
})();
