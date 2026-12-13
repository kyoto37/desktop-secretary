# -*- coding: utf-8 -*-
"""숨결의 다른 모습들: 슬라임, SF, 입자 무리.
움직임의 뼈대(자세 사이를 용수철처럼 잇기, 부딪힌 만큼 눌리기, 관성)는 skin_flow.Flow를 함께 쓰고, 그리는 법만 다르다.
색은 다른 숨결과 같은 세 가지(아래 띠색, 위 띠색, 핵색)를 쓰므로 화면에 맞춰 색 바꾸기도 그대로 된다."""
import math

from PIL import Image, ImageDraw

import skin_flow
from skin_sumgyeol import DEFAULT_PALETTE, get_palette, palette_for, set_palette

CX, CY = 128.0, 125.0
FLOOR = 222.0
R_OUT = 93.5
SS = 3


def _mix(a, b, k):
    return tuple(round(x + (y - x) * k) for x, y in zip(a, b))


def _blob(d, tf, x, y, r, t, color, amp=0.035, n=40):
    pts = []
    for i in range(n):
        ph = 2 * math.pi * i / n
        rr = r * (1 + amp * math.sin(2 * ph + t * 1.1) + amp * 0.7 * math.sin(3 * ph - t * 1.6 + 1.0))
        pts.append(tf(x + rr * math.cos(ph), y + rr * math.sin(ph)))
    d.polygon(pts, fill=color)


def _dot(d, tf, x, y, r, color):
    x, y = tf(x, y)
    r *= tf.scale
    d.ellipse((x - r, y - r, x + r, y + r), fill=color)


def _band(d, tf, r0, r1, a0, a1, color, cx=CX, cy=CY):
    """두 반지름 사이의 호 모양 띠."""
    n = max(2, int(abs(a1 - a0) / 5))
    ang = [math.radians(a0 + (a1 - a0) * i / n) for i in range(n + 1)]
    d.polygon([tf(cx + r1 * math.cos(a), cy + r1 * math.sin(a)) for a in ang] +
              [tf(cx + r0 * math.cos(a), cy + r0 * math.sin(a)) for a in reversed(ang)], fill=color)


# ------------------------------------------------------------------ 그리는 법
def draw_slime(d, tf, f, c):
    """바닥에 붙어 사는 말랑한 덩어리. 구르지 않고, 몸을 늘였다 줄였다 하며 기어간다."""
    t, lower, upper, core = c["t"], c["lower"], c["upper"], c["core"]
    wob = f.p[6]
    moving = min(1.0, abs(f.lag) * 1.6)
    crawl = math.sin(t * 9.0) * 0.07 * moving               # 기어갈 때 몸이 늘었다 줄었다 한다
    rx, ry, base = 80.0 * (1 + crawl), 112.0 * (1 - crawl) + f.p[4] * 1.5, 200.0
    lean = -f.lag * 16 + f.cx * 1.4                          # 가는 반대쪽으로 머리가 처지고, 멈추면 앞으로 쏠린다
    body, n = [], 64
    for i in range(n):
        th = 2 * math.pi * i / n
        cs, sn = math.cos(th), math.sin(th)
        x = math.copysign(abs(cs) ** 0.82, cs) * rx
        if sn >= 0:                                           # 위쪽: 둥근 지붕. 끝자락이 출렁인다
            k = 1 + wob * 1.6 * (0.6 * math.sin(3 * th + t * 1.7) + 0.4 * math.sin(5 * th - t * 1.2))
            body.append(tf(CX + x * (1 + 0.04 * math.sin(t * 1.3)) + lean * sn ** 1.5, base - ry * sn ** 0.9 * k))
        else:                                                 # 아래쪽: 바닥에 퍼진 자락
            body.append(tf(CX + x * 1.06, base + 18.5 * (-sn) ** 0.55))
    skin = _mix(lower, upper, 0.55)
    d.polygon(body, fill=skin + (232,))
    # 안쪽의 더 밝은 살(겹쳐 보이게)과 빛 받는 자리
    inner = []
    for i in range(40):
        th = 2 * math.pi * i / 40
        inner.append(tf(CX + lean * 0.7 + 58 * math.cos(th), 150 - (ry - 112) * 0.6 + 50 * math.sin(th) * (1 + crawl)))
    d.polygon(inner, fill=_mix(skin, upper, 0.7) + (236,))
    hx, hy = CX - 34 + lean, 128 - (ry - 112) * 0.8
    d.polygon([tf(hx + 15 * math.cos(a / 6) - 7 * math.sin(a / 6) * 0.5, hy + 9 * math.sin(a / 6) - 8 * math.cos(a / 6))
               for a in range(38)], fill=_mix(upper, (255, 255, 255), 0.6) + (236,))
    # 핵과, 몸 안을 떠다니는 방울
    kx, ky = CX + c["look"][0] * 1.5 + f.cx * 1.6 + lean * 0.5, 158 + f.p[8] + c["look"][1] - (ry - 112) * 0.4
    _blob(d, tf, kx, ky, f.p[7] * 0.66, t, c["core_c"] + (255,), 0.06)
    a = math.radians(f.dot_a)
    orbit = 40 if c["pose"] != "sleep" else 26
    _dot(d, tf, kx + orbit * math.cos(a), ky + orbit * 0.62 * math.sin(a), f.p[12] * 0.5, c["core_c"] + (255,))
    _dot(d, tf, kx - orbit * 0.8 * math.cos(a + 1), ky - 26 + 8 * math.sin(t * 1.4), 3.6, _mix(upper, (255, 255, 255), 0.5) + (236,))


def draw_scifi(d, tf, f, c):
    """가는 선과 눈금으로 이루어진 계기판 같은 모습. 겹겹의 고리가 저마다 다른 빠르기로 돈다."""
    t, lower, upper, core = c["t"], c["lower"], c["upper"], c["core_c"]
    work = c["pose"] == "work"
    pulse = 1 + 0.025 * math.sin(2 * math.pi * t / 3.4) + f.p[4] * 0.006
    sleep = min(max(f.p[13], 0.0), 1.0)
    # 바깥 고리: 세 토막. 천천히 돈다
    a = t * (60 if work else 14) + f.spin_lo
    for k in range(3):
        _band(d, tf, 85 * pulse, 91 * pulse, a + k * 120 + 8, a + k * 120 + 112 - 50 * sleep, lower + (255,))
    # 눈금 고리: 반대로 돈다. 여섯 칸마다 긴 눈금
    a = -t * (40 if work else 9)
    for k in range(36):
        long = k % 6 == 0
        _band(d, tf, (66 if long else 71) * pulse, 78 * pulse, a + k * 10 - 0.9, a + k * 10 + 0.9,
              (upper if long else _mix(upper, lower, 0.5)) + (255,))
    # 훑는 띠: 눈금 안쪽을 빠르게 돈다(생각 중에는 더 빠르게). 꼬리가 옅어진다
    a = t * (260 if work else 70)
    for k, al in enumerate((255, 190, 130, 80, 40)):
        col = tuple(v * al // 255 for v in upper) + (al,)
        _band(d, tf, 52 * pulse, 60 * pulse, a - k * 16 - 16, a - k * 16, col)
    _band(d, tf, 52 * pulse, 60 * pulse, a + 176, a + 196, lower + (255,))
    # 핵: 속이 빈 육각형과 가운데 마름모. 관성으로 쏠리고 마우스를 본다
    kx, ky = CX + c["look"][0] + f.cx, CY - 1 + f.p[8] * 0.6 + c["look"][1]
    r = f.p[7] * 1.02
    spin = t * (90 if work else 12)
    hexa = lambda rr, off=0: [tf(kx + rr * math.cos(math.radians(spin + off + 60 * i)), ky + rr * math.sin(math.radians(spin + off + 60 * i))) for i in range(6)]
    d.polygon(hexa(r), fill=core + (255,))
    d.polygon(hexa(r * 0.70), fill=(0, 0, 0, 0))
    d.polygon([tf(kx + r * 0.40 * math.cos(math.radians(-spin * 1.5 + 90 * i)), ky + r * 0.40 * math.sin(math.radians(-spin * 1.5 + 90 * i)))
               for i in range(4)], fill=core + (255,))
    # 신호: 바깥 고리 위를 도는 작은 마름모
    a = math.radians(f.dot_a)
    px, py, s = CX + 88 * pulse * math.cos(a), CY + 88 * pulse * math.sin(a), f.p[12] * 0.78
    d.polygon([tf(px + s * math.cos(a + i * math.pi / 2), py + s * math.sin(a + i * math.pi / 2)) for i in range(4)], fill=core + (255,))


_SEEDS = [(math.sin(i * 12.9898) * 43758.5453) % 1.0 for i in range(64)]


def draw_swarm(d, tf, f, c):
    """핵 둘레를 떼 지어 도는 알갱이들. 움직이면 뒤로 길게 끌리고, 멈추면 다시 고리로 모인다."""
    t, lower, upper = c["t"], c["lower"], c["upper"]
    work, sleep = c["pose"] == "work", min(max(f.p[13], 0.0), 1.0)
    n = 30
    for i in range(n):
        s1, s2 = _SEEDS[i], _SEEDS[i + 30]
        speed = (150 if work else 22) * (0.7 + 0.6 * s1) * (1 if i % 5 else -0.6)
        a = math.radians(i * 360 / n + t * speed + f.spin_lo)
        rad = (74 + 13 * math.sin(t * (0.9 + s2) + i * 1.7) + f.p[4] * 1.5) * (1 - 0.38 * sleep) + f.p[6] * 120 * math.sin(t * 2 + i)
        size = (4.5 + 6.5 * s2) * (1 - 0.3 * sleep)
        # 관성: 가벼운 알갱이일수록 더 뒤처진다
        x = CX + rad * math.cos(a) + f.cx * (1.0 + 2.2 * s1) - f.lag * 10 * s1
        y = CY + rad * math.sin(a)
        _dot(d, tf, x, y, size, _mix(lower, upper, s1) + (255,))
    kx, ky = CX + c["look"][0] + f.cx, CY - 2 + f.p[8] + c["look"][1]
    _blob(d, tf, kx, ky, f.p[7] * 0.95, t, c["core_c"] + (255,))
    a = math.radians(f.dot_a)
    _dot(d, tf, kx + 46 * math.cos(a), ky + 46 * math.sin(a), f.p[12] * 0.62, c["core_c"] + (255,))


# ------------------------------------------------------------------ 공통 틀
class Skin:
    NAME = "숨결"
    LIVE = True
    HOVER = True
    RADIUS = R_OUT
    DEFAULT_PALETTE = DEFAULT_PALETTE
    palette_for = staticmethod(palette_for)
    get_palette = staticmethod(get_palette)
    set_palette = staticmethod(set_palette)

    def __init__(self, label, draw, rolls=True, squash=1.0, plate=True, top_y=30):
        self.LABEL, self.draw, self.ROLLS, self.squash, self.plate, self.top_y = label, draw, rolls, squash, plate, top_y
        self.flow = skin_flow.Flow()

    def reset(self):
        self.flow = skin_flow.Flow()

    def impact(self, strength, side=False):
        self.flow.impact(strength, side)

    def fps(self, pose):
        return 15 if pose == "sleep" else 30

    def top(self, w, h):
        return int(h - (FLOOR - self.top_y) * w / 256.0)

    def frame(self, pose, now, look, roll, speed, w, h, vy=0.0):
        f = self.flow
        f.update(pose, now, speed, vy)
        stretch = 1 + 0.10 * f.air
        sx = 1 + (f.p[9] / stretch - 1) * self.squash
        sy = 1 + (f.p[10] * stretch - 1) * self.squash
        sx, sy = max(0.55, sx), max(0.55, sy)
        W, H = w * SS, h * SS
        s = W / 256.0
        oy = H - FLOOR * s - SS
        rot = math.radians(roll if self.ROLLS else 0.0)
        cr, sr = math.cos(rot), math.sin(rot)
        foot = CY + R_OUT
        lift = max(0.0, f.p[4] + f.p[5] / 2) if self.ROLLS else 0.0

        def tf(x, y):
            dx, dy = x - CX, y - CY
            x, y = CX + dx * cr - dy * sr, CY + dx * sr + dy * cr
            return ((CX + (x - CX) * sx) * s, oy + (foot - (foot - y) * sy - lift) * s)

        tf.scale = s * (sx + sy) / 2
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        lower, upper, core = get_palette()
        if self.plate:                                        # 빈 곳도 누를 수 있게 까는, 눈에 보이지 않는 판
            x, y = tf(CX, CY)
            d.ellipse((x - 92 * s, y - 92 * s, x + 92 * s, y + 92 * s), fill=(1, 1, 1, 1))
        dim = min(max(f.p[13], 0.0), 1.0)
        c = {"t": now, "pose": pose, "look": look, "lower": tuple(lower), "upper": tuple(upper), "core": tuple(core),
             "core_c": tuple(round(v + (130 - v) * 0.5 * dim) for v in core)}
        self.draw(d, tf, f, c)
        # 반투명한 곳이 있으므로 투명도를 미리 곱한 뒤 줄이고, Windows가 받는 순서(BGRA)로 바꾼다
        r, g, b, a = im.convert("RGBa").reduce(SS).split()
        return Image.merge("RGBA", (b, g, r, a)).tobytes()


SKINS = {
    "slime": Skin("숨결 · 슬라임 (말랑한 덩어리, 기어 다님)", draw_slime, rolls=False, squash=1.5, plate=False, top_y=70),
    "scifi": Skin("숨결 · SF (눈금과 고리)", draw_scifi, squash=0.45),
    "swarm": Skin("숨결 · 입자 무리", draw_swarm),
}

# 다른 AI가 만든 시안(받은 그리기 코드를 그대로 쓴다). 파일이 없어도 비서는 켜진다.
try:
    import skin_by_gpt as _g
    SKINS.update({
        "gpt_ratchet": Skin("ChatGPT 시안 · 톱니 날개 (SF)", _g.draw_ratchet, squash=0.45),
        "gpt_tideling": Skin("ChatGPT 시안 · 물결 젤리 (슬라임)", _g.draw_tideling, rolls=False, squash=1.45),
    })
except ImportError:
    pass
try:
    import skin_by_gemini as _m
    SKINS.update({
        "gem_astrolabe": Skin("Gemini 시안 · 천체 고리 (SF)", _m.draw_astrolabe, squash=0.45),
        "gem_slime": Skin("Gemini 시안 · 젤리 (슬라임)", _m.draw_slime, rolls=False, squash=1.45),
    })
except ImportError:
    pass
