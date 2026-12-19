# -*- coding: utf-8 -*-
"""GottaGo — Restroom Finder (해외 전용 웹앱)
   toilets_world/<city>.json 을 도시 단위 지연 로드. toilet.py 는 건드리지 않는다.
"""
import json, math, os, threading
import re as _re0
from flask import Blueprint, request, jsonify, Response, send_from_directory

gg_bp = Blueprint("gottago", __name__)
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "tools", "toilets_world")
_cache, _lock = {}, threading.Lock()
_meta = None
_msig = -1
# 중국 도시: 오라클(cn 엣지)에서 모으는 대로 렌더가 직접 당겨 온다 — 블루호스트·깃 커밋 없이 새 도시가 붙는다
EXTRA = "/tmp/gg_world_extra"
CN_SRC = os.environ.get("GG_CN_SRC", "https://cn.kohganemultishop.org/_ggcn_q8v3/")


def _cn_sync_once():
    import urllib.request as _u
    global _meta
    os.makedirs(EXTRA, exist_ok=True)
    get = lambda u: _u.urlopen(_u.Request(u, headers={"User-Agent": "GottaGo/1.0"}), timeout=30).read()
    idx = json.loads(get(CN_SRC))
    added = 0
    for it in idx:
        nm = it.get("name") or ""
        if not nm.endswith(".meta.json"):
            continue
        key = nm[:-10]
        if os.path.exists(os.path.join(DATA, key + ".meta.json")):
            continue                                   # 깃에 이미 있는 도시는 깃 것을 쓴다
        mp = os.path.join(EXTRA, nm)
        try:
            m = json.loads(get(CN_SRC + nm))
            if int(m.get("count") or 0) < 30 or len(m.get("bbox") or []) != 4:
                continue
            old = json.load(open(mp, encoding="utf-8")) if os.path.exists(mp) else None
            if old and old.get("count") == m.get("count") and os.path.exists(os.path.join(EXTRA, key + ".json")):
                continue
            rows = json.loads(get(CN_SRC + key + ".json"))
            if not isinstance(rows, list) or not all(isinstance(r, dict) and "lat" in r and "lng" in r for r in rows[:50]):
                continue
            with open(os.path.join(EXTRA, key + ".json.%d.tmp" % os.getpid()), "w", encoding="utf-8") as f:
                json.dump(rows, f, ensure_ascii=False)
            os.replace(os.path.join(EXTRA, key + ".json.%d.tmp" % os.getpid()), os.path.join(EXTRA, key + ".json"))
            with open(mp, "w", encoding="utf-8") as f:
                json.dump(m, f, ensure_ascii=False)
            with _lock:
                _cache.pop(key, None)
            added += 1
        except Exception:
            continue
    for it in idx:                                     # GGPLUS1210: 좌변기·유무료·편의점·약국 덧입힘(모든 도시)
        nm = it.get("name") or ""
        if not (nm.endswith(".plus.json") or nm.endswith(".metax.json")):
            continue
        mp = os.path.join(EXTRA, nm)
        sig = "%s|%s" % (it.get("mtime"), it.get("size"))
        try:
            if os.path.exists(mp) and open(mp + ".sig").read() == sig:
                continue
        except Exception:
            pass
        try:
            j = json.loads(get(CN_SRC + nm))
            if not isinstance(j, dict):
                continue
            tmp = mp + ".%d.tmp" % os.getpid()
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(j, f, ensure_ascii=False)
            os.replace(tmp, mp)
            with open(mp + ".sig", "w") as f:
                f.write(sig)
            with _lock:
                _cache.pop(nm.split(".")[0], None)
                _PLUS.pop(nm.split(".")[0], None)
            added += 1
        except Exception:
            continue
    if added:
        _meta = None
    return added


def _cn_sync_loop():
    import time as _t
    _t.sleep(20)
    while True:
        try:
            _cn_sync_once()
        except Exception:
            pass
        _t.sleep(3600)                                 # 1시간마다 — 오라클이 새로 모은 덧입힘을 빨리 받는다


threading.Thread(target=_cn_sync_loop, daemon=True).start()


def metas():
    global _meta, _msig
    try:
        sig = len([f for f in os.listdir(EXTRA) if f.endswith((".meta.json", ".metax.json"))])
    except Exception:
        sig = 0
    if _meta is None or sig != _msig:
        _msig = sig
        out, seen = [], set()
        for d in (DATA, EXTRA):
            try:
                for f in sorted(os.listdir(d)):
                    if f.endswith(".meta.json") and f not in seen:
                        try:
                            out.append(json.load(open(os.path.join(d, f), encoding="utf-8")))
                            seen.add(f)
                        except Exception:
                            pass
            except Exception:
                pass
        for m in out:                                   # GGPLUS1210: 범위 넓힌 도시(후쿠오카 등)
            try:
                x = json.load(open(os.path.join(EXTRA, m["key"] + ".metax.json"), encoding="utf-8"))
                if len(x.get("bbox") or []) == 4:
                    m["bbox"] = x["bbox"]
                    m["count"] = max(int(m.get("count") or 0), int(m.get("count") or 0) + int(x.get("count") or 0))
            except Exception:
                pass
        _meta = out
    return _meta


def city_at(lat, lng):
    """좌표가 속한 도시. 없으면 가장 가까운 도시와 거리(km)."""
    best, bd = None, 1e18
    for m in metas():
        s, w, n, e = m["bbox"]
        if s <= lat <= n and w <= lng <= e:
            return m, 0.0
        clat, clng = (s + n) / 2.0, (w + e) / 2.0
        dy = (clat - lat) * 111.32
        dx = (clng - lng) * 111.32 * math.cos(math.radians(lat))
        d = math.hypot(dx, dy)
        if d < bd:
            bd, best = d, m
    return best, bd


def _pmt(key):
    try:
        return os.path.getmtime(os.path.join(EXTRA, key + ".plus.json"))
    except Exception:
        return 0


_CMT = {}


def load(key):
    with _lock:
        if key in _cache and _CMT.get(key) != _pmt(key):   # 다른 워커가 덧입힘을 새로 받았으면 다시 읽는다
            _cache.pop(key, None)
        if key not in _cache:
            _CMT[key] = _pmt(key)
            p = os.path.join(DATA, "%s.json" % key)
            if not os.path.exists(p):
                p = os.path.join(EXTRA, "%s.json" % key)
            try:
                _cache[key] = json.load(open(p, encoding="utf-8"))
            except Exception:
                _cache[key] = []
            _cache[key] = _plus_merge(key, _cache[key])
            if len(_cache) > 6:                      # 메모리 보호: 6개 도시만 상주
                for k in list(_cache)[:-6]:
                    _cache.pop(k, None)
        return _cache[key]


_PLUS = {}
_JUNK = _re0.compile(r"水果|鲜花|五金|日用|便利店|超市|小卖|烟酒|杂货|批发|副食|文具|母婴|服装|维修|修理|ร้าน|ซ่อม|repair|hardware|bakery|pharmacy", _re0.I)
SEATCC = {"CN", "HK", "MO", "TW", "JP", "TH", "VN", "SG"}       # 쪼그려 변기가 흔한 곳 — 좌변기 여부를 보여 준다
FREE_CC = {"CN", "JP", "TW", "HK", "MO", "SG", "KR", "US", "CA", "AU"}   # 공중화장실이 보통 무료
PAID_CC = {"FR", "IT", "ES", "CZ", "VN", "DE", "AT", "CH", "NL"}   # 태국은 몰·역이 무료라 빼두고 모름으로   # 공중화장실이 유료인 경우가 흔함


def plus(key):
    mt = _pmt(key)
    hit = _PLUS.get(key)
    if not hit or hit[0] != mt:                       # 워커마다 따로 돌아서, 파일 시각으로 새것인지 본다
        try:
            hit = (mt, json.load(open(os.path.join(EXTRA, key + ".plus.json"), encoding="utf-8")))
        except Exception:
            hit = (mt, {})
        _PLUS[key] = hit
    return hit[1]


def _plus_merge(key, rows):
    px = plus(key)
    if not px:
        return rows
    tag = px.get("tag") or {}
    have = set()
    for r in rows:
        k5 = "%.5f,%.5f" % (r["lat"], r["lng"])
        x = tag.get(k5)
        if x:
            if x.get("seat"):
                r["seat"] = x["seat"]
            if x.get("feek"):
                r["feek"] = x["feek"]
        have.add((round(r["lat"], 4), round(r["lng"], 4)))
    for a in px.get("add") or []:
        k4 = (round(a["lat"], 4), round(a["lng"], 4))
        if k4 in have:
            continue
        have.add(k4)
        rows.append(a)
    return rows


def feek_of(t, cc):
    """유무료 표시: free/paid(확인) · cust(매장 손님용) · free?(보통 무료) · paid?(유료일 수 있음) · ''(모름)"""
    k = t.get("feek") or ""
    if k:
        return k
    if t.get("fee"):
        return "paid"
    if t.get("ty") == "poi":
        return "cust"
    if cc in FREE_CC:
        return "free?"
    if cc in PAID_CC:
        return "paid?"
    return ""


def seat_of(t, cc, srep):
    """좌변기: y(있음) · l(있을 듯) · n(쪼그려만) · ''(모름). 사용자 제보가 데이터를 이긴다."""
    v = srep.get("%.4f,%.4f" % (t["lat"], t["lng"])) if srep else None
    if v:
        if v.get("y", 0) > v.get("n", 0):
            return "y"
        if v.get("n", 0) > v.get("y", 0):
            return "n"
    return t.get("seat") or ""


def ident(r):
    """표시 라벨: name > near > addr 순"""
    return (r.get("name") or r.get("near") or r.get("addr") or "").strip()


# ── 사용자 제보: 신규 화장실 위치 (해외 전용, 국내 reports.json 과 분리)
import urllib.request, urllib.parse, datetime, re as _re

SB_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
SB_KEY = os.environ.get("SUPABASE_SERVICE_KEY", "") or os.environ.get("SUPABASE_KEY", "")
SB_BUCKET = os.environ.get("SUPABASE_BUCKET", "linklynk")
_REP, _rlock = None, threading.Lock()


def _sb(method, data=None):
    url = "%s/storage/v1/object/%s/gottago/reports_world.json" % (SB_URL, SB_BUCKET)
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", "Bearer " + SB_KEY)
    req.add_header("apikey", SB_KEY)
    if method != "GET":
        req.add_header("Content-Type", "application/json")
        req.add_header("x-upsert", "true")
    return urllib.request.urlopen(req, timeout=12).read()


def reps():
    global _REP
    if _REP is None:
        try:
            _REP = json.loads(_sb("GET"))
        except Exception:
            _REP = {"new": []}
        _REP.setdefault("new", [])
    return _REP


@gg_bp.route("/api/gg/report", methods=["POST"])
def gg_report():
    d = request.get_json(silent=True) or {}
    try:
        lat, lng = float(d.get("lat")), float(d.get("lng"))
    except Exception:
        return jsonify({"ok": False, "error": "bad coords"}), 400
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        return jsonify({"ok": False, "error": "bad coords"}), 400
    m, dist = city_at(lat, lng)
    if m is None or dist > 0:
        return jsonify({"ok": False, "error": "outside covered cities"}), 400
    if d.get("kind") == "seat":                       # 좌변기 있음/없음 제보(그 자리 화장실 좌표)
        v = "y" if d.get("v") == "y" else "n"
        k = "%.4f,%.4f" % (lat, lng)
        with _rlock:
            r = reps()
            sm = r.setdefault("seat", {})
            c = sm.setdefault(k, {"y": 0, "n": 0})
            c[v] = int(c.get(v, 0)) + 1
            if len(sm) > 20000:
                for kk in list(sm)[:2000]:
                    sm.pop(kk, None)
            try:
                _sb("POST", json.dumps(r, ensure_ascii=False).encode())
            except Exception:
                return jsonify({"ok": False, "error": "save failed"}), 502
        return jsonify({"ok": True, "seat": "y" if c["y"] > c["n"] else ("n" if c["n"] > c["y"] else "")})
    name = (d.get("name") or "").strip()[:40]
    fee = 1 if d.get("fee") else 0
    wc = 1 if d.get("wc") else 0
    with _rlock:
        r = reps()
        k = (round(lat, 4), round(lng, 4))
        r["new"] = [x for x in r["new"]
                    if (round(x["lat"], 4), round(x["lng"], 4)) != k]
        r["new"].append({"lat": round(lat, 6), "lng": round(lng, 6),
                         "name": name, "fee": fee,
                         "access": "휠체어" if wc else "",
                         "h24": 0, "ty": "user", "cc": m.get("cc", ""),
                         "city": m["key"],
                         "ts": datetime.datetime.utcnow().strftime("%Y-%m-%d")})
        r["new"] = r["new"][-4000:]
        try:
            _sb("POST", json.dumps(r, ensure_ascii=False).encode())
        except Exception:
            return jsonify({"ok": False, "error": "save failed"}), 502
    return jsonify({"ok": True, "count": len(r["new"])})


# ── 한국(서울 포함 전국): 국내 앱용 toilet.py 데이터를 그대로 빌려 쓴다(읽기만) ──
def _in_kr(lat, lng):
    # 후쿠오카·쓰시마·시모노세키(위도 34.85 아래, 경도 129.2 동쪽)는 일본 — 예전엔 한국으로 잘못 잡혀 후쿠오카가 안 나왔다
    if lat < 34.85 and lng > 129.2:
        return False
    return 33.0 <= lat <= 38.7 and 124.5 <= lng <= 131.9


def _kr_near(lat, lng):
    try:
        import toilet
        rows = toilet.near_v2(lat, lng, n=20, mode="walk",
                              open_only=request.args.get("open") == "1")
    except Exception:
        return jsonify({"ok": False, "error": "kr data"}), 502
    free_only = request.args.get("free") == "1"
    acc_only = request.args.get("wc") == "1"
    pub_only = request.args.get("pub") == "1"
    _STORE = ("cafe", "ff", "mart", "rest", "cine")   # 뭘 사야 쓰기 편한 곳
    items = []
    for t in rows:
        acc = t.get("access") or ""
        if free_only and t.get("fee"):
            continue
        if acc_only and "휠체어" not in acc:
            continue
        if pub_only and t.get("ty") in _STORE:
            continue
        if t.get("dist", 0) > 4000 and items:
            break
        items.append({"lat": t["lat"], "lng": t["lng"], "label": ident(t),
                      "user": 1 if t.get("ty") == "user" else 0,
                      "poi": 1 if t.get("ty") in _STORE else 0,
                      "fee": t.get("fee", 0), "h24": t.get("h24", 0),
                      "wc": 1 if "휠체어" in acc else 0,
                      "baby": 1 if "기저귀" in acc else 0,
                      "dist": t.get("dist", 0), "walk": t.get("walk", 1),
                      "feek": "paid" if t.get("fee") else ("cust" if t.get("ty") in _STORE else "free?"),
                      "open": t.get("open", ""), "open_label": t.get("open_label", "")})
    # 공중화장실을 앞으로 — 매장 화장실은 200m 더 먼 것처럼(테스트플라이트 피드백: 뭘 사야 할 것 같아 부담)
    items.sort(key=lambda it: it["dist"] + (200 if it["poi"] else 0) + (1500 if it["open"] == "closed" else 0))
    try:
        total = len(toilet._load())
    except Exception:
        total = 0
    return jsonify({"ok": True, "covered": True, "city": "한국", "cc": "KR",
                    "total": total, "items": items})


@gg_bp.route("/api/gg/near")
def gg_near():
    try:
        lat = float(request.args.get("lat"))
        lng = float(request.args.get("lng"))
    except Exception:
        return jsonify({"ok": False, "error": "bad coords"}), 400
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        return jsonify({"ok": False, "error": "bad coords"}), 400
    if _in_kr(lat, lng):                              # 한국: 국내 데이터(toilet.py, 공공데이터+OSM)로 바로 답한다
        return _kr_near(lat, lng)
    m, dist = city_at(lat, lng)
    if m is None:
        return jsonify({"ok": False, "error": "no data"}), 404
    if dist > 0:
        return jsonify({"ok": True, "covered": False, "nearest": m["label"],
                        "nearest_km": int(dist), "items": [],
                        "cities": [x["label"] for x in metas()]})
    rows = list(load(m["key"]))
    try:
        rows += [x for x in reps()["new"] if x.get("city") == m["key"]]
    except Exception:
        pass
    coslat = math.cos(math.radians(lat))
    free_only = request.args.get("free") == "1"
    acc_only = request.args.get("wc") == "1"
    pub_only = request.args.get("pub") == "1"
    seat_only = request.args.get("seat") == "1"
    cc = m.get("cc", "")
    try:
        srep = reps().get("seat") or {}
    except Exception:
        srep = {}
    out = []
    for t in rows:
        if free_only and (t.get("fee") or feek_of(t, cc) in ("paid", "paid?")):
            continue
        if seat_only and cc in SEATCC and seat_of(t, cc, srep) not in ("y", "l"):
            continue
        if acc_only and "휠체어" not in (t.get("access") or ""):
            continue
        if pub_only and t.get("ty") == "poi":
            continue
        if t.get("ty") == "poi" and _JUNK.search(t.get("name") or ""):   # 과일가게·수리점 같은 가짜 '쇼핑몰'
            continue
        dy = (t["lat"] - lat) * 111320.0
        dx = (t["lng"] - lng) * 111320.0 * coslat
        d = math.hypot(dx, dy)
        if d < 4000:
            out.append((d, t))
    # 공중화장실을 앞으로 — 매장 안 화장실은 250m 더 먼 것처럼 친다(뭘 사야 하나 부담, 테스트플라이트 피드백)
    out.sort(key=lambda x: x[0] + (250 if x[1].get("ty") == "poi" else 0))
    items = []
    seenlb = set()
    for d, t in out:
        if len(items) >= 20:
            break
        lb = _re0.sub(r"(역|駅|站|\s*Station)역 · ", "역 · ", ident(t))   # '하카타 역역' → '하카타 역'
        if t.get("ty") == "poi" and lb:                # 같은 역·매장이 노선마다 여러 번 찍힌 것(300m 안 같은 이름)은 가까운 하나만
            if any(x[0] == lb and abs(x[1] - t["lat"]) < 0.003 and abs(x[2] - t["lng"]) < 0.0035 for x in seenlb):
                continue
            seenlb.add((lb, t["lat"], t["lng"]))
        items.append({"lat": t["lat"], "lng": t["lng"], "label": lb,
                      "user": 1 if t.get("ty") == "user" else 0,
                      "poi": 1 if t.get("ty") == "poi" else 0,
                      "fee": t.get("fee", 0), "h24": t.get("h24", 0),
                      "wc": 1 if "휠체어" in (t.get("access") or "") else 0,
                      "baby": 1 if "기저귀" in (t.get("access") or "") else 0,
                      "feek": feek_of(t, cc), "seat": seat_of(t, cc, srep) if cc in SEATCC else "",
                      "seatcc": 1 if cc in SEATCC else 0,
                      "dist": int(d), "walk": max(1, int(d / 75))})
    return jsonify({"ok": True, "covered": True, "city": m["label"],
                    "cc": cc, "total": len(rows), "items": items})


_PH_CACHE = {}
_OVP = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
        "https://maps.mail.ru/osm/tools/overpass/api/interpreter"]


def _ph_osm(lat, lng, rad=2500):
    q = ('[out:json][timeout:20];(nwr["amenity"="pharmacy"](around:%d,%f,%f);nwr["shop"="chemist"](around:%d,%f,%f);'
         'nwr["healthcare"="pharmacy"](around:%d,%f,%f););out center 120;') % (rad, lat, lng, rad, lat, lng, rad, lat, lng)
    data = ("data=" + urllib.parse.quote(q)).encode()
    for u in _OVP:
        try:
            rq = urllib.request.Request(u, data=data, headers={"User-Agent": "GottaGo/1.0 (+https://apps.kohganemultishop.org/gottago)"})
            els = json.load(urllib.request.urlopen(rq, timeout=22)).get("elements", [])
            out = []
            for e in els:
                tg = e.get("tags") or {}
                la = e.get("lat") or (e.get("center") or {}).get("lat")
                lo = e.get("lon") or (e.get("center") or {}).get("lon")
                if la is None:
                    continue
                oh = tg.get("opening_hours", "")
                out.append({"lat": la, "lng": lo, "label": tg.get("name:ko") or tg.get("name") or tg.get("name:en") or "",
                            "oh": oh[:60], "h24": 1 if oh.strip() == "24/7" else 0,
                            "rx": 1 if (tg.get("dispensing") == "yes" or tg.get("amenity") == "pharmacy") else 0,
                            "drug": 1 if tg.get("shop") == "chemist" else 0, "tel": tg.get("phone", "")[:20]})
            return out
        except Exception:
            continue
    return []


def _ph_naver(lat, lng):
    """한국: OSM 약국이 듬성듬성해서 네이버 지역검색(동네 이름 + 약국)으로 채운다. 좌표는 WGS84×1e7."""
    try:
        import pig_local
        rv = pig_local._nom("reverse", {"lat": lat, "lon": lng, "format": "jsonv2", "zoom": 16, "accept-language": "ko"})
        a = rv.get("address") or {}
        gu = a.get("borough") or a.get("city_district") or a.get("county") or a.get("city") or ""
        dong = a.get("quarter") or a.get("suburb") or a.get("neighbourhood") or a.get("village") or ""
        qs = [x for x in ["%s %s 약국" % (gu, dong), "%s 약국" % dong, "%s 24시 약국" % gu, "%s 약국" % gu] if x.strip() != "약국"]
        out, seen = [], set()
        for q in qs:
            try:
                for it in pig_local._naver("local", q.strip(), 5):
                    t = pig_local._strip(it.get("title"))
                    if not t or t in seen or "약국" not in t + (it.get("category") or ""):
                        continue
                    la, lo = int(it.get("mapy", 0)) / 1e7, int(it.get("mapx", 0)) / 1e7
                    if not (33 < la < 39 and 124 < lo < 132):
                        continue
                    seen.add(t)
                    out.append({"lat": la, "lng": lo, "label": t, "oh": "", "h24": 1 if "24" in t else 0, "rx": 1,
                                "tel": it.get("telephone", ""), "road": it.get("roadAddress", "")})
            except Exception:
                continue
        return out
    except Exception:
        return []


@gg_bp.route("/api/gg/pharm")
def gg_pharm():
    import time as _t
    try:
        lat = float(request.args.get("lat")); lng = float(request.args.get("lng"))
    except Exception:
        return jsonify({"ok": False, "error": "bad coords"}), 400
    key = "%.3f,%.3f" % (lat, lng)
    hit = _PH_CACHE.get(key)
    if hit and _t.time() - hit[0] < 6 * 3600:
        rows = hit[1]
    else:
        rows = _ph_osm(lat, lng)
        try:                                          # GGPLUS1210: 도시별로 미리 모은 약국(중국처럼 실시간 OSM 이 막히거나 빈 곳)
            cm, cd = city_at(lat, lng)
            if cm is not None and cd == 0:
                have = {(round(r["lat"], 4), round(r["lng"], 4)) for r in rows}
                rows += [r for r in (plus(cm["key"]).get("ph") or []) if (round(r["lat"], 4), round(r["lng"], 4)) not in have]
        except Exception:
            pass
        if _in_kr(lat, lng):
            have = {(round(r["lat"], 3), round(r["lng"], 3)) for r in rows}
            rows += [r for r in _ph_naver(lat, lng) if (round(r["lat"], 3), round(r["lng"], 3)) not in have]
        if len(_PH_CACHE) > 3000:
            _PH_CACHE.clear()
        if rows:
            _PH_CACHE[key] = (_t.time(), rows)
    coslat = math.cos(math.radians(lat))
    out = []
    for r in rows:
        d = math.hypot((r["lat"] - lat) * 111320.0, (r["lng"] - lng) * 111320.0 * coslat)
        if d < 4000:
            out.append(dict(r, dist=int(d), walk=max(1, int(d / 75))))
    out.sort(key=lambda x: x["dist"])
    if request.args.get("h24") == "1":
        out = [x for x in out if x["h24"]]
    return jsonify({"ok": True, "covered": True, "city": "", "total": len(rows), "items": out[:20], "kind": "pharm",
                    "cn": 1 if (18 < lat < 53.6 and 73.5 < lng < 135 and not (22.1 < lat < 22.6 and 113.8 < lng < 114.45)) else 0})


_GEOC = {}
_GUA = {"User-Agent": "GottaGo/1.0 (+https://apps.kohganemultishop.org/gottago; ciuga7134@gmail.com)"}


def _gjson(u, t=8):
    return json.load(urllib.request.urlopen(urllib.request.Request(u, headers=_GUA), timeout=t))


def _g_photon(q):
    out = []
    d = _gjson("https://photon.komoot.io/api/?" + urllib.parse.urlencode({"q": q, "limit": 5}))
    for f in d.get("features") or []:
        pr, co = f.get("properties") or {}, (f.get("geometry") or {}).get("coordinates") or []
        if len(co) == 2 and pr.get("name"):
            out.append({"lat": co[1], "lng": co[0], "name": pr["name"],
                        "sub": ", ".join(x for x in [pr.get("district"), pr.get("city"), pr.get("country")] if x)})
    return out


def _g_wikidata(q, lang):
    """위키데이터: '하카타역'·'신천지' 같은 한국어 이름도 바로 좌표로(역·명소·동네)."""
    d = _gjson("https://www.wikidata.org/w/api.php?" + urllib.parse.urlencode(
        {"action": "wbsearchentities", "search": q, "language": lang, "uselang": lang, "limit": 6, "format": "json"}))
    ids = [x["id"] for x in d.get("search") or []]
    if not ids:
        return []
    e = _gjson("https://www.wikidata.org/w/api.php?" + urllib.parse.urlencode(
        {"action": "wbgetentities", "ids": "|".join(ids), "props": "claims|labels|descriptions",
         "languages": lang + "|en", "format": "json"})).get("entities") or {}
    out = []
    for i in ids:
        x = e.get(i) or {}
        v = (((x.get("claims") or {}).get("P625") or [{}])[0].get("mainsnak") or {}).get("datavalue", {}).get("value") or {}
        if v.get("latitude") is None:
            continue
        lb = (x.get("labels") or {})
        ds = (x.get("descriptions") or {})
        out.append({"lat": v["latitude"], "lng": v["longitude"],
                    "name": (lb.get(lang) or lb.get("en") or {}).get("value", q),
                    "sub": ((ds.get(lang) or ds.get("en") or {}).get("value") or "")[:60]})
    return out


def _g_wiki(q, lang):
    """위키백과 본문 검색(띄어쓰기·표기 달라도 잡힘: '캐널시티 하카타' → '캐널 시티 하카타') + 문서 좌표."""
    d = _gjson("https://%s.wikipedia.org/w/api.php?" % lang + urllib.parse.urlencode(
        {"action": "query", "generator": "search", "gsrsearch": q, "gsrlimit": 6,
         "prop": "coordinates|description", "colimit": "max", "format": "json"}))
    pages = (d.get("query") or {}).get("pages") or {}
    out = []
    for pg in sorted(pages.values(), key=lambda x: x.get("index", 99)):
        co = (pg.get("coordinates") or [None])[0]
        if co:
            out.append({"lat": co["lat"], "lng": co["lon"], "name": pg.get("title", ""),
                        "sub": (pg.get("description") or "")[:60]})
    return out


def _g_nominatim(q):
    out = []
    for r in _gjson("https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(
            {"q": q, "format": "jsonv2", "limit": 5, "accept-language": "ko,en"})) or []:
        nm = (r.get("display_name") or "").split(",")
        out.append({"lat": float(r["lat"]), "lng": float(r["lon"]), "name": nm[0].strip(),
                    "sub": ", ".join(x.strip() for x in nm[1:4])})
    return out


@gg_bp.route("/api/gg/geo")
def gg_geo():
    """장소 이름 → 좌표 후보(최대 6). 한글이면 위키데이터(외국 역·명소의 한국어 이름) 먼저,
    그다음 포톤(오픈스트리트맵) → 노미나팀, 그래도 없으면 한국 안은 네이버 지역검색."""
    q = (request.args.get("q") or "").strip()[:80]
    if len(q) < 1:
        return jsonify({"ok": False, "error": "empty"}), 400
    try:
        nla, nlo = [float(x) for x in (request.args.get("near") or "").split(",")[:2]]
    except Exception:
        nla = nlo = None

    def _near(items):                                 # 지금 있는(보던) 곳에서 300km 안을 먼저 — '텐진'이면 후쿠오카 텐진
        if nla is None:
            return items
        return sorted(items, key=lambda o: 0 if (abs(o["lat"] - nla) < 2.7 and abs(o["lng"] - nlo) < 3.3) else 1)
    if q in _GEOC:
        return jsonify({"ok": True, "items": _near(_GEOC[q])})
    ko = bool(_re0.search(r"[가-힣]", q))
    lang = "ko" if ko else ("ja" if _re0.search(r"[ぁ-ゟ゠-ヿ]", q) else ("zh" if _re0.search(r"[一-鿿]", q) else "en"))
    out = []
    steps = ([("wd", lang), ("wk", lang), ("ph", None)] if ko else [("ph", None), ("wd", lang), ("wk", lang)]) + [("nm", None)]
    for k, a in steps:
        if len(out) >= 5:
            break
        try:
            if k == "wd":
                out += _g_wikidata(q, a)
            elif k == "wk":
                out += _g_wiki(q, a)
            elif k == "ph":
                out += _g_photon(q)
            elif not out:
                out += _g_nominatim(q)
        except Exception:
            continue
    if ko and len(out) < 2:
        try:
            import pig_local
            for it in pig_local._naver("local", q, 5):
                x, y = int(it.get("mapx") or 0), int(it.get("mapy") or 0)
                if x and y:
                    out.append({"lat": y / 1e7, "lng": x / 1e7, "name": pig_local._strip(it.get("title")),
                                "sub": (it.get("roadAddress") or it.get("address") or "")[:60]})
        except Exception:
            pass
    seen, items = set(), []
    for o in out:
        k = (round(o["lat"], 3), round(o["lng"], 3))
        if k in seen:
            continue
        seen.add(k)
        items.append(o)
    items = items[:6]
    if items:                                          # 빈 결과는 기억하지 않는다(일시 장애일 수 있음)
        if len(_GEOC) > 500:
            _GEOC.clear()
        _GEOC[q] = items
    return jsonify({"ok": True, "items": _near(items)})


@gg_bp.route("/api/gg/cities")
def gg_cities():
    try:
        import toilet
        kr = [{"key": "korea", "label": "서울·한국 전국", "cc": "KR", "count": len(toilet._load()), "lat": 37.5665, "lng": 126.978}]
    except Exception:
        kr = []
    return jsonify({"ok": True, "cities": kr + [
        {"key": m["key"], "label": m["label"], "cc": m.get("cc", ""),
         "count": m.get("count", 0),
         "lat": (m["bbox"][0] + m["bbox"][2]) / 2.0,
         "lng": (m["bbox"][1] + m["bbox"][3]) / 2.0} for m in metas()]})


@gg_bp.route("/gottago/manifest.json")
def gg_manifest():
    return jsonify({
        "name": "GottaGo - Restroom Finder",
        "short_name": "GottaGo",
        "start_url": "/gottago/",
        "scope": "/gottago/",
        "display": "standalone",
        "background_color": "#0b0f16",
        "theme_color": "#0b0f16",
        "orientation": "portrait",
        "icons": [
            {"src": "/gottago/icon-192.png", "sizes": "192x192", "type": "image/png",
             "purpose": "any"},
            {"src": "/gottago/icon-512.png", "sizes": "512x512", "type": "image/png",
             "purpose": "any"},
            {"src": "/gottago/maskable-512.png", "sizes": "512x512", "type": "image/png",
             "purpose": "maskable"}
        ]
    })


@gg_bp.route("/gottago/<path:fname>")
def gg_static(fname):
    return send_from_directory(os.path.join(HERE, "static", "gottago"), fname)


@gg_bp.route("/gottago/privacy")
def gg_privacy():
    return Response(PRIVACY, mimetype="text/html; charset=utf-8")


@gg_bp.route("/gottago")
@gg_bp.route("/gottago/")
def gg_page():
    k = _re.sub(r"[^0-9a-f]", "", os.environ.get("KAKAO_JS_KEY", ""))   # 카카오 JS 키(도메인 묶인 공개 키) — 없으면 거리뷰는 링크로만
    return Response(PAGE.replace("__KKEY__", k), mimetype="text/html; charset=utf-8")


PAGE = """<!doctype html><html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>GottaGo - Restroom Finder</title>
<meta name="description" content="Find the nearest public restroom in 40+ cities worldwide incl. Korea, China, Japan. Free, wheelchair-accessible filters and a map.">
<link rel="manifest" href="/gottago/manifest.json">
<meta name="theme-color" content="#0b0f16">
<link rel="apple-touch-icon" href="/gottago/icon-192.png">
<link rel="stylesheet" href="/gottago/lf/leaflet.css">
<style>
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
html,body{max-width:100%;overflow-x:hidden}
body{margin:0;background:#0b0f16;color:#e9eef5;font:15px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Noto Sans KR",sans-serif}
.wrap{max-width:660px;margin:0 auto;padding:18px 14px 40px;overflow-x:hidden}
#adRail{display:none}
@media(min-width:1040px){#adRail{display:block;position:fixed;top:90px;left:calc(50% + 350px);width:300px;max-height:620px;overflow:hidden;color:#7f8ea0}}
#adG{margin:16px 0 4px;color:#7f8ea0}
.hd{display:flex;align-items:center;gap:10px;margin:0 0 2px}
.hd img{width:36px;height:36px;border-radius:10px;flex:none}
.hd h1{font-size:18px;margin:0;letter-spacing:-.3px}
.back{background:#141a24;border:1px solid #24303f;color:#9fb0c2;border-radius:10px;
  width:36px;height:36px;font-size:17px;line-height:1;flex:none;display:none;cursor:pointer}
.back.on{display:block}
.sub{color:#7f8ea0;font-size:12.5px;margin:0 0 14px 46px}
button{font:inherit;cursor:pointer}
.go{width:100%;background:#1ab2aa;color:#04211f;border:0;border-radius:13px;padding:15px;font-size:16px;font-weight:700}
.go:disabled{opacity:.55}
.f{display:flex;gap:7px;margin:12px 0 0;flex-wrap:wrap}
.f button{background:#141a24;border:1px solid #24303f;color:#9fb0c2;border-radius:999px;padding:7px 13px;font-size:12.5px}
.f button.on{background:#123430;border-color:#1ab2aa;color:#7ff0e2}
#map{height:min(46vh,380px);position:relative;border-radius:14px;margin-top:14px;display:none;background:#141a24}
#map.on{display:block}
.sbar{display:flex;gap:6px;margin-top:10px}.sbar input{flex:1;min-width:0;background:#141a24;border:1px solid #24303f;color:#e8eef5;border-radius:11px;padding:11px 12px;font-size:14px}
.sbar button{background:#141a24;border:1px solid #2b6f6a;color:#7ff0e2;border-radius:11px;padding:0 14px;font-size:16px}
#sres{margin-top:6px}#sres button{display:block;width:100%;text-align:left;background:#0f1520;border:1px solid #1d2632;color:#cfd8e3;border-radius:10px;padding:9px 11px;margin-top:5px;font-size:13.5px}
#sres small{color:#7f8ea0;margin-left:6px}
.hereb{position:absolute;top:10px;left:50%;transform:translateX(-50%);z-index:800;display:none;background:#0f1520;border:1px solid #2b6f6a;color:#7ff0e2;border-radius:999px;padding:8px 14px;font-size:13px;font-weight:600;box-shadow:0 3px 12px rgba(0,0,0,.45);white-space:nowrap}
.hereb.on{display:block}
.leaflet-container{background:#141a24}
.me{width:18px;height:18px;border-radius:50%;background:#2f8cff;border:3px solid #fff;box-shadow:0 0 0 0 rgba(47,140,255,.6);animation:mep 1.8s infinite}
@keyframes mep{0%{box-shadow:0 0 0 0 rgba(47,140,255,.55)}80%{box-shadow:0 0 0 22px rgba(47,140,255,0)}100%{box-shadow:0 0 0 0 rgba(47,140,255,0)}}
.locb{position:absolute;right:10px;bottom:12px;z-index:800;width:44px;height:44px;border-radius:12px;border:1px solid #24303f;background:#0f1520;color:#7ff0e2;font-size:20px;line-height:1;box-shadow:0 4px 14px rgba(0,0,0,.45);display:flex;align-items:center;justify-content:center}
.locb:active{transform:scale(.94)}
.city{color:#7f8ea0;font-size:12px;margin:14px 0 4px}
.row{display:flex;gap:10px;align-items:center;padding:12px 2px;border-bottom:1px solid #18202b;cursor:pointer}
.rvb{display:inline-block;margin-top:6px;background:#0f2a2a;border:1px solid #1d5f5a;color:#7ff0e2;border-radius:999px;padding:4px 10px;font-size:12px;cursor:pointer}
#pip{position:fixed;z-index:3000;right:10px;bottom:calc(14px + env(safe-area-inset-bottom));width:min(72vw,420px);height:min(54vw,315px);background:#0b0f16;border:1px solid #2f3d50;border-radius:14px;overflow:hidden;box-shadow:0 10px 34px rgba(0,0,0,.6);display:none;touch-action:none}
#pip.on{display:block}#pipH{position:absolute;left:0;right:0;top:0;height:34px;z-index:5;display:flex;align-items:center;gap:4px;padding:0 4px 0 9px;background:linear-gradient(rgba(5,8,12,.88),rgba(5,8,12,.45));color:#dfe7f1;font-size:12px;cursor:move}
#pipT{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}#pipH button{flex:none;width:30px;height:28px;border:none;border-radius:8px;background:rgba(255,255,255,.13);color:#fff;font-size:15px;line-height:28px;padding:0}
#pipV{position:absolute;inset:0}#pipMsg{position:absolute;inset:34px 0 0;display:flex;align-items:center;justify-content:center;text-align:center;padding:12px;color:#9fb0c4;font-size:13px;line-height:1.6;z-index:4;pointer-events:none}
#pipR{position:absolute;left:0;bottom:0;width:26px;height:26px;z-index:6;cursor:nesw-resize;background:linear-gradient(225deg,transparent 50%,rgba(127,240,226,.55) 50%)}
#pipS{position:absolute;right:8px;bottom:6px;z-index:5;color:rgba(255,255,255,.55);font-size:10px;pointer-events:none}
#pipV .pnlm-load-box,#pipV .pnlm-about-msg{display:none!important}
#pipV .pnlm-container{background:#0b0f16!important}#pipV .pnlm-grab{cursor:grab!important}#pipV .pnlm-grabbing{cursor:grabbing!important}
#rvM{position:fixed;inset:0;z-index:3000;background:rgba(0,0,0,.82);display:none;align-items:center;justify-content:center;padding:16px}
#rvM.on{display:flex}#rvBox{width:100%;max-width:640px;background:#0b0f16;border:1px solid #24303f;border-radius:14px;overflow:hidden}
#rvV{width:100%;height:min(62vh,460px);background:#111}#rvH{display:flex;justify-content:space-between;align-items:center;padding:10px 12px;color:#c3cedb;font-size:13px}
#rvH button{background:none;border:1px solid #24303f;color:#e9eef5;border-radius:8px;padding:6px 10px}
.row.sel{background:#111a1f}
.row .n{min-width:0;flex:1}
.lb{font-size:14.5px;font-weight:600;line-height:1.35;word-break:break-word}
.lb.dim{color:#8b98a8;font-weight:500}
.tags{margin-top:3px}
.tag{display:inline-block;background:#141a24;border:1px solid #24303f;color:#7f8ea0;
  border-radius:6px;padding:1px 6px;margin:2px 4px 0 0;font-size:11.5px}
.d{text-align:right;flex:none}
.d b{display:block;font-size:16px;color:#7ff0e2}
.d span{font-size:11px;color:#7f8ea0}
.msg{color:#8b98a8;text-align:center;padding:32px 8px;font-size:14px;line-height:1.7}
.chips{display:flex;gap:6px;flex-wrap:wrap;justify-content:center;margin-top:12px}
.chips button{background:#141a24;border:1px solid #24303f;color:#9fb0c2;border-radius:999px;padding:6px 12px;font-size:12px}
.add{width:100%;background:#141a24;border:1px dashed #35485f;color:#9fb0c2;
 border-radius:12px;padding:13px;font-size:14px;margin-top:14px;display:none}
.add.on{display:block}
.add:active{background:#1a2430}
.ptag{background:#2a2312;border-color:#5c4a1f;color:#e6c46c}
.utag{background:#122a1e;border-color:#1f5c46;color:#6cd6a0}
.st-y{background:#122a1e;border-color:#1f5c46;color:#6cd6a0}.st-l{background:#16231c;border-color:#2c4a3a;color:#9fd8b8}
.st-n{background:#2a1616;border-color:#5c2626;color:#f08c8c}.st-u{color:#8b98a8}
.fr{background:#122030;border-color:#24506f;color:#8cc8f0}.pd{background:#2a2312;border-color:#5c4a1f;color:#e6c46c}
.sv{display:inline-block;margin:4px 6px 0 0;font-size:11.5px;color:#9fb0c2;border:1px dashed #35485f;border-radius:6px;padding:1px 7px;cursor:pointer}
.mapq{display:flex;gap:6px;flex-wrap:wrap;justify-content:center;margin-top:10px}
.mapq a{background:#141a24;border:1px solid #24303f;color:#9fb0c2;border-radius:999px;padding:6px 12px;font-size:12px;text-decoration:none}
.foot{color:#5d6b7c;font-size:11px;margin-top:22px;line-height:1.6}
.foot a{color:#5f9fe0}
</style></head><body><div class="wrap">
<div class="hd">
  <button class="back" id="back" aria-label="Back">&#8592;</button>
  <img src="/gottago/icon-192.png" alt=""><h1>GottaGo</h1>
</div>
<p class="sub">Restroom Finder</p>
<div class="f" id="modeR"><button id="mWc" class="on">🚻 Restrooms</button><button id="mPh">💊 Pharmacies</button></div>
<form class="sbar" id="sbar"><input id="sq" type="search" enterkeyhint="search" autocomplete="off" placeholder="Search a place — station, landmark, area"><button type="submit" aria-label="Search">🔍</button></form>
<div id="sres"></div>
<button class="go" id="go">Find restrooms near me</button>
<div class="f"><button id="ffree">Free only</button><button id="fwc">Wheelchair</button><button id="fpub">Public only</button><button id="fseat">Seated toilet only</button></div>
<div id="map"><button class="hereb" id="hereb">🔍 Search this area</button><button class="locb" id="locb" aria-label="My location" title="My location">&#10148;</button></div>
<button class="add" id="addBtn">+ Add a restroom you found here</button>
<div id="out"><div class="msg">Tap the button to see the nearest restrooms.<div class="chips" id="chips"></div></div></div>
<div id="adG"></div>
<p class="foot">Data &copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors (ODbL). Opening hours are rarely mapped, so they are not shown. Always check on site.</p>
</div>
<div id="adRail"></div>
<link rel="stylesheet" href="/gottago/pn/pannellum.css"><script src="/gottago/pn/pannellum.js"></script>
<div id="pip"><div id="pipH"><span id="pipT"></span><button id="pipM" title="작게">－</button><button id="pipP" title="크게">＋</button><button id="pipF" title="전체">⤢</button><button id="pipX" title="닫기">✕</button></div><div id="pipV"></div><div id="pipMsg"></div><div id="pipR"></div><div id="pipS"></div></div>
<div id="rvM"><div id="rvBox"><div id="rvH"><span id="rvT"></span><span><a id="rvX" target="_blank" rel="noopener" style="color:#7ff0e2;margin-right:10px;font-size:12px"></a><button id="rvC">✕</button></span></div><div id="rvV"></div></div></div>
<script>window.GG_KAKAO_JS="__KKEY__";</script>
<script src="/gottago/kgad.js"></script>
<script src="/gottago/lf/leaflet.js"></script>
<script>window.addEventListener("load",function(){if(!window.KGAD)return;KGAD.banner(document.getElementById("adG"),{wait:4000});if(innerWidth>=1040)KGAD.banner(document.getElementById("adRail"),{format:"vertical",wait:4000});});</script>
<script>
var OUT=document.getElementById("out"),GO=document.getElementById("go"),BACK=document.getElementById("back");
var MAPEL=document.getElementById("map");
var MODE="wc",free=0,wc=0,pub=0,seat=0,last=null,map=null,layer=null,marks=[],me=null,meMark=null,searchSeq=0;
var KO=/^ko/i.test(navigator.language||"");
var KD={"Find restrooms near me":"내 주변 화장실 찾기","Locating...":"내 위치 찾는 중…","Free only":"무료만","Wheelchair":"휠체어","Public only":"공중화장실만",
"Tap the button to see the nearest restrooms.":"위치를 켜면 가장 가까운 화장실이 바로 나옵니다.","Geolocation not supported.":"이 기기는 위치를 지원하지 않습니다.",
"Location permission denied.":"위치 권한이 꺼져 있습니다.","Pick a city below.":"아래에서 도시를 고르세요.","You are here":"내 위치","Search a place — station, landmark, area":"장소 검색 — 역·명소·동네 (예: 하카타역, 上海 新天地)",
"🔍 Search this area":"🔍 이 지역에서 다시 찾기","No place found.":"그런 곳을 못 찾았어요. 다르게 적어 보세요.","Search point":"검색한 곳",
"Searching...":"찾는 중…","Not covered here yet.":"여기는 아직 데이터가 없습니다.","Nearest supported city: ":"가장 가까운 지원 도시: ",
"Nothing within 4 km with these filters.":"이 조건으로 4km 안에 없습니다.","mapped":"곳 등록","Paid":"유료","Free":"무료","Reported":"제보","Baby":"기저귀대",
"Public restroom":"공중화장실","min":"분","Request failed.":"요청 실패","+ Add a restroom you found here":"+ 여기 있는 화장실 제보하기","Restroom Finder":"화장실 레이다","My location":"내 위치","Inside venue":"매장·역 안","🚻 Restrooms":"🚻 화장실","💊 Pharmacies":"💊 약국","Find pharmacies near me":"내 주변 약국 찾기",
"Pharmacy":"약국","Rx":"처방조제","Seated toilet only":"좌변기만","Seated toilet":"🚽 좌변기 있음","Seated likely":"🚽 좌변기 있을 듯",
"Squat only":"⚠ 쪼그려 변기만","Seat unknown":"좌변기 모름","Usually free":"보통 무료","May be paid":"유료일 수 있음","Customers":"손님용(구매 권장)",
"Seated toilet here?":"좌변기 있었나요?","Yes":"있어요","No, squat only":"없어요(쪼그려만)","Thanks!":"고마워요! 바로 반영했어요","Drugstore":"드럭스토어",
"Search pharmacies in map app":"지도 앱에서 약국 검색","Pharmacies near you (map apps)":"지도 앱으로 바로 찾기","24h only":"24시간만","No pharmacy found within 4 km.":"4km 안에 약국을 못 찾았습니다.","Hours":"영업","Street view":"📷 입구 보기","Open in map app":"지도 앱에서 크게"};
function T(t){return KO&&KD[t]?KD[t]:t;}
function esc(t){var d=document.createElement("div");d.textContent=t==null?"":t;return d.innerHTML;}
function home(){
  ++searchSeq;
  GO.disabled=false;GO.textContent=GOTXT();
  HB.classList.remove("on");
  document.getElementById("addBtn").classList.remove("on");
  last=null; MAPEL.classList.remove("on"); BACK.classList.remove("on");
  OUT.innerHTML='<div class="msg">'+T("Tap the button to see the nearest restrooms.")+'<div class="chips" id="chips"></div></div>';
  fillChips("chips");
}
function fillChips(id){
  var target=document.getElementById(id);
  fetch("/api/gg/cities").then(function(r){return r.json();}).then(function(d){
    var c=document.getElementById(id); if(!c||c!==target||!d.ok)return;
    d.cities.forEach(function(x){
      var b=document.createElement("button");
      b.textContent=x.label+" ("+x.count+")";
      b.onclick=function(){query(x.lat,x.lng);};
      c.appendChild(b);
    });
  });
}
fillChips("chips");
if(KO){document.documentElement.lang="ko";GO.textContent=T(GO.textContent);
  ["ffree","fwc","fpub","fseat"].forEach(function(id){var b=document.getElementById(id);b.textContent=T(b.textContent);});
  var ab=document.getElementById("addBtn");ab.textContent=T(ab.textContent);
  var sb=document.querySelector(".sub");if(sb)sb.textContent=T(sb.textContent);}
BACK.onclick=function(){ if(history.state&&history.state.r){history.back();} else {home();} };
window.addEventListener("popstate",function(){ home(); });
function tg(id,set){var b=document.getElementById(id);
  b.onclick=function(){set();b.classList.toggle("on");if(last)query(last[0],last[1],true);};}
tg("ffree",function(){free=free?0:1;});
var GOTXT=function(){return MODE==="ph"?T("Find pharmacies near me"):T("Find restrooms near me");};
function setMode(m){MODE=m;document.getElementById("mWc").classList.toggle("on",m==="wc");document.getElementById("mPh").classList.toggle("on",m==="ph");
  GO.textContent=GOTXT();var fw=document.getElementById("fwc");fw.style.display=m==="ph"?"none":"";document.getElementById("fpub").style.display=m==="ph"?"none":"";document.getElementById("fseat").style.display=m==="ph"?"none":"";
  document.getElementById("ffree").textContent=m==="ph"?T("24h only"):T("Free only");
  document.getElementById("addBtn").style.display=m==="ph"?"none":"";if(last)query(last[0],last[1],true);}
["mWc","mPh"].forEach(function(id){var b=document.getElementById(id);if(KO)b.textContent=T(b.textContent);b.onclick=function(){setMode(id==="mPh"?"ph":"wc");};});
tg("fwc",function(){wc=wc?0:1;});
tg("fpub",function(){pub=pub?0:1;});
tg("fseat",function(){seat=seat?0:1;});
GO.onclick=function(){
  var seq=++searchSeq;
  if(!navigator.geolocation){OUT.innerHTML='<div class="msg">'+T("Geolocation not supported.")+'</div>';return;}
  GO.disabled=true;GO.textContent=T("Locating...");
  navigator.geolocation.getCurrentPosition(function(p){
    if(seq!==searchSeq)return;
    GO.disabled=false;GO.textContent=GOTXT();
    me=[p.coords.latitude,p.coords.longitude];SP=null;
    query(me[0],me[1],!!last);
  },function(){
    if(seq!==searchSeq)return;
    GO.disabled=false;GO.textContent=GOTXT();
    OUT.innerHTML='<div class="msg">'+T("Location permission denied.")+'<br>'+T("Pick a city below.")+'<div class="chips" id="chips2"></div></div>';
    fillChips("chips2");
  },{enableHighAccuracy:true,timeout:12000,maximumAge:30000});
};
// 내 위치 버튼: 지도 위 오른쪽 아래 — 누르면 다시 내 위치로
document.getElementById("locb").onclick=function(e){e.stopPropagation();
  if(map&&me){map.setView(me,17);if(meMark)meMark.openPopup();}
  GO.onclick();};
// 앱을 열면 바로 내 위치로 찾는다(버튼 누를 필요 없음)
setTimeout(function(){if(!searchSeq)GO.onclick();},250);
/* 장소 검색 · 지도 옮겨서 '이 지역에서 다시 찾기' — 내 위치 말고 아무 데나 */
var SP=null,PROG=0,HB=document.getElementById("hereb"),SQ=document.getElementById("sq"),SR=document.getElementById("sres");
if(KO){SQ.placeholder=T(SQ.placeholder);HB.textContent=T(HB.textContent);}
function photon(q,nr){return fetch("https://photon.komoot.io/api/?q="+encodeURIComponent(q)+"&limit=6"+(nr?"&lat="+nr[0]+"&lon="+nr[1]:""))
  .then(function(r){return r.json();}).then(function(d){return (d.features||[]).filter(function(f){return f.properties&&f.properties.name;}).map(function(f){var p=f.properties;
    return {lat:f.geometry.coordinates[1],lng:f.geometry.coordinates[0],name:p.name,sub:[p.district,p.city,p.state,p.country].filter(Boolean).slice(0,3).join(", ")};});})
  .catch(function(){return [];});}
function geoSearch(q,nr){var ko=/[가-힣]/.test(q);
  var sv=fetch("/api/gg/geo?q="+encodeURIComponent(q)+(nr?"&near="+nr[0]+","+nr[1]:"")).then(function(r){return r.json();}).then(function(d){return (d&&d.items)||[];}).catch(function(){return [];});
  return Promise.all([sv,photon(q,nr)]).then(function(x){var all=ko?x[0].concat(x[1]):x[1].concat(x[0]),seen={},out=[];
    all.forEach(function(o){var k=o.lat.toFixed(3)+","+o.lng.toFixed(3);if(!seen[k]&&out.length<6){seen[k]=1;out.push(o);}});return out;});}
function goPlace(o){SP=[o.lat,o.lng,o.name];SR.innerHTML="";SQ.blur();HB.classList.remove("on");query(o.lat,o.lng,!!last);}
document.getElementById("sbar").onsubmit=function(e){e.preventDefault();var q=SQ.value.trim();if(!q)return;
  SR.innerHTML='<div class="msg" style="padding:10px">'+T("Searching...")+'</div>';
  var nr=me||last;
  geoSearch(q,nr).then(function(it){
    if(!it.length){SR.innerHTML='<div class="msg" style="padding:10px">'+T("No place found.")+'</div>';return;}
    if(it.length===1){goPlace(it[0]);return;}
    SR.innerHTML="";it.forEach(function(o){var b=document.createElement("button");
      b.innerHTML="📍 "+esc(o.name)+(o.sub?"<small>"+esc(o.sub)+"</small>":"");b.onclick=function(){goPlace(o);};SR.appendChild(b);});
  }).catch(function(){SR.innerHTML='<div class="msg" style="padding:10px">'+T("Request failed.")+'</div>';});};
HB.onclick=function(e){e.stopPropagation();if(!map)return;var c=map.getCenter();SP=[c.lat,c.lng,""];HB.classList.remove("on");query(c.lat,c.lng,true);};
function drawMap(lat,lng,items){
  MAPEL.classList.add("on");
  if(!map){
    map=L.map("map",{zoomControl:false,attributionControl:false}).setView([lat,lng],15);
    // 지도 타일: OSM 이 막히거나 느리면(중국 등) Esri 로 한 번 갈아탄다
    // 중국: 우리 춘천 입구(cn.)가 OSM 타일을 받아 7일 캐시해 준다
    var tz="";try{tz=Intl.DateTimeFormat().resolvedOptions().timeZone||"";}catch(e){}
    var CNZ=/Shanghai|Chongqing|Chungking|Harbin|Urumqi|Kashgar|Macau|PRC/.test(tz);
    var TURL=(location.hostname.indexOf("cn.")===0?"/osm/":(CNZ?"https://cn.kohganemultishop.org/osm/":"https://tile.openstreetmap.org/"))+"{z}/{x}/{y}.png";
    var tl=L.tileLayer(TURL,{maxZoom:19}).addTo(map),te=0;
    tl.on("tileerror",function(){if(++te===3){map.removeLayer(tl);
      L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",{maxZoom:19}).addTo(map)}});
    L.control.zoom({position:"topright"}).addTo(map);
    map.on("moveend",function(){if(PROG){PROG--;return;}if(!last)return;var c=map.getCenter();
      if(Math.abs(c.lat-last[0])*111000>220||Math.abs(c.lng-last[1])*111000*Math.cos(c.lat*Math.PI/180)>220)HB.classList.add("on");});
  }
  if(layer)map.removeLayer(layer);
  marks=[];HB.classList.remove("on");
  layer=L.layerGroup().addTo(map);
  if(SP&&Math.abs(SP[0]-lat)<1e-6&&Math.abs(SP[1]-lng)<1e-6){L.marker([lat,lng],{icon:L.divIcon({className:"",html:'<div style="font-size:26px;line-height:26px">📍</div>',iconSize:[26,26],iconAnchor:[13,24]}),zIndexOffset:900})
    .addTo(layer).bindPopup(esc(SP[2]||T("Search point")));}
  if(me){meMark=L.marker(me,{icon:L.divIcon({className:"",html:'<div class="me"></div>',iconSize:[18,18],iconAnchor:[9,9]}),zIndexOffset:1000})
    .addTo(layer).bindPopup(T("You are here"));}
  var pts=[[lat,lng]];
  items.forEach(function(it,i){
    var m=L.marker([it.lat,it.lng]).addTo(layer)
      .bindPopup("<b>"+esc(it.label||T(MODE==="ph"?"Pharmacy":"Public restroom"))+"</b><br>"+it.dist+" m &middot; "+it.walk+" "+T("min"));
    marks.push(m); pts.push([it.lat,it.lng]);
  });
  // 내 위치가 한가운데, 가장 가까운 세 곳까지만 보이게 — 손가락으로 확대할 일 없게
  var near=pts.slice(0,4);
  if(near.length>1){var b=L.latLngBounds(near);var z=Math.min(map.getBoundsZoom(b.pad(.25)),17);
    var c=[lat,lng];var dl=0;near.forEach(function(p){dl=Math.max(dl,Math.abs(p[0]-c[0]),Math.abs(p[1]-c[1]))});
    map.setView(c,Math.max(Math.min(map.getBoundsZoom(L.latLngBounds([[c[0]-dl,c[1]-dl],[c[0]+dl,c[1]+dl]]).pad(.15)),17),14));}
  else map.setView([lat,lng],16);
  setTimeout(function(){map.invalidateSize();},80);
}
document.getElementById("addBtn").onclick=function(){
  var b=this;
  if(!navigator.geolocation){alert("Geolocation not supported.");return;}
  if(!confirm("Add a restroom at your current location?\\nOnly do this if you are standing at one."))return;
  b.disabled=true;b.textContent="Getting your position...";
  navigator.geolocation.getCurrentPosition(function(p){
    var nm=prompt("Name or landmark (optional)","")||"";
    var fee=confirm("Is it free?\\nOK = free, Cancel = paid")?0:1;
    var wc=confirm("Wheelchair accessible?\\nOK = yes, Cancel = no")?1:0;
    b.textContent="Sending...";
    fetch("/api/gg/report",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({lat:p.coords.latitude,lng:p.coords.longitude,name:nm,fee:fee,wc:wc})})
     .then(function(r){return r.json();}).then(function(d){
       b.disabled=false;b.textContent=T("+ Add a restroom you found here");
       if(d.ok){alert("Thanks. Your report is live.");query(p.coords.latitude,p.coords.longitude,true);}
       else alert("Could not save: "+(d.error||"unknown"));
     }).catch(function(){b.disabled=false;
       b.textContent=T("+ Add a restroom you found here");alert("Request failed.");});
  },function(){b.disabled=false;
    b.textContent=T("+ Add a restroom you found here");alert("Location permission denied.");},
  {enableHighAccuracy:true,timeout:15000,maximumAge:0});
};
/* 📷 입구 보기 — 화장실 쪽을 바라보는 거리뷰 */
var KKEY=window.GG_KAKAO_JS||"",kload=null;
function bearing(a,b,c,d){var y=Math.sin((d-b)*Math.PI/180)*Math.cos(c*Math.PI/180),x=Math.cos(a*Math.PI/180)*Math.sin(c*Math.PI/180)-Math.sin(a*Math.PI/180)*Math.cos(c*Math.PI/180)*Math.cos((d-b)*Math.PI/180);return (Math.atan2(y,x)*180/Math.PI+360)%360;}
function kakao(cb){if(window.kakao&&kakao.maps&&kakao.maps.Roadview)return cb();if(!kload){kload=[];var s=document.createElement("script");
  s.src="https://dapi.kakao.com/v2/maps/sdk.js?autoload=false&appkey="+KKEY;s.onload=function(){kakao.maps.load(function(){kload.forEach(function(f){f()});kload=[];})};
  s.onerror=function(){kload.forEach(function(f){f(1)});kload=[];};document.head.appendChild(s);}kload.push(cb);}
var PV=null,PIPW=0,RVN=0;   /* RVN: 마지막으로 누른 입구보기 번호 — 늦게 도착한 이전 사진이 덮어쓰지 못하게 */
function pipEl(id){return document.getElementById(id);}
function pipMsg(t){pipEl("pipMsg").textContent=t||"";}
function pipSize(w){var W=innerWidth,H=innerHeight,p=pipEl("pip");w=Math.max(150,Math.min(w,W-12));var h=Math.min(Math.round(w*0.75),H-60);
  p.style.width=w+"px";p.style.height=h+"px";var r=p.getBoundingClientRect();if(r.right>W)p.style.left=(W-w-6)+"px";if(r.bottom>H)p.style.top=(H-h-6)+"px";PIPW=w;if(PV)setTimeout(function(){try{PV.resize()}catch(e){}},30);}
function pipClose(){pipEl("pip").classList.remove("on");if(PV){try{PV.destroy()}catch(e){}PV=null;}pipEl("pipV").innerHTML="";}
(function(){var p=pipEl("pip"),h=pipEl("pipH"),rz=pipEl("pipR"),sx,sy,ox,oy,ow,mode=0;
  function dn(e,m){if(e.target.tagName==="BUTTON")return;mode=m;var r=p.getBoundingClientRect();sx=e.clientX;sy=e.clientY;ox=r.left;oy=r.top;ow=r.width;
    p.style.left=ox+"px";p.style.top=oy+"px";p.style.right="auto";p.style.bottom="auto";try{e.target.setPointerCapture(e.pointerId)}catch(x){}e.preventDefault();e.stopPropagation();}
  function mv(e){if(!mode)return;var dx=e.clientX-sx,dy=e.clientY-sy;
    if(mode===1){p.style.left=Math.max(0,Math.min(innerWidth-60,ox+dx))+"px";p.style.top=Math.max(0,Math.min(innerHeight-40,oy+dy))+"px";}
    else{var w=Math.max(150,ow-dx);p.style.left=(ox+ow-w)+"px";pipSize(w);}}
  function up(){mode=0;}
  h.addEventListener("pointerdown",function(e){dn(e,1)});rz.addEventListener("pointerdown",function(e){dn(e,2)});
  [h,rz].forEach(function(x){x.addEventListener("pointermove",mv);x.addEventListener("pointerup",up);x.addEventListener("pointercancel",up);});
  pipEl("pipX").onclick=pipClose;
  pipEl("pipP").onclick=function(){pipSize((PIPW||p.offsetWidth)*1.3);};
  pipEl("pipM").onclick=function(){pipSize((PIPW||p.offsetWidth)/1.3);};
  pipEl("pipF").onclick=function(){var big=p.offsetWidth>=innerWidth-30;p.style.right="auto";p.style.bottom="auto";
    if(big){pipSize(Math.min(innerWidth*0.72,420));p.style.left=(innerWidth-p.offsetWidth-10)+"px";p.style.top=(innerHeight-p.offsetHeight-14)+"px";}
    else{p.style.left="6px";p.style.top="6px";pipSize(innerWidth-12);}};
})();
/* WGS84 → GCJ-02 (중국 지도 좌표) */
function gcj(lat,lng){var a=6378245,ee=0.00669342162296594323,PI=Math.PI;
  function tl(x,y){var r=-100+2*x+3*y+0.2*y*y+0.1*x*y+0.2*Math.sqrt(Math.abs(x));r+=(20*Math.sin(6*x*PI)+20*Math.sin(2*x*PI))*2/3;r+=(20*Math.sin(y*PI)+40*Math.sin(y/3*PI))*2/3;r+=(160*Math.sin(y/12*PI)+320*Math.sin(y*PI/30))*2/3;return r;}
  function tg(x,y){var r=300+x+2*y+0.1*x*x+0.1*x*y+0.1*Math.sqrt(Math.abs(x));r+=(20*Math.sin(6*x*PI)+20*Math.sin(2*x*PI))*2/3;r+=(20*Math.sin(x*PI)+40*Math.sin(x/3*PI))*2/3;r+=(150*Math.sin(x/12*PI)+300*Math.sin(x/30*PI))*2/3;return r;}
  var dl=tl(lng-105,lat-35),dg=tg(lng-105,lat-35),rl=lat/180*PI,m=Math.sin(rl);m=1-ee*m*m;var sm=Math.sqrt(m);
  dl=(dl*180)/((a*(1-ee))/(m*sm)*PI);dg=(dg*180)/(a/sm*Math.cos(rl)*PI);return [lat+dl,lng+dg];}
function inCN(la,lo){return la>18&&la<53.6&&lo>73.5&&lo<135&&!(la>22.1&&la<22.6&&lo>113.8&&lo<114.45);}
function pnShow(cfg,src){if(PV){try{PV.destroy()}catch(e){}PV=null;}pipEl("pipV").innerHTML="";
  cfg.autoLoad=true;cfg.showControls=false;cfg.hfov=cfg.hfov||95;cfg.minHfov=40;cfg.maxHfov=120;cfg.compass=false;cfg.mouseZoom=true;
  PV=pannellum.viewer("pipV",cfg);PV.on("load",function(){pipMsg("");});PV.on("error",function(){pipMsg(KO?"거리 사진을 못 불러왔습니다.":"Couldn't load street photo.");});
  pipEl("pipS").textContent=src;}
function rvNaver(it){var tk=RVN;return fetch("https://panorama.map.naver.com/api/v2/nearby/"+it.lng+"/"+it.lat).then(function(r){return r.json()}).then(function(j){
  var f=(j.features||[])[0];if(!f)return false;var c=f.geometry.coordinates,id=encodeURIComponent(f.properties.id);
  if(Math.hypot((c[1]-it.lat)*111320,(c[0]-it.lng)*111320*Math.cos(it.lat*Math.PI/180))>150)return false;
  /* 면 하나 = 512 타일 2x2(1024px) — 캔버스로 이어 붙인다 */
  var face=function(x){return new Promise(function(res,rej){var cv=document.createElement("canvas");cv.width=cv.height=1024;var cx=cv.getContext("2d"),left=4,bad=0;
    [[1,1],[1,2],[2,1],[2,2]].forEach(function(t){var im=new Image();im.crossOrigin="anonymous";
      im.onload=function(){cx.drawImage(im,(t[0]-1)*512,(t[1]-1)*512);if(--left===0)fin();};im.onerror=function(){bad++;if(--left===0)fin();};
      im.src="https://panorama.pstatic.net/image/"+id+"/512/M/"+x+"/"+t[0]+"/"+t[1];});
    function fin(){if(bad>1)rej();else res(cv.toDataURL("image/jpeg",0.88));}});};
  return Promise.all(["f","r","b","l","u","d"].map(face)).then(function(fs){if(tk!==RVN)return true;
    pnShow({type:"cubemap",cubeMap:fs,yaw:bearing(c[1],c[0],it.lat,it.lng),pitch:-4,northOffset:0},"NAVER");return true;});});}
function rvTencent(it){var tk=RVN,g=inCN(it.lat,it.lng)?gcj(it.lat,it.lng):[it.lat,it.lng];
  return fetch("https://sv.map.qq.com/xf?lat="+g[0]+"&lng="+g[1]+"&r=250&output=json").then(function(r){return r.json()}).then(function(j){
  var d=j.detail||{};if(!d.svid)return false;var R=20037508.34,plng=d.x/R*180,plat=Math.atan(Math.exp(d.y/R*Math.PI))*360/Math.PI-90;
  var cv=document.createElement("canvas");cv.width=4096;cv.height=2048;var cx=cv.getContext("2d"),left=32,bad=0;
  return new Promise(function(res){
    for(var y=0;y<4;y++)for(var x=0;x<8;x++)(function(x,y){var im=new Image();im.crossOrigin="anonymous";
      im.onload=function(){cx.drawImage(im,x*512,y*512,512,512);if(--left===0)fin();};im.onerror=function(){bad++;if(--left===0)fin();};
      im.src="https://sv"+((x+y)%4+1)+".map.qq.com/tile?svid="+d.svid+"&x="+x+"&y="+y+"&from=web&level=2";})(x,y);
    function fin(){if(tk!==RVN)return res(true);if(bad>24)return res(false);var h=d.heading||0;
      pnShow({type:"equirectangular",panorama:cv.toDataURL("image/jpeg",0.86),northOffset:h,yaw:((bearing(plat,plng,g[0],g[1])-h+540)%360)-180,pitch:-4,haov:360,vaov:180},"Tencent");res(true);}
  });});}
function rv(it){var my=++RVN,p=pipEl("pip");p.classList.add("on");if(!PIPW)pipSize(Math.min(innerWidth*0.72,420));
  pipEl("pipT").textContent="📷 "+(it.label||T(MODE==="ph"?"Pharmacy":"Public restroom"))+" · "+it.dist+"m";
  if(PV){try{PV.destroy()}catch(e){}PV=null;}pipEl("pipV").innerHTML="";pipEl("pipS").textContent="";pipMsg(KO?"거리 사진 불러오는 중…":"Loading street view…");
  var kr=it.lat>33&&it.lat<38.7&&it.lng>124.5&&it.lng<131.9&&!(it.lat<34.85&&it.lng>129.2);
  var tries=kr?[rvNaver,rvTencent]:(inCN(it.lat,it.lng)?[rvTencent,rvNaver]:[rvNaver,rvTencent]);
  (function nx(i){if(my!==RVN)return;if(i>=tries.length){pipMsg(KO?"이 근처는 거리 사진이 아직 없습니다. 지도의 핀 위치를 참고해 주세요.":"No street photo near here yet. Use the map pin.");return;}
    tries[i](it).then(function(ok){if(!ok)nx(i+1);}).catch(function(){nx(i+1);});})(0);}
document.getElementById("rvC").onclick=function(){document.getElementById("rvM").classList.remove("on");document.getElementById("rvV").innerHTML="";};
/* 유무료·좌변기 표시 + 좌변기 제보 */
function feeTag(it){var k=it.feek||(it.fee?"paid":"");
  if(k==="paid")return '<span class="tag pd">'+T("Paid")+'</span>';
  if(k==="free")return '<span class="tag fr">'+T("Free")+'</span>';
  if(k==="free?")return '<span class="tag fr">'+T("Usually free")+'</span>';
  if(k==="paid?")return '<span class="tag pd">'+T("May be paid")+'</span>';
  if(k==="cust")return '<span class="tag">'+T("Customers")+'</span>';
  return '';}
function seatTag(it,i){if(!it.seatcc)return '';var s=it.seat,h;
  if(s==="y")h='<span class="tag st-y">'+T("Seated toilet")+'</span>';
  else if(s==="l")h='<span class="tag st-l">'+T("Seated likely")+'</span>';
  else if(s==="n")h='<span class="tag st-n">'+T("Squat only")+'</span>';
  else h='<span class="tag st-u">'+T("Seat unknown")+'</span>';
  if(s!=="y"&&s!=="n")h+='<br><span class="sv" data-i="'+i+'" data-v="y">🚽 '+T("Yes")+'</span><span class="sv" data-i="'+i+'" data-v="n">'+T("No, squat only")+'</span>';
  return h;}
function seatRep(it,v,b){fetch("/api/gg/report",{method:"POST",headers:{"Content-Type":"application/json"},
  body:JSON.stringify({kind:"seat",v:v,lat:it.lat,lng:it.lng})}).then(function(r){return r.json();}).then(function(d){
  if(d.ok){var p=b.parentNode;Array.prototype.forEach.call(p.querySelectorAll(".sv"),function(x){x.remove();});
    var t=document.createElement("span");t.className="tag "+(v==="y"?"st-y":"st-n");t.textContent=T(v==="y"?"Seated toilet":"Squat only")+" · "+T("Thanks!");p.appendChild(t);}}).catch(function(){});}
function phMapq(lat,lng,cn){var q=encodeURIComponent(cn?"药店":"pharmacy"),h='<div class="msg" style="padding:14px 4px">'+T("Pharmacies near you (map apps)")+'<div class="mapq">';
  if(cn){var g=gcj(lat,lng);h+='<a target="_blank" href="https://uri.amap.com/search?keyword='+q+'&center='+g[1]+','+g[0]+'&radius=3000&callnative=1">高德 Amap</a>'
    +'<a target="_blank" href="https://api.map.baidu.com/place/search?query='+q+'&location='+g[0]+','+g[1]+'&radius=3000&output=html&coord_type=gcj02&src=gottago">百度 Baidu</a>';}
  h+='<a target="_blank" href="https://maps.apple.com/?q='+q+'&sll='+lat+','+lng+'">Apple</a><a target="_blank" href="https://www.google.com/maps/search/'+q+'/@'+lat+','+lng+',16z">Google</a>';
  return h+'</div></div>';}
function query(lat,lng,keep){
  var seq=++searchSeq;
  GO.disabled=false;GO.textContent=GOTXT();
  last=[lat,lng];
  BACK.classList.add("on");
  if(!keep){ try{history.pushState({r:1},"","#results");}catch(e){} }
  OUT.innerHTML='<div class="msg">'+T("Searching...")+'</div>';
  fetch(MODE==="ph"?"/api/gg/pharm?lat="+lat+"&lng="+lng+(free?"&h24=1":""):"/api/gg/near?lat="+lat+"&lng="+lng+(free?"&free=1":"")+(wc?"&wc=1":"")+(pub?"&pub=1":"")+(seat?"&seat=1":""))
   .then(function(r){return r.json();}).then(function(d){
    if(seq!==searchSeq)return;
    if(!d.ok){OUT.innerHTML='<div class="msg">'+esc(d.error)+'</div>';return;}
    if(!d.covered){
      MAPEL.classList.remove("on");
      document.getElementById("addBtn").classList.remove("on");
      OUT.innerHTML='<div class="msg">'+T("Not covered here yet.")+'<br>'+T("Nearest supported city: ")+'<b>'
        +esc(d.nearest)+'</b> ('+d.nearest_km+' km)<div class="chips" id="chips3"></div></div>';
      fillChips("chips3"); return;}
    if(!d.items.length){
      MAPEL.classList.remove("on");
      document.getElementById("addBtn").classList.remove("on");
      OUT.innerHTML='<div class="msg">'+T(MODE==="ph"?"No pharmacy found within 4 km.":"Nothing within 4 km with these filters.")+'</div>'+(MODE==="ph"?phMapq(lat,lng,d.cn):"");return;}
    var h=d.kind==="pharm"?'<div class="city">💊 '+T("Pharmacy")+' &middot; '+d.items.length+'</div>':'<div class="city">'+esc(d.city)+' &middot; '+d.total+' '+T("mapped")+'</div>';
    d.items.forEach(function(it,i){
      h+='<div class="row" data-i="'+i+'"><div class="n"><div class="lb'+(it.label?"":" dim")+'">'
        +esc(it.label||T(d.kind==="pharm"?"Pharmacy":"Public restroom"))+'</div><div class="tags">';
      if(d.kind==="pharm"){ if(it.rx)h+='<span class="tag">'+T("Rx")+'</span>'; if(it.oh&&!it.h24)h+='<span class="tag">'+T("Hours")+' '+esc(it.oh)+'</span>';
        if(it.drug)h+='<span class="tag">'+T("Drugstore")+'</span>';
        if(it.tel)h+='<span class="tag">'+esc(it.tel)+'</span>'; }
      else{ h+=feeTag(it); h+=seatTag(it,i); }
   if(it.user)h+='<span class="tag utag">'+T("Reported")+'</span>';
   if(it.poi)h+='<span class="tag ptag">'+T("Inside venue")+'</span>';
      if(it.h24)h+='<span class="tag">24h</span>';
      if(it.wc)h+='<span class="tag">'+T("Wheelchair")+'</span>';
      if(it.baby)h+='<span class="tag">'+T("Baby")+'</span>';
      h+='<br><span class="rvb" data-rv="'+i+'">'+(KO?'📷 입구 보기':'📷 Street view')+'</span>';
      h+='</div></div><div class="d"><b>'+it.dist+'m</b><span>'+it.walk+' '+T("min")+'</span></div></div>';
    });
    if(d.kind==="pharm")h+=phMapq(lat,lng,d.cn);
    OUT.innerHTML=h;
    Array.prototype.forEach.call(document.querySelectorAll(".sv"),function(b){b.onclick=function(ev){ev.stopPropagation();seatRep(d.items[+b.getAttribute("data-i")],b.getAttribute("data-v"),b);};});
    drawMap(lat,lng,d.items);
    document.getElementById("addBtn").classList.add("on");
    Array.prototype.forEach.call(document.querySelectorAll(".rvb"),function(b){b.onclick=function(ev){ev.stopPropagation();rv(d.items[+b.getAttribute("data-rv")]);};});
    Array.prototype.forEach.call(document.querySelectorAll(".row"),function(el){
      el.onclick=function(){
        var i=+el.getAttribute("data-i"); var it=d.items[i];
        Array.prototype.forEach.call(document.querySelectorAll(".row"),function(x){x.classList.remove("sel");});
        el.classList.add("sel");
        if(map&&marks[i]){map.setView([it.lat,it.lng],17);marks[i].openPopup();
          MAPEL.scrollIntoView({behavior:"smooth",block:"center"});}
      };
    });
   }).catch(function(){if(seq===searchSeq)OUT.innerHTML='<div class="msg">'+T("Request failed.")+'</div>';});
}
</script></body></html>"""


PRIVACY = """<!doctype html><html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>GottaGo - Privacy Policy</title>
<style>
body{margin:0;background:#0b0f16;color:#e9eef5;font:15px/1.75 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
.w{max-width:720px;margin:0 auto;padding:28px 18px 80px}
h1{font-size:22px;margin:0 0 4px}
h2{font-size:16px;margin:26px 0 6px;color:#7ff0e2}
p,li{color:#c3cedb;font-size:14px}
.d{color:#7f8ea0;font-size:12.5px;margin:0 0 20px}
a{color:#5f9fe0}
code{background:#141a24;padding:1px 5px;border-radius:4px;font-size:13px}
</style></head><body><div class="w">
<h1>Privacy Policy</h1>
<p class="d">GottaGo - Restroom Finder &middot; Last updated: 19 December 2026</p>

<h2>Who we are</h2>
<p>GottaGo is operated by alaz ltd. Contact: <a href="mailto:cigua7134@gmail.com">cigua7134@gmail.com</a></p>

<h2>What we collect</h2>
<p><b>Location and search.</b> The app uses your location with permission or a point you select to find facilities. Searches can send coordinates and search terms to our server and map or search providers. You may search manually without granting location access.</p>
<p><b>Reports.</b> If you submit a restroom, its location, name and facility details can be stored and shown to other users. Seat-type votes are tallied by location. Do not include personal details in reports. Contact us to correct or remove a report.</p>
<p><b>Optional account.</b> Browsing does not require an account. If you use Apple sign-in on iOS or Google sign-in on Android, our service processes the account identifier and any name and email provided for account access and sync. The account menu lets you delete the account and its synced records across our apps. Public facility reports are separate.</p>
<h2>Device access and advertising</h2>
<p>We do not request background location tracking, device contacts or your photo library for facility searches. The iOS app disables the website's advertising banner. On the apps.kohganemultishop.org website, Google AdSense may serve ads and use cookies or identifiers. See <a href="https://policies.google.com/technologies/partner-sites">how Google uses data on partner sites</a>.</p>
<h2>Third parties</h2>
<p>Depending on the location and feature, searches, maps, imagery and directions may use Photon, Nominatim, Overpass, Wikidata, Esri, Kakao, Naver, Tencent, Baidu, Amap, Apple Maps or Google Maps. We use Supabase for facility reports.</p>
<p>Map tiles are served by <a href="https://www.openstreetmap.org/" target="_blank" rel="noopener">OpenStreetMap</a>.
When the map is displayed, your browser requests tiles directly from their
servers, which receive your IP address as part of any normal web request.
See the <a href="https://wiki.osmfoundation.org/wiki/Privacy_Policy" target="_blank" rel="noopener">OSM Foundation privacy policy</a>.</p>
<p>Our servers are hosted by Render. Standard web server logs (IP address,
timestamp, requested path) are retained for operational and security purposes.</p>

<h2>Data source</h2>
<p>Restroom locations come from OpenStreetMap contributors and are licensed
under the <a href="https://opendatacommons.org/licenses/odbl/" target="_blank" rel="noopener">Open Database License (ODbL)</a>.
Street and district names are resolved using the Photon geocoding service.</p>

<h2>Children</h2>
<p>This app is not directed at children under 13 and we do not knowingly
collect any information from them.</p>

<h2>Your rights</h2>
<p>For access, correction or deletion requests, write to the address
above and we will respond within 30 days.</p>

<h2>Changes</h2>
<p>If this policy changes, the date at the top of this page will be updated.</p>
</div></body></html>"""
