# -*- coding: utf-8 -*-
"""ChatGPT가 만든 시안 세 가지(받은 코드를 그대로 둔다). skin_variants.py가 불러 쓴다."""
import math


def _mix(a, b, u):
    return tuple(round(x + (y - x) * u) for x, y in zip(a, b))


def _poly(d, tf, points, rgb, alpha=255):
    d.polygon([tf(x, y) for x, y in points], fill=(*rgb, alpha))


def _disk(d, tf, x, y, r, rgb, alpha=255):
    px, py = tf(x, y)
    rp = r * tf.scale
    d.ellipse((px - rp, py - rp, px + rp, py + rp), fill=(*rgb, alpha))


def _polar(a, r):
    return 128 + r * math.cos(a), 125 + r * math.sin(a)


def _core(d, tf, f, c, dx=0.0, dy=0.0):
    lx, ly = c["look"]
    x = 128 + lx + f.cx + dx
    y = 125 + ly + f.p[8] + dy
    r = f.p[7]
    s = f.p[13]
    warm = c["core_c"]
    _disk(d, tf, x, y, r, _mix(warm, c["lower"], 0.28))
    _disk(d, tf, x - 0.08 * r, y - 0.09 * r, 0.86 * r, warm)
    _disk(d, tf, x - 0.34 * r, y - 0.40 * r, 0.13 * r,
          _mix(warm, (255, 255, 255), 0.70 - 0.48 * s))


def _signal(d, tf, f, c, x, y, size=1.0):
    r = f.p[12] * size * (1 - 0.27 * f.p[13])
    lower, upper = c["lower"], c["upper"]
    _disk(d, tf, x, y, r, lower)
    _disk(d, tf, x - 0.12 * r, y - 0.12 * r, 0.72 * r,
          _mix(upper, lower, 0.66 * f.p[13]))


def draw_ratchet(d, tf, f, c):
    t, pose = c["t"], c["pose"]
    lower, upper = c["lower"], c["upper"]
    s, extra, wobble = f.p[13], f.p[4], f.p[6]
    working = pose == "work"
    bright = _mix(upper, lower, 0.72 * s)
    turn = math.radians(0.55 * f.spin_lo) if working else 0.0
    turn += 0.10 * math.sin(2.4 * t) * (1 - s)
    span = [(0.00, 57), (0.12, 69), (0.30, 73), (0.83, 73),
            (1.02, 66), (1.53, 66), (1.69, 56), (1.39, 49),
            (0.72, 49), (0.29, 54)]

    # Three hooked plates leave open channels into the center.
    for i in range(3):
        a = turn + i * math.tau / 3
        phase = (9.0 if working else 2.7) * t - i * 1.9
        shift = (
            0.68 * extra - 12 * s
            + (1 - s) * (1.2 + 26 * wobble) * math.sin(phase)
        )
        points = [_polar(a + da, r + shift) for da, r in span]
        _poly(d, tf, points, lower)
        _poly(d, tf, [points[j] for j in (1, 2, 3, 4, 9)], bright)
        _poly(d, tf, [points[j] for j in (4, 5, 6, 7)],
              _mix(lower, bright, 0.48))

        # A pulse runs down the lip of each plate.
        pulse = 0.5 + 0.5 * math.sin(phase)
        start = a + 0.34 + 0.31 * pulse
        _poly(d, tf, [_polar(start + da, r + shift) for da, r in
                      ((0, 66), (0.14, 66), (0.14, 63), (0, 63))],
              _mix(bright, c["core_c"], (0.62 if working else 0.20) * (1 - s)))

    _core(d, tf, f, c)
    x, y = _polar(math.radians(f.dot_a), 76 - 15 * s)
    _signal(d, tf, f, c, x, y, 0.88)


def draw_tideling(d, tf, f, c):
    t, pose = c["t"], c["pose"]
    lower, upper = c["lower"], c["upper"]
    s, extra, wobble = f.p[13], f.p[4], f.p[6]
    pace = 8.0 if pose == "work" else 3.1
    phase = pace * t
    lean = 16 * f.lag * (1 - s)
    lift = min(f.air, 1.3)
    width = 65 + 0.65 * extra - 11 * s - 5 * lift
    height = 64 + 0.65 * extra - 12 * s + 6 * lift
    ripple = (2 + 62 * wobble) * (1 - 0.62 * s)
    belly = 7 * math.sin(phase) * (1 - s)
    points = []

    # Weight settles into the scallops while the crown leans into motion.
    for i in range(48):
        a = math.tau * i / 48
        u, v = math.cos(a), math.sin(a)
        wave = ripple * math.sin(3 * a + phase)
        scallop = max(0, v) ** 2 * (4 + 3 * math.cos(9 * a - 0.7 * phase))
        x = 128 + u * (width + wave + 3 * v) - lean * v
        y = 125 + v * (height + wave - scallop) + belly * u
        points.append((x, y))

    _poly(d, tf, points, lower)
    wash = [(128 + (x - 128) * 0.89, 119 + (y - 125) * 0.83)
            for x, y in points]
    _poly(d, tf, wash, _mix(lower, upper, 0.53 - 0.34 * s))
    rim = points[29:42]
    inner = [(x + (128 - x) * 0.10, y + 6) for x, y in reversed(rim)]
    _poly(d, tf, rim + inner, _mix(lower, upper, 0.88 - 0.64 * s))

    _core(d, tf, f, c, dx=0.23 * lean, dy=2 * math.sin(phase - 0.7) * (1 - s))

    # The signal rides along the outer skin, following the same surface wave.
    a = math.radians(f.dot_a)
    u, v = math.cos(a), math.sin(a)
    wave = ripple * math.sin(3 * a + phase)
    scallop = max(0, v) ** 2 * (4 + 3 * math.cos(9 * a - 0.7 * phase))
    x = 128 + u * (width + wave + 3 * v) - lean * v
    y = 125 + v * (height + wave - scallop) + belly * u
    _signal(d, tf, f, c, x, y, 0.78)


def draw_kitebud(d, tf, f, c):
    t, pose = c["t"], c["pose"]
    lower, upper = c["lower"], c["upper"]
    s, extra, wobble = f.p[13], f.p[4], f.p[6]
    phase = (9.5 if pose == "work" else 2.8) * t
    lean = 13 * f.lag * (1 - s)
    opening = 0.58 * extra + 5 * min(f.air, 1.3)
    flutter = (3 + 48 * wobble) * (1 - s)
    lit = _mix(lower, upper, 0.93 - 0.64 * s)
    mid = _mix(lower, upper, 0.53 - 0.33 * s)

    def pt(x, y):
        return 128 + x * (1 - 0.19 * s) - lean * y / 80, 125 + y * (1 - 0.22 * s)

    def facet(rgb, *points):
        _poly(d, tf, [pt(x, y) for x, y in points], rgb)

    # The tall rear fold and the short side fold flex out of phase.
    mast = (19 + flutter * math.sin(phase), -80 - 0.35 * opening)
    left = (-69 - opening, -26 + flutter * math.sin(phase + 1.8))
    right = (66 + 0.55 * opening, -8 + flutter * math.sin(phase + 3.1))
    keel = (-13 + 0.55 * flutter * math.sin(phase - 1.0), 79)
    hinge = (-5, 15)

    facet(lower, mast, (-19, -51), left, (-43, 22), keel,
          (35, 43), right, (47, -34))
    facet(lit, mast, (-19, -51), hinge, (47, -34))
    facet(mid, left, (-19, -51), hinge, (-43, 22))
    facet(mid, (47, -34), right, (35, 43), hinge)

    _core(d, tf, f, c, dx=0.24 * lean,
          dy=-2 + 2.2 * math.sin(phase - 0.45) * (1 - s))

    # The front hem folds across the lower edge of the core.
    front = (19, 35 + 0.55 * flutter * math.sin(phase + 0.6))
    facet(mid, (-43, 22), front, keel, (-51, 49))
    facet(lit, (-43, 22), front, (-18, 48))
    facet(lower, front, (35, 43), keel)

    a = math.radians(f.dot_a)
    sx, sy = pt(64 * math.cos(a), 71 * math.sin(a))
    _signal(d, tf, f, c, sx, sy, 0.83)
