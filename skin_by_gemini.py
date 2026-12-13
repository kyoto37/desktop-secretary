# -*- coding: utf-8 -*-
"""Gemini가 만든 시안 세 가지(받은 코드를 그대로 둔다). skin_variants.py가 불러 쓴다."""
import math


def _mix(c1, c2, t, a=255):
    if t <= 0.0:
        return (int(c1[0]), int(c1[1]), int(c1[2]), int(a))
    if t >= 1.0:
        return (int(c2[0]), int(c2[1]), int(c2[2]), int(a))
    u = 1.0 - t
    return (
        int(c1[0] * u + c2[0] * t),
        int(c1[1] * u + c2[1] * t),
        int(c1[2] * u + c2[2] * t),
        int(a),
    )


def _clamp_pt(x, y, max_r=91.5):
    dx = x - 128.0
    dy = y - 125.0
    dist = math.hypot(dx, dy)
    if dist > max_r and dist > 1e-6:
        s = max_r / dist
        x = 128.0 + dx * s
        y = 125.0 + dy * s
    if y > 218.0:
        y = 218.0
    return (x, y)


def _poly(d, tf, pts, fill):
    if len(pts) >= 3:
        d.polygon([tf(x, y) for x, y in pts], fill=fill)


def _circle(d, tf, x, y, r, fill):
    pr = r * tf.scale
    if pr < 0.5:
        pr = 0.5
    px, py = tf(x, y)
    d.ellipse((px - pr, py - pr, px + pr, py + pr), fill=fill)


def _arc_poly(cx, cy, r_in, r_out, a0, a1, steps=10, bevel=0.0):
    if abs(a1 - a0) <= 2.2 * abs(bevel):
        bevel = 0.0
    oa0 = a0 + bevel
    oa1 = a1 - bevel
    pts = []
    for i in range(steps + 1):
        u = i / steps
        a = oa0 + (oa1 - oa0) * u
        pts.append(_clamp_pt(cx + r_out * math.cos(a), cy + r_out * math.sin(a)))
    for i in range(steps, -1, -1):
        u = i / steps
        a = a0 + (a1 - a0) * u
        pts.append(_clamp_pt(cx + r_in * math.cos(a), cy + r_in * math.sin(a)))
    return pts


def _taper_arc(cx, cy, r, a0, a1, w0, w1, steps=10):
    outer = []
    inner = []
    for i in range(steps + 1):
        u = i / steps
        a = a0 + (a1 - a0) * u
        w = w0 + (w1 - w0) * u
        ca = math.cos(a)
        sa = math.sin(a)
        outer.append(_clamp_pt(cx + (r + w) * ca, cy + (r + w) * sa))
        inner.append(_clamp_pt(cx + max(1.0, r - w) * ca, cy + max(1.0, r - w) * sa))
    inner.reverse()
    return outer + inner


def draw_astrolabe(d, tf, f, c):
    t = c["t"]
    pose = c["pose"]
    lx, ly = c["look"]
    lower = c["lower"]
    upper = c["upper"]
    core_c = c["core_c"]
    white = (255, 255, 255)

    extra = f.p[4]
    wob = f.p[6]
    cr = max(14.0, min(37.0, f.p[7] * 0.90))
    cy_off = f.p[8]
    dot_r = max(5.0, min(14.0, f.p[12] * 0.84))
    slp = max(0.0, min(1.0, f.p[13]))
    air_k = max(0.0, min(1.0, f.air))

    is_work = pose == "work"
    is_alert = pose == "alert"
    is_happy = pose == "happy"
    is_hover = pose == "hover"
    is_drag = pose == "drag"

    # Subtle translucent outer telemetry halo drawn FIRST (strictly behind opaque layers)
    if is_work or is_alert:
        pulse = 0.5 + 0.5 * math.sin(t * 7.0)
        halo_col = _mix(upper, core_c, 0.55, 65) if is_alert else _mix(lower, upper, 0.75, 58)
        _poly(d, tf, _arc_poly(128.0, 125.0, 84.0 + pulse * 1.5, 88.5 + pulse * 1.5, 0.0, math.tau, steps=32), halo_col)

    # Outer 3-segment armored gimbal chassis
    flare = (4.5 if (is_work or is_alert or is_happy) else (2.5 if is_hover else 0.0)) + air_k * 2.5
    r_out = min(83.5, 73.5 + extra * 0.70 + flare - slp * 10.5)
    r_in = max(44.0, r_out - (17.5 - slp * 2.5))
    plate_span = math.radians(84.0 + slp * 27.0 - (4.0 if is_work else 0.0))
    base_rot = t * 0.20 * (1.0 - 0.85 * slp) + math.radians(f.spin_lo * 0.45)

    fin_col = _mix(lower, upper, 0.36 - 0.22 * slp)
    plate_col = _mix(lower, upper, 0.08 * (1.0 - slp))
    bevel_col = _mix(lower, upper, (0.90 if (is_work or is_hover) else 0.70) - 0.35 * slp)
    fin_len = 7.5 * (1.0 - 0.82 * slp) + (1.5 if is_alert else 0.0)

    for i in range(3):
        a_mid = base_rot + i * (math.tau / 3.0)
        w_off = math.sin(t * (6.5 if is_drag else 2.6) + i * 2.1) * (wob * 32.0)
        ro = min(85.0, r_out + w_off)
        ri = max(42.0, r_in + w_off)
        a0 = a_mid - plate_span * 0.5
        a1 = a_mid + plate_span * 0.5

        # Outer chamfered stabilizer fin (retracts smoothly in sleep)
        if fin_len > 1.0:
            fa0 = a_mid + plate_span * 0.08
            fa1 = a_mid + plate_span * 0.36
            fa_o0 = fa0 + 0.05
            fa_o1 = fa1 - 0.07
            r_fin = min(90.8, ro + fin_len)
            fin_pts = [
                _clamp_pt(128.0 + (ro - 2.0) * math.cos(fa0), 125.0 + (ro - 2.0) * math.sin(fa0)),
                _clamp_pt(128.0 + r_fin * math.cos(fa_o0), 125.0 + r_fin * math.sin(fa_o0)),
                _clamp_pt(128.0 + r_fin * math.cos(fa_o1), 125.0 + r_fin * math.sin(fa_o1)),
                _clamp_pt(128.0 + (ro - 2.0) * math.cos(fa1), 125.0 + (ro - 2.0) * math.sin(fa1)),
            ]
            _poly(d, tf, fin_pts, fin_col)

        # Main armor arc plate
        _poly(d, tf, _arc_poly(128.0, 125.0, ri, ro, a0, a1, steps=10, bevel=0.055), plate_col)

        # Lit outer bevel strip
        _poly(d, tf, _arc_poly(128.0, 125.0, ro - 4.2, ro, a0 + 0.04, a1 - 0.04, steps=10, bevel=0.03), bevel_col)

        # Punched transparent mechanical vent slot (closes when sleeping)
        if slp < 0.72:
            v_half = 0.13 * (1.0 - slp / 0.75)
            va_mid = a_mid - plate_span * 0.16
            _poly(
                d,
                tf,
                _arc_poly(128.0, 125.0, ri + 4.8, ro - 6.2, va_mid - v_half, va_mid + v_half, steps=4),
                (0, 0, 0, 0),
            )

    # Inner counter-rotating telemetry reticle ring
    ret_rot = -t * (1.55 if is_work else 0.45) * (1.0 - 0.85 * slp) - math.radians(f.spin_lo * 1.70)
    ret_r = max(35.0, r_in - 6.5)
    ret_c1 = _mix(lower, upper, 0.52 - 0.28 * slp)
    ret_c2 = _mix(lower, upper, 0.88 - 0.45 * slp)
    for i in range(6):
        da0 = ret_rot + i * (math.tau / 6.0) + 0.10
        da1 = da0 + 0.56
        _poly(d, tf, _arc_poly(128.0, 125.0, ret_r - 2.8, ret_r + 1.6, da0, da1, steps=5), ret_c2 if i % 2 == 0 else ret_c1)

    # 3 inward-pointing calibration arrowheads + work scanner brackets
    tick_col = _mix(upper, core_c, 0.65) if is_alert else _mix(lower, upper, 0.88 - 0.45 * slp)
    active_idx = int(t * 9.0) % 3
    for i in range(3):
        ta = ret_rot + i * (math.tau / 3.0) + 0.38
        ct = math.cos(ta)
        st = math.sin(ta)
        px = -st
        py = ct
        tip_r = max(cr + 4.5, ret_r - 9.0)
        base_r = ret_r - 2.2
        tri = [
            _clamp_pt(128.0 + tip_r * ct, 125.0 + tip_r * st),
            _clamp_pt(128.0 + base_r * ct + px * 3.6, 125.0 + base_r * st + py * 3.6),
            _clamp_pt(128.0 + base_r * ct - px * 3.6, 125.0 + base_r * st - py * 3.6),
        ]
        _poly(d, tf, tri, tick_col)

        if is_work:
            b_col = _mix(upper, white, 0.55) if i == active_idx else _mix(lower, upper, 0.60)
            _poly(d, tf, _arc_poly(128.0, 125.0, ret_r - 9.5, ret_r - 6.0, ta - 0.34, ta + 0.34, steps=5), b_col)

    # Floating warm reactor core
    cdx = lx + f.cx * 0.65
    cdy = ly + cy_off
    cdist = math.hypot(cdx, cdy)
    if cdist > 17.5:
        s = 17.5 / cdist
        cdx *= s
        cdy *= s
    cx_c = 128.0 + cdx
    cy_c = 125.0 + cdy

    _circle(d, tf, cx_c, cy_c, cr + 2.2, _mix(core_c, lower, 0.36))
    _circle(d, tf, cx_c, cy_c, cr, core_c)
    _circle(d, tf, cx_c - cr * 0.12, cy_c - cr * 0.14, cr * 0.72, _mix(core_c, white, 0.24 - 0.14 * slp))

    if is_work:
        proc_rot = t * 4.2 + math.radians(f.spin_lo * 2.2)
        p_col = _mix(core_c, white, 0.55)
        for k in range(2):
            pa0 = proc_rot + k * math.pi
            _poly(d, tf, _arc_poly(cx_c, cy_c, cr * 0.74, cr * 0.87, pa0, pa0 + 1.05, steps=6), p_col)

    _circle(d, tf, cx_c - cr * 0.33, cy_c - cr * 0.35, cr * 0.21, _mix(core_c, white, 0.92 - 0.45 * slp))

    # Signal dot: orbital telemetry beacon with tapered comet trail
    da = math.radians(f.dot_a)
    r_dot = min(90.5 - dot_r, r_out - 2.0)
    trail_span = (0.95 if is_work else 0.46) * (1.0 - 0.72 * slp)
    if trail_span > 0.08:
        _poly(
            d,
            tf,
            _taper_arc(128.0, 125.0, r_dot, da - trail_span, da, 0.7, dot_r * 0.56, steps=9),
            _mix(lower, upper, 0.76 - 0.30 * slp),
        )

    sx = 128.0 + r_dot * math.cos(da)
    sy = 125.0 + r_dot * math.sin(da)
    sx, sy = _clamp_pt(sx, sy, 90.8 - dot_r)
    dot_inner = _mix(upper, core_c, 0.68) if is_alert else _mix(lower, upper, 0.95 - 0.35 * slp)
    _circle(d, tf, sx, sy, dot_r, lower)
    _circle(d, tf, sx, sy, dot_r * 0.75, dot_inner)
    _circle(d, tf, sx - dot_r * 0.26, sy - dot_r * 0.28, dot_r * 0.26, _mix(dot_inner, white, 0.88 - 0.40 * slp))


def draw_slime(d, tf, f, c):
    t = c["t"]
    pose = c["pose"]
    lx, ly = c["look"]
    lower = c["lower"]
    upper = c["upper"]
    core_c = c["core_c"]
    white = (255, 255, 255)

    extra = f.p[4]
    wob = f.p[6]
    cr = max(14.0, min(37.0, f.p[7] * 0.92))
    cy_off = f.p[8]
    dot_r = max(5.0, min(14.0, f.p[12] * 0.84))
    slp = max(0.0, min(1.0, f.p[13]))
    air_k = max(0.0, min(1.0, f.air))
    lag = max(-1.0, min(1.0, f.lag))

    is_work = pose == "work"
    is_alert = pose == "alert"
    is_happy = pose == "happy"
    is_hover = pose == "hover"
    is_drag = pose == "drag"

    # Soft gelatinous silhouette parameters
    body_cy = 138.0 + slp * 27.0 - air_k * 16.0 - (4.0 if (is_alert or is_hover) else 0.0)
    rx = 69.0 + extra * 0.80 + slp * 6.0 - air_k * 10.0
    ry = 68.0 + extra * 0.70 - slp * 19.0 + air_k * 13.0 + (4.0 if is_alert else 0.0)
    freq = 1.65 if is_work else (1.35 if is_alert else (0.55 if slp > 0.5 else 1.0))
    amp = (2.8 + wob * 78.0) * (1.22 if is_work else (0.42 if slp > 0.5 else 1.0))
    floor_y = 217.5 - air_k * 11.0

    # Trailing liquid splash / ooze beads when moving, jumping, or excited
    if abs(lag) > 0.14 or air_k > 0.14 or is_happy or is_drag:
        dir_sign = -1.0 if lag >= 0.0 else 1.0
        for b_idx in range(2):
            br = (6.8 - b_idx * 2.1) * (1.0 - 0.5 * slp)
            if air_k > 0.18 or is_happy:
                bx = 128.0 + (-1.0 if b_idx == 0 else 1.0) * (20.0 + b_idx * 10.0) + math.sin(t * 5.0 + b_idx * 2.0) * 4.0
                by = 204.0 - b_idx * 6.0 + math.cos(t * 6.0 + b_idx) * 3.0
            else:
                bx = 128.0 + dir_sign * (68.0 + b_idx * 11.0)
                by = 192.0 - b_idx * 10.0 + math.sin(t * 6.0 + b_idx * 2.2) * 3.5
            bx, by = _clamp_pt(bx, by, 90.5 - br)
            _circle(d, tf, bx, by, br, lower)
            _circle(d, tf, bx - br * 0.12, by - br * 0.12, br * 0.72, _mix(lower, upper, 0.72))
            _circle(d, tf, bx - br * 0.28, by - br * 0.30, br * 0.25, _mix(upper, white, 0.75))

    # Build 44-point organic liquid contour
    n_pts = 44
    outer_pts = []
    mid_pts = []
    inner_pts = []
    mid_cx = 128.0 + lag * 3.0
    mid_cy = body_cy - 3.0
    in_cx = 128.0 + lag * 5.0 + f.cx * 0.35
    in_cy = body_cy - 6.0 + cy_off * 0.28

    for i in range(n_pts):
        a = (i / n_pts) * math.tau
        ca = math.cos(a)
        sa = math.sin(a)
        wave = (
            math.sin(3.0 * a + t * 2.9 * freq) * 0.50
            + math.sin(5.0 * a - t * 4.1 * freq) * 0.28
            + math.cos(2.0 * a + t * 1.9 * freq) * 0.34
        ) * amp
        skirt = (1.0 + 0.14 * (1.0 - air_k) * (sa * sa)) if sa > 0.0 else (1.0 - 0.04 * (1.0 - slp) * (-sa))
        pinch = (1.0 - 0.16 * air_k * (sa - 0.2)) if sa > 0.2 else 1.0

        px = 128.0 + (rx * skirt * pinch + wave) * ca
        py = body_cy + (ry + wave * 0.85) * sa
        if py > floor_y:
            py = floor_y

        h_frac = max(-0.35, min(1.0, (body_cy - py) / max(30.0, ry)))
        px += lag * h_frac * 19.0 + lag * 4.0

        ox, oy = _clamp_pt(px, py, 91.0)
        outer_pts.append((ox, oy))
        mid_pts.append((mid_cx + (ox - mid_cx) * 0.91, mid_cy + (oy - mid_cy) * 0.91))
        inner_pts.append((in_cx + (ox - in_cx) * 0.72, in_cy + (oy - in_cy) * 0.72))

    # Layered opaque subsurface-scattering jelly body
    _poly(d, tf, outer_pts, lower)
    _poly(d, tf, mid_pts, _mix(lower, upper, 0.46 - 0.18 * slp))
    _poly(d, tf, inner_pts, _mix(lower, upper, 0.82 - 0.32 * slp))

    # Internal rising / swirling convection bubbles
    bub_col = _mix(upper, white, 0.56 - 0.32 * slp)
    n_bub = 5 if is_work else 4
    for i in range(n_bub):
        if is_work:
            ba = math.radians(f.spin_lo * 2.0) + t * 2.8 + i * (math.tau / n_bub)
            br_orb = 36.0 + math.sin(t * 4.0 + i * 1.7) * 7.0
            bx = in_cx + math.cos(ba) * br_orb
            by = in_cy + math.sin(ba) * (br_orb * 0.78)
            rad = 3.8 + (i % 2) * 1.6
        else:
            phase = (t * (0.28 - 0.18 * slp) + i * 0.27) % 1.0
            bx = in_cx + math.sin(i * 2.4 + t * 1.3) * 32.0
            by = body_cy + ry * 0.48 - phase * (ry * 0.96)
            rad = math.sin(phase * math.pi) * (5.2 - (i % 2) * 1.4) * (1.0 - 0.4 * slp)
        if rad > 0.9:
            _circle(d, tf, bx, by, rad, bub_col)

    # Suspended warm yolk-core with liquid inertia
    cdx = lx * 1.15 + f.cx * 0.90 + lag * 4.0
    cdy = -4.0 + ly + cy_off + math.sin(t * 2.4) * 2.6 * (1.0 - 0.6 * slp)
    cdist = math.hypot(cdx, cdy)
    if cdist > 24.0:
        s = 24.0 / cdist
        cdx *= s
        cdy *= s
    cx_c = 128.0 + cdx
    cy_c = min(floor_y - cr - 5.0, body_cy + cdy)

    _circle(d, tf, cx_c, cy_c, cr + 5.2, _mix(upper, core_c, 0.32))
    _circle(d, tf, cx_c, cy_c, cr, _mix(core_c, lower, 0.22))
    _circle(d, tf, cx_c - cr * 0.06, cy_c - cr * 0.07, cr * 0.92, core_c)
    _circle(d, tf, cx_c - cr * 0.14, cy_c - cr * 0.16, cr * 0.60, _mix(core_c, white, 0.28 - 0.16 * slp))
    _circle(d, tf, cx_c - cr * 0.34, cy_c - cr * 0.36, cr * 0.19, _mix(core_c, white, 0.92 - 0.45 * slp))

    # Glossy curved wet specular crescent hugging the upper-left dome
    spec_out = []
    spec_in = []
    spec_indices = range(26, 33)
    s_len = len(spec_indices) - 1
    for idx_pos, pt_idx in enumerate(spec_indices):
        u = idx_pos / s_len
        mx, my = mid_pts[pt_idx]
        vx = mid_cx - mx
        vy = mid_cy - my
        vd = math.hypot(vx, vy)
        if vd > 1e-6:
            ux = vx / vd
            uy = vy / vd
        else:
            ux, uy = 0.0, 1.0
        inset = 5.5
        thick = 5.8 * math.sin(u * math.pi) * (1.0 - 0.45 * slp) + 0.8
        spec_out.append((mx + ux * inset, my + uy * inset))
        spec_in.append((mx + ux * (inset + thick), my + uy * (inset + thick)))
    spec_in.reverse()
    _poly(d, tf, spec_out + spec_in, _mix(upper, white, 0.78 - 0.42 * slp))

    gx, gy = mid_pts[24]
    _circle(d, tf, gx + (mid_cx - gx) * 0.14, gy + (mid_cy - gy) * 0.14, 3.6 * (1.0 - 0.4 * slp), _mix(upper, white, 0.86 - 0.45 * slp))

    # Signal dot: orbiting buoyant liquid droplet with trailing mini-bubbles
    da = math.radians(f.dot_a)
    r_dot = min(90.5 - dot_r, 78.0 + extra * 0.35 - slp * 11.0)
    n_trail = 2 if is_work else (1 if slp < 0.7 else 0)
    for k in range(n_trail):
        ta = da - (k + 1) * (0.23 if is_work else 0.20)
        tr = dot_r * (0.50 - k * 0.16)
        tx, ty = _clamp_pt(128.0 + r_dot * math.cos(ta), 125.0 + r_dot * math.sin(ta), 90.5 - tr)
        _circle(d, tf, tx, ty, tr, _mix(lower, upper, 0.74 - 0.30 * slp))

    sx, sy = _clamp_pt(128.0 + r_dot * math.cos(da), 125.0 + r_dot * math.sin(da), 90.5 - dot_r)
    dot_inner = _mix(upper, core_c, 0.65) if is_alert else _mix(lower, upper, 0.94 - 0.34 * slp)
    _circle(d, tf, sx, sy, dot_r, lower)
    _circle(d, tf, sx, sy, dot_r * 0.77, dot_inner)
    _circle(d, tf, sx - dot_r * 0.27, sy - dot_r * 0.29, dot_r * 0.27, _mix(dot_inner, white, 0.90 - 0.42 * slp))


def draw_origami(d, tf, f, c):
    t = c["t"]
    pose = c["pose"]
    lx, ly = c["look"]
    lower = c["lower"]
    upper = c["upper"]
    core_c = c["core_c"]
    white = (255, 255, 255)

    extra = f.p[4]
    wob = f.p[6]
    cr = max(14.0, min(36.0, f.p[7] * 0.88))
    cy_off = f.p[8]
    dot_r = max(5.0, min(14.0, f.p[12] * 0.82))
    slp = max(0.0, min(1.0, f.p[13]))
    air_k = max(0.0, min(1.0, f.air))
    lag = max(-1.0, min(1.0, f.lag))

    is_work = pose == "work"
    is_alert = pose == "alert"
    is_happy = pose == "happy"
    is_hover = pose == "hover"
    is_drag = pose == "drag"

    lean = lag * 0.22 + lx * 0.012
    breath = math.sin(t * 2.1) * (1.0 - 0.65 * slp)
    light_x = -0.64
    light_y = -0.77

    # 5 expressive folded outer petals: top crest, 2 wings, 2 lower origami feet
    base_angles = (
        -math.pi * 0.5,
        math.radians(-16.0),
        math.radians(60.0),
        math.radians(120.0),
        math.radians(196.0),
    )
    flap = breath * 0.075 + math.sin(t * 6.8) * wob * 1.4
    stride = math.sin(t * 9.0) * abs(lag) * 0.11

    base_reach = 80.0 + extra * 0.85 + breath * 2.8 - slp * 19.0
    if is_alert:
        base_reach += 5.5
    elif is_hover:
        base_reach += 3.5

    spread = 0.44 - 0.06 * slp + (0.04 if is_happy else 0.0)
    ridge_col = _mix(upper, white, 0.56 - 0.36 * slp)

    for i in range(5):
        ang = base_angles[i] + lean
        r_tip = base_reach
        if i == 0:
            ang += math.sin(t * 2.7) * wob * 1.1
            r_tip += 2.0
        elif i == 1:
            ang += -flap - air_k * 0.22 - (0.28 if is_drag else 0.0) + slp * 0.16 + lag * 0.12
            r_tip += 4.5
        elif i == 4:
            ang += flap + air_k * 0.22 + (0.28 if is_drag else 0.0) - slp * 0.16 + lag * 0.12
            r_tip += 4.5
        elif i == 2:
            ang += stride + air_k * 0.13 + slp * 0.08
        else:
            ang += stride - air_k * 0.13 - slp * 0.08

        if is_work:
            r_tip += max(0.0, math.sin(t * 7.5 - i * 1.256)) * 5.2

        r_tip = max(46.0, min(90.5, r_tip))
        r_sh = r_tip * (0.58 + 0.05 * slp)

        ca = math.cos(ang)
        sa = math.sin(ang)
        anchor = (128.0 + 10.0 * ca, 125.0 + 10.0 * sa)
        tip = _clamp_pt(128.0 + r_tip * ca, 125.0 + r_tip * sa, 90.5)
        sh_l = _clamp_pt(128.0 + r_sh * math.cos(ang - spread), 125.0 + r_sh * math.sin(ang - spread), 90.5)
        sh_r = _clamp_pt(128.0 + r_sh * math.cos(ang + spread), 125.0 + r_sh * math.sin(ang + spread), 90.5)

        # Directional paper-craft facet shading across the central fold
        dl = math.cos(ang - 0.55) * light_x + math.sin(ang - 0.55) * light_y
        dr = math.cos(ang + 0.55) * light_x + math.sin(ang + 0.55) * light_y
        if dl >= dr:
            k_l = min(1.0, (0.72 + 0.24 * dl) * (1.0 - 0.38 * slp))
            k_r = max(0.0, (0.24 + 0.18 * dr) * (1.0 - 0.35 * slp))
        else:
            k_l = max(0.0, (0.24 + 0.18 * dl) * (1.0 - 0.35 * slp))
            k_r = min(1.0, (0.72 + 0.24 * dr) * (1.0 - 0.38 * slp))

        _poly(d, tf, [anchor, sh_l, tip], _mix(lower, upper, k_l))
        _poly(d, tf, [anchor, tip, sh_r], _mix(lower, upper, k_r))

        # Crisp folded paper ridge highlight
        px = -sa * 1.35
        py = ca * 1.35
        mx = anchor[0] + (tip[0] - anchor[0]) * 0.55
        my = anchor[1] + (tip[1] - anchor[1]) * 0.55
        _poly(d, tf, [anchor, (mx + px, my + py), tip, (mx - px, my - py)], ridge_col)

    # Inner rotating 5-blade folded origami pinwheel
    pin_a = (
        math.radians(36.0 + f.spin_lo * 1.75)
        + lean * 0.45
        + math.sin(t * 1.5) * 0.08 * (1.0 - slp)
        + air_k * 0.35
    )
    p_tip = min(64.0, 56.0 + extra * 0.45 - slp * 13.0 + (3.5 if is_work else 0.0))
    p_sh = p_tip * 0.62
    pin_lit = _mix(upper, white, 0.22) if is_work else _mix(lower, upper, 0.90 - 0.40 * slp)
    pin_lit_alt = _mix(lower, upper, 0.78 - 0.36 * slp)
    pin_shd = _mix(lower, core_c, 0.14)

    for i in range(5):
        a = pin_a + i * (math.tau / 5.0)
        ca = math.cos(a)
        sa = math.sin(a)
        anc = (128.0 + 8.0 * ca, 125.0 + 8.0 * sa)
        pt = _clamp_pt(128.0 + p_tip * ca, 125.0 + p_tip * sa, 89.0)
        pl = _clamp_pt(128.0 + p_sh * math.cos(a - 0.34), 125.0 + p_sh * math.sin(a - 0.34), 89.0)
        pr = _clamp_pt(128.0 + p_sh * math.cos(a + 0.48), 125.0 + p_sh * math.sin(a + 0.48), 89.0)
        _poly(d, tf, [anc, pl, pt], pin_lit if i % 2 == 0 else pin_lit_alt)
        _poly(d, tf, [anc, pt, pr], pin_shd)

    # Recessed pentagonal origami paper pocket cradling the core
    nest_a = pin_a + 0.31
    nest_outer = []
    nest_inner = []
    for i in range(5):
        a = nest_a + i * (math.tau / 5.0)
        ca = math.cos(a)
        sa = math.sin(a)
        nest_outer.append((128.0 + (cr + 7.5) * ca, 125.0 + (cr + 7.5) * sa))
        nest_inner.append((128.0 + (cr + 3.2) * ca, 125.0 + (cr + 3.2) * sa))
    _poly(d, tf, nest_outer, _mix(lower, core_c, 0.22))
    _poly(d, tf, nest_inner, lower)

    # Warm round core nestled inside the paper folds
    cdx = lx + f.cx * 0.65
    cdy = ly + cy_off
    cdist = math.hypot(cdx, cdy)
    if cdist > 16.0:
        s = 16.0 / cdist
        cdx *= s
        cdy *= s
    cx_c = 128.0 + cdx
    cy_c = 125.0 + cdy

    _circle(d, tf, cx_c, cy_c, cr, _mix(core_c, lower, 0.26))
    _circle(d, tf, cx_c, cy_c, cr * 0.92, core_c)
    _circle(d, tf, cx_c - cr * 0.11, cy_c - cr * 0.13, cr * 0.65, _mix(core_c, white, 0.26 - 0.15 * slp))

    # Crisp 4-point paper-craft diamond glint on the core
    gx = cx_c - cr * 0.32
    gy = cy_c - cr * 0.34
    gr = cr * 0.24
    glint_pts = [(gx, gy - gr), (gx + gr * 0.78, gy), (gx, gy + gr), (gx - gr * 0.78, gy)]
    _poly(d, tf, glint_pts, _mix(core_c, white, 0.92 - 0.45 * slp))

    # Signal dot: round bead with a two-facet folded origami kite tail
    da = math.radians(f.dot_a)
    r_dot = min(90.5 - dot_r, 77.0 + extra * 0.35 - slp * 14.0)
    sx, sy = _clamp_pt(128.0 + r_dot * math.cos(da), 125.0 + r_dot * math.sin(da), 90.5 - dot_r)

    tail_len = (24.0 if is_work else 14.5) * (1.0 - 0.55 * slp)
    if tail_len > 4.0:
        # Backward tangent & radial normal
        tx = math.sin(da)
        ty = -math.cos(da)
        nx = math.cos(da)
        ny = math.sin(da)
        t_tip = _clamp_pt(sx + tx * tail_len, sy + ty * tail_len, 91.0)
        t_w = dot_r * 0.68
        t_mid = (sx + tx * (tail_len * 0.32), sy + ty * (tail_len * 0.32))
        t_out = _clamp_pt(t_mid[0] + nx * t_w, t_mid[1] + ny * t_w, 91.0)
        t_in = _clamp_pt(t_mid[0] - nx * t_w, t_mid[1] - ny * t_w, 91.0)
        _poly(d, tf, [(sx, sy), t_out, t_tip], _mix(lower, upper, 0.85 - 0.35 * slp))
        _poly(d, tf, [(sx, sy), t_tip, t_in], _mix(lower, upper, 0.30 - 0.15 * slp))

    dot_inner = _mix(upper, core_c, 0.70) if is_alert else _mix(lower, upper, 0.94 - 0.34 * slp)
    _circle(d, tf, sx, sy, dot_r, lower)
    _circle(d, tf, sx, sy, dot_r * 0.76, dot_inner)
    _circle(d, tf, sx - dot_r * 0.25, sy - dot_r * 0.27, dot_r * 0.26, _mix(dot_inner, white, 0.90 - 0.42 * slp))
