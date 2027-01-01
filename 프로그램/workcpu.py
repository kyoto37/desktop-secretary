# -*- coding: utf-8 -*-
"""작업 CPU 자동 조절: 아스프릿 작업(Blender·Python)이 쓰는 코어 수를 사람이 PC를 쓰는지에 맞춰 바꾼다.
작업 폴더 경로가 명령줄에 있는 작업과 그 자식만 고른다. 창을 띄운 Blender와 헷갈리는 것은 건드리지 않는다.
우선순위와 코어만 바꾸고, 끄거나 멈추지 않는다. 그만둘 때 원래대로 돌려놓는다.
비서가 갑자기 꺼져도 되돌릴 수 있게, 바꾸기 전에 원래 값을 기록 폴더의 작업CPU.json에 먼저 적는다."""
import base64
import ctypes
import ctypes.wintypes as wt
import datetime as dt
import json
import os
import re
import struct
import threading
import time

FOLDER = r"D:\SynologyDrive\아스프릿"
ACTIVE_SECS = 300            # 이 안에 입력이 있었으면 '사용 중'
MEASURE_SECS = 5             # CPU 사용량을 재는 간격
STABLE_SECS = 30             # 코어를 늘리기 전에 이만큼 그대로인지 본다
BUSY = 0.85                  # 전체 CPU가 이보다 높으면 더 줄인다
MANUAL_SECS = 3600           # '지금은 최대로/최소로'가 이어지는 시간
NORMAL, LOW, AWAY = 6 / 12, 3 / 12, 11 / 12          # 12코어 기준 비율
RUNNERS = {"python.exe", "pythonw.exe", "py.exe", "pyw.exe", "powershell.exe", "pwsh.exe", "cmd.exe", "bash.exe", "sh.exe"}
IDLE_PRI, BELOW_PRI, NORMAL_PRI = 0x40, 0x4000, 0x20


def cores(share, n):
    """비율을 코어 수로. 적어도 1개, 코어가 둘 이상이면 하나는 늘 남긴다."""
    return max(1, min(int(n * share + 0.5), max(1, n - 1)))


def top_mask(system, k):
    """쓸 수 있는 코어 가운데 번호가 높은 쪽 k개. 모든 작업이 같은 코어를 나눠 쓰므로 합쳐서 k개를 넘지 않는다."""
    bits = [i for i in range(64) if system >> i & 1]
    return sum(1 << i for i in bits[-k:])


# ---------------------------------------------------------------- 몇 개를 쓸지 정하기
class Policy:
    """입력이 없던 시간과 CPU 사용량으로 코어 수를 정한다. 줄일 때는 바로, 늘릴 때는 안정된 뒤에."""

    def __init__(self, n):
        self.n = n
        self.normal, self.low, self.away = (cores(s, n) for s in (NORMAL, LOW, AWAY))
        self.level = self.normal
        self.state = "사용 중"
        self.manual, self.until = None, 0.0
        self.rising = None               # (늘리려는 코어 수, 그렇게 된 때)

    def set_manual(self, which, now):
        self.manual, self.until = which, now + MANUAL_SECS
        self.rising = None

    def step(self, now, idle, total, job):
        """total, job: 전체와 작업이 쓰는 CPU(0~1)."""
        self.state = "사용 중" if idle < ACTIVE_SECS else "자리 비움"
        if self.manual and now >= self.until:
            self.manual = None
        if self.manual:
            self.level = self.away if self.manual == "max" else self.low
            return self.level
        if self.state == "자리 비움":
            want = self.away
        else:
            # 작업이 보통 몫(normal)을 다 써도 85%를 안 넘는지를, 다른 프로그램이 쓰는 양으로 가린다.
            # 작업 혼자 CPU를 채운 때(자리 비움에서 막 돌아온 때)에는 줄이지 않는다.
            crowded = max(0.0, total - job) > BUSY - self.normal / self.n
            if self.level <= self.low:
                want = self.low if crowded else self.normal
            else:
                want = self.low if crowded and total > BUSY else self.normal
        if want <= self.level:
            self.level, self.rising = want, None
        elif self.rising is None or self.rising[0] != want:
            self.rising = (want, now)
        elif now - self.rising[1] >= STABLE_SECS:
            self.level, self.rising = want, None
        return self.level


# ---------------------------------------------------------------- 어느 프로그램이 작업인지
def has_folder(cmd, folder=FOLDER):
    """명령줄에 작업 폴더(또는 그 안)가 있는지. '아스프릿2' 같은 다른 폴더는 아니다."""
    c, f = cmd.replace("/", "\\").lower(), folder.replace("/", "\\").rstrip("\\").lower()
    c = re.sub(r"\\\\+", r"\\", c)
    f = "(?:" + re.escape(f) + "|" + re.escape("\\" + f.replace(":", "", 1)) + ")"      # Git Bash는 /d/… 로 적는다
    return re.search(f + r"(?![^\\\"'\s;,|&)>])", c) is not None


def decoded(cmd):
    """PowerShell의 -EncodedCommand 안에 든 글도 함께 본다."""
    m = re.search(r"\s-e(?:c|nc\w*)?\s+\"?([A-Za-z0-9+/=]{16,})", cmd, re.I)
    if not m:
        return cmd
    try:
        return cmd + " " + base64.b64decode(m.group(1)).decode("utf-16-le", "ignore")
    except ValueError:
        return cmd


def windowed_blender(name, cmd):
    """창을 띄운 Blender인지. 명령줄을 못 읽었으면 그렇다고 본다(건드리지 않는 쪽)."""
    if not name.startswith("blender"):
        return False
    own = re.split(r"\s--(?=\s|$)", cmd or "")[0]
    return not re.search(r"\s(-b|--background)(?=\s|$)", own)


def is_root(name, cmd, folder=FOLDER):
    """그 자체로 작업인지: 작업 폴더가 명령줄에 있는 Python·PowerShell·명령 창, 창 없는 Blender."""
    if not cmd:
        return False
    if name == "blender.exe":
        return not windowed_blender(name, cmd) and has_folder(cmd, folder)
    if name not in RUNNERS:
        return False
    if re.search(r"\s-noe\w*", cmd, re.I) or (name == "cmd.exe" and re.search(r"\s/k", cmd, re.I)):
        return False                     # 직접 열어 둔 명령 창
    return has_folder(decoded(cmd) if name in ("powershell.exe", "pwsh.exe") else cmd, folder)


# ---------------------------------------------------------------- Windows 도구
class Windows:
    def __init__(self):
        self.k = k = ctypes.WinDLL("kernel32", use_last_error=True)
        self.nt = nt = ctypes.WinDLL("ntdll")
        k.OpenProcess.argtypes, k.OpenProcess.restype = [wt.DWORD, wt.BOOL, wt.DWORD], wt.HANDLE
        k.CloseHandle.argtypes = [wt.HANDLE]
        k.GetPriorityClass.argtypes, k.GetPriorityClass.restype = [wt.HANDLE], wt.DWORD
        k.SetPriorityClass.argtypes = [wt.HANDLE, wt.DWORD]
        k.GetProcessAffinityMask.argtypes = [wt.HANDLE, ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(ctypes.c_size_t)]
        k.SetProcessAffinityMask.argtypes = [wt.HANDLE, ctypes.c_size_t]
        k.GetCurrentProcess.restype = wt.HANDLE
        k.GetProcessTimes.argtypes = [wt.HANDLE] + [ctypes.POINTER(ctypes.c_uint64)] * 4
        k.GetSystemTimes.argtypes = [ctypes.POINTER(ctypes.c_uint64)] * 3
        nt.NtQuerySystemInformation.argtypes = [ctypes.c_int, ctypes.c_void_p, wt.ULONG, ctypes.POINTER(wt.ULONG)]
        nt.NtQueryInformationProcess.argtypes = [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.ULONG, ctypes.POINTER(wt.ULONG)]
        self.size = 1 << 20
        a, s = ctypes.c_size_t(), ctypes.c_size_t()
        k.GetProcessAffinityMask(k.GetCurrentProcess(), ctypes.byref(a), ctypes.byref(s))
        self.system = s.value

    def processes(self):
        """{pid: (켜진 시각, 부모 pid, 이름, 쓴 CPU 시간)}"""
        need = wt.ULONG()
        while True:
            buf = ctypes.create_string_buffer(self.size)
            r = self.nt.NtQuerySystemInformation(5, buf, self.size, ctypes.byref(need)) & 0xFFFFFFFF
            if r != 0xC0000004:
                break
            self.size = need.value + (1 << 18)
        if r:
            raise OSError(f"프로세스 목록을 읽지 못했습니다({r:08x})")
        raw, base, at, out = buf.raw, ctypes.addressof(buf), 0, {}
        while True:
            step, = struct.unpack_from("<I", raw, at)
            born, user, kernel = struct.unpack_from("<qqq", raw, at + 0x20)
            length, = struct.unpack_from("<H", raw, at + 0x38)
            ptr, = struct.unpack_from("<Q", raw, at + 0x40)
            pid, parent = struct.unpack_from("<QQ", raw, at + 0x50)
            name = raw[ptr - base:ptr - base + length].decode("utf-16-le", "replace").lower() if ptr else ""
            out[pid] = (born, parent, name, user + kernel)
            if not step:
                return out
            at += step

    def open(self, key, access=0x1000):
        """그 프로세스가 맞는지(번호가 다른 것에 다시 쓰이지 않았는지) 켜진 시각으로 확인하고 연다."""
        h = self.k.OpenProcess(access, False, key[0])
        if not h:
            return None
        t = [ctypes.c_uint64() for _ in range(4)]
        if self.k.GetProcessTimes(h, *(ctypes.byref(x) for x in t)) and t[0].value == key[1]:
            return h
        self.k.CloseHandle(h)
        return None

    def command(self, key):
        h = self.open(key)
        if not h:
            return ""
        try:
            need = wt.ULONG()
            self.nt.NtQueryInformationProcess(h, 60, None, 0, ctypes.byref(need))
            if not need.value:
                return ""
            buf = ctypes.create_string_buffer(need.value)
            if self.nt.NtQueryInformationProcess(h, 60, buf, need, ctypes.byref(need)):
                return ""
            n, = struct.unpack_from("<H", buf.raw, 0)
            return buf.raw[16:16 + n].decode("utf-16-le", "replace")
        finally:
            self.k.CloseHandle(h)

    def get(self, key):
        """(코어, 우선순위). 못 읽으면 None."""
        h = self.open(key)
        if not h:
            return None
        try:
            a, s = ctypes.c_size_t(), ctypes.c_size_t()
            pri = self.k.GetPriorityClass(h)
            if not self.k.GetProcessAffinityMask(h, ctypes.byref(a), ctypes.byref(s)) or not a.value or not pri:
                return None
            return a.value, pri
        finally:
            self.k.CloseHandle(h)

    def set(self, key, mask, pri):
        h = self.open(key, 0x1200)       # 정보 읽기 + 설정 바꾸기만
        if not h:
            return False
        try:
            return bool(self.k.SetProcessAffinityMask(h, mask)) & bool(self.k.SetPriorityClass(h, pri))
        finally:
            self.k.CloseHandle(h)

    def busy(self):
        """(놀고 있던 시간, 전체 시간) 누적."""
        i, k, u = (ctypes.c_uint64() for _ in range(3))
        self.k.GetSystemTimes(ctypes.byref(i), ctypes.byref(k), ctypes.byref(u))
        return i.value, k.value + u.value


# ---------------------------------------------------------------- 작업 찾아서 묶기
class Jobs:
    def __init__(self, win, record, folder=FOLDER):
        self.win, self.record, self.folder = win, record, folder
        self.members = {}                # (pid, 켜진 시각): (원래 코어, 원래 우선순위)
        self.freed = {}                  # 작업이 띄웠지만 건드리지 않을 것(창을 띄운 Blender와 그 자식)
        self.gone = {}                   # 방금 끝난 것: (pid, 켜진 시각): (원래 값, 끝난 것을 본 때, 작업인지)
        self.seen = set()                # 이미 가려 본 것
        self.masks = set()               # 우리가 쓴 적 있는 코어 묶음
        self.denied = set()
        self.saved = set()               # 원래 값을 파일에 적어 둔 것
        self.cpu = {}
        self.load()

    def load(self):
        try:
            with open(self.record, encoding="utf-8") as f:
                d = json.load(f)
            self.masks = {int(x) for x in d["masks"]}
            self.members = {(int(p), int(t)): (int(a), int(c)) for p, t, a, c in d["items"]}
        except (OSError, ValueError, KeyError, TypeError):
            return

    def save(self):
        with open(self.record + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"masks": sorted(self.masks), "items": [[*k, *v] for k, v in self.members.items()]}, f)
        os.replace(self.record + ".tmp", self.record)
        self.saved = set(self.members)

    def original(self, key, parent):
        """바꾸기 전 값. 묶인 부모에게서 물려받은 값이면 부모의 원래 값으로 본다."""
        now = self.win.get(key)
        if now is None:
            return None
        aff, pri = now
        if parent and aff in self.masks:
            aff = parent[0]
            if pri == BELOW_PRI:
                pri = parent[1] if parent[1] in (IDLE_PRI, BELOW_PRI) else NORMAL_PRI
        return aff, pri

    def scan(self, now):
        """새로 뜬 것과 끝난 것을 가려 작업 목록을 맞춘다. 작업이 쓴 CPU 시간(이번에 늘어난 만큼)을 돌려준다."""
        procs = self.win.processes()
        keys = {pid: (pid, v[0]) for pid, v in procs.items()}
        live = set(keys.values())
        for group, is_job in ((self.members, True), (self.freed, False)):
            for k in [k for k in group if k not in live]:
                self.gone[k] = (group.pop(k), now, is_job)
        self.gone = {k: v for k, v in self.gone.items() if now - v[1] < 60}
        self.denied &= live
        me = os.getpid()
        for key in sorted(live - self.seen, key=lambda k: k[1]):
            pid, born = key
            _, ppid, name, _ = procs[pid]
            if pid in (0, 4, me) or key in self.members:
                continue
            pk = keys.get(ppid)
            pk = pk if pk and pk[1] <= born else None
            if pk is None:               # 부모가 벌써 끝났으면 방금 끝난 것 가운데서 찾는다
                pk = max((k for k in self.gone if k[0] == ppid and k[1] <= born), key=lambda k: k[1], default=None)
            orig, child, loose = None, False, False
            if pk in self.members:
                orig, child = self.members[pk], True
            elif pk in self.freed:
                orig, loose = self.freed[pk], True
            elif pk in self.gone:
                orig, _, child = self.gone[pk]
                loose = not child
            elif pk is None and self.masks:
                # 중간 부모가 한순간에 떴다 사라진 경우: 우리가 정한 코어 묶음을 물려받았으면 작업의 자손이다
                v = self.win.get(key)
                if v and v[0] in self.masks and v[1] == BELOW_PRI:
                    orig, child = (self.win.system, NORMAL_PRI), True
            cmd = self.win.command(key) if name in RUNNERS or name.startswith("blender") else ""
            if (child or loose) and (loose or windowed_blender(name, cmd)):
                v, o = self.win.get(key), self.original(key, orig)
                if v and o and v != o:
                    self.win.set(key, *o)
                self.freed[key] = o or orig
            elif child or is_root(name, cmd, self.folder):
                o = self.original(key, orig)
                if o:
                    self.members[key] = o
                else:
                    self.denied.add(key)
        self.seen = live
        used, cpu = 0, {}
        for k in self.members:
            cpu[k] = procs[k[0]][3]
            used += cpu[k] - self.cpu.get(k, cpu[k] if k[1] < self.cpu.get("at", float("inf")) else 0)
        self.cpu = cpu
        self.cpu["at"] = max((k[1] for k in live), default=0)
        return used

    def apply(self, k):
        """작업 모두를 같은 k개 코어와 '보통 미만' 우선순위로 맞춘다. 이미 맞으면 그대로 둔다."""
        mask = top_mask(self.win.system, k)
        todo = []
        for key, (_, pri) in self.members.items():      # 스스로 코어를 좁혀 둔 작업도 같은 묶음으로 맞춘다(되돌릴 때는 그 값으로)
            want = (mask, pri if pri == IDLE_PRI else BELOW_PRI)
            have = self.win.get(key)
            if have and have != want:
                todo.append((key, want))
        if todo and mask != self.win.system:
            self.masks.add(mask)
        if todo or self.members.keys() - self.saved:      # 묶인 채로 태어나 바꿀 것이 없는 자식도 적어 둔다
            self.save()                  # 바꾸기 전에 원래 값부터 적는다
        for key, want in todo:
            ok = self.win.set(key, *want)
            (self.denied.discard if ok else self.denied.add)(key)

    def restore(self):
        """모두 원래대로. 되돌리는 사이에 뜬 자식까지 챙기려고 한 번 더 훑는다."""
        for _ in range(3):
            self.scan(time.monotonic())
            left = [(k, v) for k, v in self.members.items() if self.win.get(k) not in (None, v)]
            if not left:
                break
            for key, v in left:
                self.win.set(key, *v)
        still = {k: v for k, v in self.members.items() if self.win.get(k) not in (None, v)}
        self.members = still
        if still:
            self.save()                  # 못 되돌린 것은 적어 두고 다음에 켤 때 다시 한다
        else:
            try:
                os.remove(self.record)
            except OSError:
                pass


# ---------------------------------------------------------------- 비서 뒤에서 도는 부분
class Governor:
    def __init__(self, folder_of_logs, idle, folder=FOLDER, win=None):
        self.record = os.path.join(folder_of_logs, "작업CPU.json")
        self.log = os.path.join(folder_of_logs, "작업CPU기록.txt")
        self.idle, self.folder = idle, folder
        self.win = win or Windows()
        self.policy = Policy(bin(self.win.system).count("1"))
        self.thread = None
        self.wake, self.halt = threading.Event(), threading.Event()
        self.status = {}

    @property
    def on(self):
        return self.thread is not None

    def recover(self):
        """지난번에 되돌리지 못하고 꺼졌으면 되돌린다(기능을 꺼 둔 채로 켤 때)."""
        if os.path.exists(self.record) and not self.on:
            try:
                Jobs(self.win, self.record, self.folder).restore()
            except Exception as e:
                self.note(f"되돌리기 실패: {e!r}")

    def start(self):
        if self.on:
            return
        self.policy = Policy(self.policy.n)
        self.halt.clear()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def stop(self, wait=5):
        """조절을 그만두고 원래대로 돌려놓는다. 다 되면 True."""
        t, self.thread = self.thread, None
        if t is None:
            return True
        self.halt.set()
        self.wake.set()
        t.join(wait)
        self.status = {}
        return not t.is_alive()

    def manual(self, which):
        """which: 'max', 'min', None(자동으로)."""
        self.policy.set_manual(which, time.monotonic())
        self.wake.set()

    def note(self, s):
        try:
            with open(self.log, "a", encoding="utf-8") as f:
                f.write(f"{dt.datetime.now():%m-%d %H:%M:%S} {s}\n")
            if os.path.getsize(self.log) > 64 * 1024:
                with open(self.log, encoding="utf-8") as f:
                    lines = f.readlines()[-300:]
                with open(self.log, "w", encoding="utf-8") as f:
                    f.writelines(lines)
        except OSError:
            pass

    def run(self):
        jobs = Jobs(self.win, self.record, self.folder)
        halt = self.halt
        last, used, total, job = self.win.busy(), 0, 0.0, 0.0
        measured, shown, failed, known = time.monotonic(), None, None, False
        while not halt.is_set():
            try:
                now = time.monotonic()
                used += jobs.scan(now)
                if now - measured >= MEASURE_SECS:
                    cur = self.win.busy()
                    span = max(1, cur[1] - last[1])
                    total, job = 1 - (cur[0] - last[0]) / span, min(1.0, used / span)
                    last, used, measured, known = cur, 0, now, True
                k = self.policy.step(now, self.idle(), total, job)
                jobs.apply(k)
                p = self.policy
                self.status = {"state": p.state, "cores": k, "n": p.n, "jobs": len(jobs.members), "total": total if known else None, "job": job,
                               "manual": p.manual, "left": max(0, p.until - now) if p.manual else 0, "denied": len(jobs.denied)}
                what = (p.state, p.manual, k, bool(jobs.members))
                if what != shown:
                    shown = what
                    hand = {"max": ", 직접 최대로", "min": ", 직접 최소로"}.get(p.manual, "")
                    self.note(f"{p.state}{hand}: 코어 {k}/{p.n}개, 작업 {len(jobs.members)}개, 전체 CPU {total:.0%}")
                failed = None
            except Exception as e:       # 한 번 실패해도 다음에 다시 한다
                if repr(e) != failed:
                    failed = repr(e)
                    self.note(f"오류: {failed}")
            self.wake.wait(1)
            self.wake.clear()
        try:
            jobs.restore()
            self.note("조절을 끝내고 원래대로 돌려놓았습니다." if not jobs.members else f"되돌리지 못한 것 {len(jobs.members)}개")
        except Exception as e:
            self.note(f"되돌리기 실패: {e!r}")
