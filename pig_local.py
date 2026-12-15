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
# 음식 종류 — 캐치테이블·다이닝코드처럼 대분류 > 세부(소고기/돼지고기/뷔페…) 2단계.
# (대분류, 검색어, 업종에 꼭 있어야 할 말, 섞이면 안 되는 업종)
FOODS = {
    '고기·구이': (['고기집', '삼겹살', '소고기 구이', '갈비', '곱창', '한우'],
              r'육류|고기|구이|삼겹|목살|갈비|곱창|막창|대창|한우|소고기|돼지|양꼬치|양갈비|닭갈비|족발|보쌈|숯불|정육|특수부위|오리|불고기|무한리필',
              r'베트남|쌀국수|태국|인도|멕시칸|카페|분식|일식당|라멘|초밥|국수|칼국수|냉면|피자|버거|치킨'),
    '국밥·탕': (['국밥', '해장국', '순대국', '곰탕', '설렁탕', '감자탕'],
             r'국밥|해장|곰탕|설렁탕|순대|감자탕|추어탕|내장탕|선지|수육|돼지국|소머리|육개장|갈비탕|도가니|탕', r'베트남|쌀국수|태국|일식|양식|중식|카페|분식'),
    '회·해산물': (['횟집', '해산물', '조개구이', '장어', '아구찜'],
              r'회|해산물|해물|생선|수산|조개|장어|아구|대게|킹크랩|굴|전복|낙지|쭈꾸미|주꾸미|복어|매운탕|물회|초밥|오마카세|게장', r'베트남|쌀국수|태국|카페|분식|치킨|피자'),
    '면·국수': (['칼국수', '국수', '냉면', '막국수', '밀면'],
             r'국수|칼국수|냉면|막국수|밀면|수제비|우동|소바|면요리|콩국수|라멘|쌀국수', r'카페|술집|호프'),
    '한식·백반': (['백반', '한정식', '기사식당', '가정식', '쌈밥'],
              r'백반|한정식|한식|가정식|기사식당|정식|쌈밥|보리밥|비빔밥|청국장|된장|생선구이|제육|밥집|찌개|찜|전골', r'베트남|쌀국수|태국|일식|양식|중식|카페|술집|호프'),
    '분식·시장': (['분식', '떡볶이', '김밥', '시장 먹거리', '만두'],
              r'분식|떡볶이|김밥|순대|튀김|만두|어묵|호떡|시장|핫도그|빈대떡|전집', r'카페|술집|호프'),
    '중식': (['중국집', '짬뽕', '짜장면', '중화요리', '딤섬'],
           r'중식|중국|중화|짜장|짬뽕|탕수육|딤섬|만두|마라|훠궈|양꼬치', r'카페|호프'),
    '일식': (['일식', '초밥', '돈가스', '라멘', '이자카야'],
           r'일식|일본|초밥|스시|오마카세|돈가스|돈까스|카츠|라멘|우동|소바|이자카야|덮밥|규동|텐동|야키토리|오코노미|사시미', r'카페|호프'),
    '양식': (['양식', '파스타', '스테이크', '피자', '수제버거'],
           r'양식|이탈리|파스타|피자|스테이크|프렌치|버거|브런치|비스트로|레스토랑|그릴', r'카페|호프'),
    '아시안': (['쌀국수', '태국음식', '인도 커리', '타코'],
            r'베트남|쌀국수|태국|인도|커리|카레|멕시|타코|아시아|동남아|말레이|인도네시아|중동|케밥|분짜|팟타이', r'카페|호프'),
    '뷔페': (['뷔페', '한식뷔페', '호텔 뷔페', '무한리필', '해산물 뷔페'],
           r'뷔페|무한리필|샐러드바|씨푸드', r'카페|호프'),
    '빵·디저트': (['빵집', '베이커리', '디저트', '제과점'],
              r'베이커리|빵|제과|디저트|케이크|도넛|떡|과자|카페', r'술집|호프'),
}
# 세부 종류 — (검색어, 가게 업종·이름·후기 중 어디든 있어야 할 말). 업종이 '육류,고기요리'처럼 뭉뚱그려진 집은 후기로 가린다.
SUBS = {
    '한우·소고기': (['한우', '소고기 구이', '차돌박이', '숙성 소고기'], r'한우|소고기|우대|등심|안심|차돌|우설|소갈비|육회|와규|채끝|숙성육|살치|부채살|꽃등심'),
    '돼지고기': (['삼겹살', '돼지고기 구이', '흑돼지', '목살', '특수부위'], r'삼겹|목살|돼지|항정|가브리|흑돼지|갈매기|껍데기|돼지갈비|특수부위|오겹'),
    '곱창·막창': (['곱창', '막창', '대창'], r'곱창|막창|대창|특양|양곱창|염통'),
    '닭·오리': (['닭갈비', '닭한마리', '오리고기', '백숙'], r'닭|오리|백숙|삼계'),
    '양고기': (['양고기', '양갈비', '양꼬치'], r'양고기|양갈비|양꼬치|램'),
    '갈비': (['갈비', '돼지갈비', '소갈비'], r'갈비'),
    '족발·보쌈': (['족발', '보쌈'], r'족발|보쌈'),
    '돼지국밥': (['돼지국밥', '순대국밥'], r'돼지국밥|순대국'),
    '설렁탕·곰탕': (['설렁탕', '곰탕', '도가니탕'], r'설렁탕|곰탕|도가니'),
    '해장국': (['해장국', '선지해장국', '뼈해장국'], r'해장'),
    '감자탕': (['감자탕', '뼈다귀'], r'감자탕|뼈다귀'),
    '추어탕·갈비탕': (['추어탕', '갈비탕'], r'추어|갈비탕'),
    '횟집': (['횟집', '활어회', '물회'], r'횟집|활어|물회|사시미|회센터|모둠회'),
    '조개·장어': (['조개구이', '장어구이', '굴'], r'조개|장어|굴|전복'),
    '게·대게': (['대게', '킹크랩', '간장게장'], r'대게|킹크랩|게장|꽃게|홍게|털게'),
    '아구·생선찜': (['아구찜', '생선조림', '복어'], r'아구|아귀|생선|조림|복어|매운탕|코다리'),
    '초밥·오마카세': (['초밥', '스시 오마카세', '오마카세'], r'초밥|스시|오마카세'),
    '칼국수': (['칼국수', '수제비'], r'칼국수|수제비'),
    '냉면·막국수': (['냉면', '평양냉면', '막국수', '밀면'], r'냉면|막국수|밀면'),
    '잔치·비빔국수': (['잔치국수', '비빔국수', '콩국수'], r'잔치|비빔국수|콩국수|멸치국수'),
    '우동·라멘': (['우동', '라멘', '소바'], r'우동|라멘|소바'),
    '백반·가정식': (['백반', '가정식', '기사식당'], r'백반|가정식|기사식당|밥집|집밥'),
    '한정식': (['한정식'], r'한정식'),
    '찌개·전골': (['김치찌개', '청국장', '전골', '찜'], r'찌개|청국장|된장|전골|찜'),
    '쌈밥·보리밥': (['쌈밥', '보리밥', '비빔밥'], r'쌈밥|보리밥|비빔밥'),
    '생선구이': (['생선구이', '고등어구이'], r'생선구이|고등어|갈치'),
    '떡볶이': (['떡볶이'], r'떡볶이'),
    '김밥': (['김밥'], r'김밥'),
    '만두': (['만두'], r'만두'),
    '시장 먹거리': (['시장 먹거리', '빈대떡', '전집'], r'시장|빈대떡|전집|부침|튀김|순대'),
    '짜장·짬뽕': (['짬뽕', '짜장면', '중국집'], r'짜장|짬뽕|탕수육|중국집|중화'),
    '딤섬': (['딤섬', '샤오롱바오'], r'딤섬|샤오롱|소룡포'),
    '마라·훠궈': (['마라탕', '훠궈', '마라샹궈'], r'마라|훠궈'),
    '양꼬치': (['양꼬치'], r'양꼬치'),
    '돈가스': (['돈가스', '돈까스'], r'돈가스|돈까스|카츠'),
    '덮밥': (['규동', '텐동', '덮밥'], r'덮밥|규동|텐동|사케동|가츠동'),
    '이자카야': (['이자카야', '야키토리'], r'이자카야|야키토리|꼬치|선술집'),
    '파스타·피자': (['파스타', '피자'], r'파스타|피자|이탈리'),
    '스테이크': (['스테이크', '스테이크하우스'], r'스테이크'),
    '버거': (['수제버거'], r'버거'),
    '브런치': (['브런치'], r'브런치'),
    '베트남': (['쌀국수', '분짜', '베트남음식'], r'베트남|쌀국수|분짜|반미'),
    '태국': (['태국음식', '팟타이'], r'태국|팟타이|똠양'),
    '인도·커리': (['인도음식', '커리'], r'인도|커리|카레|탄두리'),
    '멕시칸': (['타코', '부리또'], r'멕시|타코|부리또'),
    '한식뷔페': (['한식뷔페'], r'한식\s*뷔페'),
    '호텔뷔페': (['호텔 뷔페'], r'호텔'),
    '해산물뷔페': (['해산물 뷔페', '씨푸드 뷔페'], r'해산물\s*뷔페|씨푸드|시푸드'),
    '고기 무한리필': (['고기 무한리필', '고기 뷔페'], r'무한리필|고기\s*뷔페'),
    '샐러드바': (['샐러드바'], r'샐러드바|샐러드\s*뷔페'),
    '빵집': (['빵집', '베이커리'], r'빵|베이커리|제과'),
    '케이크': (['케이크'], r'케이크'),
    '떡·한과': (['떡집', '한과'], r'떡|한과'),
    '도넛': (['도넛'], r'도넛'),
}
# 캐치테이블식 편의 조건 — 후기에 그 말이 나온 집만(모자라면 앞으로 당김)
NEEDS = {'주차': r'주차', '룸·단체석': r'룸|단체석|단체|회식|프라이빗|별실', '혼밥 가능': r'혼밥|1인|혼자',
         '예약 가능': r'예약', '심야·24시': r'24시|새벽|심야|늦게까지|야식', '콜키지': r'콜키지',
         '아이 동반': r'아이랑|아이와|아기|유아|키즈|아기의자', '반려동물': r'반려|애견|강아지|펫'}
# 오픈스트리트맵 cuisine 꼬리표로 거르는 해외용
FOODS_OSM = {'국밥·탕': r'soup|korean', '고기·구이': r'bbq|barbecue|grill|steak|meat|yakiniku|korean_bbq|churrasco|kebab|hot_pot',
             '회·해산물': r'seafood|fish|sushi|oyster', '면·국수': r'noodle|ramen|udon|soba|pho|lamian',
             '한식·백반': r'korean|regional|local|home', '분식·시장': r'street|snack|dumpling|korean',
             '중식': r'chinese|dumpling|dim_sum|sichuan|cantonese|hot_pot', '빵·디저트': r'bakery|pastry|cake|dessert|coffee',
             '일식': r'japanese|sushi|ramen|udon|tonkatsu|izakaya', '양식': r'italian|pizza|pasta|steak|burger|french|american',
             '아시안': r'vietnamese|thai|indian|mexican|asian|curry|pho', '뷔페': r'buffet'}
_OLD = {'국밥': '국밥·탕', '고기': '고기·구이', '회': '회·해산물', '면': '면·국수', '백반': '한식·백반', '분식': '분식·시장', '중식': '중식', '빵': '빵·디저트'}
FOODK = {k: v[0][0] for k, v in FOODS.items()}


def _fspec(food):
    """'고기·구이>돼지고기' → 대분류·세부 사양. 예전 칩 글자('고기·구이', '중식 노포')도 받는다."""
    f = (food or '').strip()
    if not f or '아무' in f:
        return None
    main, _, sub = f.partition('>')
    main = main.strip(); sub = sub.strip()
    if main not in FOODS:
        main = next((v for k, v in _OLD.items() if k in main), '')
    if main not in FOODS:
        return None
    qs, ok, no = FOODS[main]
    sp = {'k': main, 'qs': qs, 'ok': re.compile(ok), 'no': re.compile(no),
          'osm': re.compile(FOODS_OSM.get(main, '$^'), re.I), 'sub': None, 'subre': None}
    if sub in SUBS:
        sp['sub'] = sub; sp['qs'] = SUBS[sub][0] + qs[:1]; sp['subre'] = re.compile(SUBS[sub][1])
    return sp


def food_ok(c, food):
    """후보 하나가 고른 음식 대분류에 맞는지 — 업종(카테고리)으로 판정, 업종이 비면 상호로. (세부는 후기까지 보고 sub_ok)"""
    sp = _fspec(food)
    if not sp:
        return True
    cat = c.get('cat') or ''
    if sp['no'].search(cat) and not (sp['subre'] and sp['subre'].search(cat)):
        return False
    if cat.strip(' >'):
        return bool(sp['ok'].search(cat) or sp['osm'].search(cat) or (sp['subre'] and sp['subre'].search(cat + c.get('title', ''))))
    return bool(sp['ok'].search(c.get('title') or ''))       # 업종이 비었을 때만 상호로


def sub_ok(c, food, texts=''):
    """세부 종류(소고기/돼지고기/뷔페…)를 골랐으면 업종·상호·후기 중 하나에 그 말이 있어야 한다."""
    sp = _fspec(food)
    if not sp or not sp['subre']:
        return True
    return bool(sp['subre'].search((c.get('cat') or '') + ' ' + (c.get('title') or '') + ' ' + (texts or '')))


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
    sc = {'blog': 0, 'cafe': 0, 'local': 0, 'txt': ''}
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
        seen.add(d[:40]); sc['txt'] += ' ' + t + ' ' + d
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


def _kr(region, food, lat=None, lng=None, need=()):
    toks = [t for t in re.split(r'\s+', region) if len(t) >= 2]
    sp = _fspec(food)
    if sp:   # 음식을 골랐으면 검색어 전부를 그 음식으로 — '맛집·노포' 같은 넓은 말이 다른 음식을 끌고 왔다
        qs = ['%s %s' % (region, x) for x in sp['qs']] + ['%s %s %s' % (region, sp['qs'][0], x) for x in ('맛집', '노포', '현지인 맛집')]
        if sp['sub']:
            qs = qs[:6] + ['%s %s %s' % (region, sp['qs'][1] if len(sp['qs']) > 1 else sp['qs'][0], '맛집')] + qs[6:]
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
        if re.search(r'카페|커피|술집|호프|바\b|주점|포차', cat) and not (sp and (sp['k'] == '빵·디저트' or sp['sub'] == '이자카야')):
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
        if not sub_ok(c, food, sc['txt']):             # 세부(돼지고기·한우·뷔페…)가 업종·상호·후기 어디에도 없으면 뺀다
            continue
        c['score'] = sc['blog'] + 2 * sc['cafe'] + 2 * sc['local']   # 동네 카페 글·'노포/단골' 언급에 가중
        c['_txt'] = sc['txt']
        keep.append(c)
    if sum(1 for c in keep if c['blogs']) >= 6:
        keep = [c for c in keep if c['blogs']]
    nd = [(k, re.compile(NEEDS[k])) for k in (need or ()) if k in NEEDS]
    if nd:   # 편의 조건: 후기를 한 번 더 그 말로 찾아 본다(예: '종로 미도갈비 주차')
        words = ' '.join(k.split('·')[0].replace(' 가능', '') for k, _ in nd)
        def more(c):
            try:
                return ' '.join(_strip(i.get('title')) + ' ' + _strip(i.get('description'))
                                for kind in ('blog', 'cafearticle') for i in _naver(kind, '%s %s %s' % (area, c['title'], words), 10))
            except Exception:
                return ''
        with ThreadPoolExecutor(10) as ex:
            extra = list(ex.map(more, keep[:18]))
        for c, ex_t in zip(keep, extra + [''] * len(keep)):
            t = c.get('_txt', '') + ' ' + ex_t
            c['tags'] = [k for k, r in nd if r.search(t)]
            c['score'] += 4 * len(c['tags'])
        full = [c for c in keep if len(c.get('tags') or []) == len(nd)]
        if len(full) >= 4:                              # 조건 다 맞는 집이 4곳 넘으면 그 집들만
            keep = full
    for c in keep:
        c.pop('_txt', None)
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
    if '뷔페' in (food or ''):
        am = 'restaurant'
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
        if sp and sp['subre'] and not sub_ok(c, food, sc['txt']):
            continue
        c['score'] = sc['blog'] + 2 * sc['cafe'] + 2 * sc['local']
        c['rev'] = rv or ['(한국어 후기 없음 — 지도 정보: %s%s)' % (c['cat'], (' · 영업 ' + c['oh']) if c['oh'] else '')]
        keep.append(c)
    keep.sort(key=lambda c: (c['rev'][0].startswith('('), -c['score']))
    return keep[:16]


def discover(region, food='', lat=None, lng=None, need=()):
    t0 = time.time()
    if lat is not None and not _in_kr(lat, lng):
        return {'ok': True, 'cands': _glob(region, food, lat, lng)}
    rows = _kr(region, food, lat, lng, need)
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
