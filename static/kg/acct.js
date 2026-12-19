/* 고가네 앱 계정 — 아이폰 앱 안에서 「Apple로 로그인」 → 이 앱 기록(localStorage)을 서버에 쌓고, 기기 바꿔도 이어 받는다.
   아이폰 앱(Shell.swift 가 KG_NATIVE.apple 을 켬) → 「Apple로 로그인」, 안드로이드(플레이 앱·크롬) → 「Google로 로그인」.
   PC 웹에서는 안 뜬다(?kgacct=1 로 강제). */
(function () {
  if (window.__kgAcct) return; window.__kgAcct = 1;
  const N = window.KG_NATIVE || {};
  const forced = /[?&]kgacct=1/.test(location.search);
  const ANDROID = /Android/i.test(navigator.userAgent);
  const MODE = N.apple ? 'apple' : ((ANDROID || forced) ? 'google' : '');
  if (!MODE) return;
  const GCID = '375617927860-2unofc57pan31mj7vd7upg7iv0pa4hsv.apps.googleusercontent.com';
  const seg = location.pathname.split('/')[1] || '';
  const APP = ({ sky: 'sky', majak: 'majak', hwatu: 'hwatu', fly: 'fly', gottago: 'gottago', dwaeji: 'dwaeji' })[seg];
  if (!APP) return;
  const LS = window.localStorage, K = 'kg_acct', SKIP = /^(kg_acct|kg_sync_|hd_t_|_|ga|amp_|firebase)/;
  const g = k => { try { return LS.getItem(k) } catch (e) { return null } };
  const s = (k, v) => { try { v == null ? LS.removeItem(k) : LS.setItem(k, v) } catch (e) {} };
  let acct = null; try { acct = JSON.parse(g(K) || 'null') } catch (e) {}
  const api = async (p, body) => {
    const h = { 'Content-Type': 'application/json' }; if (acct && acct.tok) h['X-KG-Auth'] = acct.tok;
    try { const r = await fetch(p, body ? { method: 'POST', headers: h, body: JSON.stringify(body) } : { headers: h, cache: 'no-store' }); const j = await r.json().catch(() => ({})); j._st = r.status; return j } catch (e) { return { ok: false, err: '연결 실패' } }
  };
  // SameSky photos stay on the device, including when another app shares the origin.
  const monthKey = /^sky_\d{4}-\d{2}$/;
  function syncValue(k, v) {
    if (SKIP.test(k) || typeof v !== 'string') return null;
    if (APP !== 'sky') return /^(sky_|skf_)/.test(k) ? null : v;
    if (monthKey.test(k)) {
      try {
        const days = {};
        for (const [d, rec] of Object.entries(JSON.parse(v))) {
          if (!/^(?:[1-9]|[12]\d|3[01])$/.test(d) || !Array.isArray(rec?.c) ||
              rec.c.length !== 3 || !rec.c.every(x => typeof x === 'string' && /^#[\da-f]{6}$/i.test(x))) continue;
          days[d] = { c: rec.c, h: Number.isInteger(rec.h) ? rec.h : 0 };
        }
        return JSON.stringify(days);
      } catch { return null }
    }
    return /^(sky_(lang|theme|lastc|seenhelp)|skf_(min|snd|stats))$/.test(k) && !/data:image/i.test(v) ? v : null;
  }
  function snap() {
    const o = {}; let n = 0;
    for (let i = 0; i < LS.length; i++) {
      const k = LS.key(i); if (!k) continue;
      const v = syncValue(k, g(k)); if (v == null || v.length > 120000) continue;
      if (n + v.length > 380000) continue;
      n += v.length; o[k] = v;
    }
    return o;
  }
  function restore(data) {
    const incoming = new Map();
    for (const [k, raw] of Object.entries(data)) {
      const v = syncValue(k, raw); if (v == null) continue;
      if (APP !== 'sky' || !monthKey.test(k)) { incoming.set(k, v); continue }
      // Keep existing photos on this device. A new device renders the palette instead.
      let local = {};
      try { local = JSON.parse(g(k) || '{}') || {} } catch {}
      const days = JSON.parse(v);
      for (const [d, rec] of Object.entries(local)) {
        if (rec?.t && Array.isArray(rec.c)) days[d] = rec;
      }
      incoming.set(k, JSON.stringify(days));
    }
    for (const k of Object.keys(snap())) {
      if (!incoming.has(k) && !(APP === 'sky' && monthKey.test(k))) _rem.call(LS, k);
    }
    incoming.forEach((v,k) => _set.call(LS,k,v));
  }
  let dirty = false, pushT = null, applying = false;
  const _set = Storage.prototype.setItem, _rem = Storage.prototype.removeItem;
  Storage.prototype.setItem = function (k, v) { _set.call(this, k, v); if (this === LS && !applying && acct && !SKIP.test(k)) mark() };
  Storage.prototype.removeItem = function (k) { _rem.call(this, k); if (this === LS && !applying && acct && !SKIP.test(k)) mark() };
  function mark() { dirty = true; clearTimeout(pushT); pushT = setTimeout(push, 4000) }
  async function push() { if (!acct || !dirty) return; dirty = false; const ts = Date.now() / 1000; const r = await api('/api/acct/kv', { app: APP, data: snap(), ts }); if (r.ok) _set.call(LS, 'kg_sync_' + APP, String(ts)); else if (r._st === 401) gone(); else dirty = true }
  document.addEventListener('visibilitychange', () => { if (document.hidden) push() });
  async function pull(first) {
    const r = await api('/api/acct/kv?format=2&app=' + APP); if (r._st === 401) return gone();
    if (!r.ok) return;
    const mine = +(g('kg_sync_' + APP) || 0);
    if (r.data && r.ts > mine) {
      // 서버가 더 새것: 이 기기 기록을 서버 것으로 갈아끼우고 한 번 새로 연다
      if (first && Object.keys(snap()).length && !confirm('이 계정에 저장된 기록을 불러올까요?\n(이 기기의 지금 기록은 계정 기록으로 바뀝니다)')) { dirty = true; return push() }
      applying = true;
      try { restore(r.data); _set.call(LS, 'kg_sync_' + APP, String(r.ts)) }
      finally { applying = false }
      toast('계정 기록을 불러왔습니다'); setTimeout(() => location.reload(), 700)
    } else { dirty = true; push() }
  }
  function gone() { acct = null; _rem.call(LS, K); paint() }
  // ── 애플 로그인(네이티브) ──
  window.__kgApple = async function (res) {
    busy(false);
    if (!res || !res.ok) { if (res && res.err && !/1001|cancel/i.test(res.err)) toast('로그인 실패: ' + res.err); return }
    const r = await api('/api/acct/apple', { token: res.token, code: res.code, name: res.name || '', email: res.email || '' });
    if (!r.ok) return toast(r.err || '로그인 실패');
    acct = { tok: r.tok, name: r.me.name, email: r.me.email }; _set.call(LS, K, JSON.stringify(acct)); paint(); close(); toast('로그인됐습니다 — 기록이 계정에 쌓입니다'); pull(true)
  };
  // ── 구글 로그인(안드로이드) — Google Identity Services ──
  let gisP = null;
  function gis() { if (gisP) return gisP; gisP = new Promise((ok, no) => { const s = document.createElement('script'); s.src = 'https://accounts.google.com/gsi/client'; s.async = true; s.onload = () => { try { google.accounts.id.initialize({ client_id: GCID, callback: onGoogle, ux_mode: 'popup', auto_select: false, itp_support: true, use_fedcm_for_prompt: true }); ok() } catch (e) { no(e) } }; s.onerror = no; document.head.appendChild(s) }); return gisP }
  async function onGoogle(res) {
    if (!res || !res.credential) return toast('구글 로그인 실패');
    const r = await api('/api/acct/google', { cred: res.credential });
    if (!r.ok) return toast(r.err || '로그인 실패');
    acct = { tok: r.tok, name: r.me.name, email: r.me.email }; _set.call(LS, K, JSON.stringify(acct)); paint(); close(); toast('로그인됐습니다 — 기록이 계정에 쌓입니다'); pull(true)
  }
  async function gButton() { const box = sh.querySelector('#kgG'); if (!box) return; try { await gis(); google.accounts.id.renderButton(box, { theme: 'outline', size: 'large', shape: 'pill', text: 'signin_with', locale: 'ko', width: Math.min(360, box.clientWidth || 320) }) } catch (e) { box.textContent = '구글 로그인을 불러오지 못했습니다(인터넷 확인)' } }
  function login() { try { busy(true); window.webkit.messageHandlers.kg.postMessage({ t: 'apple' }) } catch (e) { busy(false); toast('이 기능은 아이폰 앱에서만 됩니다') } }
  async function logout() { await push(); await api('/api/acct/logout', {}); try { if (MODE === 'google' && window.google) google.accounts.id.disableAutoSelect() } catch (e) {} gone(); close(); toast('로그아웃했습니다') }
  async function del() {
    if (!confirm('계정을 삭제할까요?\n서버에 저장된 이 계정의 모든 앱 기록이 지워지고 되돌릴 수 없습니다.')) return;
    const r = await api('/api/acct/delete', {}); if (!r.ok && r._st !== 401) return toast('삭제 실패 — 잠시 뒤 다시');
    gone(); close(); toast('계정과 서버 기록을 지웠습니다')
  }
  // ── 화면 ──
  const st = document.createElement('style'); st.textContent = `
#kgA{position:fixed;z-index:2147483000;right:calc(10px + env(safe-area-inset-right,0px));bottom:calc(14px + env(safe-area-inset-bottom,0px));width:34px;height:34px;border-radius:50%;border:1px solid #ffffff33;background:#000000a8;color:#fff;font:700 15px -apple-system,system-ui,sans-serif;display:flex;align-items:center;justify-content:center;backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px);opacity:.78;padding:0}
#kgA.on{background:#fff;color:#000;border-color:#fff}
#kgS{position:fixed;inset:0;z-index:2147483001;background:#0008;display:none;align-items:flex-end;justify-content:center}
#kgS.on{display:flex}#kgS .bx{width:min(100%,440px);background:#1c1c1e;color:#f2f2f7;border-radius:18px 18px 0 0;padding:22px 20px calc(22px + env(safe-area-inset-bottom,0px));font:15px -apple-system,system-ui,sans-serif;display:flex;flex-direction:column;gap:12px}
#kgS h3{margin:0;font-size:19px}#kgS p{margin:0;color:#aeaeb2;line-height:1.55;font-size:14px}
#kgS button{font:600 17px -apple-system,system-ui,sans-serif;padding:14px;border-radius:12px;border:0;width:100%}
#kgS .ap{background:#fff;color:#000;display:flex;align-items:center;justify-content:center;gap:8px}#kgS .gr{background:#2c2c2e;color:#f2f2f7}#kgS .rd{background:transparent;color:#ff453a;font-weight:500;font-size:15px}
#kgT{position:fixed;left:50%;transform:translateX(-50%);bottom:calc(60px + env(safe-area-inset-bottom,0px));z-index:2147483002;background:#000d;color:#fff;font:14px -apple-system,system-ui,sans-serif;padding:10px 16px;border-radius:20px;display:none;max-width:86vw;text-align:center}`;
  document.head.appendChild(st);
  const btn = document.createElement('button'); btn.id = 'kgA'; btn.setAttribute('aria-label', '계정'); btn.onclick = open;
  const sh = document.createElement('div'); sh.id = 'kgS'; sh.onclick = e => { if (e.target === sh) close() };
  const ts = document.createElement('div'); ts.id = 'kgT';
  document.body.append(btn, sh, ts);
  const APL = '<svg width="16" height="19" viewBox="0 0 814 1000" fill="currentColor"><path d="M788 341c-6 4-108 62-108 190 0 148 130 200 134 202-1 3-21 72-69 142-43 62-88 124-156 124s-86-40-165-40c-77 0-104 41-166 41s-106-58-156-128C44 790 0 669 0 554c0-185 120-283 239-283 63 0 115 41 155 41 38 0 97-44 168-44 27 0 124 2 188 94zM555 168c30-35 51-84 51-133 0-7-1-14-2-19-48 2-106 32-140 72-27 31-53 80-53 130 0 8 1 15 2 18 3 1 9 2 14 2 44 0 99-29 128-70z"/></svg>';
  function paint() { btn.className = acct ? 'on' : ''; btn.textContent = acct ? ((acct.name || acct.email || '나').trim()[0] || '나') : '';
    if (!acct) btn.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 4-7 8-7s8 3 8 7"/></svg>' }
  function open() {
    sh.innerHTML = '<div class="bx">' + (acct
      ? '<h3>' + esc(acct.name || '내 계정') + '</h3><p>' + esc(acct.email || 'Apple ID로 로그인됨') + '<br>이 앱 기록이 계정에 자동으로 저장됩니다. 기기를 바꿔도 같은 Apple ID로 로그인하면 이어집니다.</p><button class="gr" id="kgSy">지금 저장</button><button class="gr" id="kgLo">로그아웃</button><button class="rd" id="kgDe">계정 삭제</button>'
      : MODE === 'apple'
        ? '<h3>기록을 계정에 저장</h3><p>Apple ID로 로그인하면 이 앱 기록(진행·설정·모은 것)이 계정에 쌓입니다. 폰을 바꾸거나 앱을 지웠다 깔아도 그대로 이어집니다.</p><button class="ap" id="kgIn">' + APL + 'Apple로 로그인</button><button class="gr" id="kgX">나중에</button>'
        : '<h3>기록을 계정에 저장</h3><p>Google 계정으로 로그인하면 이 앱 기록(진행·설정·모은 것)이 계정에 쌓입니다. 폰을 바꾸거나 앱을 지웠다 깔아도 그대로 이어집니다.</p><div id="kgG" style="min-height:44px;display:flex;justify-content:center"></div><button class="gr" id="kgX">나중에</button>')
      + '<p style="font-size:12px;text-align:center"><a href="/privacy" style="color:#8e8e93">개인정보처리방침</a> · <a href="/terms" style="color:#8e8e93">이용약관</a></p></div>';
    if (!acct && MODE === 'google') setTimeout(gButton, 0);
    sh.classList.add('on');
    const b = id => sh.querySelector('#' + id);
    if (b('kgIn')) b('kgIn').onclick = login; if (b('kgX')) b('kgX').onclick = close;
    if (b('kgSy')) b('kgSy').onclick = async () => { dirty = true; await push(); toast('저장했습니다') };
    if (b('kgLo')) b('kgLo').onclick = logout; if (b('kgDe')) b('kgDe').onclick = del;
  }
  function close() { sh.classList.remove('on') }
  function busy(on) { const x = sh.querySelector('#kgIn'); if (x) { x.disabled = on; x.style.opacity = on ? .5 : 1 } }
  let tt; function toast(m) { ts.textContent = m; ts.style.display = 'block'; clearTimeout(tt); tt = setTimeout(() => ts.style.display = 'none', 2600) }
  function esc(x) { return String(x || '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c])) }
  paint();
  if (acct) api('/api/acct/me').then(r => { if (r._st === 401) gone(); else if (r.ok) { acct.name = r.me.name || acct.name; acct.email = r.me.email || acct.email; _set.call(LS, K, JSON.stringify(acct)); paint(); pull(false) } });
})();
