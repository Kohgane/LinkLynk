# -*- coding: utf-8 -*-
"""돼지레이다 예비 경로 — 브리가네(블루호스트)가 막혀도 렌더 안에서 바로 실존 가게 후보를 긁는다.
국내: 네이버 지역검색(지도 등록 가게) + 블로그 후기 발췌(체험단·협찬 글 제외)
해외: 오픈스트리트맵(노미나팀) 식당 + 한국인 블로그 후기 발췌
음식 칩을 고르면 그 업종만, 체인은 빼지 않고 그 지점 후기(블로그·네이버 카페)가 있을 때만 남긴다. 카카오맵(KAKAO_REST_KEY 또는 KAKAO_CLIENT_ID)도 후보로 쓴다.
키는 렌더 환경변수 NAVER_CLIENT_ID / NAVER_CLIENT_SECRET 만 쓴다."""
import os, re, json, time, urllib.request, urllib.parse, urllib.error
from concurrent.futures import ThreadPoolExecutor

AD = re.compile(r'체험단|협찬|원고료|소정의|제공받아|지원받아|업체로부터')
CHAIN = re.compile(r'(맥도날드|버거킹|롯데리아|KFC|스타벅스|이디야|투썸|파리바게뜨|뚜레쥬르|본죽|김밥천국|맘스터치|서브웨이|도미노|피자헛|교촌|BBQ|bhc|굽네|'
                   r'McDonald|Burger King|Starbucks|Subway|Domino|Pizza Hut|Hooters|Costa|Luckin|瑞幸|麦当劳|肯德基|星巴克|必胜客|汉堡王|德克士|Tim Hortons|Shake Shack|Wagas)', re.I)
# 음식 칩마다: 검색어 · 반드시 맞아야 할 업종 · 섞이면 안 되는 업종(고기 골랐는데 쌀국수 나오던 문제)
FOODS = [
    ('국밥', ['국밥', '해장국', '순대국', '곰탕', '설렁탕', '감자탕'],
     r'국밥|해장|곰탕|설렁탕|순대|감자탕|추어탕|내장탕|선지|수육|돼지국|소머리|육개장|탕', r'베트남|쌀국수|태국|일식|양식|중식|카페|분식'),
    ('고기', ['고기집', '삼겹살', '소고기 구이', '갈비', '곱창', '한우'],
     r'육류|고기|구이|삼겹|목살|갈비|곱창|막창|대창|한우|소고기|돼지|양꼬치|양갈비|닭갈비|족발|보쌈|숯불|정육|특수부위|오리|불고기', r'베트남|쌀국수|태국|인도|멕시칸|카페|분식|일식당|라멘|초밥|국수|칼국수|냉면|피자|버거|치킨'),
    ('회', ['횟집', '해산물', '조개구이', '장어', '아구찜'],
     r'회|해산물|해물|생선|수산|조개|장어|아구|대게|킹크랩|굴|전복|낙지|쭈꾸미|주꾸미|복어|매운탕|물회|초밥|오마카세', r'베트남|쌀국수|태국|카페|분식|치킨|피자'),
    ('면', ['칼국수', '국수', '냉면', '막국수', '밀면'],
     r'국수|칼국수|냉면|막국수|밀면|수제비|우동|소바|면요리|콩국수|잔치국수|비빔국수|라멘', r'카페|술집|호프'),
    ('백반', ['백반', '한정식', '기사식당', '가정식', '쌈밥'],
     r'백반|한정식|한식|가정식|기사식당|정식|쌈밥|보리밥|비빔밥|청국장|된장|생선구이|제육|밥집', r'베트남|쌀국수|태국|일식|양식|중식|카페|술집|호프'),
    ('분식', ['분식', '떡볶이', '김밥', '시장 먹거리', '만두'],
     r'분식|떡볶이|김밥|순대|튀김|만두|어묵|호떡|시장|핫도그', r'카페|술집|호프'),
    ('중식', ['중국집', '짬뽕', '짜장면', '중화요리', '딤섬'],
     r'중식|중국|중화|짜장|짬뽕|탕수육|딤섬|만두|마라|양꼬치', r'카페|술집|호프'),
    ('빵', ['빵집', '베이커리', '디저트', '제과점'],
     r'베이커리|빵|제과|디저트|케이크|도넛|떡|과자|카페', r'술집|호프'),
]
# 오픈스트리트맵 cuisine 꼬리표로 거르는 해외용
FOODS_OSM = {'국밥': r'soup|korean', '고기': r'bbq|barbecue|grill|steak|meat|yakiniku|korean_bbq|churrasco|kebab|hot_pot',
             '회': r'seafood|fish|sushi|oyster', '면': r'noodle|ramen|udon|soba|pho|pasta|lamian',
             '백반': r'korean|regional|local|home', '분식': r'street|snack|dumpling|korean',
             '중식': r'chinese|dumpling|dim_sum|sichuan|cantonese|hot_pot', '빵': r'bakery|pastry|cake|dessert|coffee'}
FOODK = {k: q[0] for k, q, _o, _n in FOODS}


def _fspec(food):
    f = food or ''
    if '아무' in f:
        return None
    for k, qs, ok, no in FOODS:
        if k in f:
            return {'k': k, 'qs': qs, 'ok': re.compile(ok), 'no': re.compile(no), 'osm': re.compile(FOODS_OSM.get(k, '$^'), re.I)}
    return None


def food_ok(c, food):
    """후보 하나가 고른 음식 종류에 맞는지 — 업종(카테고리)으로 판정, 업종이 비면 상호로."""
    sp = _fspec(food)
    if not sp:
        return True
    cat = c.get('cat') or ''
    if sp['no'].search(cat):
        return False
    if cat.strip(' >'):
        return bool(sp['ok'].search(cat) or sp['osm'].search(cat))
    return bool(sp['ok'].search(c.get('title') or ''))       # 업종이 비었을 때만 상호로


def _branch(name):
    """'교촌치킨 종로점' → '종로점' (체인 지점 이름). 본점·직영점은 지점 표시로 안 친다."""
    m = re.search(r'(\S{1,10}점)\s*$', name or '')
    if not m or m.group(1) in ('본점', '직영점', '맛집점') or ' ' not in (name or '').strip():
        return ''
    return m.group(1)


LOCALW = re.compile(r'노포|단골|현지인|동네|토박이|오래된|몇\s*년째|어릴\s*때부터|사장님|할머니|할매|줄\s*서')
NUA = {'User-Agent': 'DwaejiRadar/1.0 (+https://apps.kohganemultishop.org/dwaeji)'}


def _strip(s):
    return re.sub(r'<[^>]+>|&[a-z#0-9]+;', '', s or '').strip()


DIAG = {}
import threading as _th
_RL, _RL_T = _th.Lock(), [0.0]
_KEYS = {'ok': None, 'at': 0}


def _key_pool():
    """검색 API 키 후보: 전용 환경변수 → 로그인용 환경변수 → 회원이 저장해 둔 네이버 키(암호화 저장분)."""
    pool = []
    for a, b in (('NAVER_SEARCH_ID', 'NAVER_SEARCH_SECRET'), ('NAVER_CLIENT_ID', 'NAVER_CLIENT_SECRET')):
        if os.environ.get(a) and os.environ.get(b):
            pool.append((os.environ[a], os.environ[b], 'env:' + a))
    try:
        import store
        rows = store._q("SELECT id FROM linklynk_users WHERE naver_id_enc IS NOT NULL LIMIT 8", (), fetch="all") or []
        for r in rows:
            k = store.get_naver_keys(r.get('id') if isinstance(r, dict) else r[0])
            if k:
                pool.append((k['client_id'], k['client_secret'], 'user'))
    except Exception as e:
        DIAG['store'] = type(e).__name__
    return pool


def _naver_raw(kind, q, n, cid, csec):
    rq = urllib.request.Request('https://openapi.naver.com/v1/search/%s.json?display=%d&query=%s' % (kind, n, urllib.parse.quote(q)),
                                headers={'X-Naver-Client-Id': cid, 'X-Naver-Client-Secret': csec})
    for att in range(3):
        with _RL:                                      # 네이버 검색 API는 초당 10건 — 몰아 쏘면 429로 후기가 통째로 빈다
            w = _RL_T[0] + 0.12 - time.time()
            if w > 0:
                time.sleep(w)
            _RL_T[0] = time.time()
        try:
            return json.load(urllib.request.urlopen(rq, timeout=6)).get('items', [])
        except urllib.error.HTTPError as e:
            if e.code != 429 or att == 2:
                raise
            DIAG['429'] = DIAG.get('429', 0) + 1
            time.sleep(0.6 * (att + 1))


def _pick_key():
    if _KEYS['ok'] and time.time() - _KEYS['at'] < 3600:
        return _KEYS['ok']
    tried = []
    for cid, csec, src in _key_pool():
        try:
            _naver_raw('local', '서울 맛집', 1, cid, csec)
            _KEYS.update(ok=(cid, csec), at=time.time())
            DIAG['key'] = src
            DIAG['tried'] = tried
            return _KEYS['ok']
        except urllib.error.HTTPError as e:
            tried.append('%s:%s' % (src, e.code))
        except Exception as e:
            tried.append('%s:%s' % (src, type(e).__name__))
    DIAG['key'] = None
    DIAG['tried'] = tried
    return None


def _naver(kind, q, n=5):
    k = _pick_key()
    if not k:
        raise RuntimeError('no naver search key')
    return _naver_raw(kind, q, n, k[0], k[1])


def diag():
    _pick_key()
    return dict(DIAG)


def _nom(path, params, t=8):
    u = 'https://nominatim.openstreetmap.org/' + path + '?' + urllib.parse.urlencode(params)
    return json.load(urllib.request.urlopen(urllib.request.Request(u, headers=NUA), timeout=t))


def _in_kr(lat, lng):
    return 33.0 <= lat <= 38.7 and 124.5 <= lng <= 131.9


def _reviews(names, area, strict=False, branch=''):
    """가게 이름(들)로 블로그·카페(맘카페·동네 카페) 글을 찾아, 그 가게 얘기이면서 먹은 얘기인 발췌만.
    체인 지점은 지점 이름('종로점')이 글에 있어야 센다 — 같은 간판이라도 지점마다 맛이 달라서.
    돌려주는 값: (발췌 최대 4개, 점수 정보 dict)"""
    its = []
    for nm in [x for x in names if x][:2]:
        for kind, n in (('blog', 10), ('cafearticle', 10)):
            try:
                for it in _naver(kind, '%s %s%s' % (area, nm, ' 맛집' if strict else ''), n):
                    it['_k'] = kind; its.append(it)
            except Exception:
                pass
    out, seen = [], set()
    keys = [re.sub(r'\s', '', k)[:5].lower() for k in names if k]
    bk = re.sub(r'\s', '', branch)[:-1] if branch else ''           # '종로점' → '종로'
    sc = {'blog': 0, 'cafe': 0, 'local': 0}
    for it in its:
        d, t = _strip(it.get('description')), _strip(it.get('title'))
        if len(d) < 30 or d[:40] in seen or AD.search(d + t) or 'copyright' in d.lower():
            continue
        flat = re.sub(r'\s', '', (t if strict else d + t)).lower()
        if keys and not any(k in flat for k in keys):   # 해외는 글 제목에 가게 이름이 있어야(동명 화가·공연 글 차단)
            continue
        if bk and bk not in re.sub(r'\s', '', d + t):     # 체인: 그 지점 얘기가 아니면 버린다
            continue
        if not re.search(r'맛|메뉴|먹|식당|국물|고기|가격|위안|웨이팅|주문|요리|음식', d):   # 원·면 한 글자는 '2천억 원' 같은 남의 얘기까지 걸러 못 낸다
            continue
        seen.add(d[:40])
        sc['cafe' if it['_k'] == 'cafearticle' else 'blog'] += 1
        if LOCALW.search(d + t):
            sc['local'] += 1
        if len(out) < 4:
            out.append(('[카페] ' if it['_k'] == 'cafearticle' else '') + d[:170])
    return out, sc


def _kakao_key():
    return (os.environ.get('KAKAO_REST_KEY') or os.environ.get('KAKAO_CLIENT_ID') or '').strip()


def _kakao(q, lat=None, lng=None, page=1):
    """카카오맵 장소검색(음식점 FD6) — 네이버에 없는 동네 가게를 더 긁는다. 키가 없거나 막히면 빈 목록."""
    k = _kakao_key()
    if not k:
        return []
    pr = {'query': q, 'category_group_code': 'FD6', 'size': 15, 'page': page}
    if lat is not None:
        pr.update(y=lat, x=lng, radius=2500, sort='accuracy')
    try:
        rq = urllib.request.Request('https://dapi.kakao.com/v2/local/search/keyword.json?' + urllib.parse.urlencode(pr),
                                    headers={'Authorization': 'KakaoAK ' + k})
        return json.load(urllib.request.urlopen(rq, timeout=6)).get('documents', [])
    except Exception as e:
        DIAG['kakao'] = type(e).__name__ + (':%s' % e.code if hasattr(e, 'code') else '')
        return []


def _km(a, b, c, d):
    import math
    r = math.pi / 180
    x = (d - b) * r * math.cos((a + c) / 2 * r); y = (c - a) * r
    return math.sqrt(x * x + y * y) * 6371


def _kr(region, food, lat=None, lng=None):
    toks = [t for t in re.split(r'\s+', region) if len(t) >= 2]
    sp = _fspec(food)
    if sp:   # 음식을 골랐으면 검색어 전부를 그 음식으로 — '맛집·노포' 같은 넓은 말이 다른 음식을 끌고 왔다
        qs = ['%s %s' % (region, x) for x in sp['qs']] + ['%s %s %s' % (region, sp['qs'][0], x) for x in ('맛집', '노포', '현지인 맛집')]
    else:
        qs = ['%s %s' % (region, x) for x in ['맛집', '노포', '현지인 맛집', '오래된 식당', '한식', '밥집', '기사식당', '시장 맛집']]
    rows, seen = [], set()
    nz = lambda t: re.sub(r'[\s·\-_.,()]', '', t or '').lower()

    def add(t, road, cat, la, lo, src):
        if not t or nz(t) in seen:
            return
        if lat is not None and la:
            if _km(lat, lng, la, lo) > 3.0:          # 내 위치 기준이면 3km 밖은 뺀다
                return
        elif toks and not any(k in road for k in toks):
            return
        c = {'title': t, 'road': road, 'cat': cat, 'cc': '', 'src': src}
        if la:
            c['lat'], c['lng'] = la, lo
        if re.search(r'카페|커피|술집|호프|바\b|주점|포차', cat) and not (sp and sp['k'] == '빵'):
            return
        if not food_ok(c, food):
            return
        seen.add(nz(t)); rows.append(c)

    def one(q):
        try:
            return _naver('local', q, 5)
        except Exception:
            return []
    with ThreadPoolExecutor(8) as ex:
        res_n = list(ex.map(one, qs[:10]))
        res_k = list(ex.map(lambda q: _kakao(q, lat, lng), qs[:6])) if _kakao_key() else []
    for res in res_n:
        for r in res:
            la = lo = None
            try:
                la, lo = int(r.get('mapy') or 0) / 1e7, int(r.get('mapx') or 0) / 1e7
                if not la:
                    la = lo = None
            except Exception:
                pass
            add(_strip(r.get('title')), r.get('roadAddress') or r.get('address') or '', r.get('category') or '', la, lo, 'naver')
    for res in res_k:
        for r in res:
            try:
                la, lo = float(r.get('y')), float(r.get('x'))
            except Exception:
                la = lo = None
            add(r.get('place_name') or '', r.get('road_address_name') or r.get('address_name') or '',
                (r.get('category_name') or '').replace(' > ', '>'), la, lo, 'kakao')
    DIAG['cands_raw'] = len(rows)
    area = ' '.join(toks[-2:]) if toks else region     # '서울 종로'처럼 시+동네 — 첫 토큰(서울)만 쓰면 후기가 다른 동네로 샌다
    rows = rows[:22]
    with ThreadPoolExecutor(10) as ex:
        revs = list(ex.map(lambda c: _reviews([c['title'].split(' ')[0] if _branch(c['title']) else c['title']], area,
                                              branch=_branch(c['title'])), rows))
    keep = []
    for c, (rv, sc) in zip(rows, revs):
        c['rev'] = rv
        c['blogs'] = sc['blog'] + sc['cafe']
        n = sc['blog'] + sc['cafe']
        if _branch(c['title']) and n < 2:              # 체인 지점: 그 지점 후기가 2개 미만이면 판단 근거 없음 → 뺀다
            continue
        c['score'] = sc['blog'] + 2 * sc['cafe'] + 2 * sc['local']   # 동네 카페 글·'노포/단골' 언급에 가중
        keep.append(c)
    if sum(1 for c in keep if c['blogs']) >= 6:
        keep = [c for c in keep if c['blogs']]
    keep.sort(key=lambda c: -c['score'])
    return keep[:16]


def _glob(region, food, lat, lng):
    if lat is None:
        try:
            g = _nom('search', {'q': region, 'format': 'jsonv2', 'limit': 1, 'accept-language': 'ko'})
            if not g:
                return []
            lat, lng = float(g[0]['lat']), float(g[0]['lon'])
        except Exception:
            return []
    city, cc = region, ''
    try:
        a = _nom('reverse', {'lat': lat, 'lon': lng, 'format': 'jsonv2', 'zoom': 10, 'accept-language': 'ko'}).get('address') or {}
        cc = (a.get('country_code') or '').upper()
        city = re.sub(r'(특별시|광역시|시|성)$', '', a.get('city') or a.get('state') or region) or region
    except Exception:
        pass
    am = 'cafe' if '빵' in (food or '') else 'restaurant'
    rows, seen = [], set()
    for span in (0.015, 0.03):
        vb = '%f,%f,%f,%f' % (lng - span, lat + span, lng + span, lat - span)
        try:
            rs = _nom('search', {'format': 'jsonv2', 'amenity': am, 'viewbox': vb, 'bounded': 1, 'limit': 50,
                                 'extratags': 1, 'namedetails': 1, 'addressdetails': 1, 'accept-language': 'ko,zh,en'})
        except Exception:
            rs = []
        for r in rs:
            nd = r.get('namedetails') or {}; ex = r.get('extratags') or {}
            nm = nd.get('name') or r.get('name') or ''
            if not nm or nm in seen:
                continue
            seen.add(nm)
            ad = r.get('address') or {}
            rows.append({'title': nd.get('name:ko') or nm, 'local': nm, 'ko': nd.get('name:ko') or '', 'en': nd.get('name:en') or '',
                         'road': ' '.join(x for x in [ad.get('road'), ad.get('house_number'), ad.get('suburb')] if x and not re.search(r'[Ѐ-ӿ]', x)),   # 러시아어 표기 섞임 방지
                         'cat': (ex.get('cuisine') or am).replace(';', ', '), 'oh': ex.get('opening_hours', ''),
                         'lat': float(r['lat']), 'lng': float(r['lon']), 'cc': cc,
                         'chain': bool(ex.get('brand') or CHAIN.search(nm + ' ' + (nd.get('name:en') or '')))})
        if len(rows) >= 12:
            break
    sp = _fspec(food)
    if sp:
        rows = [c for c in rows if sp['osm'].search(c['cat']) or sp['ok'].search(c['title'])]
    rows = rows[:24]
    with ThreadPoolExecutor(12) as ex:
        revs = list(ex.map(lambda c: _reviews([c['ko'], c['en'], c['local']], city, True), rows))
    keep = []
    for c, (rv, sc) in zip(rows, revs):
        if c.get('chain') and len(rv) < 2:             # 체인은 그 가게 한국어 후기 2개 이상일 때만
            continue
        c['score'] = sc['blog'] + 2 * sc['cafe'] + 2 * sc['local']
        c['rev'] = rv or ['(한국어 후기 없음 — 지도 정보: %s%s)' % (c['cat'], (' · 영업 ' + c['oh']) if c['oh'] else '')]
        keep.append(c)
    keep.sort(key=lambda c: (c['rev'][0].startswith('('), -c['score']))
    return keep[:16]


def discover(region, food='', lat=None, lng=None):
    t0 = time.time()
    if lat is not None and not _in_kr(lat, lng):
        return {'ok': True, 'cands': _glob(region, food, lat, lng)}
    rows = _kr(region, food, lat, lng)
    if len(rows) < 3 and lat is None and time.time() - t0 < 6:
        g = _glob(region, food, None, None)
        if len(g) >= 3:
            rows = g
    return {'ok': True, 'cands': rows}


def verify(picks, region='', food=''):
    """AI가 낸 가게 이름을 네이버 지역검색으로 실존·지역 확인. 키가 없으면 None(확인 없이 보여 준다)."""
    if not _pick_key():
        return None
    toks = [t for t in re.split(r'\s+', region or '') if len(t) >= 2]
    _vfood = food
    nz = lambda s: re.sub(r'[\s·\-_.,()]|본점$', '', _strip(s or '')).lower()

    def one(ip):
        i, p = ip
        nm = str(p.get('name') or '').split('(')[0].strip()
        if not nm:
            return None
        try:
            items = _naver('local', '%s %s' % (region, nm), 5)
        except Exception:
            return None
        k = nz(nm)
        for it in items:
            t = _strip(it.get('title')); road = it.get('roadAddress') or it.get('address') or ''
            if toks and not any(x in road for x in toks):
                continue
            if k and (k in nz(t) or nz(t) in k):
                if _vfood and not food_ok({'title': t, 'cat': it.get('category') or ''}, _vfood):
                    return None                          # 고른 음식과 다른 업종(고기 골랐는데 쌀국수집) → 뺀다
                return {'i': i, 'title': t, 'road': road}
        return None
    with ThreadPoolExecutor(8) as ex:
        res = [r for r in ex.map(one, list(enumerate(picks))) if r]
    return {r['i']: r for r in res}
