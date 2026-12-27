# -*- coding: utf-8 -*-
"""Gemini(안티그래비티)·ChatGPT(codex)·Claude 사용량을 한 화면에 보여 주는 로컬 앱.
실행: python usage_app.py  → 브라우저에 http://127.0.0.1:8765 이 열린다. 1분마다 새로 읽는다.
비서(pet.py)도 gemini·codex·claude 함수를 불러 쓴다.
외부로 아무것도 보내지 않는다. 로컬 파일과 `agy usage --json`만 읽는다."""
import datetime as dt, glob, html, json, os, shutil, subprocess, threading, time, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 8765
KST = dt.timezone(dt.timedelta(hours=9))
HOME = os.path.expanduser("~")


def kst(t):
    if t is None:
        return None
    if isinstance(t, (int, float)):
        return dt.datetime.fromtimestamp(t, KST)
    return dt.datetime.fromisoformat(str(t).replace("Z", "+00:00")).astimezone(KST)


def left(t):
    if t is None:
        return ""
    s = int((t - dt.datetime.now(KST)).total_seconds())
    if s <= 0:
        return "지남"
    d, s = divmod(s, 86400); h, s = divmod(s, 3600); m = s // 60
    return (f"{d}일 " if d else "") + (f"{h}시간 " if h or d else "") + f"{m}분 뒤"


# ---------- 보이지 않는 데스크톱에서 실행 ----------
# agy는 하위 프로그램을 새 콘솔 창으로 띄우기도 해서, 창 숨김 옵션만으로는 가끔 터미널이 깜빡인다.
# 그래서 화면에 나오지 않는 별도 데스크톱을 만들어 그 위에서 실행한다(하위 프로그램도 그 데스크톱을 물려받음).
_HIDDEN_DESK = None


def run_hidden(cmd, timeout=60):
    if os.name != "nt":
        return subprocess.run(cmd, capture_output=True, timeout=timeout).stdout
    import ctypes, ctypes.wintypes as wt
    k32, u32 = ctypes.windll.kernel32, ctypes.windll.user32
    global _HIDDEN_DESK
    name = "agy_hidden"
    if _HIDDEN_DESK is None:
        u32.CreateDesktopW.restype = wt.HANDLE
        _HIDDEN_DESK = u32.CreateDesktopW(name, None, None, 0, 0x10000000, None)  # GENERIC_ALL
        if not _HIDDEN_DESK:
            raise OSError(f"CreateDesktop 실패 {ctypes.GetLastError()}")

    class SA(ctypes.Structure):
        _fields_ = [("nLength", wt.DWORD), ("lpSecurityDescriptor", wt.LPVOID), ("bInheritHandle", wt.BOOL)]

    class SI(ctypes.Structure):
        _fields_ = [("cb", wt.DWORD), ("lpReserved", wt.LPWSTR), ("lpDesktop", wt.LPWSTR), ("lpTitle", wt.LPWSTR),
                    ("dwX", wt.DWORD), ("dwY", wt.DWORD), ("dwXSize", wt.DWORD), ("dwYSize", wt.DWORD),
                    ("dwXCountChars", wt.DWORD), ("dwYCountChars", wt.DWORD), ("dwFillAttribute", wt.DWORD),
                    ("dwFlags", wt.DWORD), ("wShowWindow", wt.WORD), ("cbReserved2", wt.WORD),
                    ("lpReserved2", ctypes.c_void_p), ("hStdInput", wt.HANDLE), ("hStdOutput", wt.HANDLE),
                    ("hStdError", wt.HANDLE)]

    class PI(ctypes.Structure):
        _fields_ = [("hProcess", wt.HANDLE), ("hThread", wt.HANDLE), ("dwProcessId", wt.DWORD), ("dwThreadId", wt.DWORD)]

    k32.CreateFileW.restype = wt.HANDLE
    sa = SA(ctypes.sizeof(SA), None, True)
    r, w = wt.HANDLE(), wt.HANDLE()
    if not k32.CreatePipe(ctypes.byref(r), ctypes.byref(w), ctypes.byref(sa), 0):
        raise OSError("CreatePipe 실패")
    k32.SetHandleInformation(r, 1, 0)  # 읽는 쪽은 물려주지 않음
    nul = k32.CreateFileW("NUL", 0xC0000000, 3, ctypes.byref(sa), 3, 0, None)
    si = SI(); si.cb = ctypes.sizeof(SI)
    si.lpDesktop = "WinSta0\\" + name
    si.dwFlags = 0x100 | 0x1  # STARTF_USESTDHANDLES | STARTF_USESHOWWINDOW
    si.wShowWindow = 0        # SW_HIDE
    si.hStdInput, si.hStdOutput, si.hStdError = nul, w, nul
    exe = shutil.which(cmd[0]) or cmd[0]
    line = subprocess.list2cmdline([exe] + list(cmd[1:]))
    pi = PI()
    ok = k32.CreateProcessW(None, ctypes.create_unicode_buffer(line), None, None, True,
                            0x10, None, None, ctypes.byref(si), ctypes.byref(pi))  # CREATE_NEW_CONSOLE
    err = ctypes.GetLastError()
    k32.CloseHandle(w); k32.CloseHandle(nul)
    if not ok:
        k32.CloseHandle(r)
        raise OSError(f"CreateProcess 실패 {err}")
    chunks = []

    def reader():
        buf = ctypes.create_string_buffer(65536); n = wt.DWORD()
        while k32.ReadFile(r, buf, 65536, ctypes.byref(n), None) and n.value:
            chunks.append(buf.raw[:n.value])

    t = threading.Thread(target=reader, daemon=True); t.start()
    if k32.WaitForSingleObject(pi.hProcess, int(timeout * 1000)) != 0:
        k32.TerminateProcess(pi.hProcess, 1)
    t.join(3)  # 남아 있는 하위 프로그램이 파이프를 쥐고 있어도 3초 뒤엔 넘어감
    k32.CloseHandle(pi.hProcess); k32.CloseHandle(pi.hThread)
    if not t.is_alive():
        k32.CloseHandle(r)
    return b"".join(chunks)


# ---------- Gemini (안티그래비티) ----------
def gemini():
    if not shutil.which("agy"):
        return {"error": "이 PC에 안티그래비티(agy)가 없습니다", "missing": True}
    try:
        out = run_hidden(["agy", "usage", "--json"], timeout=60)
        data = json.loads(out.decode("utf-8-sig"))
    except Exception as e:
        return {"error": f"agy usage 실패: {e}"}
    rows = []
    for g in data["command"]["data"]["groups"]:
        name = "Gemini" if g["name"].startswith("Gemini") else "안티그래비티 Claude·GPT (Opus 대행)"
        for b in g["buckets"]:
            rows.append({"group": name, "window": "주간" if b["window"] == "weekly" else "5시간",
                         "used": None if b.get("disabled") else round((1 - b["remaining_fraction"]) * 100, 1),
                         "reset": kst(b.get("reset_time")), "note": "주간 한도에 걸려 꺼짐" if b.get("disabled") else ""})
    return {"rows": rows}


# ---------- ChatGPT (codex) ----------
def codex():
    files = sorted(glob.glob(os.path.join(HOME, ".codex", "sessions", "**", "rollout-*.jsonl"), recursive=True),
                   key=os.path.getmtime)[-20:]
    best = None
    for f in files:
        try:
            for l in open(f, encoding="utf-8", errors="replace"):
                if '"rate_limits"' not in l:
                    continue
                try:
                    o = json.loads(l)
                except Exception:
                    continue
                rl = (o.get("payload") or {}).get("rate_limits")
                if rl and rl.get("primary") and (best is None or o["timestamp"] > best[0]):
                    best = (o["timestamp"], rl)
        except OSError:
            pass
    if not best:
        return {"error": "codex 기록 없음"}
    t, rl = best
    rows = []
    for key, label in (("primary", "주간"), ("secondary", "보조 창")):
        p = rl.get(key)
        if p:
            w = p.get("window_minutes")
            if w and w < 10080:
                label = f"{w // 60}시간"
            rows.append({"group": "ChatGPT (codex)", "window": label, "used": p.get("used_percent"),
                         "reset": kst(p.get("resets_at")), "note": ""})
    return {"rows": rows, "asof": kst(t), "plan": rl.get("plan_type")}


# ---------- Claude (로컬 기록의 토큰 수) ----------
_claude_cache = {}


def claude():
    since = dt.datetime.now(KST) - dt.timedelta(days=7)
    cut = since.timestamp()
    seen, days, models = set(), {}, {}
    for f in glob.glob(os.path.join(HOME, ".claude", "projects", "**", "*.jsonl"), recursive=True):
        try:
            mt = os.path.getmtime(f)
        except OSError:
            continue
        if mt < cut:
            continue
        c = _claude_cache.get(f)
        if not c or c[0] != mt:
            recs = []
            try:
                for l in open(f, encoding="utf-8", errors="replace"):
                    if '"usage"' not in l:
                        continue
                    try:
                        o = json.loads(l)
                    except Exception:
                        continue
                    m = o.get("message") or {}
                    u = m.get("usage")
                    if not u or not o.get("timestamp"):
                        continue
                    recs.append((m.get("id") or o.get("uuid"), o["timestamp"], m.get("model", "?"),
                                 u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0),
                                 u.get("cache_read_input_tokens", 0), u.get("output_tokens", 0)))
            except OSError:
                continue
            c = (mt, recs)
            _claude_cache[f] = c
        for mid, ts, model, inp, cr, out in c[1]:
            if mid in seen:
                continue
            seen.add(mid)
            t = kst(ts)
            if t < since or model.startswith("<"):
                continue
            day = t.strftime("%m-%d")
            days[day] = days.get(day, 0) + inp + out
            mm = models.setdefault(model, [0, 0, 0])
            mm[0] += inp; mm[1] += cr; mm[2] += out
    return {"days": dict(sorted(days.items())), "models": models}


# ---------- 화면 ----------
CSS = """
body{font-family:'Malgun Gothic',sans-serif;background:#f6f6f4;color:#222;margin:0;padding:24px;max-width:860px}
h1{font-size:20px;margin:0 0 4px}.sub{color:#777;font-size:13px;margin-bottom:20px}
.card{background:#fff;border-radius:10px;padding:16px 20px;margin-bottom:16px;box-shadow:0 1px 3px rgba(0,0,0,.08)}
.card h2{font-size:16px;margin:0 0 12px}.row{display:grid;grid-template-columns:150px 1fr 70px;gap:10px;align-items:center;margin:8px 0}
.bar{height:14px;background:#e8e8e4;border-radius:7px;overflow:hidden}.fill{height:100%;border-radius:7px}
.pct{text-align:right;font-weight:bold}.meta{color:#666;font-size:12px;margin:-4px 0 8px 160px}
.err{color:#b00}table{border-collapse:collapse;font-size:13px;width:100%}td,th{padding:4px 8px;text-align:right;border-bottom:1px solid #eee}
td:first-child,th:first-child{text-align:left}.note{color:#777;font-size:12px}
"""


def color(p):
    return "#3a9d5d" if p < 50 else "#e0a030" if p < 80 else "#d0453a"


def bar_rows(rows):
    h = []
    for r in rows:
        if r["used"] is None:
            h.append(f'<div class="row"><div>{r["window"]}</div><div class="note">{r["note"]}</div><div></div></div>')
            continue
        p = r["used"]
        h.append(f'<div class="row"><div>{r["window"]} 사용</div><div class="bar"><div class="fill" '
                 f'style="width:{min(p,100)}%;background:{color(p)}"></div></div><div class="pct">{p:g} %</div></div>')
        if r["reset"]:
            h.append(f'<div class="meta">리셋 {r["reset"]:%m-%d %H:%M} ({left(r["reset"])})</div>')
    return "".join(h)


def fmt(n):
    return f"{n/1e6:.1f}M" if n >= 1e6 else f"{n/1e3:.0f}K" if n >= 1e3 else str(n)


def page():
    g, c, cl = gemini(), codex(), claude()
    now = dt.datetime.now(KST)
    out = [f"<!DOCTYPE html><html lang='ko'><head><meta charset='utf-8'><meta http-equiv='refresh' content='60'>"
           f"<title>AI 사용량</title><style>{CSS}</style></head><body><h1>AI 사용량</h1>"
           f"<div class='sub'>{now:%Y-%m-%d %H:%M} 기준 · 1분마다 새로 고침</div>"]
    # Gemini
    out.append("<div class='card'><h2>Gemini (안티그래비티)</h2>")
    if "error" in g:
        out.append(f"<div class='err'>{html.escape(g['error'])}</div>")
    else:
        out.append(bar_rows([r for r in g["rows"] if r["group"] == "Gemini"]))
        out.append("<h2 style='margin-top:14px;font-size:14px'>안티그래비티 Claude·GPT (agy-auto의 Opus 대행 몫)</h2>")
        out.append(bar_rows([r for r in g["rows"] if r["group"] != "Gemini"]))
    out.append("</div>")
    # ChatGPT
    out.append("<div class='card'><h2>ChatGPT (codex)</h2>")
    if "error" in c:
        out.append(f"<div class='err'>{html.escape(c['error'])}</div>")
    else:
        out.append(bar_rows(c["rows"]))
        out.append(f"<div class='note'>마지막 codex 실행 {c['asof']:%m-%d %H:%M} 때 기록된 값 · 요금제 {html.escape(str(c['plan']))}</div>")
    out.append("</div>")
    # Claude
    out.append("<div class='card'><h2>Claude (Claude Code 로컬 기록, 최근 7일 토큰)</h2>")
    if cl["days"]:
        mx = max(cl["days"].values())
        for d, v in cl["days"].items():
            out.append(f'<div class="row"><div>{d}</div><div class="bar"><div class="fill" style="width:{v/mx*100:.0f}%;'
                       f'background:#6b7fd0"></div></div><div class="pct">{fmt(v)}</div></div>')
        out.append("<table style='margin-top:10px'><tr><th>모델</th><th>입력</th><th>캐시 읽기</th><th>출력</th></tr>")
        for m, (i, cr, o) in sorted(cl["models"].items(), key=lambda x: -x[1][2]):
            out.append(f"<tr><td>{html.escape(m)}</td><td>{fmt(i)}</td><td>{fmt(cr)}</td><td>{fmt(o)}</td></tr>")
        out.append("</table>")
    else:
        out.append("<div class='note'>최근 7일 기록 없음</div>")
    out.append("<div class='note' style='margin-top:8px'>요금제 한도 %는 로컬 파일에 없어 여기 못 보여 줍니다. "
               "Claude 앱 설정 → 사용량에서 보거나 Claude에게 물어보세요. 막대는 입력+출력 토큰(캐시 읽기 제외).</div></div>")
    out.append("</body></html>")
    return "".join(out)


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path not in ("/", "/index.html"):
            self.send_response(404); self.end_headers(); return
        try:
            body = page().encode("utf-8")
        except Exception as e:
            body = f"<pre>오류: {html.escape(repr(e))}</pre>".encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    import sys
    if "--once" in sys.argv:  # 시험용: 화면 HTML을 파일로 쓰고 끝낸다
        open(sys.argv[-1], "w", encoding="utf-8").write(page())
        sys.exit(0)
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    except OSError:  # 이미 켜져 있으면 브라우저만 연다
        webbrowser.open(f"http://127.0.0.1:{PORT}")
        sys.exit(0)
    threading.Timer(0.8, lambda: webbrowser.open(f"http://127.0.0.1:{PORT}")).start()
    srv.serve_forever()
