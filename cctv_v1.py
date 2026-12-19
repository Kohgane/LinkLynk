# -*- coding: utf-8 -*-
"""CCTV 레이다 — 공공 지도와 승인된 수사관용 사설 CCTV 정보
   - 공공 CCTV: 행안부 전국CCTV표준데이터 → cctv_cam (격자 0.005° 색인)
   - 사설 CCTV: 승인된 형사들이 현장에서 찾아 올리는 비공개 층 → cctv_priv
   - 가입: 신청(경찰 메일·소속·계급) → 관리자 승인. 승인 전에는 공공 정보만 조회.
   - 승인된 수사관의 주변 조회를 cctv_log에 기록한다.
"""
import csv, io, json, math, os, re, secrets, threading, time, zipfile
import urllib.request, urllib.parse
from flask import Blueprint, request, jsonify, Response

cctv_bp = Blueprint("cctv", __name__)
HERE = os.path.dirname(os.path.abspath(__file__))
G = 200.0                       # 격자: 1/200도 ≈ 위도 555m
DAY_CAP = 400                   # 한 사람 하루 조회 상한
OK_MAIL = ("police.go.kr",)     # 경찰 메일만 신청 가능
_ST = {"load": "", "at": 0}


def _cn():
    import psycopg2
    return psycopg2.connect(os.environ["DATABASE_URL"])


def _kv(k):
    with _cn() as cn, cn.cursor() as c:
        c.execute("select v from cctv_kv where k=%s", (k,))
        r = c.fetchone()
        return r[0] if r else None


def _kv_set(k, v):
    with _cn() as cn, cn.cursor() as c:
        c.execute("insert into cctv_kv(k,v) values(%s,%s) on conflict(k) do update set v=excluded.v", (k, v))


def _admin_ok():
    k = request.headers.get("X-CT-Admin") or request.args.get("k") or ""
    a = _kv("admin") or ""
    return bool(a) and secrets.compare_digest(k, a)


def _user():
    tok = request.headers.get("X-CT") or ""
    if len(tok) < 20:
        return None
    with _cn() as cn, cn.cursor() as c:
        c.execute("""select id,status,name,org,rnk,q_today,q_day,via,extract(day from now()-verified_at),
                            extract(day from now()-created_at),invites_left from cctv_user where tok=%s""", (tok,))
        r = c.fetchone()
        if not r:
            return None
        c.execute("update cctv_user set last_seen=now() where id=%s", (r[0],))
    return {"id": r[0], "status": r[1], "name": r[2], "org": r[3], "rnk": r[4], "q": r[5] or 0, "qd": r[6], "via": r[7],
            "vage": float(r[8]) if r[8] is not None else None, "dage": float(r[9] or 0), "inv": r[10] or 0}


def _investigator(u):
    # Review sessions are never police credentials, including previously issued tokens.
    return bool(u and u["status"] == "ok" and u.get("via") in ("mail", "invite"))


def _need_ok():
    u = _user()
    if not _investigator(u):
        return None, (jsonify(ok=False, err="승인된 계정만 볼 수 있습니다"), 403)
    return u, None


_ANON = {}       # 인증 안 한 일반 이용자: IP별 조회 수(분·일)


def _viewer():
    """공공 CCTV 지도는 누구나 본다(이미 공개된 행안부 자료). 인증한 수사관이면 계정을, 아니면 익명 표지를 준다."""
    u = _user()
    if _investigator(u):
        return u, None
    ip = (request.headers.get("X-Forwarded-For") or request.remote_addr or "?").split(",")[0].strip()
    now = time.time(); day = time.strftime("%Y-%m-%d")
    a = _ANON.get(ip)
    if not a or a["day"] != day:
        a = _ANON[ip] = {"day": day, "n": 0, "m": []}
    a["m"] = [t for t in a["m"] if now - t < 60]
    if len(a["m"]) >= 20 or a["n"] >= 300:
        return None, (jsonify(ok=False, err="조회가 너무 많습니다 — 잠시 뒤 다시 해 주세요"), 429)
    a["m"].append(now); a["n"] += 1
    if len(_ANON) > 50000:
        _ANON.clear()
    return {"id": None, "anon": True, "ip": ip}, None


def _log(uid, act, lat=None, lng=None):
    try:
        with _cn() as cn, cn.cursor() as c:
            c.execute("insert into cctv_log(uid,act,lat,lng) values(%s,%s,%s,%s)", (uid, act[:60], lat, lng))
    except Exception:
        pass


def _bump(u):
    with _cn() as cn, cn.cursor() as c:
        c.execute("""update cctv_user set q_today=case when q_day=current_date then q_today+1 else 1 end, q_day=current_date
                     where id=%s returning q_today""", (u["id"],))
        return c.fetchone()[0]


# ── 시군구 (kr_sigungu_geo.json, 2013 코드) ─────────────────────────────────
SIDO = {"11": "서울", "21": "부산", "22": "대구", "23": "인천", "24": "광주", "25": "대전", "26": "울산", "29": "세종",
        "31": "경기", "32": "강원", "33": "충북", "34": "충남", "35": "전북", "36": "전남", "37": "경북", "38": "경남", "39": "제주"}
_SG = []


def _sg_load():
    if _SG:
        return _SG
    d = json.load(open(os.path.join(HERE, "kr_sigungu_geo.json"), encoding="utf-8"))
    for f in d["features"]:
        g = f["geometry"]
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        rings = [p[0] for p in polys]
        xs = [x for r in rings for x, y in r]
        ys = [y for r in rings for x, y in r]
        p = f["properties"]
        _SG.append((min(xs), min(ys), max(xs), max(ys), rings, SIDO.get(p["code"][:2], ""), p["name"]))
    return _SG


def _inring(x, y, r):
    inside = False
    j = len(r) - 1
    for i in range(len(r)):
        xi, yi = r[i]
        xj, yj = r[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi:
            inside = not inside
        j = i
    return inside


def sgg_of(lat, lng):
    for x0, y0, x1, y1, rings, sido, name in _sg_load():
        if x0 <= lng <= x1 and y0 <= lat <= y1 and any(_inring(lng, lat, r) for r in rings):
            return sido, name
    return "", ""


# ── 공공 CCTV 적재 ───────────────────────────────────────────────────────────
COLS = {"org": ["관리기관명"], "road": ["소재지도로명주소"], "jibun": ["소재지지번주소"], "purpose": ["설치목적구분"],
        "cnt": ["카메라대수"], "dir": ["촬영방면정보"], "ym": ["설치연월", "설치년월"], "phone": ["관리기관전화번호"],
        "lat": ["WGS84위도", "위도"], "lng": ["WGS84경도", "경도"]}


def _decode(b):
    for enc in ("utf-8-sig", "cp949", "euc-kr"):
        try:
            return b.decode(enc)
        except Exception:
            continue
    return b.decode("utf-8", "replace")


def _rows_from_csv(text):
    rd = csv.reader(io.StringIO(text))
    head = [h.strip().replace(" ", "") for h in next(rd)]
    ix = {}
    for k, names in COLS.items():
        for n in names:
            if n in head:
                ix[k] = head.index(n)
                break
    if "lat" not in ix or "lng" not in ix:
        raise ValueError("머리줄에 위경도 칸이 없음: %s" % head[:20])
    for r in rd:
        g = lambda k: (r[ix[k]].strip() if k in ix and ix[k] < len(r) else "")
        yield [g("org"), g("road"), g("jibun"), g("purpose"), g("cnt"), g("dir"), g("ym"), g("phone"), g("lat"), g("lng")]


def _norm(row):
    org, road, jibun, purpose, cnt, dr, ym, phone, la, lo = (list(row) + [""] * 10)[:10]
    try:
        la, lo = float(la), float(lo)
    except Exception:
        return None
    if not (33 < la < 39 and 124 < lo < 132):
        return None
    try:
        cnt = int(float(cnt or 0))
    except Exception:
        cnt = 0
    return (int(math.floor(la * G)), int(math.floor(lo * G)), la, lo, org[:80], purpose[:40], cnt, road[:200], jibun[:200],
            dr[:120], re.sub(r"[^0-9\-]", "", phone)[:20], ym[:10])


def _insert(rows, reset=False):
    from psycopg2.extras import execute_values
    n = 0
    with _cn() as cn, cn.cursor() as c:
        if reset:
            c.execute("truncate cctv_cam restart identity")
        buf = []
        for r in rows:
            t = _norm(r)
            if not t:
                continue
            buf.append(t)
            if len(buf) >= 2000:
                execute_values(c, "insert into cctv_cam(gy,gx,lat,lng,org,purpose,cnt,addr,jibun,dir,phone,ym) values %s", buf)
                n += len(buf)
                buf = []
        if buf:
            execute_values(c, "insert into cctv_cam(gy,gx,lat,lng,org,purpose,cnt,addr,jibun,dir,phone,ym) values %s", buf)
            n += len(buf)
    return n


def _fill_sgg():
    """시군구가 빈 줄에 시군구를 채운다(관리기관 전화 묶음·관할 표시용)."""
    with _cn() as cn, cn.cursor() as c:
        c.execute("select id,lat,lng from cctv_cam where sgg is null")
        rows = c.fetchall()
        up = []
        for i, la, lo in rows:
            s, n = sgg_of(la, lo)
            up.append((("%s %s" % (s, n)).strip() or "?", i))
            if len(up) >= 5000:
                c.executemany("update cctv_cam set sgg=%s where id=%s", up)
                cn.commit()
                up = []
        if up:
            c.executemany("update cctv_cam set sgg=%s where id=%s", up)


SRC = ["https://file.localdata.go.kr/file/download/cctv_info/info", "https://file.localdata.go.kr/file/cctv_info/info"]


def _fetch(u):
    rq = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
                                            "Referer": "https://www.data.go.kr/data/15075538/fileData.do", "Accept": "*/*"})
    return urllib.request.urlopen(rq, timeout=120).read()


_SGC = {}


def _sgg_fast(la, lo):
    k = (round(la, 3), round(lo, 3))
    if k not in _SGC:
        s, n = sgg_of(la, lo)
        _SGC[k] = ("%s %s" % (s, n)).strip() or "?"
    return _SGC[k]


def _stream_insert(fh):
    """CSV 를 줄 단위로 흘려 넣는다(메모리 적게). 시군구도 넣으면서 채운다."""
    from psycopg2.extras import execute_values
    rd = csv.reader(fh)
    head = [h.strip().replace(" ", "").lstrip("\ufeff") for h in next(rd)]
    ix = {}
    for k, names in COLS.items():
        for nm in names:
            if nm in head:
                ix[k] = head.index(nm)
                break
    if "lat" not in ix or "lng" not in ix:
        raise ValueError("머리줄에 위경도 칸이 없음: %s" % head[:20])
    n, buf = 0, []
    cn = _cn()
    try:
        c = cn.cursor()
        c.execute("truncate cctv_cam restart identity")
        for r in rd:
            g = lambda k: (r[ix[k]].strip() if k in ix and ix[k] < len(r) else "")
            t = _norm([g("org"), g("road"), g("jibun"), g("purpose"), g("cnt"), g("dir"), g("ym"), g("phone"), g("lat"), g("lng")])
            if not t:
                continue
            buf.append(t + (_sgg_fast(t[2], t[3]),))
            if len(buf) >= 3000:
                execute_values(c, "insert into cctv_cam(gy,gx,lat,lng,org,purpose,cnt,addr,jibun,dir,phone,ym,sgg) values %s", buf)
                n += len(buf)
                buf = []
                if n % 30000 == 0:
                    _kv_set("load", "진행 중 %d행" % n)
        if buf:
            execute_values(c, "insert into cctv_cam(gy,gx,lat,lng,org,purpose,cnt,addr,jibun,dir,phone,ym,sgg) values %s", buf)
            n += len(buf)
        cn.commit()
    finally:
        cn.close()
    return n


def _load_bg():
    import tempfile
    log = []
    try:
        lk = _kv("lock") or "0"
        if time.time() - float(lk) < 1800:
            return
        _kv_set("lock", str(time.time()))
        _kv_set("load", "진행 중 — 내려받는 중")
        path = None
        for u in SRC:
            try:
                rq = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
                                                        "Referer": "https://file.localdata.go.kr/file/cctv_info/info", "Accept": "*/*"})
                rs = urllib.request.urlopen(rq, timeout=180)
                fd, tmp = tempfile.mkstemp(prefix="cctv_", dir="/tmp")
                size = 0
                with os.fdopen(fd, "wb") as f:
                    while True:
                        ch = rs.read(1 << 20)
                        if not ch:
                            break
                        f.write(ch)
                        size += len(ch)
                head = open(tmp, "rb").read(600)
                log.append("%s %dB" % (u[-40:], size))
                if head[:2] == b"PK" or (b"<html" not in head.lower() and b"," in head):
                    path = tmp
                    break
                os.remove(tmp)
            except Exception as e:
                log.append("%s ✗ %s" % (u[-40:], str(e)[:120]))
        if not path:
            _kv_set("load", "실패 · " + " / ".join(log))
            return
        _kv_set("load", "진행 중 — 넣는 중 · " + " / ".join(log))
        n = 0
        if open(path, "rb").read(2) == b"PK":
            z = zipfile.ZipFile(path)
            for nm in z.namelist():
                if nm.lower().endswith(".csv"):
                    raw = z.open(nm).read(4000)
                    enc = "utf-8-sig"
                    try:
                        raw.decode("utf-8")
                    except UnicodeDecodeError:
                        enc = "cp949"
                    n += _stream_insert(io.TextIOWrapper(z.open(nm), encoding=enc, errors="replace", newline=""))
                    break
        else:
            raw = open(path, "rb").read(4000)
            enc = "utf-8-sig"
            try:
                raw.decode("utf-8")
            except UnicodeDecodeError:
                enc = "cp949"
            with open(path, encoding=enc, errors="replace", newline="") as fh:
                n = _stream_insert(fh)
        os.remove(path)
        _kv_set("load", "OK %d행 · %s · %s" % (n, time.strftime("%Y-%m-%d %H:%M"), " / ".join(log)))
    except Exception as e:
        _kv_set("load", "오류 %s · %s" % (str(e)[:200], " / ".join(log)))
    finally:
        try:
            _kv_set("lock", "0")
        except Exception:
            pass


@cctv_bp.route("/cctv/api/admin/load", methods=["POST", "GET"])
def ad_load():
    if not _admin_ok():
        return jsonify(ok=False), 403
    threading.Thread(target=_load_bg, daemon=True).start()
    return jsonify(ok=True)


@cctv_bp.route("/cctv/api/admin/rows", methods=["POST", "OPTIONS"])
def ad_rows():
    """브라우저로 받은 CSV 를 조각내 올리는 길: {reset:bool, csv:"..."} 또는 {rows:[[...]]}, 마지막 조각에 done:true"""
    if request.method == "OPTIONS":
        return _cors(Response(""))
    if not _admin_ok():
        return _cors(jsonify(ok=False)), 403
    j = request.get_json(force=True, silent=True) or {}
    if j.get("csv"):
        rows = list(_rows_from_csv(j["csv"]))
    else:
        rows = j.get("rows") or []
    n = _insert(rows, reset=bool(j.get("reset")))
    if j.get("done"):
        threading.Thread(target=_fill_sgg, daemon=True).start()
    return _cors(jsonify(ok=True, n=n))


def _cors(r):
    r.headers["Access-Control-Allow-Origin"] = "*"
    r.headers["Access-Control-Allow-Headers"] = "Content-Type, X-CT-Admin"
    r.headers["Access-Control-Allow-Methods"] = "POST, OPTIONS"
    return r


@cctv_bp.route("/cctv/api/admin/state")
def ad_state():
    if not _admin_ok():
        return jsonify(ok=False), 403
    with _cn() as cn, cn.cursor() as c:
        c.execute("select count(*), count(*) filter (where sgg is null) from cctv_cam")
        n, nos = c.fetchone()
        c.execute("""select u.id,u.name,u.org,u.rnk,u.email,u.phone,u.status,u.created_at,u.approved_at,u.last_seen,u.note,u.via,u.hold_reason,v.name
                     from cctv_user u left join cctv_user v on v.id=u.inviter order by (u.status in ('held','pending')) desc, u.created_at desc limit 300""")
        us = [dict(zip(["id", "name", "org", "rnk", "email", "phone", "status", "created", "approved", "seen", "note", "via", "why", "inviter"],
                       [x.isoformat() if hasattr(x, "isoformat") else x for x in r])) for r in c.fetchall()]
        c.execute("select u.name, l.act, l.lat, l.lng, l.at from cctv_log l left join cctv_user u on u.id=l.uid order by l.id desc limit 80")
        lg = [[a, b, cc, d, e.isoformat()] for a, b, cc, d, e in c.fetchall()]
    return jsonify(ok=True, cams=n, nosgg=nos, load=_kv("load") or "", users=us, log=lg)


@cctv_bp.route("/cctv/api/admin/user", methods=["POST"])
def ad_user():
    if not _admin_ok():
        return jsonify(ok=False), 403
    j = request.get_json(force=True, silent=True) or {}
    st = j.get("status")
    if st not in ("ok", "blocked", "pending", "held"):
        return jsonify(ok=False, err="status")
    uid = int(j.get("id") or 0)
    with _cn() as cn, cn.cursor() as c:
        c.execute("update cctv_user set status=%s, note=coalesce(%s,note), approved_at=case when %s='ok' then now() else approved_at end where id=%s",
                  (st, j.get("note"), st, uid))
        if st == "ok":
            c.execute("update cctv_user set hold_reason=null where id=%s", (uid,))
        if st == "blocked":                            # 막힌 사람을 초대한 사람도 함께 멈춰 세우고, 그 사람이 뿌린 안 쓴 초대장은 거둔다
            c.execute("""update cctv_user set status='held', hold_reason='초대한 사람이 차단됨'
                         where id=(select inviter from cctv_user where id=%s) and status='ok'""", (uid,))
            c.execute("delete from cctv_inv where by_user=%s and used_by is null", (uid,))
    return jsonify(ok=True)


# ── 신청·내 상태 ────────────────────────────────────────────────────────────
REVERIFY_DAYS = 180


def _hash(code, tok):
    import hashlib
    return hashlib.sha256(("%s|%s" % (code, tok)).encode()).hexdigest()


def _send_mail(to, subject, html):
    """구글 Apps Script 중계로 보낸다(주소·비밀값은 cctv_kv 의 relay_url, relay_sig). 성공하면 True."""
    url, sig = _kv("relay_url"), _kv("relay_sig")
    if not url or not sig:
        return False
    try:
        body = json.dumps({"k": sig, "to": to, "subject": subject, "html": html}).encode()
        rq = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
        return urllib.request.urlopen(rq, timeout=30).read().decode()[:10].strip() == "ok"
    except Exception:
        return False


def _mail_code(uid, tok, email):
    code = "%06d" % secrets.randbelow(1000000)
    with _cn() as cn, cn.cursor() as c:
        c.execute("update cctv_user set mail_hash=%s, mail_at=now(), mail_tries=0 where id=%s", (_hash(code, tok), uid))
    html = ("<div style='font-family:sans-serif;font-size:15px;line-height:1.7'>CCTV 레이다 인증번호입니다.<br>"
            "<b style='font-size:28px;letter-spacing:6px'>%s</b><br>15분 안에 앱에 넣어 주세요.<br>"
            "<span style='color:#888;font-size:12px'>직접 신청하지 않았다면 이 메일은 무시하세요.</span></div>") % code
    return _send_mail(email, "[CCTV 레이다] 인증번호 %s" % code, html)


@cctv_bp.route("/cctv/api/apply", methods=["POST"])
def apply():
    j = request.get_json(force=True, silent=True) or {}
    f = {k: (str(j.get(k) or "").strip())[:80] for k in ("name", "org", "rnk", "email", "phone")}
    inv = re.sub(r"[^A-Z0-9]", "", str(j.get("invite") or "").upper())[:12]
    if not all(f.values()):
        return jsonify(ok=False, err="빈 칸 없이 적어 주세요")
    if f["email"].lower().split("@")[-1] not in OK_MAIL:
        return jsonify(ok=False, err="경찰 메일(@police.go.kr)로만 신청할 수 있습니다")
    if not j.get("agree"):
        return jsonify(ok=False, err="이용 수칙에 동의해 주세요")
    tok = secrets.token_urlsafe(32)
    with _cn() as cn, cn.cursor() as c:
        c.execute("select count(*) from cctv_user where created_at > now() - interval '1 hour'")
        if c.fetchone()[0] > 30:
            return jsonify(ok=False, err="신청이 몰렸습니다. 잠시 뒤에 다시")
        by = None
        if inv:
            c.execute("select i.by_user from cctv_inv i join cctv_user u on u.id=i.by_user where i.code=%s and i.used_by is null and u.status='ok' and u.via in ('mail','invite')", (inv,))
            r = c.fetchone()
            if not r:
                return jsonify(ok=False, err="초대 코드가 맞지 않거나 이미 쓰였습니다")
            by = r[0]
        c.execute("""insert into cctv_user(tok,name,org,rnk,email,phone,status,via,inviter,invites_left)
                     values(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) returning id""",
                  (tok, f["name"], f["org"], f["rnk"], f["email"].lower(), re.sub(r"[^0-9\-]", "", f["phone"]),
                   "ok" if by else "verify", "invite" if by else "mail", by,
                   1 if by else 3))
        uid = c.fetchone()[0]
        if by:
            c.execute("update cctv_inv set used_by=%s, used_at=now() where code=%s", (uid, inv))
        if by:
            c.execute("update cctv_user set verified_at=now() where id=%s", (uid,))
    _log(uid, "apply:" + ("inv" if by else "mail"))
    if by:
        return jsonify(ok=True, tok=tok, status="ok")
    sent = _mail_code(uid, tok, f["email"].lower())
    return jsonify(ok=True, tok=tok, status="verify", sent=sent)


@cctv_bp.route("/cctv/api/verify", methods=["POST"])
def verify():
    tok = request.headers.get("X-CT") or ""
    code = re.sub(r"\D", "", str((request.get_json(force=True, silent=True) or {}).get("code") or ""))
    with _cn() as cn, cn.cursor() as c:
        c.execute("select id,mail_hash,mail_at,mail_tries,status from cctv_user where tok=%s", (tok,))
        r = c.fetchone()
        if not r or r[4] not in ("verify", "reverify"):
            return jsonify(ok=False, err="인증할 계정이 없습니다")
        uid, h, at, tries, st = r
        if (tries or 0) >= 5:
            return jsonify(ok=False, err="5번 틀렸습니다. 인증번호를 다시 받아 주세요")
        c.execute("select now() - %s > interval '15 minutes'", (at,))
        if not h or c.fetchone()[0]:
            return jsonify(ok=False, err="인증번호가 만료됐습니다. 다시 받아 주세요")
        if not secrets.compare_digest(h, _hash(code, tok)):
            c.execute("update cctv_user set mail_tries=coalesce(mail_tries,0)+1 where id=%s", (uid,))
            return jsonify(ok=False, err="인증번호가 맞지 않습니다")
        c.execute("update cctv_user set status='ok', verified_at=now(), mail_hash=null where id=%s", (uid,))
    _log(uid, "verified")
    return jsonify(ok=True)


@cctv_bp.route("/cctv/api/resend", methods=["POST"])
def resend():
    tok = request.headers.get("X-CT") or ""
    with _cn() as cn, cn.cursor() as c:
        c.execute("select id,email,status,mail_at from cctv_user where tok=%s", (tok,))
        r = c.fetchone()
        if not r or r[2] not in ("verify", "reverify"):
            return jsonify(ok=False, err="인증할 계정이 없습니다")
        if r[3]:
            c.execute("select now() - %s < interval '60 seconds'", (r[3],))
            if c.fetchone()[0]:
                return jsonify(ok=False, err="1분 뒤에 다시 받을 수 있습니다")
    return jsonify(ok=_mail_code(r[0], tok, r[1]))


@cctv_bp.route("/cctv/api/me")
def me():
    u = _user()
    if not u:
        return jsonify(ok=False, status="none")
    if u["status"] == "ok" and not _investigator(u):
        return jsonify(ok=True, status="public", invites=0)
    st = u["status"]
    if st == "ok" and u.get("via") == "mail" and u.get("vage") is not None and u["vage"] > REVERIFY_DAYS:
        tok = request.headers.get("X-CT") or ""
        with _cn() as cn, cn.cursor() as c:                       # 6개월마다 경찰 메일로 다시 확인(퇴직·전출 거르기)
            c.execute("update cctv_user set status='reverify' where id=%s returning email", (u["id"],))
            em = c.fetchone()[0]
        _mail_code(u["id"], tok, em)
        st = "reverify"
    return jsonify(ok=True, status=st, name=u["name"], org=u["org"], rnk=u["rnk"], invites=u.get("inv", 0))


@cctv_bp.route("/cctv/api/delete", methods=["POST"])
def delete_me():
    """계정 삭제: 신청 정보·조회 기록·초대장을 지우고, 팀에 남긴 사설 CCTV는 작성자 표시만 뗀다."""
    u = _user()
    if not u:
        return jsonify(ok=False, err="계정이 없습니다")
    with _cn() as cn, cn.cursor() as c:
        c.execute("update cctv_priv set by_user=null where by_user=%s", (u["id"],))
        c.execute("delete from cctv_inv where by_user=%s and used_by is null", (u["id"],))
        c.execute("delete from cctv_log where uid=%s", (u["id"],))
        c.execute("delete from cctv_user where id=%s", (u["id"],))
    return jsonify(ok=True)


@cctv_bp.route("/cctv/icon-<int:n>.png")
def icon(n):
    from cctv_icons import png
    b = png(n)
    if not b:
        return "", 404
    rs = Response(b, mimetype="image/png")
    rs.headers["Cache-Control"] = "public, max-age=86400"
    return rs


@cctv_bp.route("/cctv/privacy")
def privacy_page():
    return Response(_PRIVACY, mimetype="text/html")


@cctv_bp.route("/cctv/manifest.json")
def manifest():
    return jsonify(name="CCTV 레이다", short_name="CCTV 레이다", start_url="/cctv", scope="/cctv", display="standalone",
                   background_color="#0b1220", theme_color="#0b1220", lang="ko",
                   icons=[{"src": "/cctv/icon-192.png", "sizes": "192x192", "type": "image/png"},
                          {"src": "/cctv/icon-512.png", "sizes": "512x512", "type": "image/png"},
                          {"src": "/cctv/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}])


_PRIVACY = """<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>개인정보처리방침 · CCTV 레이다</title><style>
:root{--bg:#fafaf7;--fg:#1d1d1f;--mu:#5c5c63;--ln:#e3e1da;--ac:#0b5cad}
@media (prefers-color-scheme:dark){:root{--bg:#0d1117;--fg:#e6edf3;--mu:#9aa4ae;--ln:#2a313a;--ac:#6cb6ff}}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.75 -apple-system,"Apple SD Gothic Neo","Noto Sans KR",system-ui,sans-serif}
main{max-width:720px;margin:0 auto;padding:28px max(18px,env(safe-area-inset-right)) 60px max(18px,env(safe-area-inset-left))}
h1{font-size:24px;margin:0 0 4px}h2{font-size:17px;margin:28px 0 6px;color:var(--ac)}small{color:var(--mu)}
table{border-collapse:collapse;width:100%;font-size:14.5px}td,th{border:1px solid var(--ln);padding:7px 9px;text-align:left;vertical-align:top}ul{padding-left:20px}
</style></head><body><main>
<h1>개인정보처리방침</h1><small>CCTV 레이다 · 시행일 2026년 12월 15일</small>
<h2>1. 운영자</h2><p>고우진 (KOHGANE) · 문의 cigua7134@gmail.com</p>
<h2>2. 받는 정보와 쓰는 곳</h2><table>
<tr><th>정보</th><th>쓰는 곳</th><th>보관</th></tr>
<tr><td>이름 · 계급 · 소속 · 경찰 메일 · 휴대폰</td><td>수사기관 소속 확인(메일 인증번호 발송), 오남용 시 연락</td><td>계정 삭제 때까지</td></tr>
<tr><td>비인증 이용자의 IP 주소·요청 시각 및 횟수</td><td>분당·일별 요청 한도 적용</td><td>서버 메모리에서 관리하며 프로세스 종료 또는 카운터 초기화 시 삭제</td></tr>
<tr><td>승인된 수사관의 조회 기록(조회한 지점 좌표·시각·반경)</td><td>하루 조회 한도, 이상 조회 자동 멈춤, 오남용 확인</td><td>계정 삭제 때까지</td></tr>
<tr><td>사설 CCTV 등록 내용(장소·관리자 연락처·카메라 번호·메모)</td><td>승인된 수사관끼리 공유</td><td>등록자가 지우거나 운영자가 정리할 때까지</td></tr>
<tr><td>현재 위치(‘내 위치’를 누를 때만)</td><td>지도를 그 자리로 옮김 — 서버에 따로 저장하지 않음(승인된 수사관이 주변을 조회하면 조회 지점이 기록됨)</td><td>저장 안 함</td></tr>
</table>
<h2>3. 밖으로 넘기는 정보</h2><p>팔거나 광고에 쓰지 않습니다. 인증번호 메일은 Google(Gmail)을 거쳐 보내고, 데이터는 Supabase(데이터베이스)·Render(서버)에 저장됩니다. 주소 검색어는 네이버 지역검색에 보냅니다. 법령에 따른 요청이 있을 때만 수사기관에 제공합니다.</p>
<h2>4. 공공 CCTV 정보</h2><p>행정안전부 전국CCTV표준데이터(공공데이터, 지자체 입력)를 그대로 보여 줍니다. 개인정보가 아닙니다.</p>
<h2>5. 계정 삭제</h2><p>앱 오른쪽 위 ✉(내 계정) › <b>계정 삭제</b>를 누르면 신청 정보·조회 기록·초대장이 바로 지워집니다. 내가 등록한 사설 CCTV는 팀 자료라 남되 작성자 표시가 떨어집니다. 메일로 요청해도 지워 드립니다.</p>
<h2>6. 이용 대상</h2><p>공공 CCTV 지도와 관리기관 연락처는 인증 없이 이용할 수 있습니다. 사설 CCTV 정보 조회·등록은 승인된 수사관만 할 수 있습니다. 만 14세 미만은 쓸 수 없습니다.</p>
</main></body></html>"""


@cctv_bp.route("/cctv/api/invite", methods=["GET", "POST"])
def invite():
    u, bad = _need_ok()
    if bad:
        return bad
    with _cn() as cn, cn.cursor() as c:
        if request.method == "POST":
            if (u.get("dage") or 0) < 3:
                return jsonify(ok=False, err="가입 3일 뒤부터 초대할 수 있습니다")
            c.execute("update cctv_user set invites_left=invites_left-1 where id=%s and invites_left>0 returning invites_left", (u["id"],))
            if not c.fetchone():
                return jsonify(ok=False, err="남은 초대장이 없습니다")
            code = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(8))
            c.execute("insert into cctv_inv(code,by_user) values(%s,%s)", (code, u["id"]))
            _log(u["id"], "invite+")
        c.execute("""select i.code, i.created_at, v.name, v.org from cctv_inv i left join cctv_user v on v.id=i.used_by
                     where i.by_user=%s order by i.created_at desc""", (u["id"],))
        rows = [{"code": a, "at": b.strftime("%m-%d"), "used": ("%s %s○○" % (d or "", (nm or "")[:1])) if nm else ""}
                for a, b, nm, d in c.fetchall()]
        c.execute("select invites_left from cctv_user where id=%s", (u["id"],))
        left = c.fetchone()[0]
    return jsonify(ok=True, left=left, list=rows)


def _watch(u, lat, lng):
    """이상하면 스스로 멈춘다: 한 시간 60회 넘게, 하루 3개 넘는 시도를 넘나들면 'held'."""
    with _cn() as cn, cn.cursor() as c:
        c.execute("select count(*) from cctv_log where uid=%s and act like 'near%%' and at > now() - interval '1 hour'", (u["id"],))
        hr = c.fetchone()[0]
        c.execute("select lat,lng from cctv_log where uid=%s and act like 'near%%' and at > now() - interval '24 hours' and lat is not null", (u["id"],))
        sidos = {sgg_of(a, b)[0] for a, b in c.fetchall()}
        sidos.add(sgg_of(lat, lng)[0])
        sidos.discard("")
        why = ""
        if hr > 60:
            why = "한 시간 조회 %d회" % hr
        elif len(sidos) > 3:
            why = "하루에 %d개 시도 조회(%s)" % (len(sidos), ",".join(sorted(sidos)))
        if why:
            c.execute("update cctv_user set status='held', hold_reason=%s where id=%s", (why, u["id"]))
        return why


# ── 조회 ─────────────────────────────────────────────────────────────────────
def _dist(a, b, c, d):
    R = 6371000.0
    p1, p2 = math.radians(a), math.radians(c)
    dp, dl = p2 - p1, math.radians(d - b)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


@cctv_bp.route("/cctv/api/near")
def near():
    u, bad = _viewer()
    if bad:
        return bad
    try:
        lat, lng = float(request.args["lat"]), float(request.args["lng"])
        r = max(50, min(1000, int(request.args.get("r", 300))))
    except Exception:
        return jsonify(ok=False, err="좌표")
    if not u.get("anon"):
        cap = 50 if (u.get("dage") or 0) < 7 else DAY_CAP           # 첫 1주는 하루 50회
        if _bump(u) > cap:
            return jsonify(ok=False, err="오늘 조회 한도(%d회)를 넘었습니다" % cap), 429
        why = _watch(u, lat, lng)
        if why:
            _log(u["id"], "held:" + why[:40], lat, lng)
            return jsonify(ok=False, err="이상 조회로 잠시 멈췄습니다 — 관리자 확인 뒤 풀립니다"), 403
        _log(u["id"], "near:%d" % r, lat, lng)
    dy = r / 111320.0
    dx = r / (111320.0 * math.cos(math.radians(lat)))
    gy0, gy1 = int(math.floor((lat - dy) * G)), int(math.floor((lat + dy) * G))
    gx0, gx1 = int(math.floor((lng - dx) * G)), int(math.floor((lng + dx) * G))
    out, priv = [], []
    with _cn() as cn, cn.cursor() as c:
        c.execute("""select id,lat,lng,org,purpose,cnt,addr,jibun,dir,phone,ym,sgg from cctv_cam
                     where gy between %s and %s and gx between %s and %s""", (gy0, gy1, gx0, gx1))
        grp = {}                                       # 한 자리에 카메라마다 한 줄씩 올린 지자체가 많다 → 한 곳으로 묶고 대수를 더한다
        for i, la, lo, org, pur, cnt, addr, jib, dr, ph, ym, csg in c.fetchall():
            d = _dist(lat, lng, la, lo)
            os_ = _org_sido(org)
            if os_ and csg and csg != "?" and not csg.startswith(os_):
                continue                               # 좌표를 잘못 넣은 줄(서울시청 앞에 오산시청 CCTV 같은 것)은 뺀다
            if d <= r:
                k = (round(la, 6), round(lo, 6), org, addr or jib, pur, dr)
                if k in grp:
                    grp[k]["cnt"] += cnt or 1
                    continue
                grp[k] = {"id": i, "lat": la, "lng": lo, "d": round(d), "org": org, "pur": pur, "cnt": cnt or 1, "addr": addr or jib,
                          "jibun": jib, "dir": dr, "tel": ph, "ym": ym}
        out = list(grp.values())
        if u.get("anon"):                              # 사설 CCTV(수사관이 올린 점주 연락처 등)는 인증한 수사관에게만
            c.execute("select 1 where false")
        else:
          c.execute("""select p.id,p.lat,p.lng,p.place,p.contact,p.cam_no,p.memo,p.created_at,u.org,u.rnk,u.name from cctv_priv p
                     left join cctv_user u on u.id=p.by_user
                     where not p.hidden and p.lat between %s and %s and p.lng between %s and %s""",
                  (lat - dy, lat + dy, lng - dx, lng + dx))
        for i, la, lo, pl, ct, cam, memo, at, uorg, urnk, unm in c.fetchall():
            d = _dist(lat, lng, la, lo)
            if d <= r:
                priv.append({"id": i, "lat": la, "lng": lo, "d": round(d), "place": pl, "contact": ct, "cam": cam, "memo": memo,
                             "at": at.strftime("%Y-%m-%d"), "by": " ".join(x for x in (uorg, urnk, (unm or "")[:1] + "○○") if x)})
        sido, sgg = sgg_of(lat, lng)
    # 관할: 반경 안 CCTV 관리기관을 대수로 센다(옛 행정경계보다 정확). 전화는 그 기관이 가장 많이 적은 번호.
    by = {}
    for o in out:
        if not o["org"]:
            continue
        b = by.setdefault(o["org"], {"org": o["org"], "n": 0, "tels": {}, "near": 9e9})
        b["n"] += o["cnt"] or 1
        b["near"] = min(b["near"], o["d"])
        if o["tel"]:
            b["tels"][o["tel"]] = b["tels"].get(o["tel"], 0) + 1
    tels = sorted(by.values(), key=lambda b: (-b["n"], b["near"]))[:4]
    tels = [{"org": b["org"], "n": b["n"], "tel": max(b["tels"], key=b["tels"].get) if b["tels"] else ""} for b in tels]
    gov = ""
    near150 = {}
    for o in out:
        if o["d"] <= 150 and o["org"]:
            near150[o["org"]] = near150.get(o["org"], 0) + (o["cnt"] or 1)
    if near150:
        gov = max(near150, key=near150.get)
    out.sort(key=lambda x: x["d"])
    priv.sort(key=lambda x: x["d"])
    psgg = sgg
    m = re.search(r"([가-힣]+[시군구])청?$", (gov or "").replace(" ", " ").strip())
    if m:
        psgg = m.group(1)                              # 경계가 옛것이라 틀릴 때가 있어, 경찰관서 찾기는 관리 지자체 이름을 쓴다
    return jsonify(ok=True, cams=out[:400], priv=priv, pub=bool(u.get("anon")), sido=sido, sgg=sgg, gov=gov, ctl=tels, police=_police(lat, lng, sido, psgg, out))


_PC = {}
_SIDO_FULL = [("서울", "서울"), ("부산", "부산"), ("대구", "대구"), ("인천", "인천"), ("광주광역", "광주"), ("대전", "대전"), ("울산", "울산"),
              ("세종", "세종"), ("경기", "경기"), ("강원", "강원"), ("충청북", "충북"), ("충북", "충북"), ("충청남", "충남"), ("충남", "충남"),
              ("전라북", "전북"), ("전북", "전북"), ("전라남", "전남"), ("전남", "전남"), ("경상북", "경북"), ("경북", "경북"),
              ("경상남", "경남"), ("경남", "경남"), ("제주", "제주")]


def _org_sido(org):
    o = (org or "").strip()
    for a, b in _SIDO_FULL:
        if o.startswith(a):
            return b
    return ""


def _police(lat, lng, sido, sgg, cams):
    """가까운 경찰서·지구대·파출소 — 네이버 지역검색. 동 이름은 근처 CCTV 지번주소에서 뽑는다."""
    dong = ""
    for c in cams[:20]:
        m = re.search(r"\s([가-힣0-9]+(동|읍|면|가))(\s|$)", c.get("jibun") or "")
        if m:
            dong = m.group(1)
            break
    key = (sgg, dong)
    if key in _PC and time.time() - _PC[key][0] < 86400:
        res = _PC[key][1]
    else:
        res = []
        try:
            import pig_local
            seen = set()
            for q in [x for x in ("%s %s 지구대" % (sgg, dong), "%s %s 파출소" % (sgg, dong), "%s %s 경찰서" % (sido, sgg)) if x.strip()]:
                for it in pig_local._naver("local", q.strip(), 5):
                    t = pig_local._strip(it.get("title"))
                    cat = it.get("category") or ""
                    if not t or t in seen or not re.search(r"(경찰서|지구대|파출소|치안센터|경찰청)$", t) or "점" in t[-3:]:
                        continue
                    seen.add(t)
                    res.append({"name": t, "tel": it.get("telephone", ""), "road": it.get("roadAddress", ""),
                                "lat": int(it.get("mapy", 0)) / 1e7, "lng": int(it.get("mapx", 0)) / 1e7})
        except Exception:
            pass
        _PC[key] = (time.time(), res)
    for p in res:
        p["d"] = round(_dist(lat, lng, p["lat"], p["lng"])) if p.get("lat") else None
    return sorted(res, key=lambda p: p["d"] if p["d"] is not None else 9e9)[:6]


@cctv_bp.route("/cctv/api/priv", methods=["POST"])
def priv_add():
    u, bad = _need_ok()
    if bad:
        return bad
    j = request.get_json(force=True, silent=True) or {}
    try:
        lat, lng = float(j["lat"]), float(j["lng"])
    except Exception:
        return jsonify(ok=False, err="좌표")
    f = {k: (str(j.get(k) or "").strip())[:200] for k in ("place", "contact", "cam", "memo")}
    if not f["place"]:
        return jsonify(ok=False, err="설치 장소를 적어 주세요")
    with _cn() as cn, cn.cursor() as c:
        c.execute("insert into cctv_priv(lat,lng,place,contact,cam_no,memo,by_user) values(%s,%s,%s,%s,%s,%s,%s) returning id",
                  (lat, lng, f["place"], f["contact"], f["cam"], f["memo"], u["id"]))
        pid = c.fetchone()[0]
    _log(u["id"], "priv+%d" % pid, lat, lng)
    return jsonify(ok=True, id=pid)


@cctv_bp.route("/cctv/api/priv/<int:pid>", methods=["DELETE"])
def priv_del(pid):
    u, bad = _need_ok()
    if bad:
        return bad
    with _cn() as cn, cn.cursor() as c:
        c.execute("update cctv_priv set hidden=true where id=%s and by_user=%s", (pid, u["id"]))
        n = c.rowcount
    _log(u["id"], "priv-%d" % pid)
    return jsonify(ok=bool(n))


@cctv_bp.route("/cctv/api/cam/<int:cid>")
def cam_one(cid):
    u, bad = _viewer()
    if bad:
        return bad
    with _cn() as cn, cn.cursor() as c:
        c.execute("select lat,lng from cctv_cam where id=%s", (cid,))
        r = c.fetchone()
    return jsonify(ok=bool(r), lat=r[0] if r else None, lng=r[1] if r else None)


# ── 화면 ─────────────────────────────────────────────────────────────────────
@cctv_bp.route("/cctv")
@cctv_bp.route("/cctv/")
def page():
    rs = Response(open(os.path.join(HERE, "static", "cctv", "index.html"), encoding="utf-8").read(), mimetype="text/html")
    rs.headers["X-Robots-Tag"] = "noindex, nofollow"
    rs.headers["Cache-Control"] = "no-cache"
    return rs


@cctv_bp.route("/cctv/admin")
def admin_page():
    rs = Response(open(os.path.join(HERE, "static", "cctv", "admin.html"), encoding="utf-8").read(), mimetype="text/html")
    rs.headers["X-Robots-Tag"] = "noindex, nofollow"
    rs.headers["Cache-Control"] = "no-store"
    return rs


@cctv_bp.route("/cctv/api/geo")
def geo():
    """주소·건물·상호 → 좌표. 네이버 지역검색 먼저(국내), 없으면 화면이 /api/gg/geo 로 넘어간다."""
    u, bad = _viewer()
    if bad:
        return bad
    q = (request.args.get("q") or "").strip()[:80]
    items = []
    if q:
        try:
            import pig_local
            for it in pig_local._naver("local", q, 5):
                x, y = int(it.get("mapx") or 0), int(it.get("mapy") or 0)
                if x and y:
                    items.append({"lat": y / 1e7, "lng": x / 1e7, "name": pig_local._strip(it.get("title")),
                                  "sub": (it.get("roadAddress") or it.get("address") or "")[:70]})
        except Exception:
            pass
    return jsonify(ok=True, items=items)
