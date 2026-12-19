# 고가네 앱 계정 — 「Apple로 로그인」(아이폰 앱 안 네이티브) → 사람마다 기록을 서버에 쌓는다.
# 앱(껍데기)이 Apple 신분 토큰(JWT)을 넘기면 애플 공개키로 검증하고 우리 세션 토큰을 준다.
# 기록은 앱별(sky·majak·hwatu·fly·gottago·dwaeji…) 기록을 동기화하며 하늘 사진은 기기에만 둔다.
# 계정 삭제(App Store 5.1.1(v))는 기록·세션·계정을 지우고, APPLE_P8 가 있으면 애플 토큰도 철회한다.
import os, json, time, base64, secrets, threading, re
import requests
from flask import Blueprint, request, jsonify, send_from_directory
from cryptography.hazmat.primitives.asymmetric import rsa, padding, ec
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

ac_bp = Blueprint("acct", __name__)
APPS = ("sky", "majak", "hwatu", "fly", "gottago", "dwaeji", "gogabridj")
AUD = tuple("org.kohgane." + s for s in ("samesky", "majak", "hwatu", "earthflight", "gottago", "dwaeji", "gogabridj"))
_JW = {"t": 0, "k": {}}
_GJ = {"t": 0, "k": {}}
GOOGLE_CLIENT = "375617927860-2unofc57pan31mj7vd7upg7iv0pa4hsv.apps.googleusercontent.com"
_PAGES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "kg")
_READY = [False]
MAX_KV = 400_000


def _cn():
    import psycopg2
    cn = psycopg2.connect(os.environ["DATABASE_URL"])
    if not _READY[0]:
        with cn, cn.cursor() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS kg_users(id bigserial primary key, sub text unique not null,
                         email text, name text, aud text, rtok text, created timestamptz default now(), seen timestamptz default now())""")
            c.execute("""CREATE TABLE IF NOT EXISTS kg_sess(tok text primary key, uid bigint not null,
                         created timestamptz default now())""")
            c.execute("""CREATE TABLE IF NOT EXISTS kg_kv(uid bigint not null, app text not null, data jsonb not null,
                         ts double precision not null, primary key(uid, app))""")
        _READY[0] = True
    return cn


def _b64d(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _apple_keys(force=False):
    if force or time.time() - _JW["t"] > 3600 or not _JW["k"]:
        r = requests.get("https://appleid.apple.com/auth/keys", timeout=10).json()
        _JW["k"] = {k["kid"]: k for k in r.get("keys", [])}; _JW["t"] = time.time()
    return _JW["k"]


def verify_apple(tok):
    h, p, s = tok.split(".")
    hd = json.loads(_b64d(h)); pl = json.loads(_b64d(p))
    if hd.get("alg") != "RS256": raise ValueError("alg")
    k = _apple_keys().get(hd.get("kid")) or _apple_keys(True).get(hd.get("kid"))
    if not k: raise ValueError("kid")
    pub = rsa.RSAPublicNumbers(int.from_bytes(_b64d(k["e"]), "big"), int.from_bytes(_b64d(k["n"]), "big")).public_key()
    pub.verify(_b64d(s), (h + "." + p).encode(), padding.PKCS1v15(), hashes.SHA256())
    if pl.get("iss") != "https://appleid.apple.com": raise ValueError("iss")
    if pl.get("aud") not in AUD: raise ValueError("aud")
    if float(pl.get("exp", 0)) < time.time() - 60: raise ValueError("exp")
    return pl


def _google_keys(force=False):
    if force or time.time() - _GJ["t"] > 3600 or not _GJ["k"]:
        r = requests.get("https://www.googleapis.com/oauth2/v3/certs", timeout=10).json()
        _GJ["k"] = {k["kid"]: k for k in r.get("keys", [])}; _GJ["t"] = time.time()
    return _GJ["k"]


def verify_google(tok):
    h, p, s = tok.split(".")
    hd = json.loads(_b64d(h)); pl = json.loads(_b64d(p))
    if hd.get("alg") != "RS256": raise ValueError("alg")
    k = _google_keys().get(hd.get("kid")) or _google_keys(True).get(hd.get("kid"))
    if not k: raise ValueError("kid")
    pub = rsa.RSAPublicNumbers(int.from_bytes(_b64d(k["e"]), "big"), int.from_bytes(_b64d(k["n"]), "big")).public_key()
    pub.verify(_b64d(s), (h + "." + p).encode(), padding.PKCS1v15(), hashes.SHA256())
    if pl.get("iss") not in ("accounts.google.com", "https://accounts.google.com"): raise ValueError("iss")
    if pl.get("aud") != GOOGLE_CLIENT: raise ValueError("aud")
    if float(pl.get("exp", 0)) < time.time() - 60: raise ValueError("exp")
    return pl


@ac_bp.route("/api/acct/google", methods=["POST"])
def google_login():
    j = request.get_json(silent=True) or {}
    try:
        pl = verify_google(j.get("cred") or "")
    except Exception as e:
        return jsonify(ok=False, err="구글 확인 실패 (%s)" % str(e)[:40]), 401
    cn = _cn()
    try:
        with cn, cn.cursor() as cur:
            cur.execute("""INSERT INTO kg_users(sub, email, name, aud) VALUES(%s,%s,%s,'google')
                           ON CONFLICT (sub) DO UPDATE SET seen=now(),
                             email=COALESCE(NULLIF(EXCLUDED.email,''), kg_users.email),
                             name=COALESCE(NULLIF(EXCLUDED.name,''), kg_users.name)
                           RETURNING id, email, name""", ("g:" + pl["sub"], (pl.get("email") or "")[:120], (pl.get("name") or "")[:40]))
            uid, em, nm = cur.fetchone()
            tok = secrets.token_urlsafe(32)
            cur.execute("INSERT INTO kg_sess(tok, uid) VALUES(%s,%s)", (tok, uid))
    finally:
        cn.close()
    return jsonify(ok=True, tok=tok, me={"name": nm or "", "email": em or ""})


@ac_bp.route("/privacy")
def kg_privacy():
    return send_from_directory(_PAGES_DIR, "privacy.html")


@ac_bp.route("/terms")
def kg_terms():
    return send_from_directory(_PAGES_DIR, "terms.html")


@ac_bp.route("/support")
def kg_support():
    return send_from_directory(_PAGES_DIR, "support.html")


def _uid(cur):
    t = request.headers.get("X-KG-Auth") or ""
    if not t: return None
    cur.execute("SELECT uid FROM kg_sess WHERE tok=%s", (t,))
    r = cur.fetchone()
    return r[0] if r else None


# ── 애플 토큰 철회용(선택) — 렌더 환경변수 APPLE_P8 · APPLE_KEY_ID · APPLE_TEAM_ID 가 있을 때만 ──
def _client_secret(aud):
    p8 = os.environ.get("APPLE_P8", ""); kid = os.environ.get("APPLE_KEY_ID", ""); team = os.environ.get("APPLE_TEAM_ID", "")
    if not (p8 and kid and team): return None
    key = serialization.load_pem_private_key("\n".join(l.strip() for l in p8.strip().splitlines() if l.strip()).encode(), None)
    e = lambda d: base64.urlsafe_b64encode(json.dumps(d, separators=(",", ":")).encode()).rstrip(b"=").decode()
    m = e({"alg": "ES256", "kid": kid}) + "." + e({"iss": team, "iat": int(time.time()), "exp": int(time.time()) + 3000,
                                                    "aud": "https://appleid.apple.com", "sub": aud})
    r, s = decode_dss_signature(key.sign(m.encode(), ec.ECDSA(hashes.SHA256())))
    return m + "." + base64.urlsafe_b64encode(r.to_bytes(32, "big") + s.to_bytes(32, "big")).rstrip(b"=").decode()


def _exchange(code, aud):
    cs = _client_secret(aud)
    if not (cs and code): return None
    try:
        r = requests.post("https://appleid.apple.com/auth/token", timeout=10, data={
            "client_id": aud, "client_secret": cs, "code": code, "grant_type": "authorization_code"}).json()
        return r.get("refresh_token")
    except Exception:
        return None


def _revoke(rtok, aud):
    cs = _client_secret(aud)
    if not (cs and rtok): return
    try:
        requests.post("https://appleid.apple.com/auth/revoke", timeout=10, data={
            "client_id": aud, "client_secret": cs, "token": rtok, "token_type_hint": "refresh_token"})
    except Exception:
        pass


@ac_bp.route("/kg/acct.js")
def acct_js():
    r = send_from_directory(os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "kg"), "acct.js")
    r.headers["Cache-Control"] = "no-cache"
    return r


@ac_bp.route("/api/acct/apple", methods=["POST"])
def apple_login():
    j = request.get_json(silent=True) or {}
    try:
        pl = verify_apple(j.get("token") or "")
    except Exception as e:
        return jsonify(ok=False, err="애플 확인 실패 (%s)" % str(e)[:40]), 401
    name = (j.get("name") or "").strip()[:40]
    email = (pl.get("email") or j.get("email") or "")[:120]
    cn = _cn()
    try:
        with cn, cn.cursor() as cur:
            cur.execute("""INSERT INTO kg_users(sub, email, name, aud) VALUES(%s,%s,%s,%s)
                           ON CONFLICT (sub) DO UPDATE SET seen=now(),
                             email=COALESCE(NULLIF(EXCLUDED.email,''), kg_users.email),
                             name=COALESCE(NULLIF(EXCLUDED.name,''), kg_users.name)
                           RETURNING id, email, name""", (pl["sub"], email, name, pl["aud"]))
            uid, em, nm = cur.fetchone()
            tok = secrets.token_urlsafe(32)
            cur.execute("INSERT INTO kg_sess(tok, uid) VALUES(%s,%s)", (tok, uid))
    finally:
        cn.close()
    code = j.get("code")
    if code:  # 철회용 리프레시 토큰은 뒤에서 받아 둔다
        def _bg(uid=uid, code=code, aud=pl["aud"]):
            rt = _exchange(code, aud)
            if rt:
                c2 = _cn()
                try:
                    with c2, c2.cursor() as cur: cur.execute("UPDATE kg_users SET rtok=%s WHERE id=%s", (rt, uid))
                finally:
                    c2.close()
        threading.Thread(target=_bg, daemon=True).start()
    return jsonify(ok=True, tok=tok, me={"name": nm or "", "email": em or ""})


@ac_bp.route("/api/acct/me")
def me():
    cn = _cn()
    try:
        with cn, cn.cursor() as cur:
            uid = _uid(cur)
            if not uid: return jsonify(ok=False), 401
            cur.execute("UPDATE kg_users SET seen=now() WHERE id=%s RETURNING name, email", (uid,))
            nm, em = cur.fetchone()
            cur.execute("SELECT app, ts FROM kg_kv WHERE uid=%s", (uid,))
            return jsonify(ok=True, me={"name": nm or "", "email": em or ""}, apps={a: t for a, t in cur.fetchall()})
    finally:
        cn.close()


def _sync_data(app, data):
    """Also protect devices still running a cached version of the sync client."""
    if not isinstance(data, dict):
        return None
    if app != "sky":
        return {k: v for k, v in data.items() if not k.startswith(("sky_", "skf_"))}
    clean = {}
    for key, value in data.items():
        if not isinstance(value, str):
            continue
        if key in ("sky_lang", "sky_theme", "sky_lastc", "sky_seenhelp", "skf_min", "skf_snd", "skf_stats"):
            if "data:image" not in value.lower():
                clean[key] = value
        elif re.fullmatch(r"sky_\d{4}-\d{2}", key):
            try:
                month = json.loads(value)
            except (ValueError, RecursionError):
                continue
            if not isinstance(month, dict):
                continue
            days = {}
            for day, entry in month.items():
                if not re.fullmatch(r"[1-9]|[12]\d|3[01]", day) or not isinstance(entry, dict):
                    continue
                colors = entry.get("c")
                if not isinstance(colors, list) or len(colors) != 3 or not all(
                        isinstance(c, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", c) for c in colors):
                    continue
                hour = entry.get("h")
                days[day] = {"c": colors, "h": hour if type(hour) is int and 0 <= hour < 24 else 0}
            clean[key] = json.dumps(days, separators=(",", ":"))
    return clean


@ac_bp.route("/api/acct/kv", methods=["GET", "POST"])
def kv():
    cn = _cn()
    try:
        with cn, cn.cursor() as cur:
            uid = _uid(cur)
            if not uid: return jsonify(ok=False), 401
            if request.method == "GET":
                app = (request.args.get("app") or "")[:20]
                # Older SameSky clients clear local thumbnails before applying server data.
                if app == "sky" and request.args.get("format") != "2":
                    return jsonify(ok=False, err="refresh_required"), 409
                cur.execute("SELECT data, ts FROM kg_kv WHERE uid=%s AND app=%s", (uid, app))
                r = cur.fetchone()
                return jsonify(ok=True, data=_sync_data(app, r[0]) if r else None, ts=r[1] if r else 0)
            j = request.get_json(silent=True) or {}
            app = (j.get("app") or "")[:20]; data = j.get("data")
            if app not in APPS or not isinstance(data, dict): return jsonify(ok=False, err="bad"), 400
            raw = json.dumps(_sync_data(app, data), ensure_ascii=False)
            if len(raw) > MAX_KV: return jsonify(ok=False, err="너무 크다"), 413
            ts = float(j.get("ts") or time.time())
            cur.execute("""INSERT INTO kg_kv(uid, app, data, ts) VALUES(%s,%s,%s,%s)
                           ON CONFLICT (uid, app) DO UPDATE SET data=EXCLUDED.data, ts=EXCLUDED.ts
                           WHERE kg_kv.ts <= EXCLUDED.ts""", (uid, app, raw, ts))
            return jsonify(ok=True, ts=ts)
    finally:
        cn.close()


@ac_bp.route("/api/acct/logout", methods=["POST"])
def logout():
    cn = _cn()
    try:
        with cn, cn.cursor() as cur:
            cur.execute("DELETE FROM kg_sess WHERE tok=%s", (request.headers.get("X-KG-Auth") or "",))
        return jsonify(ok=True)
    finally:
        cn.close()


@ac_bp.route("/api/acct/delete", methods=["POST"])
def delete():
    cn = _cn()
    try:
        with cn, cn.cursor() as cur:
            uid = _uid(cur)
            if not uid: return jsonify(ok=False), 401
            cur.execute("SELECT rtok, aud FROM kg_users WHERE id=%s", (uid,))
            rt, aud = cur.fetchone()
            cur.execute("DELETE FROM kg_kv WHERE uid=%s", (uid,))
            cur.execute("DELETE FROM kg_sess WHERE uid=%s", (uid,))
            cur.execute("DELETE FROM kg_users WHERE id=%s", (uid,))
        if rt: threading.Thread(target=_revoke, args=(rt, aud), daemon=True).start()
        return jsonify(ok=True)
    finally:
        cn.close()


# 각 앱 화면에 계정 스크립트를 붙인다(파일마다 고치지 않고 한곳에서)
_PAGES = ("/sky", "/majak", "/hwatu", "/fly", "/gottago", "/dwaeji")


@ac_bp.after_app_request
def _inject(resp):
    try:
        if resp.status_code != 200 or "text/html" not in (resp.content_type or ""): return resp
        p = request.path
        if not p.startswith(_PAGES) or p.startswith(("/fly/tiles", "/hwatu/duel", "/majak/race.html")): return resp
        if getattr(resp, "direct_passthrough", False): resp.direct_passthrough = False
        body = resp.get_data(as_text=True)
        if "/kg/acct.js" in body: return resp
        i = body.lower().rfind("</body>")
        tag = '<script src="/kg/acct.js?v=2" defer></script>'
        resp.set_data(body[:i] + tag + body[i:] if i >= 0 else body + tag)
    except Exception:
        pass
    return resp
