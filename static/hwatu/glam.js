/* 저승화투 — 화려하게: 오로라·금테 판·광 패 금박·불티 (index·duel 공용) */
(function(){
var RM=window.matchMedia&&matchMedia('(prefers-reduced-motion: reduce)').matches;
var css=''+
'@property --hwA{syntax:"<angle>";inherits:false;initial-value:0deg}'+
'body::before{content:"";position:fixed;inset:-25%;z-index:0;pointer-events:none;filter:blur(18px);'+
' background:radial-gradient(30% 24% at 20% 24%,rgba(184,50,31,.24),transparent 70%),radial-gradient(28% 22% at 82% 30%,rgba(216,180,106,.16),transparent 70%),radial-gradient(40% 30% at 50% 88%,rgba(127,232,208,.11),transparent 70%),radial-gradient(24% 20% at 12% 78%,rgba(120,60,200,.12),transparent 70%);'+
' animation:hwAur 26s ease-in-out infinite alternate}'+
'@keyframes hwAur{0%{transform:translate(0,0) rotate(0)}50%{transform:translate(4%,-3%) rotate(5deg)}100%{transform:translate(-4%,3%) rotate(-4deg)}}'+
/* 판 — 금테가 돈다 (혼자 하기 .table / 여럿이 #table) */
'body[data-fx=hwatu] .table,#table{position:relative;border-radius:26px;'+
' background:radial-gradient(110% 70% at 50% 50%,rgba(92,22,15,.32),rgba(14,10,16,.55) 72%);box-shadow:0 22px 60px rgba(0,0,0,.55),inset 0 0 50px rgba(0,0,0,.45)}'+
'body[data-fx=hwatu] .table{padding:14px 10px 12px}#table{padding:14px 10px}'+
'body[data-fx=hwatu] .table::before,#table::before{content:"";position:absolute;inset:0;border-radius:inherit;padding:1.6px;pointer-events:none;'+
' background:conic-gradient(from var(--hwA),rgba(106,74,26,.6),#f3dfa6 10%,rgba(156,122,44,.8) 22%,rgba(106,74,26,.3) 40%,#fff1c4 55%,rgba(156,122,44,.7) 70%,rgba(106,74,26,.6));'+
' -webkit-mask:linear-gradient(#000 0 0) content-box,linear-gradient(#000 0 0);-webkit-mask-composite:xor;mask-composite:exclude;animation:hwSpin 9s linear infinite}'+
'@keyframes hwSpin{to{--hwA:360deg}}'+
'body[data-fx=hwatu] .table::after,#table::after{content:"";position:absolute;inset:7px;border-radius:20px;pointer-events:none;border:1px solid rgba(216,180,106,.14);'+
' background:linear-gradient(#d8b46a,#d8b46a) left 8px top 8px/20px 1.5px no-repeat,linear-gradient(#d8b46a,#d8b46a) left 8px top 8px/1.5px 20px no-repeat,'+
' linear-gradient(#d8b46a,#d8b46a) right 8px top 8px/20px 1.5px no-repeat,linear-gradient(#d8b46a,#d8b46a) right 8px top 8px/1.5px 20px no-repeat,'+
' linear-gradient(#d8b46a,#d8b46a) left 8px bottom 8px/20px 1.5px no-repeat,linear-gradient(#d8b46a,#d8b46a) left 8px bottom 8px/1.5px 20px no-repeat,'+
' linear-gradient(#d8b46a,#d8b46a) right 8px bottom 8px/20px 1.5px no-repeat,linear-gradient(#d8b46a,#d8b46a) right 8px bottom 8px/1.5px 20px no-repeat;opacity:.8}'+
'body[data-fx=hwatu] .table>*,#table>*{position:relative;z-index:1}'+
/* 광 패 금박이 흐른다 */
'body[data-fx=hwatu] .cd.kw .ft::before,body:not([data-fx]) .cd.kw::before{content:"";position:absolute;inset:0;border-radius:inherit;z-index:2;pointer-events:none;mix-blend-mode:screen;'+
' background:linear-gradient(115deg,transparent 30%,rgba(255,240,190,.55) 45%,rgba(160,255,230,.35) 50%,rgba(255,170,210,.28) 55%,transparent 64%);background-size:260% 100%;animation:hwFoil 3.6s ease-in-out infinite}'+
'@keyframes hwFoil{0%{background-position:125% 0}55%,100%{background-position:-45% 0}}'+
'body[data-fx=hwatu] .cd.kw .ft{animation:hwKw 2.8s ease-in-out infinite}'+
'@keyframes hwKw{50%{filter:brightness(1.08) drop-shadow(0 0 10px rgba(243,210,122,.55))}}'+
/* 판돈·노잣돈·주요 버튼 반짝 */
'.pot,.wallet,#acts button,.duelB{position:relative;overflow:hidden}'+
'.pot::after,.wallet::after,#acts button::after{content:"";position:absolute;inset:0;pointer-events:none;background:linear-gradient(110deg,transparent 35%,rgba(255,240,200,.28) 50%,transparent 65%);background-size:260% 100%;animation:hwSheen 5s linear infinite}'+
'@keyframes hwSheen{0%{background-position:130% 0}100%{background-position:-130% 0}}'+
'.plaque{animation:hwPl 4s ease-in-out infinite}'+
'@keyframes hwPl{50%{box-shadow:0 0 22px rgba(216,180,106,.35),0 0 2px rgba(243,223,166,.6)}}'+
'.hw-em{position:fixed;bottom:-12px;border-radius:50%;pointer-events:none;z-index:2;background:radial-gradient(circle,#fff5d0,#ffb347 45%,rgba(232,90,30,0) 70%);box-shadow:0 0 8px 2px rgba(255,170,70,.5);animation:hwEm linear forwards}'+
'@keyframes hwEm{0%{transform:translate(0,0) scale(1);opacity:0}10%{opacity:1}70%{opacity:.85}100%{transform:translate(var(--dx),-105vh) scale(.3);opacity:0}}'+
'@media (prefers-reduced-motion:reduce){body::before,.table::before,#table::before,.cd.kw .ft::before,.cd.kw::before,.cd.kw .ft,.pot::after,.wallet::after,#acts button::after,.plaque{animation:none!important}}';
var st=document.createElement('style');st.id='hwGlam';st.textContent=css;document.head.appendChild(st);
if(RM)return;var live=0;
setInterval(function(){if(document.hidden||live>12)return;var e=document.createElement('i');e.className='hw-em';var s=2+Math.random()*4;
 e.style.cssText='left:'+(Math.random()*100)+'vw;width:'+s+'px;height:'+s+'px;--dx:'+(Math.random()*80-40)+'px;animation-duration:'+(6+Math.random()*6)+'s';
 document.body.appendChild(e);live++;setTimeout(function(){e.remove();live--},12500)},700);
})();
