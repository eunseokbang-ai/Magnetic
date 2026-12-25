# -*- coding: utf-8 -*-
"""영상에 나오는 프로그램 규모 수치를 저장소에서 직접 센다. → assets/facts.json

    python facts.py

- tests        : 수집된 자동 시험 수 (backend pytest + MineMag pytest + frontend vitest 의 it/test 개수)
- modules      : magcore 의 파이썬 모듈 수 (git 이 추적하는 것)
- manual_pages : 기술 매뉴얼 PDF 쪽수
- commits      : 커밋 수
"""
import json
import os
import re
import subprocess
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
OUT = r"D:\dronemag_promo_work\assets\facts.json"


def run(cmd, cwd):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace").stdout


def collected(cwd, target="tests"):
    out = run([sys.executable, "-m", "pytest", target, "--collect-only", "-q", "-p", "no:warnings"], cwd)
    m = re.search(r"(\d+) tests? collected", out)
    return int(m.group(1)) if m else 0


def frontend_tests():
    n = 0
    for root, _, files in os.walk(os.path.join(REPO, "frontend", "src")):
        for f in files:
            if re.search(r"\.test\.(js|jsx)$", f):
                s = open(os.path.join(root, f), encoding="utf-8").read()
                n += len(re.findall(r"^\s*(?:it|test)(?:\.each\([^)]*\))?\(", s, re.M))
    return n


def manual_pages():
    import fitz
    return len(fitz.open(os.path.join(REPO, "docs", "Magnetic_Processing_Technical_Manual.pdf")))


backend = collected(os.path.join(REPO, "backend"))
minemag = collected(os.path.join(REPO, "minemag", "backend"))
front = frontend_tests()
modules = len([p for p in run(["git", "ls-files", "magcore"], REPO).split() if p.endswith(".py") and not p.endswith("__init__.py")])
facts = dict(tests=backend + minemag + front, tests_backend=backend, tests_minemag=minemag, tests_frontend=front, modules=modules, manual_pages=manual_pages(),
             commits=int(run(["git", "rev-list", "--count", "HEAD"], REPO).strip()))
json.dump(facts, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(facts)
