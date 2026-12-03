# 저승화투 친구 대결(섯다 1:1) — 방 상태는 Postgres(DATABASE_URL), 서버가 패를 돌리고 숨긴다.
# 노잣돈(앱 재화)은 안 건다 — 방 안에서만 쓰는 '판돈 패' 200개로 승패만 가린다.
import os, json, random, secrets, time
from flask import Blueprint, request, jsonify

hd_bp = Blueprint("hwduel", __name__)
_READY = [False]
START, ANTE, MAXR = 200, 10, 2
KW = (1, 3, 8)
ALPH = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _cn():
    import psycopg2
    cn = psycopg2.connect(os.environ["DATABASE_URL"])
    if not _READY[0]:
        with cn, cn.cursor() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS hw_rooms(code text primary key,
                         st jsonb not null, upd timestamptz default now())""")
            c.execute("DELETE FROM hw_rooms WHERE upd < now() - interval '2 days'")
        _READY[0] = True
    return cn


# ── 족보(클라이언트 evalHand/judge 와 같은 규칙) ──
def ev(a, b):
    x, y = sorted([a["m"], b["m"]])
    k = lambda c: c["s"] and c["m"] in KW
    both = lambda p, q: {a["m"], b["m"]} == {p, q} if p != q else False
    if k(a) and k(b) and (x, y) == (3, 8): return {"r": 1000, "n": "38광땡"}
    if k(a) and k(b) and (x, y) == (1, 8): return {"r": 950, "n": "18광땡"}
    if k(a) and k(b) and (x, y) == (1, 3): return {"r": 940, "n": "13광땡"}
    if x == y: return {"r": 800 + x, "n": "장땡" if x == 10 else f"{x}땡"}
    if both(3, 7) and a["s"] and b["s"]: return {"r": 100, "n": "땡잡이", "sp": "ttang"}
    if both(4, 7) and a["s"] and b["s"]: return {"r": 101, "n": "암행어사", "sp": "amhaeng"}
    if both(4, 9): return {"r": 103, "n": "구사", "sp": "gusa"}
    for p, q, r, n in ((1, 2, 760, "알리"), (1, 4, 750, "독사"), (1, 9, 740, "구삥"),
                       (1, 10, 730, "장삥"), (10, 4, 720, "장사"), (4, 6, 710, "세륙")):
        if both(p, q): return {"r": r, "n": n}
    g = (a["m"] + b["m"]) % 10
    return {"r": 100 + g, "n": "갑오" if g == 9 else "망통" if g == 0 else f"{g}끗"}


def judge(p, c):
    def sp(h, o):
        if h.get("sp") == "ttang" and 801 <= o["r"] <= 809: return 1
        if h.get("sp") == "amhaeng" and o["r"] in (950, 940): return 1
        return 0
    if sp(p, c): return 1
    if sp(c, p): return -1
    if (p.get("sp") == "gusa" and c["r"] < 800) or (c.get("sp") == "gusa" and p["r"] < 800): return "redeal"
    return 1 if p["r"] > c["r"] else -1 if p["r"] < c["r"] else 0


# ── 상태 ──
def _new_player(name):
    return {"tok": secrets.token_urlsafe(12), "name": (name or "산 자")[:10], "chips": START,
            "hand": [], "in": 0, "ready": False}


def _deal(st, carry=0):
    d = [{"m": m, "s": s} for m in range(1, 11) for s in (1, 0)]
    random.SystemRandom().shuffle(d)
    st["pot"] = carry
    for i, p in enumerate(st["p"]):
        p["hand"] = [d[i * 2], d[i * 2 + 1]]
        a = min(ANTE, p["chips"]); p["chips"] -= a; st["pot"] += a
        p["in"] = 0; p["ready"] = False
    st["phase"] = "bet"; st["raises"] = 0; st["acted"] = []
    st["turn"] = 1 - st["dealer"]
    st["round"] += 1; st["res"] = None
    st["log"] = (st.get("log") or [])[-6:] + [f"{st['round']}번째 판 — 판돈 {st['pot']}"]


def _show(st, folded=None):
    P = st["p"]
    if folded is not None:
        w = 1 - folded
        P[w]["chips"] += st["pot"]
        st["res"] = {"win": w, "fold": folded, "pot": st["pot"]}
        st["log"].append(f"{P[folded]['name']} 다이 → {P[w]['name']} +{st['pot']}")
    else:
        h = [ev(*P[0]["hand"]), ev(*P[1]["hand"])]
        j = judge(h[0], h[1])
        if j == "redeal":
            st["log"].append(f"구사! 판돈 {st['pot']} 그대로 다시 돌린다")
            st["res"] = {"redeal": True, "h": h, "pot": st["pot"], "hands": [P[0]["hand"], P[1]["hand"]]}
            st["phase"] = "show"; st["carry"] = st["pot"]; st["pot"] = 0
            return
        if j == 0:
            half = st["pot"] // 2
            P[0]["chips"] += half; P[1]["chips"] += st["pot"] - half
            st["res"] = {"win": -1, "h": h, "pot": st["pot"]}
            st["log"].append(f"비김 ({h[0]['n']} = {h[1]['n']}) — 반씩")
        else:
            w = 0 if j == 1 else 1
            P[w]["chips"] += st["pot"]
            st["res"] = {"win": w, "h": h, "pot": st["pot"]}
            st["log"].append(f"{P[w]['name']} {h[w]['n']}로 +{st['pot']}")
        st["res"]["hands"] = [P[0]["hand"], P[1]["hand"]]
    st["carry"] = 0; st["pot"] = 0; st["phase"] = "show"
    if any(p["chips"] < ANTE for p in P):
        st["phase"] = "over"
        loser = 0 if P[0]["chips"] < ANTE else 1
        st["log"].append(f"{P[loser]['name']} 패가 바닥났다 — 승부 끝")


def _act(st, me, a):
    P = st["p"]; o = 1 - me
    if a == "ready":
        if st["phase"] == "over":
            for p in P: p["chips"] = START
            st["phase"] = "show"; st["log"].append("새 승부 — 다시 200씩")
        if st["phase"] not in ("show", "wait"): return "지금은 못 한다"
        if len(P) < 2: return "상대가 아직 안 왔다"
        P[me]["ready"] = True
        if all(p["ready"] for p in P):
            if st["round"] > 0: st["dealer"] = 1 - st["dealer"]
            _deal(st, st.get("carry", 0))
        return None
    if st["phase"] != "bet": return "지금은 못 한다"
    if st["turn"] != me: return "네 차례가 아니다"
    owe = P[o]["in"] - P[me]["in"]
    if a == "die":
        _show(st, folded=me); return None
    if a == "call":
        pay = min(owe, P[me]["chips"]); P[me]["chips"] -= pay; P[me]["in"] += pay; st["pot"] += pay
        st["acted"].append(me)
        if owe > 0 or len(set(st["acted"])) >= 2 or P[o]["chips"] == 0:
            st["log"].append(f"{P[me]['name']} {'콜' if owe else '체크'} → 패 깐다")
            _show(st); return None
        st["log"].append(f"{P[me]['name']} 체크"); st["turn"] = o; return None
    if a == "raise":
        if st["raises"] >= MAXR: return "더는 못 올린다"
        if P[me]["chips"] <= owe: return "패가 모자라다"
        pay = min(owe + max(ANTE, st["pot"] + owe), P[me]["chips"])
        P[me]["chips"] -= pay; P[me]["in"] += pay; st["pot"] += pay
        st["raises"] += 1; st["acted"].append(me); st["turn"] = o
        st["log"].append(f"{P[me]['name']} 따당! (+{pay})"); return None
    return "모르는 동작"


def _view(st, me):
    P = st["p"]; o = 1 - me if len(P) > 1 else None
    res = st.get("res")
    show_opp = st["phase"] in ("show", "over") and res and "hands" in res
    v = {"code": st["code"], "me": me, "phase": st["phase"], "pot": st["pot"], "round": st["round"],
         "turn": st.get("turn"), "raises": st.get("raises", 0), "maxr": MAXR, "ante": ANTE,
         "log": st.get("log", [])[-5:], "res": None,
         "you": {"name": P[me]["name"], "chips": P[me]["chips"], "hand": P[me]["hand"], "in": P[me]["in"],
                 "ready": P[me]["ready"], "eval": ev(*P[me]["hand"]) if P[me]["hand"] else None},
         "opp": None}
    if o is not None:
        v["opp"] = {"name": P[o]["name"], "chips": P[o]["chips"], "in": P[o]["in"], "ready": P[o]["ready"],
                    "n": len(P[o]["hand"]), "hand": P[o]["hand"] if show_opp else None}
        v["owe"] = max(0, P[o]["in"] - P[me]["in"])
    if res:
        r = dict(res); r.pop("hands", None)
        if "win" in r and r["win"] in (0, 1): r["iwin"] = (r["win"] == me)
        if "h" in r: r["mine"] = r["h"][me]; r["theirs"] = r["h"][1 - me]; r.pop("h")
        v["res"] = r
    return v


def _load(cur, code, lock=True):
    cur.execute("SELECT st FROM hw_rooms WHERE code=%s" + (" FOR UPDATE" if lock else ""), (code,))
    row = cur.fetchone()
    return row[0] if row else None


def _save(cur, st):
    cur.execute("UPDATE hw_rooms SET st=%s, upd=now() WHERE code=%s", (json.dumps(st, ensure_ascii=False), st["code"]))


def _who(st, tok):
    for i, p in enumerate(st["p"]):
        if secrets.compare_digest(p["tok"], tok or ""): return i
    return None


@hd_bp.route("/api/hwatu/room/new", methods=["POST"])
def room_new():
    name = (request.get_json(silent=True) or {}).get("name")
    p = _new_player(name)
    cn = _cn()
    try:
        with cn, cn.cursor() as cur:
            for _ in range(8):
                code = "".join(random.SystemRandom().choice(ALPH) for _ in range(5))
                st = {"code": code, "p": [p], "phase": "wait", "dealer": 0, "round": 0, "pot": 0,
                      "carry": 0, "log": [f"{p['name']} 방을 열었다 — 친구를 불러라"], "t": time.time()}
                cur.execute("INSERT INTO hw_rooms(code, st) VALUES(%s,%s) ON CONFLICT DO NOTHING RETURNING code",
                            (code, json.dumps(st, ensure_ascii=False)))
                if cur.fetchone():
                    return jsonify(ok=True, code=code, tok=p["tok"], v=_view(st, 0))
    finally:
        cn.close()
    return jsonify(ok=False, err="방을 못 만들었다"), 500


@hd_bp.route("/api/hwatu/room/<code>/join", methods=["POST"])
def room_join(code):
    code = code.upper()[:8]
    name = (request.get_json(silent=True) or {}).get("name")
    cn = _cn()
    try:
        with cn, cn.cursor() as cur:
            st = _load(cur, code)
            if not st: return jsonify(ok=False, err="없는 방이다"), 404
            if len(st["p"]) >= 2: return jsonify(ok=False, err="이미 둘이 앉았다"), 409
            p = _new_player(name or "산 자2")
            if p["name"] == st["p"][0]["name"]: p["name"] = (p["name"] + "2")[:10]
            st["p"].append(p); st["log"].append(f"{p['name']} 입장 — 둘 다 '시작'을 누르면 패가 돈다")
            _save(cur, st)
            return jsonify(ok=True, code=code, tok=p["tok"], v=_view(st, 1))
    finally:
        cn.close()


@hd_bp.route("/api/hwatu/room/<code>", methods=["GET"])
def room_get(code):
    code = code.upper()[:8]
    cn = _cn()
    try:
        with cn, cn.cursor() as cur:
            st = _load(cur, code, lock=False)
            if not st: return jsonify(ok=False, err="없는 방이다"), 404
            me = _who(st, request.args.get("t"))
            if me is None: return jsonify(ok=False, err="이 방 사람이 아니다"), 403
            r = jsonify(ok=True, v=_view(st, me))
            r.headers["Cache-Control"] = "no-store"
            return r
    finally:
        cn.close()


@hd_bp.route("/api/hwatu/room/<code>/act", methods=["POST"])
def room_act(code):
    code = code.upper()[:8]
    j = request.get_json(silent=True) or {}
    cn = _cn()
    try:
        with cn, cn.cursor() as cur:
            st = _load(cur, code)
            if not st: return jsonify(ok=False, err="없는 방이다"), 404
            me = _who(st, j.get("t"))
            if me is None: return jsonify(ok=False, err="이 방 사람이 아니다"), 403
            err = _act(st, me, j.get("a"))
            if err: return jsonify(ok=False, err=err, v=_view(st, me))
            _save(cur, st)
            return jsonify(ok=True, v=_view(st, me))
    finally:
        cn.close()
