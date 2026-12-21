# -*- coding: utf-8 -*-
"""깜빡임 기록: 터미널(콘솔) 창이 화면에 뜰 때마다 어떤 프로그램이 띄웠는지 깜빡임기록.txt에 남긴다.

Windows가 창이 나타날 때 알려 주는 신호(SetWinEventHook)를 받아, 콘솔 창이면
그 창의 프로그램과 부모 프로그램들(누가 실행했는지)을 적는다. 비서와 상관없는 프로그램도 적힌다.
Tk와 따로, 자기 스레드에서만 돈다(Tk를 건드리지 않는다). 파일이 커지면 최근 500줄만 남긴다.

비서 없이 따로 돌릴 수도 있다: pythonw flicker_log.py
비서와 따로 켠 것이 함께 떠 있으면 먼저 켠 쪽만 적고, 그쪽이 꺼지면 다른 쪽이 이어받는다."""
import ctypes
import ctypes.wintypes as wt
import datetime as dt
import os
import threading

CONSOLE_CLASSES = {"ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS", "PseudoConsoleWindow"}
EVENT_OBJECT_SHOW = 0x8002
MAX_LINES = 500

u32 = ctypes.WinDLL("user32", use_last_error=True)
k32 = ctypes.WinDLL("kernel32", use_last_error=True)

WINEVENTPROC = ctypes.WINFUNCTYPE(None, wt.HANDLE, wt.DWORD, wt.HWND, wt.LONG, wt.LONG, wt.DWORD, wt.DWORD)
u32.SetWinEventHook.argtypes = [wt.DWORD, wt.DWORD, wt.HMODULE, WINEVENTPROC, wt.DWORD, wt.DWORD, wt.DWORD]
u32.SetWinEventHook.restype = wt.HANDLE
u32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
u32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
u32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
u32.IsWindowVisible.argtypes = [wt.HWND]
k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
k32.OpenProcess.restype = wt.HANDLE
k32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
k32.CloseHandle.argtypes = [wt.HANDLE]
k32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
k32.CreateToolhelp32Snapshot.restype = wt.HANDLE
k32.CreateMutexW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.LPCWSTR]
k32.CreateMutexW.restype = wt.HANDLE
k32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
ntdll = ctypes.WinDLL("ntdll")
ntdll.NtQueryInformationProcess.argtypes = [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.ULONG, ctypes.POINTER(wt.ULONG)]
MUTEX_NAME = "Local\\DesktopSecretaryFlickerLog"


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD), ("th32ProcessID", wt.DWORD),
                ("th32DefaultHeapID", ctypes.c_void_p), ("th32ModuleID", wt.DWORD), ("cntThreads", wt.DWORD),
                ("th32ParentProcessID", wt.DWORD), ("pcPriClassBase", wt.LONG), ("dwFlags", wt.DWORD),
                ("szExeFile", wt.WCHAR * 260)]


k32.Process32FirstW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
k32.Process32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]


def _processes():
    """{pid: (부모 pid, 실행 파일 이름)}"""
    out = {}
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)
    if not snap or snap == wt.HANDLE(-1).value:
        return out
    try:
        e = PROCESSENTRY32W()
        e.dwSize = ctypes.sizeof(e)
        ok = k32.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            out[e.th32ProcessID] = (e.th32ParentProcessID, e.szExeFile)
            ok = k32.Process32NextW(snap, ctypes.byref(e))
    finally:
        k32.CloseHandle(snap)
    return out


def _path(pid):
    h = k32.OpenProcess(0x1000, False, pid)        # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        n = wt.DWORD(1024)
        return buf.value if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)) else ""
    finally:
        k32.CloseHandle(h)


class UNICODE_STRING(ctypes.Structure):
    _fields_ = [("Length", wt.USHORT), ("MaximumLength", wt.USHORT), ("Buffer", ctypes.c_void_p)]


def _cmdline(pid, limit=200):
    """그 프로그램을 실행한 명령줄의 앞부분. 못 읽으면 빈 문자열."""
    h = k32.OpenProcess(0x1000, False, pid)
    if not h:
        return ""
    try:
        buf = ctypes.create_string_buffer(70000)
        if ntdll.NtQueryInformationProcess(h, 60, buf, len(buf), None) != 0:   # ProcessCommandLineInformation
            return ""
        us = UNICODE_STRING.from_buffer(buf)
        return " ".join(ctypes.wstring_at(us.Buffer, us.Length // 2).split())[:limit] if us.Buffer else ""
    finally:
        k32.CloseHandle(h)


class FlickerLog:
    def __init__(self, path):
        self.path = path
        self._cb = WINEVENTPROC(self._on_event)       # 지워지지 않게 붙들어 둔다
        self._lock = threading.Lock()

    def start(self):
        threading.Thread(target=self._loop, daemon=True, name="flicker_log").start()

    def _loop(self):
        self._mutex = k32.CreateMutexW(None, False, MUTEX_NAME)      # 두 곳에서 같은 일을 두 번 적지 않게
        if self._mutex:
            k32.WaitForSingleObject(self._mutex, 0xFFFFFFFF)         # 먼저 켠 쪽이 꺼질 때까지 기다린다
        hook = u32.SetWinEventHook(EVENT_OBJECT_SHOW, EVENT_OBJECT_SHOW, None, self._cb, 0, 0, 0x0002)  # OUTOFCONTEXT|SKIPOWN
        if not hook:
            return
        msg = wt.MSG()
        while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            u32.TranslateMessage(ctypes.byref(msg))
            u32.DispatchMessageW(ctypes.byref(msg))

    def _on_event(self, hook, event, hwnd, id_obj, id_child, thread, ms):
        try:
            if id_obj != 0 or not hwnd:
                return
            buf = ctypes.create_unicode_buffer(256)
            u32.GetClassNameW(hwnd, buf, 256)
            cls = buf.value
            if cls not in CONSOLE_CLASSES:
                return
            title = ctypes.create_unicode_buffer(256)
            u32.GetWindowTextW(hwnd, title, 256)
            pid = wt.DWORD()
            u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            procs = _processes()
            chain, p = [], pid.value
            for _ in range(10):                           # 창 주인 → 부모 → 그 부모 …
                if p not in procs:
                    break
                parent, name = procs[p]
                chain.append((name, p))
                p = parent
            line = (f"{dt.datetime.now():%m-%d %H:%M:%S.%f}"[:-3] + f" [{cls}] 제목='{title.value}' "
                    f"경로='{_path(pid.value)}' 실행한 순서: {' < '.join(f'{n}({i})' for n, i in chain) or '?'}\n")
            line += "".join(f"        {n}({i}): {c}\n" for n, i in chain[:6] if (c := _cmdline(i)))
            self._write(line)
        except Exception:
            pass

    def _write(self, line):
        with self._lock:
            with open(self.path, "a", encoding="utf-8") as f:      # 평소에는 덧붙이기만 하고
                f.write(line)
            try:
                big = os.path.getsize(self.path) > MAX_LINES * 400
            except OSError:
                big = False
            if big:                                                 # 파일이 커졌을 때만 최근 MAX_LINES줄로 줄인다
                with open(self.path, encoding="utf-8") as f:
                    lines = f.readlines()[-MAX_LINES:]
                with open(self.path, "w", encoding="utf-8") as f:
                    f.writelines(lines)


def start(path):
    try:
        log = FlickerLog(path)
        log.start()
        return log
    except Exception:
        return None


if __name__ == "__main__":          # 비서 없이 기록만 하기
    import sys
    here = os.path.dirname(os.path.abspath(__file__))
    FlickerLog(sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "깜빡임기록.txt"))._loop()
