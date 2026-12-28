# -*- coding: utf-8 -*-
"""업데이트를 골라 설치하는 창.
목록은 UpdateList.ps1이 찾고(권한 필요 없음), 설치는 UpdateInstall.ps1이 관리자 권한으로 한다.
안정성이 확인된 것(기준은 UpdateRules.ps1)만 미리 체크한다. 고르지 않은 것은 설치하지 않고, 다시 시작도 하지 않는다."""
import ctypes
import json
import os
import subprocess
import threading
import time
import tkinter as tk

CODE = os.path.dirname(os.path.abspath(__file__))        # 프로그램 폴더
HERE = os.path.dirname(CODE)                             # 비서 폴더(설정·기록이 있는 곳)
WORK = os.path.join(HERE, "업데이트")
LIST = os.path.join(WORK, "목록.json")
LOG = os.path.join(WORK, "진행.jsonl")
FRESH = 10 * 60            # 방금 점검에서 찾은 목록이면 다시 찾지 않는다(초)
KINDS = {"Driver": "드라이버", "Windows": "Windows"}


def read_list():
    with open(LIST, encoding="utf-8-sig") as f:
        d = json.load(f)
    if d.get("error"):
        raise RuntimeError(d["error"])
    rows = d.get("updates") or []
    return [rows] if isinstance(rows, dict) else rows


def find_updates(fresh=False):
    """필요한 업데이트 목록. 1~3분 걸리므로 따로 도는 스레드에서 부른다."""
    try:
        if not fresh and time.time() - os.path.getmtime(LIST) < FRESH:
            return read_list()
    except (OSError, ValueError, RuntimeError):
        pass
    try:
        os.remove(LIST)
    except OSError:
        pass
    subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                    os.path.join(CODE, "UpdateList.ps1"), "-Out", LIST],
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   timeout=900, creationflags=0x08000000)
    if not os.path.isfile(LIST):
        raise RuntimeError("업데이트 목록을 만들지 못했습니다.")
    return read_list()


def run_elevated(args):
    """powershell을 관리자 권한으로, 창 없이 실행하고 끝날 때까지 기다린다. 권한 창에서 '아니요'를 누르면 False."""
    from ctypes import wintypes as wt

    class INFO(ctypes.Structure):
        _fields_ = [("cbSize", wt.DWORD), ("fMask", wt.ULONG), ("hwnd", wt.HWND), ("lpVerb", wt.LPCWSTR),
                    ("lpFile", wt.LPCWSTR), ("lpParameters", wt.LPCWSTR), ("lpDirectory", wt.LPCWSTR),
                    ("nShow", ctypes.c_int), ("hInstApp", wt.HINSTANCE), ("lpIDList", ctypes.c_void_p),
                    ("lpClass", wt.LPCWSTR), ("hkeyClass", wt.HKEY), ("dwHotKey", wt.DWORD),
                    ("hIcon", wt.HANDLE), ("hProcess", wt.HANDLE)]

    shell = ctypes.WinDLL("shell32", use_last_error=True)
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
    k32.CloseHandle.argtypes = [wt.HANDLE]
    info = INFO(cbSize=ctypes.sizeof(INFO), fMask=0x40, lpVerb="runas", lpFile="powershell.exe",      # 0x40: 프로세스 핸들 받기
                lpParameters=subprocess.list2cmdline(args), lpDirectory=HERE, nShow=0)
    if not shell.ShellExecuteExW(ctypes.byref(info)):
        if ctypes.get_last_error() == 1223:                 # 사용자가 취소함
            return False
        raise ctypes.WinError(ctypes.get_last_error())
    if info.hProcess:
        k32.WaitForSingleObject(info.hProcess, 0xFFFFFFFF)
        k32.CloseHandle(info.hProcess)
    return True


def size_text(n):
    return "" if not n else f"{n / 1024 ** 3:.1f} GB" if n >= 1024 ** 3 else f"{max(1, round(n / 1024 ** 2))} MB"


class UpdateWindow:
    current = None          # 창은 하나만 띄운다

    @classmethod
    def open(cls, pet, th, rows=None, kind="All"):
        """rows가 있으면 바로 보여 주고, 없으면 찾는 동안 기다리는 화면을 띄운다. th: 색과 글꼴."""
        w = cls.current
        if w is not None and w.win.winfo_exists():
            if not w.busy:
                w.kind = kind
                w.show(rows) if rows is not None else w.search()
            w.front()
            return w
        cls.current = cls(pet, th, rows, kind)
        return cls.current

    def __init__(self, pet, th, rows, kind):
        self.th, self.ui, self.kind = th, pet.ui, kind
        self.busy = False           # 설치하는 중
        self.token = 0              # 늦게 온 검색 결과를 버리는 번호
        self.box = []               # 다른 스레드가 넘긴 할 일
        self.rows, self.on, self.marks, self.states = [], {}, {}, {}
        s = self.ui
        self.win = w = tk.Toplevel(pet.root)
        w.title("업데이트 고르기")
        w.configure(bg=th["PANEL"])
        W, H = int(660 * s), int(600 * s)
        x, y = (w.winfo_screenwidth() - W) // 2, max(0, (w.winfo_screenheight() - H) // 2 - int(30 * s))
        w.geometry(f"{W}x{H}+{x}+{y}")
        w.minsize(int(480 * s), int(360 * s))
        pad = int(20 * s)
        self.head = tk.Label(w, bg=th["PANEL"], fg=th["INK"], font=th["title"], anchor="w")
        self.head.pack(fill="x", padx=pad, pady=(pad, 0))
        self.sub = tk.Label(w, bg=th["PANEL"], fg=th["SUB"], font=th["small"], anchor="w", justify="left")
        self.sub.pack(fill="x", padx=pad, pady=(int(4 * s), int(10 * s)))
        self.foot = tk.Frame(w, bg=th["PANEL"])
        self.foot.pack(side="bottom", fill="x", padx=pad, pady=(int(12 * s), pad))
        mid = tk.Frame(w, bg=th["PANEL"])
        mid.pack(fill="both", expand=True, padx=(pad, int(8 * s)))
        self.canvas = c = tk.Canvas(mid, bg=th["PANEL"], highlightthickness=0, bd=0)
        bar = tk.Scrollbar(mid, command=c.yview)
        c.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        c.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(c, bg=th["PANEL"])
        item = c.create_window(0, 0, window=self.body, anchor="nw")
        self.wraps = []

        def resize(e):
            c.itemconfigure(item, width=e.width)
            for lab in self.wraps:
                if lab.winfo_exists():
                    lab.configure(wraplength=max(120, e.width - int(150 * s)))

        c.bind("<Configure>", resize)
        self.body.bind("<Configure>", lambda e: c.configure(scrollregion=c.bbox("all")))
        w.bind("<MouseWheel>", self.wheel)
        w.bind("<Escape>", lambda e: self.close())
        w.protocol("WM_DELETE_WINDOW", self.close)
        self.show(rows) if rows is not None else self.search()
        self.front()
        self.poll()

    # ---------------------------------------------------------------- 창
    def wheel(self, e):
        if self.body.winfo_height() > self.canvas.winfo_height():
            self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units")

    def front(self):
        self.win.deiconify()
        self.win.lift()
        self.win.focus_force()

    def close(self):
        """설치하는 중에 닫아도 설치는 뒤에서 끝까지 이어진다."""
        self.token += 1
        UpdateWindow.current = None if not self.busy else self
        if self.busy:
            self.win.iconify()
        else:
            self.win.destroy()

    def poll(self):
        if not self.win.winfo_exists():
            return
        while self.box:
            fn, *a = self.box.pop(0)
            fn(*a)
        if self.win.winfo_exists():
            self.win.after(150, self.poll)

    def clear(self):
        for f in (self.body, self.foot):
            for c in f.winfo_children():
                c.destroy()
        self.wraps.clear()
        self.canvas.yview_moveto(0)

    def button(self, text, cmd, accent=False, side="right"):
        th, s = self.th, self.ui
        bg, hov, fg = (th["ACCENT"], th["ACCENT_H"], th["ON_ACCENT"]) if accent else (th["BTN"], th["BTN_H"], th["INK"])
        b = tk.Button(self.foot, text=text, command=cmd, bg=bg, fg=fg, activebackground=hov, activeforeground=fg,
                      disabledforeground=th["SUB"], relief="flat", bd=0, font=th["bold"] if accent else th["font"],
                      padx=int(14 * s), pady=int(6 * s), cursor="hand2")
        b.pack(side=side, padx=(int(8 * s), 0) if side == "right" else (0, int(8 * s)))
        return b

    # ---------------------------------------------------------------- 찾기
    def search(self, fresh=False):
        self.clear()
        self.token += 1
        token = self.token
        self.head.configure(text="업데이트를 찾고 있습니다…")
        self.sub.configure(text="1~3분 걸립니다. 아직 아무것도 설치하지 않습니다.")
        self.button("닫기", self.close)

        def work():
            try:
                got, err = find_updates(fresh), None
            except Exception as e:
                got, err = None, e
            self.box.append((self.found, token, got, err))

        threading.Thread(target=work, daemon=True).start()

    def found(self, token, rows, err):
        if token != self.token:
            return
        if err is not None:
            self.fail(f"업데이트를 찾지 못했습니다.\n{err}")
        else:
            self.show(rows)

    def fail(self, text):
        self.head.configure(text="잠시 뒤 다시 해 주세요")
        self.sub.configure(text=text)
        for c in self.foot.winfo_children():
            c.destroy()
        self.button("닫기", self.close)
        self.button("다시 찾기", lambda: self.search(True), True)

    # ---------------------------------------------------------------- 고르기
    def show(self, rows):
        self.clear()
        self.token += 1
        self.rows = [r for r in rows if self.kind == "All" or r["kind"] == self.kind]
        self.on = {r["id"]: not r["reason"] for r in self.rows}
        self.marks, self.states = {}, {}
        safe = [r for r in self.rows if not r["reason"]]
        rest = [r for r in self.rows if r["reason"]]
        name = "업데이트" if self.kind == "All" else KINDS[self.kind] + " 업데이트"
        if not self.rows:
            self.head.configure(text=f"새로 설치할 {name}가 없습니다")
            self.sub.configure(text="그래픽 드라이버나 BIOS는 제조사 프로그램에 더 새 버전이 있을 수 있습니다." if self.kind != "Windows" else "")
            self.button("닫기", self.close, True)
            self.button("다시 찾기", lambda: self.search(True))
            return
        self.head.configure(text=f"설치할 {name}를 골라 주세요")
        self.sub.configure(text="안정성이 확인된 것만 미리 체크해 두었습니다. 체크한 것만 설치하고, PC를 다시 시작하지 않습니다.")
        if safe:
            self.group(f"안정성이 확인된 것 {len(safe)}개", safe)
        if rest:
            self.group(f"아직 권하지 않는 것 {len(rest)}개", rest)
        self.go = self.button("", self.install, True)
        self.button("닫기", self.close)
        if safe:
            self.button("안정된 것만", lambda: self.select(lambda r: not r["reason"]), side="left")
        self.button("모두 해제", lambda: self.select(lambda r: False), side="left")
        self.count()

    def group(self, title, rows):
        th, s = self.th, self.ui
        tk.Label(self.body, text=title, bg=th["PANEL"], fg=th["ACCENT"], font=th["bold"], anchor="w").pack(
            fill="x", pady=(int(10 * s), int(4 * s)))
        for r in rows:
            f = tk.Frame(self.body, bg=th["PANEL"], cursor="hand2", takefocus=1, highlightthickness=1,
                         highlightbackground=th["PANEL"], highlightcolor=th["ACCENT"])
            f.pack(fill="x", pady=int(2 * s))
            z = int(18 * s)
            m = tk.Canvas(f, width=z, height=z, bg=th["PANEL"], highlightthickness=0, bd=0)
            m.pack(side="left", anchor="n", padx=(int(4 * s), int(10 * s)), pady=int(6 * s))
            st = tk.Label(f, bg=th["PANEL"], fg=th["SUB"], font=th["small"])
            st.pack(side="right", anchor="n", padx=(int(8 * s), int(6 * s)), pady=int(6 * s))
            t = tk.Frame(f, bg=th["PANEL"])
            t.pack(side="left", fill="x", expand=True, pady=int(4 * s))
            a = tk.Label(t, text=r["title"], bg=th["PANEL"], fg=th["INK"], font=th["font"], justify="left", anchor="w",
                         wraplength=int(480 * s))
            a.pack(fill="x")
            self.wraps.append(a)
            info = " · ".join(x for x in (KINDS.get(r["kind"], ""), r.get("date") and r["date"] + " 배포", size_text(r.get("size"))) if x)
            g = tk.Frame(t, bg=th["PANEL"])
            g.pack(fill="x")
            subs = [tk.Label(g, text=info, bg=th["PANEL"], fg=th["SUB"], font=th["small"])]
            if r["reason"]:
                subs.append(tk.Label(g, text=r["reason"], bg=th["PANEL"], fg=th["MID"], font=th["small"]))
            for i, lab in enumerate(subs):
                lab.pack(side="left", padx=(0, int(10 * s)))
            for x in [f, m, st, t, a, g] + subs:
                x.bind("<Button-1>", lambda e, i=r["id"]: self.toggle(i))
            f.bind("<space>", lambda e, i=r["id"]: self.toggle(i))
            self.marks[r["id"]], self.states[r["id"]] = m, st
            self.draw(r["id"])

    def draw(self, i):
        m, th = self.marks[i], self.th
        z = int(18 * self.ui)
        m.delete("all")
        on = self.on[i]
        m.create_rectangle(1, 1, z - 2, z - 2, fill=th["ACCENT"] if on else th["FIELD"], outline=th["ACCENT"] if on else th["SUB"])
        if on:
            m.create_line(z * .24, z * .5, z * .43, z * .69, z * .76, z * .29, fill=th["ON_ACCENT"], width=max(2, round(2 * self.ui)))

    def toggle(self, i):
        if not self.busy:
            self.on[i] = not self.on[i]
            self.draw(i)
            self.count()

    def select(self, want):
        for r in self.rows:
            self.on[r["id"]] = want(r)
            self.draw(r["id"])
        self.count()

    def count(self):
        n = sum(self.on.values())
        self.go.configure(text=f"{n}개 설치" if n else "설치할 것을 골라 주세요", state="normal" if n else "disabled")

    # ---------------------------------------------------------------- 설치
    def install(self, restore=True):
        ids = [r["id"] for r in self.rows if self.on[r["id"]]]
        if not ids or self.busy:
            return
        self.busy = True
        self.ended = False
        for c in self.foot.winfo_children():
            c.destroy()
        self.button("작게 두기", self.close)
        for i in ids:
            self.state(i, "기다리는 중")
        self.head.configure(text="관리자 권한 창에서 '예'를 눌러 주세요")
        self.sub.configure(text="Windows PowerShell이라는 이름으로 뜹니다.")
        os.makedirs(WORK, exist_ok=True)
        open(LOG, "w").close()
        args = ["-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File",
                os.path.join(CODE, "UpdateInstall.ps1"), "-Ids", ",".join(ids), "-Log", LOG]
        if not restore:
            args.append("-NoRestore")

        def work():
            try:
                ok, err = run_elevated(args), None
            except Exception as e:
                ok, err = False, e
            self.box.append((self.exited, ok, err))

        threading.Thread(target=work, daemon=True).start()
        self.read_at = 0
        self.follow()

    def follow(self):
        if self.busy and self.win.winfo_exists():
            self.read()
            self.win.after(400, self.follow)

    def read(self):
        """진행 파일에 새로 적힌 줄을 읽는다. 아직 다 안 적힌 줄은 다음에 읽는다."""
        try:
            with open(LOG, "rb") as f:
                f.seek(self.read_at)
                data = f.read()
        except OSError:
            return
        data = data[:data.rfind(b"\n") + 1]
        self.read_at += len(data)
        for line in data.decode("utf-8", "replace").splitlines():
            try:
                self.event(json.loads(line))
            except ValueError:
                pass

    def state(self, i, text, color="SUB"):
        if i in self.states:
            self.states[i].configure(text=text, fg=self.th[color])

    def event(self, d):
        st, i = d.get("state"), d.get("id")
        if st == "restore":
            self.head.configure(text="되돌릴 수 있게 복원 지점을 만들고 있습니다…")
            self.sub.configure(text="작게 두셔도 설치는 계속됩니다. 끝날 때까지 PC를 끄지 말아 주세요.")
        elif st == "search":
            self.head.configure(text="설치하고 있습니다…")
            self.sub.configure(text="작게 두셔도 설치는 계속됩니다. 끝날 때까지 PC를 끄지 말아 주세요.")
        elif st == "download":
            self.state(i, "내려받는 중", "ACCENT")
        elif st == "install":
            self.state(i, "설치하는 중", "ACCENT")
        elif st == "ok":
            self.state(i, "설치했습니다", "GOOD")
        elif st == "fail":
            self.state(i, "실패", "BAD")
            self.errors = getattr(self, "errors", []) + [d.get("msg", "")]
        elif st == "norestore":
            self.finish("복원 지점을 만들지 못했습니다",
                        "아직 아무것도 설치하지 않았습니다. 복원 지점 없이 설치하면 문제가 생겼을 때 되돌리기 어렵습니다.\n" + d.get("msg", ""),
                        ("복원 지점 없이 설치", lambda: self.install(False)))
        elif st == "error":
            self.finish("설치하지 못했습니다", d.get("msg", ""), ("다시 하기", self.install))
        elif st == "done":
            n, total = d.get("ok", 0), d.get("total", 0)
            why = "\n".join(dict.fromkeys(getattr(self, "errors", [])))
            self.finish(f"{total}개 가운데 {n}개를 설치했습니다" if n < total else f"{n}개를 모두 설치했습니다",
                        "\n".join(x for x in ("마무리하려면 편하실 때 PC를 다시 시작해 주세요." if d.get("reboot") else "", why) if x))
            try:
                os.remove(LIST)         # 설치한 것이 다음 목록에 또 나오지 않게
            except OSError:
                pass

    def exited(self, ok, err):
        self.read()
        if self.ended:
            return
        if err is not None:
            self.finish("설치를 시작하지 못했습니다", str(err), ("다시 하기", self.install))
        elif not ok:
            self.finish("설치하지 않았습니다", "관리자 권한 창에서 '예'를 누르셔야 설치할 수 있습니다.", ("다시 하기", self.install))
        else:
            self.finish("설치가 중간에 끝났습니다", "끝까지 진행됐는지 확인하지 못했습니다. 다시 찾아 확인해 주세요.",
                        ("다시 찾기", lambda: self.search(True)))

    def finish(self, head, sub, action=None):
        self.busy, self.ended, self.errors = False, True, []
        self.head.configure(text=head)
        self.sub.configure(text=sub, wraplength=int(600 * self.ui))
        for lab in self.states.values():
            if lab.cget("text") == "기다리는 중":
                lab.configure(text="")
        for c in self.foot.winfo_children():
            c.destroy()
        if action:
            self.button(action[0], action[1], True)
        self.button("닫기", self.close, not action)
        self.win.deiconify()
