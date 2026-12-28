# -*- coding: utf-8 -*-
"""비서를 어느 PC에서나 같은 파이썬과 부품으로 돌리는 부분.
버전은 Environment.ps1 한 곳에 적혀 있고, 그대로 받은 것이 .runtime 폴더에 들어간다. PC에 깔린 파이썬은 건드리지 않는다.
전용 파이썬으로 바꾼 뒤 비서가 바로 꺼지면 앞의 파이썬으로 되돌리고, 그 환경은 다시 쓰지 않는다."""
import glob
import os
import re
import shutil
import subprocess
import sys

CODE = os.path.dirname(os.path.abspath(__file__))        # 프로그램 폴더
HERE = os.path.dirname(CODE)                             # 비서 폴더(설정·기록이 있는 곳)
if CODE not in sys.path:
    sys.path.insert(0, CODE)
import selfupdate  # noqa: E402

SCRIPT = os.path.join(CODE, "Environment.ps1")
ROOT = os.path.join(HERE, ".runtime")
BAD = os.path.join(ROOT, "bad.txt")
STAY = "DESKTOP_SECRETARY_STAY"             # 이 값이 있으면 지금 파이썬 그대로 켠다(바꾼 뒤 지켜보는 동안)
HIDDEN = 0x08000000 if os.name == "nt" else 0
# 전용 파이썬에 딸려 오지만 비서가 쓰지 않는 것: 설명서, 편집기, 부품 설치·개발용 도구(약 83MB)
EXTRA = ("Doc", "include", "libs", "Lib/test", "Lib/idlelib", "Lib/ensurepip", "Lib/site-packages/pip", "Lib/site-packages/pip-*.dist-info")


def env_id():
    with open(SCRIPT, encoding="utf-8-sig") as f:
        return re.search(r"^\$EnvId = '([\w.-]+)'", f.read(), re.M).group(1)


def is_bad(eid):
    try:
        with open(BAD, encoding="utf-8") as f:
            return eid in f.read().split()
    except OSError:
        return False


def python():
    """정해진 전용 파이썬(pythonw.exe). 아직 없거나 문제가 있던 것이면 None."""
    try:
        eid = env_id()
    except (OSError, AttributeError):
        return None
    exe = os.path.join(ROOT, eid, "pythonw.exe")
    return exe if os.path.isfile(exe) and not is_bad(eid) else None


def using(exe):
    """지금 이 프로그램이 exe와 같은 폴더의 파이썬으로 돌고 있는지."""
    return os.path.normcase(os.path.dirname(os.path.abspath(sys.executable))) == os.path.normcase(os.path.dirname(exe))


def handoff(launcher):
    """다른 파이썬으로 켜졌는데 전용 파이썬이 있으면 그것으로 다시 켠다. 넘겼으면 True(부른 쪽은 끝낸다)."""
    if os.environ.pop(STAY, None):
        return False
    exe = python()
    if exe is None or using(exe):
        return False
    try:
        subprocess.Popen([exe, launcher], cwd=HERE, env=dict(os.environ, **{STAY: "1"}))
    except OSError:
        return False
    return True


def prepare():
    """전용 파이썬이 없으면 받아 둔다(몇 분 걸린다). 지금 다른 파이썬으로 돌고 있어 다시 켜야 하면 True."""
    if os.name != "nt" or is_bad(env_id()):
        return False
    if python() is None:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", SCRIPT], cwd=HERE,
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=1800, creationflags=HIDDEN)
        if python() is None:
            raise RuntimeError("전용 파이썬을 받지 못했습니다.\n" + r.stderr.decode("utf-8", "replace").strip()[:300])
    return not using(python())


def start_restart(old):
    """비서가 꺼지기를 기다렸다가 전용 파이썬으로 다시 켜는 프로그램을 띄운다. 부른 쪽은 바로 비서를 끄면 된다."""
    subprocess.Popen([old, os.path.join(CODE, "envsync.py"), "--restart", str(os.getpid())], cwd=HERE,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=HIDDEN)


def restart(pid, watch=20):
    if not selfupdate.wait_exit(pid):
        return
    eid, exe = env_id(), python()
    if exe:
        try:
            if selfupdate.launch(exe).wait(watch) == 0:
                return                              # 오류 없이 꺼졌다: 직접 끄신 것이니 그대로 둔다
        except subprocess.TimeoutExpired:
            return                                  # 잘 켜졌다
        except OSError:
            pass
        with open(BAD, "a", encoding="utf-8") as f:  # 켜지자마자 오류로 꺼졌다
            f.write(eid + "\n")
    selfupdate.launch()


# 이 폴더의 비서를 켜는 바로가기(자동 실행, 바탕 화면)가 전용 파이썬을 가리키게 한다. 다른 바로가기는 건드리지 않는다.
RELINK = """$ErrorActionPreference='Stop'
$w=New-Object -ComObject WScript.Shell
foreach($d in 'Startup','Desktop','Programs'){
 Get-ChildItem -LiteralPath ([Environment]::GetFolderPath($d)) -Filter *.lnk | ForEach-Object {
  $s=$w.CreateShortcut($_.FullName)
  if($s.Arguments.Trim('"') -eq $env:PET_LAUNCHER -and $s.TargetPath -ne $env:PET_PYTHON){$s.TargetPath=$env:PET_PYTHON;$s.Save()}
 }
}"""


def slim(folder):
    """전용 파이썬에서 안 쓰는 부분(EXTRA)을 지운다. 필요하면 Environment.ps1이 언제든 다시 받을 수 있는 것들이다."""
    for pattern in EXTRA:
        for path in glob.glob(os.path.join(glob.escape(folder), *pattern.split("/"))):
            shutil.rmtree(path, ignore_errors=True)


def settle(launcher):
    """전용 파이썬으로 잘 돌고 있을 때 부른다. 바로가기를 맞추고, 옛 전용 파이썬과 안 쓰는 부분을 치운다."""
    exe = python()
    if exe is None or not using(exe):
        return
    env = dict(os.environ, PET_LAUNCHER=launcher, PET_PYTHON=exe)
    r = subprocess.run(["powershell.exe", "-NoProfile", "-Command", RELINK], env=env, stdin=subprocess.DEVNULL,
                       capture_output=True, timeout=60, creationflags=HIDDEN)
    if r.returncode != 0:
        return                                      # 바로가기가 옛것을 가리킬 수 있으니 지우지 않는다
    keep = os.path.basename(os.path.dirname(exe))
    for n in os.listdir(ROOT):
        if n.startswith("py") and n != keep:
            shutil.rmtree(os.path.join(ROOT, n), ignore_errors=True)
    slim(os.path.join(ROOT, keep))


if __name__ == "__main__" and len(sys.argv) == 3 and sys.argv[1] == "--restart":
    try:
        restart(int(sys.argv[2]))
    except Exception:
        import traceback
        with open(selfupdate.log_path("error.log"), "a", encoding="utf-8") as f:
            f.write(traceback.format_exc() + "\n")
        selfupdate.launch()
