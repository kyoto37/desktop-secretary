# -*- coding: utf-8 -*-
"""추상형 캐릭터 '숨결'. 감싸는 두 호와 가운데 핵, 작은 신호 점으로 된 기호다.
제미나이가 낸 시안(10번)을 코드로 옮겨 그리고, 자세마다 움직임을 붙였다.
- 서 있기: 두 호가 숨쉬듯 열렸다 닫힌다      - 걷기: 오뚝이처럼 좌우로 구르고 핵이 가는 쪽으로 쏠린다
- 알림: 핵과 신호 점이 튀어 오른다             - 점검 중: 신호 점이 고리를 따라 돈다
- 잠: 호가 오므라들고 핵이 작고 어두워진다"""
import colorsys
import math

from PIL import Image, ImageDraw

NAME = "숨결"
LABEL = "숨결 (처음의 고정된 형태)"

LOWER = (26, 138, 150)      # 아래 호 (시안의 #126E78은 어두운 바탕화면에서 묻혀서 조금 밝혔다)
UPPER = (36, 199, 163)      # 위 호
CORE = (255, 107, 74)       # 핵·신호 점
DEFAULT_PALETTE = (LOWER, UPPER, CORE)


def get_palette():
    return (LOWER, UPPER, CORE)


def set_palette(p):
    global LOWER, UPPER, CORE
    LOWER, UPPER, CORE = (tuple(int(v) for v in c) for c in p)


def _hsl(h, s, l):
    r, g, b = colorsys.hls_to_rgb((h % 360) / 360.0, l, s)
    return (round(r * 255), round(g * 255), round(b * 255))


def palette_for(bg):
    """캐릭터 주변 화면색(bg, RGB)에 어울리는 (아래 호, 위 호, 핵) 색.
    - 밝기: 어두운 화면에서는 밝게, 밝은 화면에서는 짙게 해서 묻히지 않게 한다.
    - 색조: 화면에 뚜렷한 색이 있으면 그 색과 대비되는 양쪽 색(색상환에서 ±150도)을 호와 핵에 쓴다.
      화면이 무채색에 가까우면 원래 시안의 청록 + 산호색을 쓴다."""
    r, g, b = (v / 255.0 for v in bg)
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    t = min(max((lum - 0.35) / 0.3, 0.0), 1.0)            # 0 = 어두운 화면, 1 = 밝은 화면
    if s > 0.2 and 0.1 < l < 0.9:
        arc_h, core_h = h * 360 + 150, h * 360 - 150
    else:
        arc_h, core_h = 172, 12

    def mix(dark, light):
        return dark + (light - dark) * t

    return (_hsl(arc_h + 8, 0.66, mix(0.42, 0.27)),
            _hsl(arc_h, 0.62, mix(0.60, 0.40)),
            _hsl(core_h, 0.92, mix(0.64, 0.54)))

CX, CY = 135.0, 125.0       # 고리의 중심 (256 x 256 기준)
FLOOR = 222.0               # 바닥에 닿는 높이
SS = 4                      # 가장자리를 매끄럽게 하려고 4배로 그렸다가 줄인다
RADIUS = 93.5               # 구를 때 바닥에 닿는 바깥 반지름 (256 기준)
DOT_ANGLE = 312.0


LOOKS = True                # 서 있을 때 핵이 마우스 쪽을 바라본다
HOVER = True                # 마우스를 올리면 호가 살짝 열린다


ROLLS = True                # 걸을 때 뒤뚱거리지 않고 굴러간다(굴러간 각도를 roll로 받는다)


def key(pose, t, blink, left, look=(0, 0), roll=0.0):
    """(전체 기울기, 호 벌어짐, 핵 반지름, 핵 x, 핵 y, 점 각도, 점 거리, 점 크기, 어둡게)"""
    rot = opening = cdx = cdy = doff = 0.0
    core, dot_a, dot_r, dim = 34.0, DOT_ANGLE, 13.0, False
    if pose == "idle":
        s = math.sin(2 * math.pi * (int(t / 3.2 * 96) % 96) / 96)
        opening, core = 4 * s, 34 + 1.5 * s
        cdx, cdy = look
    elif pose == "hover":
        opening, core, doff = 8, 36.5, 4
        cdx, cdy = look
    elif pose == "walk":
        opening, core = 2, 34
    elif pose == "happy":
        opening, core, doff = 12, 38, 8
    elif pose == "drag":
        s = math.sin(2 * math.pi * (int(t / 0.8 * 40) % 40) / 40)
        rot, opening, doff, cdy = 18 * s, 8, 10, 6
    elif pose == "work":
        ph = int(t / 1.6 * 90) % 90
        dot_a = DOT_ANGLE + 360 * ph / 90
        core = 32 + 3 * math.sin(2 * math.pi * ph / 45)
        doff = -2
    elif pose == "sleep":
        s = math.sin(2 * math.pi * (int(t / 4.0 * 80) % 80) / 80)
        opening, core, dim = -11 + 1.5 * s, 24 + 1.5 * s, True
        doff, dot_r, dot_a = -40, 9, 60
    elif pose == "alert":
        b = abs(math.sin(math.pi * (int(t / 0.5 * 30) % 30) / 30))
        core, cdy, doff, dot_r = 34 + 6 * b, -10 * b, 18 * b, 13 + 3 * b
    rot += roll
    return tuple(round(v, 1) for v in (rot, opening, core, cdx, cdy, dot_a, doff, dot_r)) + (dim,)


def _thick_arc(im, cx, cy, r, width, a0, a1, color):
    """둥근 끝을 가진 굵은 호. 각도는 3시 방향에서 시계 방향(도).
    굵은 선으로 긋지 않고(그러면 선 안에 미세한 틈이 생긴다) 부채꼴에서 안쪽 원을 파내 빈틈없이 채운다."""
    m = Image.new("L", im.size, 0)
    d = ImageDraw.Draw(m)
    ro, ri = r + width / 2, r - width / 2
    d.pieslice((cx - ro, cy - ro, cx + ro, cy + ro), a0, a1, fill=255)
    d.ellipse((cx - ri, cy - ri, cx + ri, cy + ri), fill=0)
    for a in (a0, a1):
        x, y = cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a))
        d.ellipse((x - width / 2, y - width / 2, x + width / 2, y + width / 2), fill=255)
    im.paste(color, (0, 0), m)


def draw(k, w, h):
    """투명 바탕의 RGBA 그림(w x h)."""
    rot, opening, core, cdx, cdy, dot_a, doff, dot_r, dim = k
    W, Hh = w * SS, h * SS
    s = W / 256.0
    ox, oy = 0.0, Hh - FLOOR * s - SS          # 바닥에 닿게

    def pt(x, y):                               # 256 기준 좌표를 고리 중심 둘레로 돌려 화면 좌표로
        a = math.radians(rot)
        dx, dy = x - CX, y - CY
        return (ox + (CX + dx * math.cos(a) - dy * math.sin(a)) * s,
                oy + (CY + dx * math.sin(a) + dy * math.cos(a)) * s)

    im = Image.new("RGBA", (W, Hh), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # 고리 안쪽 빈 곳도 누를 수 있게, 눈에 보이지 않을 만큼 옅은 원을 깐다(완전히 투명하면 클릭이 통과한다).
    x, y = pt(CX, CY)
    d.ellipse((x - 92 * s, y - 92 * s, x + 92 * s, y + 92 * s), fill=(128, 128, 128, 1))
    x, y = pt(136, 124)
    _thick_arc(im, x, y, 81 * s, 25 * s, -17 + opening + rot, 138 - opening + rot, LOWER + (255,))
    x, y = pt(132, 128)
    _thick_arc(im, x, y, 76 * s, 24 * s, 168 + opening + rot, 280 - opening + rot, UPPER + (255,))
    d = ImageDraw.Draw(im)
    color = (tuple((c + 130) // 2 for c in CORE) if dim else CORE) + (255,)     # 잠잘 때는 회색을 섞어 어둡게
    x, y = pt(134 + cdx, 122 + cdy)
    d.ellipse((x - core * s, y - core * s, x + core * s, y + core * s), fill=color)
    a = math.radians(dot_a)
    x, y = pt(CX + (83 + doff) * math.cos(a), CY + (83 + doff) * math.sin(a))
    d.ellipse((x - dot_r * s, y - dot_r * s, x + dot_r * s, y + dot_r * s), fill=color)
    # 줄일 때 색에 투명도를 미리 곱해 두고 평균을 낸다. 그러지 않으면 가장자리에 어두운 테가 생긴다.
    return im.convert("RGBa").reduce(SS).convert("RGBA")


def top(w, h):
    """그림이 시작되는 높이(말풍선을 그 위에 놓는다)."""
    return int(h - (FLOOR - 36) * w / 256.0)
