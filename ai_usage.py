# -*- coding: utf-8 -*-
"""PC 점검 보고서(PCMaintenance.ps1)에 넣을 AI 사용량을 JSON으로 내보낸다.
사용법: python ai_usage.py <usage_app.py가 있는 폴더>   그 폴더에는 아무것도 쓰지 않는다."""
import datetime as dt
import json
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
import usage_app as ua  # noqa: E402


def conv(o):
    if isinstance(o, dt.datetime):
        return o.isoformat()
    raise TypeError(type(o).__name__)


out = {}
for name, fn in (("gemini", ua.gemini), ("codex", ua.codex), ("claude", ua.claude)):
    try:
        out[name] = fn()
    except Exception as e:                  # 하나가 실패해도 나머지는 보여 준다
        out[name] = {"error": repr(e)}
# 받는 쪽의 글자 설정에 상관없이 한글이 깨지지 않게 ASCII로만 내보낸다
sys.stdout.buffer.write(json.dumps(out, ensure_ascii=True, default=conv).encode("ascii"))
