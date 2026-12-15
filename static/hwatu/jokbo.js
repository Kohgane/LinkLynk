/* 저승화투 — 그림 족보 (큰 표 + 게임 중 옆에 뜨는 작은 족보)
   <script src="/hwatu/jokbo.js" data-watch="np"></script>
   data-watch = 내 패 이름이 찍히는 칸의 id (그 이름에 맞는 줄을 밝힌다) */
(function(){
var me=document.currentScript,WATCH=(me&&me.getAttribute('data-watch'))||'np';
var MON=['송학','매조','벚꽃','흑싸리','난초','모란','홍싸리','공산','국화','단풍'];
// [키, 이름, [[달,상패?],[달,상패?]], 설명, 묶음]
var R=[
 ['g38','38광땡',[[3,1],[8,1]],'제일 높은 패','광땡'],
 ['g18','18광땡',[[1,1],[8,1]],'','광땡'],
 ['g13','13광땡',[[1,1],[3,1]],'','광땡'],
 ['jang','장땡',[[10,1],[10,0]],'10월 두 장','땡'],
 ['ttang','9땡 … 1땡',[[9,1],[9,0]],'같은 달 두 장 · 숫자 클수록 위','땡'],
 ['ali','알리',[[1,1],[2,0]],'1·2','끗 위'],
 ['doksa','독사',[[1,0],[4,0]],'1·4','끗 위'],
 ['gubbing','구삥',[[1,0],[9,0]],'1·9','끗 위'],
 ['jangbbing','장삥',[[1,0],[10,0]],'1·10','끗 위'],
 ['jangsa','장사',[[10,0],[4,0]],'10·4','끗 위'],
 ['seryuk','세륙',[[4,0],[6,0]],'4·6','끗 위'],
 ['gabo','갑오',[[2,0],[7,0]],'합의 끝자리 9 — 끗 중 최고','끗'],
 ['kkut','1끗 … 8끗',[[3,0],[4,0]],'두 장 합의 끝자리 (3+4=7끗)','끗'],
 ['mang','망통',[[2,0],[8,0]],'끝자리 0 — 제일 낮다','끗'],
 ['tjab','땡잡이',[[3,1],[7,1]],'3광+7열 · 1~9땡을 잡는다','특수'],
 ['amh','암행어사',[[4,1],[7,1]],'4열+7열 · 13·18광땡을 잡는다','특수'],
 ['gusa','구사',[[4,0],[9,0]],'4·9 · 상대가 땡 아래면 판을 다시','특수']];
function keyOf(n){n=String(n||'').replace(/\s/g,'');if(!n)return '';
 var m={'38광땡':'g38','18광땡':'g18','13광땡':'g13','장땡':'jang','알리':'ali','독사':'doksa','구삥':'gubbing','장삥':'jangbbing','장사':'jangsa','세륙':'seryuk','갑오':'gabo','망통':'mang','땡잡이':'tjab','암행어사':'amh','구사':'gusa'};
 for(var k in m)if(n.indexOf(k)===0)return m[k];
 if(/^[1-9]땡/.test(n))return 'ttang';if(/^[1-8]끗/.test(n))return 'kkut';return ''}
function cd(c,big){var m=c[0],up=c[1],kw=up&&(m===1||m===3||m===8);
 return '<span class="jkc'+(big?' b':'')+(kw?' kw':up?'':' pi')+'" title="'+m+'월 '+MON[m-1]+(kw?' 광':up?' 열끗':' 피')+'"><img src="/hwatu/img/c'+m+'.webp" alt="" loading="lazy" draggable="false">'+
  (kw?'<i class="jt k">光</i>':up?'<i class="jt y">열</i>':'')+'<em>'+m+'</em></span>'}
var css=''+
'.jkc{position:relative;display:inline-block;width:24px;aspect-ratio:2/3;border-radius:4px;overflow:hidden;background:#140f18;box-shadow:0 0 0 1px rgba(216,180,106,.35),0 2px 6px rgba(0,0,0,.5);vertical-align:middle;flex:none}'+
'.jkc.b{width:38px;border-radius:6px}'+
'.jkc img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;pointer-events:none}'+
'.jkc.pi img{filter:saturate(.25) brightness(.68)}'+
'.jkc.kw{box-shadow:0 0 0 1.5px #f3dfa6,0 0 10px rgba(243,223,166,.55)}'+
'.jkc em{position:absolute;left:1px;bottom:0;font:700 8px/1 Georgia,serif;font-style:normal;color:#fff;text-shadow:0 0 3px #000,0 0 2px #000;padding:1px}'+
'.jkc.b em{font-size:10px}'+
'.jkc .jt{position:absolute;right:1px;top:1px;font:700 7px/1 serif;font-style:normal;padding:1px 2px;border-radius:3px}'+
'.jkc.b .jt{font-size:9px}'+
'.jkc .jt.k{background:linear-gradient(160deg,#fff1c4,#d8b46a);color:#3a1c08}'+
'.jkc .jt.y{background:rgba(127,232,208,.9);color:#062a22}'+
/* 큰 표 */
'.jkT{display:grid;gap:6px}'+
'.jkG{font:700 10.5px/1 inherit;letter-spacing:.28em;color:#8f8370;margin:8px 0 2px;display:flex;align-items:center;gap:8px}'+
'.jkG::after{content:"";flex:1;height:1px;background:linear-gradient(90deg,rgba(216,180,106,.35),transparent)}'+
'.jkR{display:grid;grid-template-columns:22px auto 1fr;align-items:center;gap:10px;padding:6px 8px;border-radius:12px;background:rgba(255,255,255,.025);border:1px solid rgba(216,180,106,.1)}'+
'.jkR .rk{font:600 13px Georgia,serif;color:#8f8370;text-align:center}'+
'.jkR .cs{display:flex;gap:4px}'+
'.jkR b{display:block;font-size:14px;color:#f3dfa6;letter-spacing:.04em}'+
'.jkR small{display:block;font-size:11px;color:#a89d87;line-height:1.45;margin-top:1px}'+
'.jkR.sp{background:linear-gradient(90deg,rgba(127,232,208,.07),transparent);border-color:rgba(127,232,208,.22)}'+
'.jkR.sp b{color:#9ff3de}'+
'.jkR.hit{background:linear-gradient(90deg,rgba(243,223,166,.2),rgba(243,223,166,.04));border-color:#f3dfa6;box-shadow:0 0 18px rgba(243,223,166,.25)}'+
'.jkR.hit .rk{color:#f3dfa6}'+
/* 옆 족보 */
'#jkTab{position:fixed;right:0;top:46%;z-index:60;writing-mode:vertical-rl;font:700 12px/1 "Gowun Batang",serif;letter-spacing:.35em;padding:12px 7px 10px;border-radius:12px 0 0 12px;'+
 'color:#1a1208;background:linear-gradient(180deg,#f3dfa6,#d8b46a 55%,#9c7a2c);box-shadow:-4px 6px 18px rgba(0,0,0,.5),0 0 14px rgba(243,223,166,.35);border:none;cursor:pointer;transition:transform .25s}'+
'#jkTab.open{transform:translateX(100%)}'+
'#jkSide{position:fixed;right:0;top:50%;z-index:61;width:196px;max-height:82vh;max-height:82dvh;overflow:auto;transform:translate(104%,-50%);transition:transform .35s cubic-bezier(.2,.9,.25,1);'+
 'padding:10px 8px 10px 10px;border-radius:16px 0 0 16px;background:linear-gradient(180deg,rgba(28,22,30,.94),rgba(14,11,16,.96));border:1px solid rgba(216,180,106,.35);border-right:none;'+
 'overscroll-behavior:contain;-webkit-overflow-scrolling:touch;touch-action:pan-y;box-shadow:-12px 0 40px rgba(0,0,0,.6);backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px);padding-right:max(8px,env(safe-area-inset-right,0px))}'+
'#jkSide.open{transform:translate(0,-50%)}'+
'#jkSide h4{display:flex;justify-content:space-between;align-items:center;margin:0 0 6px;font:700 12px/1 "Gowun Batang",serif;letter-spacing:.3em;color:#f3dfa6}'+
'#jkSide h4 button{background:none;border:none;color:#a89d87;font-size:16px;cursor:pointer;padding:0 4px}'+
'.jkS{display:flex;align-items:center;gap:6px;padding:3px 4px;border-radius:8px;font-size:11.5px;color:#d9cdb5;line-height:1.2}'+
'.jkS .n{flex:1;min-width:0}'+
'.jkS .cs{display:flex;gap:2px}'+
'.jkS.sp .n{color:#9ff3de}'+
'.jkS.hit{background:linear-gradient(90deg,rgba(243,223,166,.28),rgba(243,223,166,.06));box-shadow:inset 0 0 0 1px #f3dfa6;color:#fff}'+
'.jkS.hit .n::after{content:" ← 내 패";color:#f3dfa6;font-size:10px}'+
'.jkSg{font-size:9.5px;letter-spacing:.3em;color:#7d7262;margin:6px 0 2px 4px}'+
'#jkTab,#jkSide h4 button,#jkPeek{width:auto!important;min-width:0!important;height:auto!important;margin:0!important;flex:none!important}'+
'#jkPeek{position:fixed;right:0;top:38%;z-index:62;display:flex;align-items:center;gap:8px;padding:8px 12px 8px 10px;border-radius:14px 0 0 14px;cursor:pointer;'+
 'background:linear-gradient(90deg,rgba(40,30,20,.96),rgba(22,17,24,.96));border:1px solid #f3dfa6;border-right:none;box-shadow:-8px 8px 30px rgba(0,0,0,.6),0 0 22px rgba(243,223,166,.3);'+
 'transform:translateX(110%);transition:transform .45s cubic-bezier(.2,.9,.25,1.15);color:#efe6d2;font:inherit;text-align:left}'+
'#jkPeek.on{transform:none}'+
'#jkPeek .rk{font:700 18px/1 Georgia,serif;color:#f3dfa6;min-width:30px;text-align:center}'+
'#jkPeek .rk small{display:block;font:10px/1.2 inherit;color:#a89d87;letter-spacing:.1em;margin-top:2px}'+
'#jkPeek .cs{display:flex;gap:2px}'+
'#jkPeek b{display:block;font-size:14px;color:#fff}'+
'#jkPeek em{display:block;font-style:normal;font-size:10.5px;color:#a89d87;margin-top:1px}'+
'@media (min-width:1100px){#jkSide{transform:translate(0,-50%)}#jkTab{display:none}}'+
'@media (prefers-reduced-motion:reduce){#jkSide,#jkTab{transition:none}}';
var st=document.createElement('style');st.textContent=css;document.head.appendChild(st);
function bigTable(){var h='<div class="jkT">',g='',i=0;R.forEach(function(r){if(r[4]!==g){g=r[4];h+='<div class="jkG">'+g+(g==='특수'?' — 순위 밖에서 판을 뒤집는 패':'')+'</div>'}
 i++;h+='<div class="jkR'+(r[4]==='특수'?' sp':'')+'" data-k="'+r[0]+'"><span class="rk">'+(r[4]==='특수'?'✦':i)+'</span><span class="cs">'+cd(r[2][0],1)+cd(r[2][1],1)+'</span><span><b>'+r[1]+'</b><small>'+r[3]+'</small></span></div>'});
 return h+'</div>'}
function sideList(){var h='<h4><span>족 보</span><button type="button" aria-label="닫기">×</button></h4>',g='';R.forEach(function(r){if(r[4]!==g){g=r[4];h+='<div class="jkSg">'+g+'</div>'}
 h+='<div class="jkS'+(r[4]==='특수'?' sp':'')+'" data-k="'+r[0]+'"><span class="cs">'+cd(r[2][0])+cd(r[2][1])+'</span><span class="n">'+r[1]+'</span></div>'});return h}
function ready(fn){if(document.readyState!=='loading')fn();else document.addEventListener('DOMContentLoaded',fn)}
ready(function(){
 var jb=document.getElementById('jb');
 if(jb){var keep=jb.querySelector('span[style*="wisp"]');var luck=keep?keep.outerHTML:'';
  jb.innerHTML='<div style="font-size:11.5px;color:#a89d87;margin-bottom:4px">위에서 아래로 높은 패 · 끗이 같으면 선 잡은 쪽이 이긴다</div>'+bigTable()+(luck?'<div style="margin-top:8px">'+luck+'</div>':'')}
 var tab=document.createElement('button');tab.id='jkTab';tab.type='button';tab.textContent='족보';
 var side=document.createElement('div');side.id='jkSide';side.innerHTML=sideList();
 document.body.appendChild(side);document.body.appendChild(tab);
 var peek=document.createElement('button');peek.id='jkPeek';peek.type='button';document.body.appendChild(peek);
 var pinned=false,peekT=0;
 function rankOf(k){var n=0,out=null;R.forEach(function(r){if(r[4]!=='특수')n++;if(r[0]===k)out=r[4]==='특수'?['✦','특수']:[n,'위 / 14']});return out}
 function showPeek(k,name){var r=R.filter(function(x){return x[0]===k})[0];if(!r)return;var rk=rankOf(k);
  peek.innerHTML='<span class="rk">'+rk[0]+'<small>'+rk[1]+'</small></span><span class="cs">'+cd(r[2][0])+cd(r[2][1])+'</span><span><b>'+String(name).replace(/[<>&]/g,'')+'</b><em>족보 보기 ›</em></span>';
  peek.classList.add('on');clearTimeout(peekT);peekT=setTimeout(function(){peek.classList.remove('on')},3400)}
 peek.onclick=function(){peek.classList.remove('on');open(true)};
 function open(o){side.classList.toggle('open',o);tab.classList.toggle('open',o);pinned=o;if(o){var hit=side.querySelector('.jkS.hit');if(hit)try{hit.scrollIntoView({block:'nearest'})}catch(e){}}}
 tab.onclick=function(){open(true)};side.querySelector('h4 button').onclick=function(){open(false)};
 var last='';
 function mark(name){var k=keyOf(name);
  if(k===last)return;   /* 판방은 1초마다 화면을 다시 그린다 — 같은 패면 손대지 않아야 족보를 위로 올려 볼 수 있다 */
  document.querySelectorAll('.jkS,.jkR').forEach(function(e){e.classList.toggle('hit',!!k&&e.getAttribute('data-k')===k)});
  if(k&&k!==last&&!side.classList.contains('open'))setTimeout(function(){showPeek(k,name)},700);
  if(!k)peek.classList.remove('on');
  var hit=side.querySelector('.jkS.hit');if(hit&&side.classList.contains('open')&&hit.scrollIntoView)try{hit.scrollIntoView({block:'nearest'})}catch(e){}
  last=k}
 window.JOKBO={mark:mark,open:open};
 var w=document.getElementById(WATCH);
 if(w){new MutationObserver(function(){mark(w.textContent)}).observe(w,{childList:true,characterData:true,subtree:true});mark(w.textContent)}
});
})();
