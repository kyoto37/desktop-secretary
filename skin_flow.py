# -*- coding: utf-8 -*-
"""'숨결'의 흐르는 형태. 처음 시안(두 호 + 핵 + 점)을 출발점으로 삼되, 고정된 도형으로 두지 않는다.
- 두 호는 굵기가 일정한 선이 아니라 붓으로 그은 듯한 '띠'다. 가운데가 도톰하고 끝이 가늘며, 끝자락이 물풀처럼 일렁인다.
- 핵은 완전한 원이 아니라 천천히 출렁이는 덩어리다. 신호 점은 정해진 자리에 박혀 있지 않고 주변을 떠다닌다.
- 자세는 그림 몇 장을 바꿔 끼우는 것이 아니라, 모양을 정하는 값들이 용수철처럼 목표를 따라가며 이어진다.
  그래서 서 있다가 열리고, 구르다 멈추고, 떨어져 납작해졌다 되돌아오는 변화가 끊기지 않고 흐른다.
그림은 매번 새로 그린다(도형을 3배로 채워 그린 뒤 줄인다). 색은 skin_sumgyeol의 색 기능을 함께 쓴다."""
import math

from PIL import Image, ImageDraw

from skin_sumgyeol import DEFAULT_PALETTE, get_palette, palette_for, set_palette  # noqa: F401  (pet.py가 쓴다)

NAME = "숨결"
LABEL = "숨결 (흐르는 형태)"
LIVE = True                 # 미리 그려 둔 그림을 쓰지 않고 매번 그린다
HOVER = True
ROLLS = True                # 걸을 때 굴러간다

CX, CY = 135.0, 125.0       # 몸의 중심 (256 x 256 기준)
FLOOR = 222.0               # 바닥에 닿는 높이
RADIUS = 93.5               # 구를 때 바닥에 닿는 바깥 반지름
SS = 3
SEG = 26                    # 띠 하나를 이루는 마디 수

# 자세마다 향해 가는 값. (아래 띠 시작각, 끝각, 위 띠 시작각, 끝각, 띠 반지름 더하기, 띠 굵기 더하기, 일렁임,
#                         핵 반지름, 핵 y, 가로 배율, 세로 배율, 점 거리 더하기, 점 크기, 어둡게)
POSES = {
    "idle":  (-17, 138, 168, 280, 0, 0, 0.040, 34.0, 0, 1.00, 1.00, 0, 13, 0),
    "hover": (-4, 126, 178, 266, 5, 1, 0.065, 37.0, -3, 0.99, 1.02, 6, 14, 0),
    "walk":  (-21, 141, 164, 284, 0, 0, 0.022, 33.0, 0, 1.03, 0.97, -2, 12, 0),
    "happy": (2, 120, 184, 260, 6, 2, 0.070, 39.0, -2, 0.94, 1.09, 10, 15, 0),
    "drag":  (4, 116, 188, 258, 3, -1, 0.100, 33.0, 7, 0.91, 1.12, 12, 13, 0),
    "work":  (-12, 132, 172, 276, 1, -1, 0.030, 32.0, 0, 1.00, 1.00, -29, 8, 0),
    "alert": (-8, 130, 174, 272, 4, 2, 0.060, 37.0, -5, 0.97, 1.05, 14, 15, 0),
    "sleep": (-30, 150, 158, 322, -2, 1, 0.012, 24.0, 9, 1.07, 0.86, -44, 8, 1),
}
NP = 14
STIFF, DAMP = 110.0, 13.0   # 용수철의 세기와 잦아드는 정도(살짝 넘쳤다 돌아오게)


class Flow:
    """모양을 정하는 값들의 지금 상태."""

    def __init__(self):
        self.p = list(map(float, POSES["idle"]))
        self.v = [0.0] * NP
        self.pose = "idle"
        self.t = None
        self.spin_lo = self.spin_up = 0.0       # 생각 중일 때 띠가 도는 각도
        self.dot_a = 312.0                      # 점이 떠 있는 각도
        self.lag = 0.0                          # 구를 때 끝자락이 뒤로 끌리는 정도
        self.speed = 0.0                        # 바로 앞 순간의 옆 빠르기(빨라지고 느려지는 정도를 알려고)
        self.cx = self.cvx = 0.0                # 핵이 관성으로 쏠린 거리와 그 빠르기
        self.air = 0.0                          # 공중에서 위아래로 늘어난 정도

    def update(self, pose, now, speed, vy=0.0):
        dt = 0.033 if self.t is None else min(max(now - self.t, 0.001), 0.1)
        self.t = now
        if pose != self.pose:
            if pose == "alert":                     # 알릴 때는 한 번 솟는다
                self.v[10] += 1.6; self.v[7] += 60
            self.pose = pose
        tgt = POSES.get(pose, POSES["idle"])
        steps = max(1, int(dt / 0.012))         # 잘게 나눠 계산해야 용수철이 튀지 않는다
        h = dt / steps
        for _ in range(steps):
            for i in range(NP):
                self.v[i] += ((tgt[i] - self.p[i]) * STIFF - self.v[i] * DAMP) * h
                self.p[i] += self.v[i] * h
        # 생각 중에는 띠가 천천히 돌고(점은 그 안에서 반대로 빠르게 돈다), 끝나면 가까운 쪽으로 돌아온다
        if pose == "work":
            self.spin_lo = self.spin_up = (self.spin_lo + 50 * dt) % 360
        else:
            for name in ("spin_lo", "spin_up"):
                a = getattr(self, name)
                if a:
                    a = a - min(a, 240 * dt) if a <= 180 else a + min(360 - a, 240 * dt)
                    setattr(self, name, 0.0 if a >= 360 or a < 0.01 else a)
        # 점: 서 있을 때는 느리게 떠다니고, 생각 중에는 빠르게 돈다
        t = now
        if pose == "work":
            self.dot_a = (self.dot_a - 250 * dt) % 360
        else:
            home = (60 if pose == "sleep" else 312) + (0 if pose == "sleep" else 7 * math.sin(t * 0.55) + 3 * math.sin(t * 1.37))
            d = (home - self.dot_a + 180) % 360 - 180
            self.dot_a = (self.dot_a + d * min(1.0, 5 * dt)) % 360
        self.lag += (max(-1.0, min(1.0, speed)) - self.lag) * min(1.0, 6 * dt)
        # 관성: 빨라지면 핵이 뒤로 처지고, 멈추면 앞으로 쏠렸다가 출렁이며 돌아온다
        push = max(-14.0, min(14.0, -(speed - self.speed) / dt * 9.0))
        self.speed = speed
        for _ in range(steps):
            self.cvx += ((push - self.cx) * 150.0 - self.cvx * 9.0) * h
            self.cx += self.cvx * h
        # 공중에서는 빠를수록 위아래로 길어진다
        self.air += (min(1.3, abs(vy)) - self.air) * min(1.0, 18 * dt)

    def impact(self, strength, side=False):
        """바닥(또는 벽)에 부딪힌 세기만큼 납작해졌다가 튕겨 돌아온다."""
        if side:
            self.v[9] -= 3.0 * strength; self.v[10] += 2.2 * strength
        else:
            self.v[9] += 3.0 * strength; self.v[10] -= 4.2 * strength
            self.v[6] += 0.5 * strength                     # 끝자락도 한 번 크게 출렁인다


_flow = Flow()


def reset():
    global _flow
    _flow = Flow()


def impact(strength, side=False):
    _flow.impact(strength, side)


def _ribbon(d, tf, a0, a1, R, W, wob, t, phase, lag, color, tip):
    """붓으로 그은 듯한 띠. 가운데가 도톰하고 끝이 가늘며, 끝으로 갈수록 더 일렁인다.
    color에서 tip 색으로 끝자락이 살짝 물든다."""
    pts, half = [], []
    for i in range(SEG + 1):
        u = i / SEG
        edge = abs(2 * u - 1)                                   # 0 = 가운데, 1 = 끝
        sway = wob * (0.30 + 0.70 * edge ** 1.4)
        rr = R * (1 + sway * (0.62 * math.sin(3.1 * math.pi * u + t * 1.35 + phase)
                              + 0.38 * math.sin(5.3 * math.pi * u - t * 0.95 + phase * 1.7)))
        rr -= R * 0.045 * edge ** 3                             # 끝은 살짝 안으로 말린다
        a = a0 + (a1 - a0) * u - lag * 7.0 * edge ** 2          # 구를 때 끝자락이 뒤로 끌린다
        a += sway * 18 * math.sin(t * 0.8 + phase + u * 2.0) * edge
        pts.append((CX + rr * math.cos(math.radians(a)), CY + rr * math.sin(math.radians(a))))
        half.append(W / 2 * (0.40 + 0.60 * math.sin(math.pi * (0.06 + 0.88 * u)) ** 0.75))
    left, right = [], []
    for i in range(SEG + 1):
        x0, y0 = pts[max(i - 1, 0)]
        x1, y1 = pts[min(i + 1, SEG)]
        dx, dy = x1 - x0, y1 - y0
        n = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / n * half[i], dx / n * half[i]
        left.append(tf(pts[i][0] + nx, pts[i][1] + ny))
        right.append(tf(pts[i][0] - nx, pts[i][1] - ny))
    # 가운데부터 끝 쪽으로 겹쳐 그려, 색이 바뀌는 자리에 틈이 생기지 않게 한다
    mid = SEG // 2
    d.polygon(left[mid - 5:mid + 6] + right[mid - 5:mid + 6][::-1], fill=color)
    for lo, hi, step in ((mid - 5, 0, -1), (mid + 5, SEG, 1)):
        i = lo
        while i != hi:
            j = i + step
            k = abs(j - mid) / mid
            c = tuple(round(color[n] + (tip[n] - color[n]) * max(0.0, (k - 0.35) / 0.65) ** 1.5) for n in range(3)) + (255,)
            a, b = (i, j) if step > 0 else (j, i)
            a2 = max(a - 1, 0) if step < 0 else a
            b2 = min(b + 1, SEG) if step > 0 else b
            seg = list(range(min(a, a2), max(b, b2) + 1))
            d.polygon([left[n] for n in seg] + [right[n] for n in reversed(seg)], fill=c)
            i = j
        end = 0 if step < 0 else SEG                          # 둥근 끝
        x, y = tf(*pts[end])
        r = half[end] * tf.scale
        d.ellipse((x - r, y - r, x + r, y + r), fill=tuple(tip) + (255,))


def frame(pose, now, look, roll, speed, w, h, vy=0.0):
    """지금 모습을 그려, Windows에 바로 줄 수 있는 형식(투명도를 미리 곱한 BGRA)으로 돌려준다."""
    f = _flow
    f.update(pose, now, speed, vy)
    a_lo0, a_lo1, a_up0, a_up1, dR, dW, wob, core, core_y, sx, sy, d_off, d_r, dim = f.p
    stretch = 1 + 0.10 * f.air
    sx, sy = max(0.6, sx / stretch), max(0.6, sy * stretch)
    t = now
    breath = math.sin(2 * math.pi * t / 3.4)
    slow = math.sin(2 * math.pi * t / (5.5 if pose == "sleep" else 3.4))
    if pose in ("idle", "hover", "sleep"):
        k = 1.5 if pose == "sleep" else 4.0
        a_lo0 += k * breath; a_lo1 -= k * breath; a_up0 += k * breath; a_up1 -= k * breath
        core += 1.4 * slow
    elif pose == "work":
        core += 2.6 * math.sin(2 * math.pi * t / 0.8)
    elif pose == "alert":
        b = abs(math.sin(math.pi * t / 0.5))
        core += 4 * b; core_y -= 7 * b; d_off += 8 * b; dR += 3 * b
    lean = look[0] * 0.9                                        # 마우스가 있는 쪽으로 몸이 살짝 돌아본다
    if pose in ("idle", "hover"):                               # 가만히 있을 때도 몸 전체가 아주 천천히 이리저리 돈다
        lean += 7 * math.sin(t * 0.31) + 4 * math.sin(t * 0.73 + 1.3)
    lift = max(0.0, dR + dW / 2)                                # 부풀 때 바닥을 뚫지 않게 그만큼 떠오른다
    W, H = w * SS, h * SS
    s = W / 256.0
    oy = H - FLOOR * s - SS
    rot = math.radians(roll)
    cr, sr = math.cos(rot), math.sin(rot)
    foot = CY + RADIUS                                          # 납작해질 때 바닥에 붙어 있게, 발밑을 기준으로 늘이고 줄인다

    def tf(x, y):
        dx, dy = x - CX, y - CY
        x, y = CX + dx * cr - dy * sr, CY + dx * sr + dy * cr
        x = CX + (x - CX) * sx
        y = foot - (foot - y) * sy - lift
        return (x * s, oy + y * s)

    tf.scale = s * (sx + sy) / 2
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lower, upper, corec = get_palette()
    # 고리 안쪽 빈 곳도 누를 수 있게, 눈에 보이지 않는 판을 깐다
    x, y = tf(CX, CY)
    d.ellipse((x - 92 * s, y - 92 * s, x + 92 * s, y + 92 * s), fill=(1, 1, 1, 1))
    tip_lo = tuple((a * 2 + b) // 3 for a, b in zip(lower, upper))
    tip_up = tuple(min(255, round(c + (255 - c) * 0.28)) for c in upper)
    _ribbon(d, tf, a_lo0 + f.spin_lo + lean, a_lo1 + f.spin_lo + lean, 81 + dR, 25 + dW, wob, t, 0.0, f.lag,
            tuple(lower), tip_lo)
    _ribbon(d, tf, a_up0 + f.spin_up + lean, a_up1 + f.spin_up + lean, 76 + dR, 24 + dW, wob * 1.15, t, 2.1, f.lag,
            tuple(upper), tip_up)
    # 핵: 천천히 출렁이는 덩어리
    cc = tuple(round(c + (130 - c) * 0.5 * min(max(dim, 0.0), 1.0)) for c in corec)
    kx, ky = 134 + look[0] + f.cx, 122 + core_y + look[1]
    amp = 0.035 if pose != "sleep" else 0.015
    blob = []
    for i in range(44):
        ph = 2 * math.pi * i / 44
        rr = core * (1 + amp * math.sin(2 * ph + t * 1.1) + amp * 0.7 * math.sin(3 * ph - t * 1.6 + 1.0))
        blob.append(tf(kx + rr * math.cos(ph), ky + rr * math.sin(ph)))
    d.polygon(blob, fill=cc + (255,))
    # 신호 점: 떠다니고, 생각 중에는 꼬리를 끌며 돈다
    dist = 83 + d_off + (0 if pose in ("work", "sleep") else 4 * math.sin(t * 0.83))
    if pose == "work":
        for back, size, alpha in ((66, 0.42, 70), (44, 0.58, 120), (22, 0.78, 185)):
            a = math.radians(f.dot_a + back)
            x, y = tf(CX + dist * math.cos(a), CY + dist * math.sin(a))
            r = d_r * size * tf.scale
            d.ellipse((x - r, y - r, x + r, y + r), fill=tuple(c * alpha // 255 for c in cc) + (alpha,))
    a = math.radians(f.dot_a + (lean if pose != "work" else 0))     # 띠가 돌아볼 때 점도 틈새를 따라간다
    x, y = tf(CX + dist * math.cos(a), CY + dist * math.sin(a))
    r = d_r * tf.scale
    d.ellipse((x - r, y - r, x + r, y + r), fill=cc + (255,))
    # 불투명한 색과 완전히 투명한 곳만 있으므로, 그대로 평균 내어 줄이면 투명도를 미리 곱한 그림이 된다
    return im.reduce(SS).tobytes("raw", "BGRA")


def still(pose, t, w, h, look=(0, 0), roll=0.0, settle=40):
    """설명 그림용: 자세가 자리 잡은 뒤의 한 장면(RGBA)."""
    reset()
    data = b""
    for i in range(settle):
        data = frame(pose, t - (settle - 1 - i) * 0.033, look, roll, 0.0, w, h)
    b, g, r, a = Image.frombytes("RGBA", (w, h), data).split()
    return Image.merge("RGBa", (r, g, b, a)).convert("RGBA")


def fps(pose):
    """자세마다 1초에 몇 장 그릴지. 자는 동안은 천천히."""
    return 15 if pose == "sleep" else 30


def top(w, h):
    """그림이 시작되는 높이(말풍선을 그 위에 놓는다)."""
    return int(h - (FLOOR - 36) * w / 256.0)
