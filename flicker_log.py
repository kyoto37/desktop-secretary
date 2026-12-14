# -*- coding: utf-8 -*-
"""깜빡임 기록: 터미널(콘솔) 창이 화면에 뜰 때마다 어떤 프로그램이 띄웠는지 깜빡임기록.txt에 남긴다.

Windows가 창이 나타날 때 알려 주는 신호(SetWinEventHook)를 받아, 콘솔 창이면
그 창의 프로그램과 부모 프로그램들(누가 실행했는지)을 적는다. 비서와 상관없는 프로그램도 적힌다.
Tk와 따로, 자기 스레드에서만 돈다(Tk를 건드리지 않는다). 최근 500줄만 남긴다."""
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


class FlickerLog:
    def __init__(self, path):
        self.path = path
        self._cb = WINEVENTPROC(self._on_event)       # 지워지지 않게 붙들어 둔다
        self._lock = threading.Lock()

    def start(self):
        threading.Thread(target=self._loop, daemon=True, name="flicker_log").start()

    def _loop(self):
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
            for _ in range(5):                            # 창 주인 → 부모 → 그 부모 …
                if p not in procs:
                    break
                parent, name = procs[p]
                chain.append(f"{name}({p})")
                p = parent
            line = (f"{dt.datetime.now():%m-%d %H:%M:%S.%f}"[:-3] + f" [{cls}] 제목='{title.value}' "
                    f"경로='{_path(pid.value)}' 실행한 순서: {' < '.join(chain) or '?'}\n")
            self._write(line)
        except Exception:
            pass

    def _write(self, line):
        with self._lock:
            try:
                with open(self.path, encoding="utf-8") as f:
                    lines = f.readlines()[-(MAX_LINES - 1):]
            except OSError:
                lines = []
            lines.append(line)
            with open(self.path, "w", encoding="utf-8") as f:
                f.writelines(lines)


def start(path):
    try:
        log = FlickerLog(path)
        log.start()
        return log
    except Exception:
        return None
