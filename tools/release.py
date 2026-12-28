# -*- coding: utf-8 -*-
"""새 버전 내기: python tools/release.py 2026.12.27.1 [노트북 설치 파일.zip]
version.json을 다시 만든다. main에 올라가면 두 PC의 비서가 6시간 안에 스스로 받아 바뀐다.
프로그램 파일을 고치고 이것을 돌리지 않으면 비서는 바뀐 줄 모른다."""
import hashlib
import json
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def names():
    top = [n for n in os.listdir(ROOT) if n.endswith(".pyw") or n == "README.md"]
    code = ["프로그램/" + n for n in os.listdir(os.path.join(ROOT, "프로그램")) if n.endswith((".py", ".ps1"))]
    art = ["캐릭터 그림/" + n for n in os.listdir(os.path.join(ROOT, "캐릭터 그림"))]
    return sorted(top + code + art)


def main(version, out=None):
    files = {}
    for n in names():
        with open(os.path.join(ROOT, n), "rb") as f:
            files[n] = hashlib.sha256(f.read()).hexdigest()
    with open(os.path.join(ROOT, "version.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"version": version, "files": files}, f, ensure_ascii=False, indent=1)
    if out:
        top = "비서-노트북-설치-" + version
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for n in ("install.ps1", "설치.bat"):
                z.write(os.path.join(ROOT, "installer", n), f"{top}/{n}")
            z.write(os.path.join(ROOT, "config.example.json"), f"{top}/app/config.json")
            for n in list(files) + ["version.json"]:
                z.write(os.path.join(ROOT, n), f"{top}/app/{n}")
    print(version, len(files))


if __name__ == "__main__":
    main(*sys.argv[1:3])
