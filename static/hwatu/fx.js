/* KGFX — 저승화투·저승마작 공용 임팩트 연출 (도장·흔들림·번쩍·엽전·먹물) */
(function(){
if(window.KGFX)return;
const css=`
#kgfx{position:fixed;inset:0;pointer-events:none;z-index:9998;overflow:hidden}
#kgfx .fl{position:absolute;inset:0;opacity:0;animation:kgfl .55s ease-out forwards}
@keyframes kgfl{0%{opacity:.85}100%{opacity:0}}
#kgfx .st{position:absolute;left:50%;top:42%;transform:translate(-50%,-50%) scale(3) rotate(-8deg);opacity:0;
 font:900 clamp(40px,13vw,92px)/1 "Nanum Myeongjo","Noto Serif KR",serif;letter-spacing:.04em;white-space:nowrap;
 padding:.12em .36em;border:.07em solid currentColor;border-radius:.12em;text-shadow:0 0 18px rgba(0,0,0,.55);
 animation:kgst 1.6s cubic-bezier(.2,1.6,.4,1) forwards}
#kgfx .st small{display:block;font-size:.3em;letter-spacing:.2em;margin-top:.25em;text-align:center;font-weight:700}
@keyframes kgst{0%{opacity:0;transform:translate(-50%,-50%) scale(3) rotate(-8deg)}
 18%{opacity:1;transform:translate(-50%,-50%) scale(1) rotate(-8deg)}
 80%{opacity:1;transform:translate(-50%,-50%) scale(1.04) rotate(-8deg)}
 100%{opacity:0;transform:translate(-50%,-60%) scale(1.1) rotate(-8deg)}}
#kgfx .st.win{color:#ffd76a;background:rgba(120,20,10,.72)}
#kgfx .st.big{color:#fff3b0;background:rgba(150,10,10,.85);box-shadow:0 0 60px rgba(255,200,80,.6)}
#kgfx .st.lose{color:#cfd6e6;background:rgba(10,14,24,.8)}
#kgfx .st.tie{color:#9ff0d8;background:rgba(10,40,40,.8)}
#kgfx .cn{position:absolute;width:22px;height:22px;border-radius:50%;
 background:radial-gradient(circle at 35% 35%,#fff2b0,#e0a92e 55%,#8a5a10);box-shadow:0 0 6px rgba(255,200,80,.7);
 animation:kgcn 1.1s cubic-bezier(.3,.7,.4,1) forwards}
#kgfx .cn:after{content:"";position:absolute;left:8px;top:8px;width:6px;height:6px;background:#6b4308;border-radius:1px}
@keyframes kgcn{0%{transform:translate(0,0) scale(.4);opacity:1}55%{transform:translate(var(--x),var(--y)) scale(1.1);opacity:1}
 100%{transform:translate(var(--x2),var(--y2)) scale(.5);opacity:0}}
#kgfx .ink{position:absolute;inset:0;background:radial-gradient(ellipse at center,transparent 35%,rgba(0,0,0,.85));opacity:0;animation:kgink 1.2s ease-out forwards}
@keyframes kgink{0%{opacity:0}25%{opacity:1}100%{opacity:0}}
.kgshake{animation:kgsh .5s cubic-bezier(.36,.07,.19,.97) both}
@keyframes kgsh{10%,90%{transform:translate(-2px,1px)}20%,80%{transform:translate(4px,-2px)}30%,50%,70%{transform:translate(-7px,3px)}40%,60%{transform:translate(7px,-3px)}}
.kgflip{animation:kgfp .45s ease-out both}
@keyframes kgfp{0%{transform:rotateY(90deg) scale(1.15)}100%{transform:rotateY(0) scale(1)}}
.kgpulse{animation:kgpu .8s ease-out}
@keyframes kgpu{0%{transform:scale(1)}30%{transform:scale(1.35);filter:brightness(1.6)}100%{transform:scale(1)}}
#kgfx .cd3{position:absolute;left:50%;top:45%;transform:translate(-50%,-50%);font:900 120px/1 serif;color:#ffd76a;text-shadow:0 0 30px #b31;animation:kgcd .9s ease-out forwards}
@keyframes kgcd{0%{opacity:0;transform:translate(-50%,-50%) scale(2.4)}25%{opacity:1;transform:translate(-50%,-50%) scale(1)}100%{opacity:0;transform:translate(-50%,-50%) scale(.7)}}
@media (prefers-reduced-motion:reduce){.kgshake,#kgfx .st,#kgfx .cn{animation-duration:.01s!important}}
`;
let root=null;
function R(){if(root&&root.isConnected)return root;const s=document.createElement('style');s.textContent=css;document.head.appendChild(s);
 root=document.createElement('div');root.id='kgfx';document.body.appendChild(root);return root}
function el(cls,html){const d=document.createElement('div');d.className=cls;if(html!=null)d.innerHTML=html;R().appendChild(d);return d}
function gone(d,ms){setTimeout(()=>d.remove(),ms)}
let AC=null;function tone(f,d,t,v,dl){try{AC=AC||new (window.AudioContext||window.webkitAudioContext)();const s=AC.currentTime+(dl||0),o=AC.createOscillator(),g=AC.createGain();
 o.type=t||'sine';o.frequency.value=f;g.gain.setValueAtTime(.0001,s);g.gain.exponentialRampToValueAtTime(v||.1,s+.015);g.gain.exponentialRampToValueAtTime(.0001,s+d);o.connect(g).connect(AC.destination);o.start(s);o.stop(s+d+.05)}catch(e){}}
function buzz(p){try{navigator.vibrate&&navigator.vibrate(p)}catch(e){}}
const FX={
 shake(t){const n=t||document.body;n.classList.remove('kgshake');void n.offsetWidth;n.classList.add('kgshake');setTimeout(()=>n.classList.remove('kgshake'),600)},
 flash(c){const d=el('fl');d.style.background=c||'radial-gradient(circle,rgba(255,230,150,.95),rgba(255,120,40,.4) 60%,transparent)';gone(d,700)},
 stamp(txt,kind,sub){const d=el('st '+(kind||'win'),txt+(sub?'<small>'+sub+'</small>':''));gone(d,1700);
  if(kind==='big'){FX.flash();FX.shake();tone(98,2.2,'sine',.16);tone(196,1.6,'triangle',.08,.03);tone(1568,.6,'sine',.06,.25);buzz([60,40,200])}
  else if(kind==='lose'){tone(130,.5,'sawtooth',.05);tone(98,.7,'sine',.08,.1);buzz(120)}
  else if(kind==='tie'){tone(660,.25,'triangle',.06);tone(660,.25,'triangle',.06,.18)}
  else{tone(784,.25,'sine',.08);tone(1175,.35,'sine',.07,.09);buzz(60)}},
 coins(from,to,n){const a=from&&from.getBoundingClientRect?from.getBoundingClientRect():{left:innerWidth/2,top:innerHeight/2,width:0,height:0};
  const b=to&&to.getBoundingClientRect?to.getBoundingClientRect():{left:innerWidth/2,top:innerHeight-60,width:0,height:0};
  const ax=a.left+a.width/2-11,ay=a.top+a.height/2-11,bx=b.left+b.width/2-11,by=b.top+b.height/2-11;
  for(let i=0;i<(n||14);i++){const c=el('cn');c.style.left=ax+'px';c.style.top=ay+'px';c.style.animationDelay=(i*35)+'ms';
   c.style.setProperty('--x',(Math.random()*180-90)+'px');c.style.setProperty('--y',(-60-Math.random()*90)+'px');
   c.style.setProperty('--x2',(bx-ax)+'px');c.style.setProperty('--y2',(by-ay)+'px');gone(c,1300+i*35);tone(2200+Math.random()*900,.06,'triangle',.025,.5+i*.035)}
  if(to)setTimeout(()=>FX.pulse(to),900)},
 ink(){gone(el('ink'),1300)},
 pulse(n){if(!n)return;n.classList.remove('kgpulse');void n.offsetWidth;n.classList.add('kgpulse')},
 flip(n){if(!n)return;n.classList.remove('kgflip');void n.offsetWidth;n.classList.add('kgflip');tone(900,.05,'square',.03)},
 count(cb){let k=3;const step=()=>{if(k===0){const d=el('cd3','시작!');d.style.fontSize='72px';gone(d,950);tone(1046,.4,'square',.06);buzz(80);cb&&cb();return}
  const d=el('cd3',String(k));gone(d,950);tone(523,.15,'square',.05);k--;setTimeout(step,800)};step()},
 tone,buzz
};
window.KGFX=FX;
})();
