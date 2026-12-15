"""CCTV 레이다 앱 아이콘 — Pillow 로 그려서 PNG 로 낸다(/cctv/icon-<n>.png). 바이너리를 저장소에 두지 않으려고 코드로 그린다."""
import io
import math

_CACHE = {}


def _draw(n):
    from PIL import Image, ImageDraw, ImageFilter
    S = 4096                                   # 4배로 그려서 줄인다(테두리 매끈)
    k = S / 1024.0
    im = Image.new("RGB", (S, S), (7, 12, 23))
    # 배경: 가운데가 밝은 남색 원형 그라데이션
    bg = Image.new("RGB", (S, S))
    px = ImageDraw.Draw(bg)
    cx, cy = S * 0.5, S * 0.45
    R = S * 0.75
    for i in range(120, 0, -1):
        t = i / 120.0
        c = tuple(int(a + (b - a) * (1 - t)) for a, b in zip((7, 12, 23), (22, 41, 74)))
        r = R * t
        px.ellipse([cx - r, cy - r, cx + r, cy + r], fill=c)
    im = bg
    d = ImageDraw.Draw(im, "RGBA")
    ox, oy = 512 * k, 540 * k
    cyan = (56, 225, 255)
    # 레이더 고리·십자선
    for r in (140, 250, 360):
        rr = r * k
        d.ellipse([ox - rr, oy - rr, ox + rr, oy + rr], outline=cyan + (72,), width=int(6 * k))
    d.line([ox, 160 * k, ox, 920 * k], fill=cyan + (40,), width=int(4 * k))
    d.line([132 * k, oy, 892 * k, oy], fill=cyan + (40,), width=int(4 * k))
    # 스윕(0° → -45°), 바깥으로 갈수록 진하게
    sw = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sw)
    rr = 360 * k
    for i in range(46):
        a0, a1 = -45 + i, -44 + i
        alpha = int(140 * (i / 45.0))
        sd.pieslice([ox - rr, oy - rr, ox + rr, oy + rr], a0, a1, fill=cyan + (alpha,))
    im.paste(sw, (0, 0), sw)
    d = ImageDraw.Draw(im, "RGBA")
    ex, ey = ox + rr * math.cos(math.radians(-45)), oy + rr * math.sin(math.radians(-45))
    d.line([ox, oy, ex, ey], fill=(127, 240, 255, 255), width=int(8 * k))
    # 카메라 몸통(기울인 사각형)
    cam = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    cd = ImageDraw.Draw(cam)
    bx, by = 512 * k, 520 * k
    cd.rounded_rectangle([bx - 210 * k, by - 70 * k, bx + 120 * k, by + 70 * k], radius=int(34 * k), fill=(226, 234, 246, 255))
    cd.rounded_rectangle([bx - 210 * k, by - 70 * k, bx + 120 * k, by - 40 * k], radius=int(14 * k), fill=(255, 255, 255, 170))
    cd.rounded_rectangle([bx + 120 * k, by - 52 * k, bx + 190 * k, by + 52 * k], radius=int(14 * k), fill=(223, 231, 243, 255))
    for r, c in ((44, (11, 18, 32)), (26, (31, 111, 178))):
        cd.ellipse([bx + (190 - r) * k, by - r * k, bx + (190 + r) * k, by + r * k], fill=c + (255,))
    cd.ellipse([bx + 174 * k, by - 16 * k, bx + 190 * k, by], fill=(191, 233, 255, 255))
    cd.ellipse([bx - 174 * k, by - 14 * k, bx - 146 * k, by + 14 * k], fill=(255, 59, 59, 255))
    cam = cam.rotate(18, resample=Image.BICUBIC, center=(bx, by))
    # 받침대
    d.line([430 * k, 610 * k, 470 * k, 700 * k, 560 * k, 700 * k], fill=(201, 213, 232, 255), width=int(26 * k), joint="curve")
    im.paste(cam, (0, 0), cam)
    d = ImageDraw.Draw(im, "RGBA")
    # 목표점(빨간 점)
    d.ellipse([ex - 34 * k, ey - 34 * k, ex + 34 * k, ey + 34 * k], outline=(255, 59, 59, 130), width=int(6 * k))
    d.ellipse([ex - 16 * k, ey - 16 * k, ex + 16 * k, ey + 16 * k], fill=(255, 59, 59, 255))
    im = im.resize((n, n), Image.LANCZOS)
    b = io.BytesIO()
    im.save(b, "PNG", optimize=True)
    return b.getvalue()


def png(n):
    if n not in (180, 192, 512, 1024):
        return None
    if n not in _CACHE:
        _CACHE[n] = _draw(n)
    return _CACHE[n]
