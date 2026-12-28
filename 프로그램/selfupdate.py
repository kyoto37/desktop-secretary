# -*- coding: utf-8 -*-
"""비서가 스스로 새 버전을 받아 바뀌는 부분.
배포 저장소의 version.json에 적힌 버전이 더 새것이면, 달라진 파일만 받아 확인한 뒤 바꾸고 비서를 다시 켠다.
설정·메모·알림은 건드리지 않는다. 바꾼 뒤 비서가 바로 꺼지면 앞 버전으로 되돌리고, 그 버전은 다시 받지 않는다."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request

CODE = os.path.dirname(os.path.abspath(__file__))        # 프로그램 폴더
HERE = os.path.dirname(CODE)                             # 비서 폴더(설정·기록이 있는 곳)
REPO = "kyoto37/desktop-secretary"
BASE = f"https://raw.githubusercontent.com/{REPO}/main/"
WORK = os.path.join(HERE, "업데이트")
LOGS = os.path.join(HERE, "기록")
NEW, OLD = os.path.join(WORK, "새 버전"), os.path.join(WORK, "이전 버전")
BAD, RESULT = os.path.join(WORK, "되돌린 버전.txt"), os.path.join(WORK, "결과.json")
KEEP = {"config.json", "상태.json", "알림.json", "메모.txt"}      # 개인 파일. 목록에 있어도 바꾸지 않는다
TYPES = (".py", ".pyw", ".ps1", ".md", ".npy", ".png")
LIMIT = 30 * 1024 * 1024


def log_path(name):
    """기록 파일을 둘 자리. 기록 폴더가 없으면 만든다."""
    os.makedirs(LOGS, exist_ok=True)
    return os.path.join(LOGS, name)


def gather_logs():
    """예전 버전이 비서 폴더에 바로 남긴 기록을 기록 폴더로 옮긴다. 같은 이름이 이미 있으면 그 뒤에 붙인다."""
    for name in ("error.log", "닫힘기록.txt", "충돌기록.txt", "깜빡임기록.txt"):
        src = os.path.join(HERE, name)
        if not os.path.isfile(src):
            continue
        try:
            dst = log_path(name)
            if os.path.exists(dst):
                with open(src, "rb") as a, open(dst, "ab") as b:
                    shutil.copyfileobj(a, b)
                os.remove(src)
            else:
                os.replace(src, dst)
        except OSError:                             # 다른 프로그램이 쓰는 중이면 다음에 켤 때 다시 한다
            pass


def version_key(v):
    return [int(x) for x in re.findall(r"\d+", str(v))]


def current():
    try:
        with open(os.path.join(HERE, "version.json"), encoding="utf-8") as f:
            return str(json.load(f)["version"])
    except (OSError, ValueError, KeyError):
        return "0"


def fetch(name):
    req = urllib.request.Request(BASE + urllib.parse.quote(name), headers={"User-Agent": "desktop-secretary", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = r.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise RuntimeError(f"파일이 너무 큽니다: {name}")
    return data


def sha(data):
    return hashlib.sha256(data).hexdigest()


def safe_name(n):
    parts = n.split("/")
    return (len(parts) <= 2 and all(p and p not in (".", "..") and not re.search(r'[\\:*?"<>|]', p) for p in parts)
            and n.lower().endswith(TYPES) and n not in KEEP)


def prepare():
    """새 버전이 있으면 달라진 파일을 받아 '새 버전' 폴더에 모아 두고 버전 이름을 돌려준다. 없으면 None."""
    raw = fetch("version.json")
    man = json.loads(raw.decode("utf-8"))
    ver, files = str(man["version"]), man["files"]
    if version_key(ver) <= version_key(current()):
        return None
    try:
        with open(BAD, encoding="utf-8") as f:
            if ver in f.read().split():
                return None
    except OSError:
        pass
    shutil.rmtree(NEW, ignore_errors=True)
    os.makedirs(NEW)
    for name, digest in files.items():
        if not safe_name(name):
            raise RuntimeError(f"받을 수 없는 파일 이름입니다: {name}")
        try:
            with open(os.path.join(HERE, name), "rb") as f:
                if sha(f.read()) == digest:
                    continue
        except OSError:
            pass
        data = fetch(name)
        if sha(data) != digest:                    # 올리는 중이거나 전송이 깨진 경우. 다음에 다시 한다
            raise RuntimeError(f"받은 파일이 목록과 다릅니다: {name}")
        if name.endswith((".py", ".pyw")):
            compile(data, name, "exec")
        path = os.path.join(NEW, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
    with open(os.path.join(NEW, "version.json"), "wb") as f:
        f.write(raw)
    return ver


def start_restart(python):
    """비서가 꺼지기를 기다렸다가 파일을 바꾸고 다시 켜는 프로그램을 띄운다. 부른 쪽은 바로 비서를 끄면 된다."""
    subprocess.Popen([python, os.path.join(CODE, "selfupdate.py"), "--apply", str(os.getpid())], cwd=HERE,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=0x08000000 if os.name == "nt" else 0)


def take_result():
    """방금 새 버전으로 바뀌었거나 되돌렸으면 그 내용을 한 번만 돌려준다."""
    try:
        with open(RESULT, encoding="utf-8") as f:
            r = json.load(f)
        os.remove(RESULT)
        return r
    except (OSError, ValueError):
        return None


def listed(folder):
    with open(os.path.join(folder, "version.json"), encoding="utf-8") as f:
        return json.load(f)["files"]


def drop_stale_cache():
    """원본 .py가 없어졌거나 다른 파이썬이 남긴 __pycache__ 파일을 지운다."""
    for home in (CODE, HERE):                       # 예전에는 프로그램이 비서 폴더에 바로 있었다
        folder = os.path.join(home, "__pycache__")
        try:
            names = os.listdir(folder)
        except OSError:
            continue
        for n in names:
            parts = n.split(".")                    # 예: pet.cpython-315.pyc
            if n.endswith(".pyc") and (parts[1] != sys.implementation.cache_tag or not os.path.exists(os.path.join(home, parts[0] + ".py"))):
                try:
                    os.remove(os.path.join(folder, n))
                except OSError:
                    pass
        try:
            os.rmdir(folder)                        # 비었을 때만 지워진다
        except OSError:
            pass


def tidy():
    """앞 버전에는 있었지만 지금 버전에서 빠진 파일을 '이전 버전' 폴더로 옮긴다. 비서가 잘 켜진 뒤에 부른다.
    직접 고치셨거나 개인 파일이면 그대로 둔다. 옮긴 이름을 돌려준다."""
    try:
        old, new = listed(OLD), listed(HERE)
    except (OSError, ValueError, KeyError):
        old, new = {}, {}
    moved = []
    for n, digest in old.items():
        src, dst = os.path.join(HERE, n), os.path.join(OLD, n)
        if n in new or not safe_name(n):
            continue
        try:
            with open(src, "rb") as f:
                if sha(f.read()) != digest:
                    continue
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            os.replace(src, dst)
            moved.append(n)
        except OSError:
            pass
    drop_stale_cache()
    return moved


# ---------------------------------------------------------------- 따로 도는 부분
def wait_exit(pid, secs=60):
    if os.name != "nt":
        end = time.time() + secs
        while time.time() < end:
            try:
                os.kill(pid, 0)
            except OSError:
                return True
            time.sleep(0.1)
        return False
    import ctypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = ctypes.c_void_p
    k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    h = k.OpenProcess(0x00100000, False, pid)       # SYNCHRONIZE
    if not h:
        return True                                 # 이미 꺼졌다
    done = k.WaitForSingleObject(h, secs * 1000) == 0
    k.CloseHandle(h)
    return done


def put(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = dst + ".새것"
    shutil.copyfile(src, tmp)
    for i in range(20):                             # 백신이 잠깐 잡고 있을 수 있다
        try:
            os.replace(tmp, dst)
            return
        except PermissionError:
            if i == 19:
                raise
            time.sleep(0.5)


def swap():
    """'새 버전'의 파일로 바꾼다. 바꾸기 전 파일은 '이전 버전'에 둔다. 새로 생긴 파일 이름을 돌려준다."""
    shutil.rmtree(OLD, ignore_errors=True)
    os.makedirs(OLD)
    names = []
    for d, _, fs in os.walk(NEW):
        names += [os.path.relpath(os.path.join(d, f), NEW) for f in fs]
    for n in names:
        if os.path.exists(os.path.join(HERE, n)):
            os.makedirs(os.path.dirname(os.path.join(OLD, n)), exist_ok=True)
            shutil.copyfile(os.path.join(HERE, n), os.path.join(OLD, n))
    added = [n for n in names if not os.path.exists(os.path.join(HERE, n))]
    try:
        for n in sorted(names, key=lambda n: n == "version.json"):      # 버전 표시는 맨 나중에
            put(os.path.join(NEW, n), os.path.join(HERE, n))
    except OSError:
        undo(added)
        raise
    return added


def undo(added):
    for d, _, fs in os.walk(OLD):
        for f in fs:
            p = os.path.join(d, f)
            put(p, os.path.join(HERE, os.path.relpath(p, OLD)))
    for n in added:
        try:
            os.remove(os.path.join(HERE, n))
        except OSError:
            pass


def launch(python=None):
    """비서를 켠다. 켠 것을 지켜볼 수 있게, 여기서 정한 파이썬 그대로 켜지도록 표시해 둔다(envsync.STAY)."""
    pyw = next(f for f in sorted(os.listdir(HERE)) if f.endswith(".pyw"))
    return subprocess.Popen([python or sys.executable, os.path.join(HERE, pyw)], cwd=HERE,
                            env=dict(os.environ, DESKTOP_SECRETARY_STAY="1"))


def result(**k):
    with open(RESULT, "w", encoding="utf-8") as f:
        json.dump(k, f, ensure_ascii=False)


def apply(pid, watch=20):
    if not wait_exit(pid):
        return                                      # 비서가 안 꺼졌으면 아무것도 바꾸지 않는다
    before = current()
    with open(os.path.join(NEW, "version.json"), encoding="utf-8") as f:
        ver = str(json.load(f)["version"])
    try:
        added = swap()
    except OSError as e:
        result(ok=False, version=ver, msg=str(e))
        launch()
        return
    result(ok=True, version=ver, before=before)
    p = launch()
    try:
        p.wait(watch)
    except subprocess.TimeoutExpired:
        shutil.rmtree(NEW, ignore_errors=True)
        return                                      # 잘 켜졌다
    undo(added)                                     # 켜지자마자 꺼졌다
    with open(BAD, "a", encoding="utf-8") as f:
        f.write(ver + "\n")
    result(ok=False, version=ver, msg="새 버전이 켜지지 않았습니다.")
    launch()


if __name__ == "__main__" and len(sys.argv) == 3 and sys.argv[1] == "--apply":
    try:
        apply(int(sys.argv[2]))
    except Exception:
        import traceback
        with open(log_path("error.log"), "a", encoding="utf-8") as f:
            f.write(traceback.format_exc() + "\n")
        launch()
