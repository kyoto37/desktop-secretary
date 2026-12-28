# -*- coding: utf-8 -*-
"""비서가 스스로 하는 작은 일들: 알림 시간 알아듣기, 메모, 디스크·폴더 크기, 바로가기 기본값, 상태 저장.
모두 이 PC 안에서만 읽고 쓴다. 지우는 일은 하지 않는다."""
import ctypes
import datetime as dt
import json
import os
import re
import shutil

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))      # 비서 폴더(이 파일은 그 안의 프로그램 폴더에 있다)


# ---------------------------------------------------------------- 파일에 적어 두는 것
def load_json(name, default):
    try:
        with open(os.path.join(HERE, name), encoding="utf-8-sig") as f:
            v = json.load(f)
        return v if isinstance(v, type(default)) else default
    except (OSError, ValueError):
        return default


def save_json(name, value):
    try:
        path = os.path.join(HERE, name)
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(value, f, ensure_ascii=False, indent=2)
        os.replace(path + ".tmp", path)
    except OSError:
        pass


# ---------------------------------------------------------------- 디스크
def gb(n):
    n = float(n)
    if n >= 1024 ** 4:
        return f"{n / 1024 ** 4:.1f} TB"
    if n >= 10 * 1024 ** 3:
        return f"{n / 1024 ** 3:.0f} GB"
    if n >= 1024 ** 3:
        return f"{n / 1024 ** 3:.1f} GB"
    return f"{n / 1024 ** 2:.0f} MB"


def drives():
    """내장 드라이브 목록 [{letter, total, free}]. 구글 드라이브 같은 가상 드라이브는 뺀다."""
    k32 = ctypes.windll.kernel32
    out = []
    mask = k32.GetLogicalDrives()
    for i in range(26):
        if not mask >> i & 1:
            continue
        root = f"{chr(65 + i)}:\\"
        if k32.GetDriveTypeW(root) != 3:           # 3 = 고정 디스크
            continue
        label = ctypes.create_unicode_buffer(128)
        fs = ctypes.create_unicode_buffer(64)
        k32.GetVolumeInformationW(root, label, 128, None, None, None, fs, 64)
        if "google" in label.value.lower() or fs.value.upper().startswith("FAT"):
            continue
        try:
            u = shutil.disk_usage(root)
        except OSError:
            continue
        out.append({"letter": root[0], "total": u.total, "free": u.free})
    return out


def folder_size(path, stop=None):
    """폴더 안 파일 크기의 합. 읽지 못하는 곳은 건너뛴다. stop()이 참이 되면 그만둔다."""
    total, stack = 0, [path]
    while stack:
        if stop and stop():
            return None
        try:
            with os.scandir(stack.pop()) as it:
                for e in it:
                    try:
                        if e.is_symlink():
                            continue
                        if e.is_dir(follow_symlinks=False):
                            stack.append(e.path)
                        else:
                            total += e.stat(follow_symlinks=False).st_size
                    except OSError:
                        pass
        except OSError:
            pass
    return total


# ---------------------------------------------------------------- 바로가기 기본값
def default_shortcuts():
    """자주 쓰실 만한 곳 가운데 이 PC에 실제로 있는 것만 넣는다. config.json에서 고칠 수 있다."""
    home = os.path.expanduser("~")
    appdata = os.environ.get("APPDATA", "")
    progdata = os.environ.get("PROGRAMDATA", r"C:\ProgramData")
    cands = [
        ("블렌더", os.path.join(appdata, r"Microsoft\Windows\Start Menu\Programs\Blender\Blender 5.2.lnk"), ["blender"]),
        ("아스프릿 폴더", r"D:\SynologyDrive\아스프릿", ["아스프릿", "건물"]),
        ("사진 폴더", r"D:\사진", ["사진"]),
        ("보정한 사진", r"D:\사진\저장된 claude 사진", ["보정", "인스타"]),
        ("배틀넷 (와우)", os.path.join(progdata, r"Microsoft\Windows\Start Menu\Programs\Battle.net\Battle.net.lnk"),
         ["와우", "wow", "배틀넷", "battle"]),
        ("녹화 폴더", os.path.join(home, r"Videos\Radeon ReLive"), ["녹화", "라데온", "radeon"]),
        ("다운로드", os.path.join(home, "Downloads"), ["다운로드", "download"]),
    ]
    if not os.path.exists(cands[0][1]):            # 블렌더 버전이 다르면 시작 메뉴에서 찾아본다
        import glob
        found = glob.glob(os.path.join(appdata, r"Microsoft\Windows\Start Menu\Programs\Blender\Blender*.lnk"))
        if found:
            cands[0] = ("블렌더", max(found), ["blender"])
    return [{"name": n, "path": p, "keys": k} for n, p, k in cands if os.path.exists(p)]


def default_watch_folders():
    home = os.path.expanduser("~")
    cands = [("녹화 폴더", os.path.join(home, r"Videos\Radeon ReLive")),
             ("Google 폴더", os.path.join(os.environ.get("LOCALAPPDATA", ""), "Google"))]
    return [{"name": n, "path": p} for n, p in cands if os.path.isdir(p)]


def find_shortcut(text, shortcuts):
    """'블렌더 켜 줘'처럼 바로가기를 여는 말이면 그 바로가기를 돌려준다."""
    t = text.replace(" ", "").lower()
    verbs = ("열어", "열자", "켜", "실행", "띄워", "가자", "시작", "틀어", "open")
    best = None
    for sc in shortcuts:
        words = [sc["name"].replace(" ", "").lower()] + [k.lower() for k in sc.get("keys", [])]
        base = re.sub(r"(폴더|\(.*?\))", "", words[0])
        if base:
            words.append(base)
        hit = max((len(w) for w in words if w and w in t), default=0)
        if not hit:
            continue
        exact = any(t == w for w in words)
        if (exact or any(v in t for v in verbs)) and (best is None or hit > best[0]):
            best = (hit, sc)
    return best[1] if best else None


# ---------------------------------------------------------------- 알림(타이머)
_REL = re.compile(r"(?:(\d+)\s*시간)?\s*(?:(\d+)\s*분)?\s*(?:(\d+)\s*초)?\s*(?:뒤에|뒤|후에|후|있다가|이따가|타이머)")
_ABS = re.compile(r"(내일|모레)?\s*(오전|오후|아침|저녁|밤|새벽|낮)?\s*(?<!\d)(\d{1,2})\s*시(?!간)\s*(?:(\d{1,2})\s*분|(반))?\s*에?")
_DAY = re.compile(r"(내일|모레)")
_FILLER = re.compile(r"(알려\s*줘요?|알려\s*주세요|알려줘|알림|알람|깨워\s*줘|말해\s*줘|리마인드|해\s*줘|라고|하라고|맞춰\s*줘|"
                     r"설정|부탁해?|좀|나한테|저한테|\s+에\s*$)")


def parse_reminder(text, now=None):
    """'30분 뒤에 빨래 알려 줘', '오후 3시에 회의', '10분 타이머' → (시각, 내용). 알림 말이 아니면 None."""
    now = now or dt.datetime.now()
    t = text.strip()
    asks = any(k in t.replace(" ", "") for k in ("알려", "알림", "알람", "타이머", "깨워", "리마인드", "말해줘"))
    when, span = None, None
    for m in _REL.finditer(t):
        h, mi, s = (int(v) if v else 0 for v in m.groups())
        if h or mi or s:
            when, span = now + dt.timedelta(hours=h, minutes=mi, seconds=s), m.span()
            break
    if when is None and asks:
        m = _ABS.search(t)
        if m:
            day, ampm, hh, mm, half = m.groups()
            hh, mm = int(hh), (30 if half else int(mm or 0))
            if hh > 24 or mm > 59:
                return None
            if ampm in ("오후", "저녁", "밤", "낮") and hh < 12:
                hh += 12
            if ampm in ("오전", "아침", "새벽") and hh == 12:
                hh = 0
            base = now.replace(second=0, microsecond=0)
            cand = base.replace(hour=hh % 24, minute=mm)
            if day:
                cand += dt.timedelta(days=1 if day == "내일" else 2)
            elif cand <= now:
                if not ampm and hh <= 12 and cand + dt.timedelta(hours=12) > now:
                    cand += dt.timedelta(hours=12)      # '3시에'를 오후 2시에 말하면 오후 3시
                else:
                    cand += dt.timedelta(days=1)
            when, span = cand, m.span()
    if when is None:
        return None
    if not asks and not t[span[1]:].strip() and not t[:span[0]].strip():
        asks = True                                      # '10분 뒤'만 적어도 알림으로 본다
    if not asks:
        return None
    msg = (t[:span[0]] + " " + t[span[1]:]).strip()
    msg = _DAY.sub("", msg)
    msg = re.sub(r"으라고(?=\s|$)", "기", msg)
    msg = re.sub(r"하라고(?=\s|$)", "하기", msg)
    for _ in range(3):
        msg = _FILLER.sub(" ", msg).strip()
    msg = re.sub(r"\s+", " ", msg).strip(" .,!?~")
    msg = re.sub(r"(을|를|이라고|라고)$", "", msg).strip()
    return when, msg


def when_text(when, now=None):
    now = now or dt.datetime.now()
    day = (when.date() - now.date()).days
    head = "" if day == 0 else "내일 " if day == 1 else "모레 " if day == 2 else f"{when:%m월 %d일} "
    ampm = "오전" if when.hour < 12 else "오후"
    h = when.hour % 12 or 12
    return f"{head}{ampm} {h}시" + (f" {when.minute}분" if when.minute else "")


def left_text(when, now=None):
    s = int((when - (now or dt.datetime.now())).total_seconds())
    if s < 60:
        return f"{max(s, 0)}초"
    h, m = divmod(s // 60, 60)
    return f"{h}시간 {m}분" if h and m else f"{h}시간" if h else f"{m}분"


# ---------------------------------------------------------------- 메모
MEMO = "메모.txt"


def parse_memo(text):
    """'메모 우유 사기', '우유 사기라고 메모해 줘' → 적을 내용. 메모 말이 아니면 None. 보여 달라는 말이면 ''."""
    t = text.strip()
    flat = t.replace(" ", "")
    if "메모" not in flat and "적어" not in flat and "기억해" not in flat:
        return None
    if re.search(r"메모(?!리)", t) and any(k in flat for k in ("보여", "열어", "뭐있", "목록", "읽어", "볼래", "알려")):
        return ""
    m = re.match(r"^메모(?:\s+|\s*[:：]\s*)(.+)$", t)
    if m and not re.search(r"(해\s*줘|해줘|해\s*주세요)$", m.group(1)):
        return m.group(1).strip()
    m = re.match(r"^(.+?)\s*(?:이라고|라고|을|를)?\s*(?:메모|적어|기억)\s*(?:해\s*둬|해\s*놔|해\s*줘요?|해\s*주세요|둬|놔|줘)\.?$", t)
    if m:
        body = re.sub(r"^메모\s*[:：]?\s*", "", m.group(1)).strip()
        return body or None
    if flat == "메모":
        return ""
    return None


def add_memo(body):
    with open(os.path.join(HERE, MEMO), "a", encoding="utf-8") as f:
        f.write(f"{dt.datetime.now():%Y-%m-%d %H:%M}  {body}\n")


def read_memos(n=6):
    try:
        with open(os.path.join(HERE, MEMO), encoding="utf-8-sig") as f:
            lines = [x.rstrip("\n") for x in f if x.strip()]
    except OSError:
        return []
    return lines[-n:]
