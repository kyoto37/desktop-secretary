# -*- coding: utf-8 -*-
"""두 번 눌러 데스크톱 비서를 켠다. 창 없이(pythonw) 실행되고, 오류가 나면 기록 폴더의 error.log에 남긴다."""
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
sys.path.insert(0, os.path.join(HERE, "프로그램"))
try:
    import envsync
    if not envsync.handoff(os.path.abspath(__file__)):       # 전용 파이썬이 있으면 그것으로 다시 켠다
        import pet
        pet.main()
except Exception:
    os.makedirs(os.path.join(HERE, "기록"), exist_ok=True)
    with open(os.path.join(HERE, "기록", "error.log"), "a", encoding="utf-8") as f:
        f.write(traceback.format_exc() + "\n")
    sys.exit(1)                                              # 오류로 꺼졌음을 envsync가 알 수 있게
