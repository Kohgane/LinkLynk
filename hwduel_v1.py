# 저승 판방 — 화투(섯다 2~6인) · 마작(같은 판 속도 대결 2~6인). 사람+컴퓨터 섞어서.
# 방 상태는 Postgres(DATABASE_URL) hw_rooms. 패는 서버가 돌리고 숨긴다. 노잣돈(앱 재화)은 안 건다.
import os, json, random, secrets, time
from flask import Blueprint, request, jsonify

hd_bp = Blueprint("hwduel", __name__)
_READY = [False]
START, ANTE, MAXR = 200, 10, 2
KW = (1, 3, 8)
ALPH = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
AI_NAMES = ["저승차사", "염라 졸개", "도깨비", "구미호", "처녀귀신", "달걀귀신", "저승사자 막내", "무당귀신"]
AI_LV = {1: "순둥", 2: "보통", 3: "독함"}
TURN_SEC, READY_SEC, AI_THINK = 45, 25, 1.2
RNG = random.SystemRandom()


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


# ── 섯다 족보 (클라이언트 evalHand/judge 와 같은 규칙) ──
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


def judge2(p, c):  # 1:1 (테스트·호환용)
    def sp(h, o):
        if h.get("sp") == "ttang" and 801 <= o["r"] <= 809: return 1
        if h.get("sp") == "amhaeng" and o["r"] in (950, 940): return 1
        return 0
    if sp(p, c): return 1
    if sp(c, p): return -1
    if (p.get("sp") == "gusa" and c["r"] < 800) or (c.get("sp") == "gusa" and p["r"] < 800): return "redeal"
    return 1 if p["r"] > c["r"] else -1 if p["r"] < c["r"] else 0


def judge_n(hs):
    """hs: {idx: eval}. 반환 ("redeal", None) 또는 ("win", [idx...])"""
    ids = list(hs)
    gusa = [i for i in ids if hs[i].get("sp") == "gusa"]
    if gusa:
        others = [hs[i]["r"] for i in ids if i not in gusa]
        if not others or max(others) < 800: return "redeal", None
    top = max(hs[i]["r"] for i in ids)
    if 801 <= top <= 809:
        t = [i for i in ids if hs[i].get("sp") == "ttang"]
        if t: return "win", t
    if top in (950, 940):
        t = [i for i in ids if hs[i].get("sp") == "amhaeng"]
        if t: return "win", t
    return "win", [i for i in ids if hs[i]["r"] == top]


def strength(h):
    r = h["r"]
    if r >= 940: return 1.0
    if r >= 801: return 0.80 + (r - 800) * 0.015
    if r >= 710: return 0.62 + (r - 710) / 50 * 0.12
    if h.get("sp") in ("ttang", "amhaeng"): return 0.45
    if h.get("sp") == "gusa": return 0.5
    return (r - 100) / 9 * 0.58


# ── 공통 ──
def _player(name, ai=0):
    return {"tok": "" if ai else secrets.token_urlsafe(12), "name": (name or "산 자")[:10], "ai": ai,
            "chips": START, "hand": [], "in": 0, "fold": False, "out": False, "ready": bool(ai),
            "last": "", "prog": 0.0, "done": None, "seen": time.time()}


def _ai_name(st):
    used = {p["name"] for p in st["p"]}
    for n in AI_NAMES:
        if n not in used: return n
    return "귀신" + str(len(st["p"]))


def _log(st, s):
    st["log"] = (st.get("log") or [])[-8:] + [s]


# ── 섯다 진행 ──
def _alive(st):  # 판에 낀 사람(다이 안 함)
    return [i for i, p in enumerate(st["p"]) if not p["out"] and not p["fold"]]


def _next_from(st, i, cand):
    n = len(st["p"])
    for k in range(1, n + 1):
        j = (i + k) % n
        if j in cand: return j
    return None


def _deal(st):
    d = [{"m": m, "s": s} for m in range(1, 11) for s in (1, 0)]
    RNG.shuffle(d)
    st["pot"] = st.get("carry", 0); st["carry"] = 0
    k = 0
    for p in st["p"]:
        p["fold"] = False; p["in"] = 0; p["last"] = ""; p["hand"] = []
        if p["out"]: continue
        p["hand"] = [d[k], d[k + 1]]; k += 2
        a = min(ANTE, p["chips"]); p["chips"] -= a; st["pot"] += a
        p["ready"] = bool(p["ai"])
    st["phase"] = "bet"; st["raises"] = 0; st["cur"] = 0; st["res"] = None
    st["round"] += 1
    al = _alive(st)
    st["need"] = [i for i in al if st["p"][i]["chips"] > 0]
    st["turn"] = _next_from(st, st["dealer"], st["need"]) if st["need"] else None
    st["t_last"] = time.time()
    _log(st, f"{st['round']}번째 판 — {len(al)}명, 판돈 {st['pot']}")
    if not st["need"]: _show(st)


def _show(st):
    P = st["p"]; al = _alive(st)
    if len(al) == 1:
        w = al[0]; P[w]["chips"] += st["pot"]
        st["res"] = {"win": [w], "pot": st["pot"], "fold": True, "hands": {}}
        _log(st, f"다 죽고 {P[w]['name']} 혼자 남아 +{st['pot']}")
    else:
        hs = {i: ev(*P[i]["hand"]) for i in al}
        kind, ws = judge_n(hs)
        hands = {str(i): {"hand": P[i]["hand"], "n": hs[i]["n"]} for i in al}
        if kind == "redeal":
            st["res"] = {"redeal": True, "pot": st["pot"], "hands": hands}
            st["carry"] = st["pot"]; st["pot"] = 0
            _log(st, f"구사! 판돈 {st['carry']} 들고 다시 돌린다")
        elif len(ws) > 1:
            st["res"] = {"tie": True, "win": ws, "pot": st["pot"], "hands": hands}
            st["carry"] = st["pot"]; st["pot"] = 0
            _log(st, "비겼다! 판돈 " + str(st["carry"]) + " 묻고 다음 판")
        else:
            share = st["pot"] // len(ws)
            for k, w in enumerate(ws): P[w]["chips"] += share + (st["pot"] - share * len(ws) if k == 0 else 0)
            st["res"] = {"win": ws, "pot": st["pot"], "hands": hands}
            _log(st, " · ".join(P[w]["name"] for w in ws) + f" {hs[ws[0]]['n']}로 +{st['pot'] // len(ws)}")
    st["pot"] = 0; st["phase"] = "show"; st["turn"] = None; st["need"] = []
    st["t_last"] = time.time()
    for p in st["p"]:
        if not p["out"] and p["chips"] < ANTE and not st.get("carry"):
            p["out"] = True; _log(st, f"{p['name']} 패가 바닥났다 — 탈락")
        p["ready"] = bool(p["ai"]) or p["out"]
    if len([p for p in st["p"] if not p["out"]]) <= 1:
        st["phase"] = "over"
        w = [p["name"] for p in st["p"] if not p["out"]]
        _log(st, (w[0] if w else "아무도") + " 최종 승리!")


def _sd_act(st, me, a):
    P = st["p"]
    if st["phase"] != "bet": return "지금은 못 한다"
    if st["turn"] != me: return "내 차례가 아니다"
    p = P[me]; owe = st["cur"] - p["in"]
    if a == "die":
        p["fold"] = True; p["last"] = "다이"
    elif a == "call":
        pay = min(owe, p["chips"]); p["chips"] -= pay; p["in"] += pay; st["pot"] += pay
        p["last"] = ("콜" if owe else "체크") + (" (올인)" if p["chips"] == 0 and owe else "")
    elif a == "raise":
        if st["raises"] >= MAXR: return "더는 못 올린다"
        if p["chips"] <= owe: return "패가 모자라다"
        pay = min(owe + max(ANTE, st["pot"] + owe), p["chips"])
        p["chips"] -= pay; p["in"] += pay; st["pot"] += pay; st["cur"] = max(st["cur"], p["in"])
        st["raises"] += 1; p["last"] = f"따당 +{pay}"
        st["need"] = [i for i in _alive(st) if i != me and P[i]["chips"] > 0]
    else:
        return "모르는 동작"
    if me in st["need"]: st["need"].remove(me)
    _log(st, f"{p['name']} {p['last']}")
    st["t_last"] = time.time()
    if len(_alive(st)) <= 1 or not st["need"]:
        _show(st)
    else:
        st["turn"] = _next_from(st, me, st["need"])
    return None


def _sd_ready(st, me):
    P = st["p"]
    if st["phase"] == "over":
        if me != 0: return "방장만 새 판을 연다"
        for p in P: p.update({"chips": START, "out": False, "hand": [], "fold": False, "in": 0})
        st["phase"] = "show"; st["carry"] = 0; _log(st, "새 승부 — 다시 200씩")
    if st["phase"] not in ("show",): return "지금은 못 한다"
    P[me]["ready"] = True
    _maybe_deal(st)
    return None


def _maybe_deal(st):
    if st["phase"] == "show" and all(p["ready"] or p["out"] for p in st["p"]):
        live = [i for i, p in enumerate(st["p"]) if not p["out"]]
        if st["round"] > 0 and live: st["dealer"] = _next_from(st, st["dealer"], live)
        _deal(st)


def _ai_move(st, i):
    p = st["p"][i]; lv = p["ai"]
    s = strength(ev(*p["hand"])) + RNG.uniform(-0.08, 0.08)
    owe = st["cur"] - p["in"]
    bluff = {1: 0.03, 2: 0.12, 3: 0.28}[lv]
    fold_t = {1: 0.44, 2: 0.32, 3: 0.22}[lv]  # 2026-12-04 아주 살짝 하향
    raise_t = {1: 0.87, 2: 0.74, 3: 0.64}[lv]
    can_raise = st["raises"] < MAXR and p["chips"] > owe
    if can_raise and (s >= raise_t or RNG.random() < bluff): return "raise"
    if owe > 0 and s < fold_t and RNG.random() < {1: 0.75, 2: 0.6, 3: 0.5}[lv]: return "die"
    return "call"


def _sd_tick(st):
    """AI 차례·시간초과 처리. 바뀌었으면 True."""
    now = time.time(); ch = False
    for _ in range(8):
        if st["phase"] == "bet" and st["turn"] is not None:
            p = st["p"][st["turn"]]
            if p["ai"] and now - st["t_last"] >= AI_THINK:
                _sd_act(st, st["turn"], _ai_move(st, st["turn"])); st["t_last"] = now; ch = True
                break  # 한 번에 한 수 — 사람이 보이게
            if not p["ai"] and now - st["t_last"] >= TURN_SEC:
                owe = st["cur"] - p["in"]
                _sd_act(st, st["turn"], "die" if owe > 0 else "call"); p["last"] += " (시간초과)"; ch = True
                continue
        if st["phase"] == "show" and now - st["t_last"] >= READY_SEC:
            for p in st["p"]: p["ready"] = True
            _maybe_deal(st); ch = True; continue
        break
    return ch


# ── 마작 속도 대결 ──
MJ_LV = {1: 3, 2: 6, 3: 9}          # 판 크기 → 마작 층
MJ_AI_SEC = {1: 100, 2: 70, 3: 45}  # 컴퓨터가 한 판 깨는 데 걸리는 대략 초
MJ_UNDER = {1: 75, 2: 150, 3: 240}  # '시간 안에 완주' 미션 기준(판 크기별 초)
# 대결 미션 — 판마다 셋을 뽑아 모두 같은 걸 받는다. first·under 는 서버가, 나머지는 손에서 잰다.
MJ_MS = ["first", "under", "clean", "combo5", "solo", "zhong4", "pairs20"]


def _mj_prog(st, p, now):
    if not p["ai"]: return p["prog"]
    if st["phase"] not in ("run", "over") or not st.get("t0"): return 0.0
    el = now - st["t0"]
    return max(0.0, min(1.0, el / p["fin"]))


def _mj_tick(st):
    if st["phase"] != "run": return False
    now = time.time(); ch = False
    for i, p in enumerate(st["p"]):
        if p["ai"] and p["done"] is None and _mj_prog(st, p, now) >= 1:
            p["done"] = round(p["fin"], 1); ch = True
            _log(st, f"{p['name']} 완주 ({_fmt(p['done'])})")
    if all(p["done"] is not None or (not p["ai"] and now - p.get("seen", now) > 120) for p in st["p"]):
        st["phase"] = "over"; ch = True
    return ch


def _fmt(s):
    s = int(s); return f"{s // 60}:{s % 60:02d}"


def _mj_act(st, me, a, j):
    P = st["p"]; p = P[me]
    if a == "start":
        if me != 0: return "방장만 시작한다"
        if st["phase"] not in ("wait", "over"): return "이미 달리는 중"
        if len(P) < 2: return "적어도 둘은 있어야 한다"
        st["seed"] = RNG.randrange(1, 2 ** 31); st["t0"] = time.time() + 4
        st["ms"] = RNG.sample(MJ_MS, 3)
        for q in P:
            q.update(prog=0.0, done=None, ms=[])
            if q["ai"]: q["fin"] = MJ_AI_SEC[q["ai"]] * MJ_LV[st["size"]] / 6 * RNG.uniform(0.85, 1.2)
        st["phase"] = "run"; st["round"] += 1
        _log(st, f"{st['round']}번째 판 — 3·2·1 출발!"); return None
    if a == "prog":
        if st["phase"] != "run" or p["done"] is not None: return None
        try: p["prog"] = max(p["prog"], min(1.0, float(j.get("v", 0))))
        except Exception: pass
        return None
    if a == "done":
        if st["phase"] != "run" or p["done"] is not None: return None
        p["prog"] = 1.0; p["done"] = round(max(1, time.time() - st["t0"]), 1)
        first = not any(q["done"] is not None and q["done"] < 9999 for k, q in enumerate(P) if k != me)
        got = [k for k in (j.get("ms") or []) if k in st.get("ms", []) and k not in ("first", "under")][:3]
        if "first" in st.get("ms", []) and first: got.append("first")
        if "under" in st.get("ms", []) and p["done"] <= MJ_UNDER[st["size"]]: got.append("under")
        p["ms"] = got
        _log(st, f"{p['name']} 완주 ({_fmt(p['done'])})")
        _mj_tick(st); return None
    if a == "giveup":
        if st["phase"] == "run" and p["done"] is None:
            p["done"] = 9999; _log(st, f"{p['name']} 포기"); _mj_tick(st)
        return None
    return "모르는 동작"


# ── 화면에 줄 것 ──
def _view(st, me):
    now = time.time(); P = st["p"]; kind = st["kind"]
    v = {"code": st["code"], "kind": kind, "me": me, "host": me == 0, "cap": st["cap"], "phase": st["phase"],
         "round": st["round"], "log": (st.get("log") or [])[-6:], "started": st.get("started", False)}
    if kind == "sd":
        res = st.get("res")
        show = st["phase"] in ("show", "over") and res is not None
        v.update(pot=st["pot"], turn=st.get("turn"), dealer=st.get("dealer", 0), maxr=MAXR, ante=ANTE,
                 raises=st.get("raises", 0), cur=st.get("cur", 0),
                 left=max(0, int((TURN_SEC if st["phase"] == "bet" else READY_SEC) - (now - st.get("t_last", now)))))
        v["players"] = []
        for i, p in enumerate(P):
            q = {"i": i, "name": p["name"], "ai": p["ai"], "chips": p["chips"], "in": p["in"], "fold": p["fold"],
                 "out": p["out"], "ready": p["ready"], "last": p["last"], "n": len(p["hand"])}
            if i == me and p["hand"]:
                q["hand"] = p["hand"]; q["ev"] = ev(*p["hand"])["n"]
            elif show and str(i) in (res.get("hands") or {}):
                q["hand"] = res["hands"][str(i)]["hand"]; q["ev"] = res["hands"][str(i)]["n"]
            v["players"].append(q)
        v["owe"] = max(0, st.get("cur", 0) - P[me]["in"])
        if res:
            v["res"] = {k: res[k] for k in ("win", "pot", "fold", "redeal", "tie") if k in res}
    else:
        v.update(size=st["size"], lv=MJ_LV[st["size"]], seed=st.get("seed"),
                 t0=st.get("t0"), now=now)
        v["ms"] = st.get("ms") or []; v["under"] = MJ_UNDER[st["size"]]
        v["players"] = [{"i": i, "name": p["name"], "ai": p["ai"], "ms": p.get("ms") or [],
                         "prog": round(_mj_prog(st, p, now), 3), "done": p["done"]} for i, p in enumerate(P)]
    return v


def _load(cur, code, lock=True):
    cur.execute("SELECT st FROM hw_rooms WHERE code=%s" + (" FOR UPDATE" if lock else ""), (code,))
    row = cur.fetchone()
    return row[0] if row else None


def _save(cur, st):
    cur.execute("UPDATE hw_rooms SET st=%s, upd=now() WHERE code=%s", (json.dumps(st, ensure_ascii=False), st["code"]))


def _who(st, tok):
    if not tok: return None
    for i, p in enumerate(st["p"]):
        if p["tok"] and secrets.compare_digest(p["tok"], tok): return i
    return None


def _busy(st):
    """패를 돌리는 중(섯다 베팅)·달리는 중(마작)이면 자리를 못 바꾼다. 판과 판 사이엔 바꿀 수 있다."""
    return (st["kind"] == "sd" and st["phase"] == "bet") or (st["kind"] == "mj" and st["phase"] == "run")


def _tick(st):
    return _sd_tick(st) if st["kind"] == "sd" else _mj_tick(st)


# ── API ──
@hd_bp.route("/api/hwatu/room/new", methods=["POST"])
def room_new():
    j = request.get_json(silent=True) or {}
    kind = "mj" if j.get("kind") == "mj" else "sd"
    cap = max(2, min(6, int(j.get("cap") or 2)))
    ai_n = max(0, min(cap - 1, int(j.get("ai") or 0)))
    ai_lv = max(1, min(3, int(j.get("lv") or 2)))
    p = _player(j.get("name"))
    st = {"kind": kind, "cap": cap, "p": [p], "phase": "wait", "dealer": 0, "round": 0, "pot": 0, "carry": 0,
          "log": [f"{p['name']} 방을 열었다"], "t_last": time.time(), "size": max(1, min(3, int(j.get("size") or 2)))}
    for _ in range(ai_n):
        st["p"].append(_player(_ai_name(st), ai=ai_lv))
    if ai_n: _log(st, f"컴퓨터 {ai_n}명 착석 ({AI_LV[ai_lv]})")
    cn = _cn()
    try:
        with cn, cn.cursor() as cur:
            for _ in range(8):
                code = "".join(RNG.choice(ALPH) for _ in range(5))
                st["code"] = code
                if j.get("go") and len(st["p"]) >= 2: _start(st)
                cur.execute("INSERT INTO hw_rooms(code, st) VALUES(%s,%s) ON CONFLICT DO NOTHING RETURNING code",
                            (code, json.dumps(st, ensure_ascii=False)))
                if cur.fetchone():
                    return jsonify(ok=True, code=code, tok=p["tok"], v=_view(st, 0))
    finally:
        cn.close()
    return jsonify(ok=False, err="방을 못 만들었다"), 500


def _start(st):
    st["started"] = True
    if st["kind"] == "sd":
        st["phase"] = "show"
        for p in st["p"]: p["ready"] = True
        _maybe_deal(st)
    else:
        _mj_act(st, 0, "start", {})


@hd_bp.route("/api/hwatu/room/<code>/join", methods=["POST"])
def room_join(code):
    code = code.upper()[:8]
    j = request.get_json(silent=True) or {}
    cn = _cn()
    try:
        with cn, cn.cursor() as cur:
            st = _load(cur, code)
            if not st: return jsonify(ok=False, err="없는 방이다"), 404
            if st.get("kind", "sd") == "sd" and "kind" not in st: return jsonify(ok=False, err="옛날 방이다 — 새로 열어라"), 410
            if len(st["p"]) >= st["cap"]: return jsonify(ok=False, err="자리가 꽉 찼다"), 409
            if st.get("started") and st["kind"] == "sd" and st["phase"] == "bet":
                return jsonify(ok=False, err="지금 패를 돌리는 중이다 — 이 판 끝나면 다시 눌러라"), 409
            if st["kind"] == "mj" and st["phase"] == "run":
                return jsonify(ok=False, err="지금 달리는 중이다 — 이 판 끝나면 다시 눌러라"), 409
            p = _player(j.get("name") or f"산 자{len(st['p']) + 1}")
            if p["name"] in {q["name"] for q in st["p"]}: p["name"] = (p["name"][:8] + str(len(st["p"]) + 1))
            if st.get("started") and st["kind"] == "sd": p["ready"] = False      # 판 사이에 들어온 사람은 다음 판부터
            st["p"].append(p); _log(st, f"{p['name']} 입장 ({len(st['p'])}/{st['cap']})")
            _save(cur, st)
            me = len(st["p"]) - 1
            _notify(st, 0, "저승 판방 · 친구 입장!", f"{p['name']} 님이 들어왔다 ({len(st['p'])}/{st['cap']}) — 시작을 누르세요")
            return jsonify(ok=True, code=code, tok=p["tok"], v=_view(st, me))
    finally:
        cn.close()


@hd_bp.route("/api/hwatu/room/<code>", methods=["GET"])
def room_get(code):
    code = code.upper()[:8]
    cn = _cn()
    try:
        with cn, cn.cursor() as cur:
            st = _load(cur, code)
            if not st: return jsonify(ok=False, err="없는 방이다"), 404
            if "kind" not in st: return jsonify(ok=False, err="옛날 방이다 — 새로 열어라"), 410
            me = _who(st, request.args.get("t"))
            if me is None: return jsonify(ok=False, err="이 방 사람이 아니다"), 403
            before = (st["phase"], st.get("turn"))
            st["p"][me]["seen"] = time.time()
            _tick(st)
            _save(cur, st)
            _after(st, before, None)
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
            if "kind" not in st: return jsonify(ok=False, err="옛날 방이다 — 새로 열어라"), 410
            me = _who(st, j.get("t"))
            if me is None: return jsonify(ok=False, err="이 방 사람이 아니다"), 403
            a = j.get("a"); before = (st["phase"], st.get("turn"))
            st["p"][me]["seen"] = time.time()
            err = None
            if a == "addai":
                if me != 0: err = "방장만 한다"
                elif _busy(st): err = "판이 도는 중이다 — 끝나고 앉혀라"
                elif len(st["p"]) >= st["cap"]: err = "자리가 꽉 찼다 — 최대 인원을 늘려라"
                else:
                    lv = max(1, min(3, int(j.get("lv") or 2)))
                    st["p"].append(_player(_ai_name(st), ai=lv)); _log(st, f"컴퓨터 {st['p'][-1]['name']} 착석 ({AI_LV[lv]})")
            elif a == "kick":
                k = int(j.get("i") or -1)
                if me != 0 or k <= 0 or k >= len(st["p"]) or _busy(st): err = "못 뺀다 (판이 도는 중엔 못 뺀다)"
                else:
                    _log(st, f"{st['p'][k]['name']} 퇴장"); st["p"].pop(k)
                    st["res"] = None
                    if st.get("dealer", 0) >= len(st["p"]): st["dealer"] = 0
                    if st["kind"] == "sd" and st.get("started") and len([q for q in st["p"] if not q["out"]]) <= 1:
                        st["phase"] = "over"
            elif a == "cap":
                try: n = int(j.get("v") or 0)
                except Exception: n = 0
                if me != 0: err = "방장만 바꾼다"
                elif not 2 <= n <= 6: err = "2~6명만 된다"
                elif n < len(st["p"]): err = f"지금 {len(st['p'])}명이 앉아 있다 — 먼저 빼고 줄여라"
                else:
                    st["cap"] = n; _log(st, f"방장이 최대 인원을 {n}명으로 바꿨다")
            elif a == "start":
                if me != 0: err = "방장만 시작한다"
                elif len(st["p"]) < 2: err = "적어도 둘은 있어야 한다 — 컴퓨터를 앉혀라"
                elif st["kind"] == "sd":
                    if st.get("started"): err = "이미 시작했다"
                    else: _start(st)
                else:
                    st["started"] = True; err = _mj_act(st, me, "start", j)
            elif st["kind"] == "sd":
                err = _sd_ready(st, me) if a == "ready" else _sd_act(st, me, a)
            else:
                err = _mj_act(st, me, a, j)
            if err: return jsonify(ok=False, err=err, v=_view(st, me))
            _tick(st)
            _save(cur, st)
            _after(st, before, me)
            return jsonify(ok=True, v=_view(st, me))
    finally:
        cn.close()


def _after(st, before, actor):
    """사람에게 갈 알림 — 내 차례가 됐거나 판이 시작됐을 때."""
    try:
        if st["kind"] == "sd":
            t = st.get("turn")
            if st["phase"] == "bet" and t is not None and (before[0] != "bet" or before[1] != t) and not st["p"][t]["ai"] and t != actor:
                _notify(st, t, "저승화투 · 내 차례", f"판돈 {st['pot']} — 다이·콜·따당")
        elif st["phase"] == "run" and before[0] != "run":
            for i, p in enumerate(st["p"]):
                if not p["ai"] and i != actor: _notify(st, i, "저승마작 · 출발!", "판이 열렸다 — 지금 들어와서 달려라")
    except Exception:
        pass


# ── 웹 푸시(VAPID + aes128gcm, cryptography 만 사용) — 상대가 들어오거나 내 차례면 알림 ──
import base64, hmac, hashlib, threading, urllib.request as _ur
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import serialization, hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
_VK = [None]


def _b64u(b): return base64.urlsafe_b64encode(b).rstrip(b"=").decode()
def _ub64u(s): return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
def _hm(k, m): return hmac.new(k, m, hashlib.sha256).digest()


def _vapid():
    if _VK[0]: return _VK[0]
    cn = _cn()
    try:
        with cn, cn.cursor() as c:
            c.execute("CREATE TABLE IF NOT EXISTS hw_kv(k text primary key, v text)")
            c.execute("SELECT v FROM hw_kv WHERE k='vapid'")
            r = c.fetchone()
            if not r:
                pk = ec.generate_private_key(ec.SECP256R1())
                pem = pk.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                       serialization.NoEncryption()).decode()
                c.execute("INSERT INTO hw_kv(k,v) VALUES('vapid',%s) ON CONFLICT (k) DO NOTHING", (pem,))
                c.execute("SELECT v FROM hw_kv WHERE k='vapid'")
                r = c.fetchone()
    finally:
        cn.close()
    pk = serialization.load_pem_private_key(r[0].encode(), None)
    pub = pk.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    _VK[0] = (pk, pub)
    return _VK[0]


def _encrypt(sub, data):
    ua_pub = _ub64u(sub["keys"]["p256dh"]); auth = _ub64u(sub["keys"]["auth"])
    eph = ec.generate_private_key(ec.SECP256R1())
    as_pub = eph.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    shared = eph.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_pub))
    ikm = _hm(_hm(auth, shared), b"WebPush: info\x00" + ua_pub + as_pub + b"\x01")
    salt = os.urandom(16); prk = _hm(salt, ikm)
    cek = _hm(prk, b"Content-Encoding: aes128gcm\x00\x01")[:16]
    nonce = _hm(prk, b"Content-Encoding: nonce\x00\x01")[:12]
    ct = AESGCM(cek).encrypt(nonce, data + b"\x02", None)
    return salt + (4096).to_bytes(4, "big") + bytes([65]) + as_pub + ct


def _jwt(aud):
    pk, pub = _vapid()
    h = _b64u(json.dumps({"typ": "JWT", "alg": "ES256"}).encode())
    b = _b64u(json.dumps({"aud": aud, "exp": int(time.time()) + 12 * 3600,
                          "sub": "mailto:cigua7134@gmail.com"}).encode())
    r, s = decode_dss_signature(pk.sign((h + "." + b).encode(), ec.ECDSA(hashes.SHA256())))
    return h + "." + b + "." + _b64u(r.to_bytes(32, "big") + s.to_bytes(32, "big")), _b64u(pub)


def _push_one(sub, title, body, url):
    try:
        ep = sub["endpoint"]; u = ep.split("/")
        tok, k = _jwt(u[0] + "//" + u[2])
        data = _encrypt(sub, json.dumps({"title": title, "body": body, "url": url}, ensure_ascii=False).encode())
        rq = _ur.Request(ep, data=data, method="POST", headers={
            "Authorization": f"vapid t={tok}, k={k}", "Content-Encoding": "aes128gcm",
            "Content-Type": "application/octet-stream", "TTL": "300", "Urgency": "high"})
        _ur.urlopen(rq, timeout=10).read()
    except Exception as e:
        print("hwduel push fail", str(e)[:200])


def _notify(st, who, title, body):
    """who 가 최근 4초 안에 화면을 보고 있으면(폴링 중) 생략."""
    try:
        p = st["p"][who]
        if not p.get("sub") or time.time() - float(p.get("seen") or 0) < 4: return
        url = "https://apps.kohganemultishop.org/" + ("majak/race.html" if st.get("kind") == "mj" else "hwatu/duel.html") + "?r=" + st["code"]
        threading.Thread(target=_push_one, args=(p["sub"], title, body, url), daemon=True).start()
    except Exception:
        pass


@hd_bp.route("/api/hwatu/push/key")
def push_key():
    return jsonify(ok=True, key=_b64u(_vapid()[1]))


@hd_bp.route("/api/hwatu/room/<code>/sub", methods=["POST"])
def room_sub(code):
    code = code.upper()[:8]
    j = request.get_json(silent=True) or {}
    sub = j.get("sub") or {}
    if not (isinstance(sub, dict) and str(sub.get("endpoint", "")).startswith("https://") and (sub.get("keys") or {}).get("p256dh")):
        return jsonify(ok=False, err="bad sub"), 400
    sub = {"endpoint": sub["endpoint"][:600], "keys": {"p256dh": sub["keys"]["p256dh"][:200], "auth": sub["keys"].get("auth", "")[:100]}}
    cn = _cn()
    try:
        with cn, cn.cursor() as cur:
            st = _load(cur, code)
            if not st: return jsonify(ok=False), 404
            me = _who(st, j.get("t"))
            if me is None: return jsonify(ok=False), 403
            st["p"][me]["sub"] = sub; _save(cur, st)
            return jsonify(ok=True)
    finally:
        cn.close()

# ── 앱 심사용 영상 보관 (애플 심사관이 볼 화면 녹화) — 올리기는 해시가 맞는 사람만, 보기는 누구나 ──
_BLOB_H = "036af2dadfc83ec279fc743ac75fdcc3a87496815cb528858b63e1a82bc27d4e"


def _blob_cn():
    cn = _cn()
    with cn, cn.cursor() as c:
        c.execute("CREATE TABLE IF NOT EXISTS kg_blob(name text primary key, ctype text, data bytea, at timestamptz default now())")
    return cn


@hd_bp.route("/api/kgblob/<name>", methods=["POST"])
def blob_put(name):
    h = hashlib.sha256((request.headers.get("X-Kg-Pass") or "").encode()).hexdigest()
    if not hmac.compare_digest(h, _BLOB_H): return jsonify(ok=False), 403
    import re as _re
    if not _re.fullmatch(r"[a-z0-9_\-]{1,40}\.(mp4|png|jpg)", name): return jsonify(ok=False, err="name"), 400
    data = request.get_data()
    if not data or len(data) > 20 * 1024 * 1024: return jsonify(ok=False, err="size"), 400
    ct = {"mp4": "video/mp4", "png": "image/png", "jpg": "image/jpeg"}[name.rsplit(".", 1)[1]]
    import psycopg2
    cn = _blob_cn()
    try:
        with cn, cn.cursor() as c:
            c.execute("INSERT INTO kg_blob(name,ctype,data) VALUES(%s,%s,%s) ON CONFLICT (name) DO UPDATE SET ctype=EXCLUDED.ctype, data=EXCLUDED.data, at=now()",
                      (name, ct, psycopg2.Binary(data)))
    finally:
        cn.close()
    return jsonify(ok=True, url="https://apps.kohganemultishop.org/review/" + name, n=len(data))


@hd_bp.route("/review/<name>")
def blob_get(name):
    from flask import Response
    cn = _blob_cn()
    try:
        with cn, cn.cursor() as c:
            c.execute("SELECT ctype, data FROM kg_blob WHERE name=%s", (name,))
            r = c.fetchone()
    finally:
        cn.close()
    if not r: return "없음", 404
    ct, data = r[0], bytes(r[1]); n = len(data)
    rg = request.headers.get("Range", "")
    import re as _re
    m = _re.match(r"bytes=(\d*)-(\d*)", rg)
    if m and (m.group(1) or m.group(2)):          # 사파리는 영상을 조각(Range)으로 달라고 한다
        a = int(m.group(1)) if m.group(1) else max(0, n - int(m.group(2)))
        b = int(m.group(2)) if m.group(1) and m.group(2) else n - 1
        b = min(b, n - 1)
        rs = Response(data[a:b + 1], 206, mimetype=ct)
        rs.headers["Content-Range"] = f"bytes {a}-{b}/{n}"
    else:
        rs = Response(data, 200, mimetype=ct)
    rs.headers["Accept-Ranges"] = "bytes"; rs.headers["Cache-Control"] = "public, max-age=3600"
    rs.headers["Access-Control-Allow-Origin"] = "*"
    return rs
