"""Shared setup for the seminar figure scripts (make_figures_*.py).

The scripts drive DroneMag Studio's own backend in-process (FastAPI
TestClient, no server, no port). Which copy of the program they run is
set by the MAGNETIC_ROOT environment variable (default C:\\magnetic, the
working tree); the code version is written into every summary JSON.

Network: the Andong run asks the program for INTERMAGNET observatory days
(public data, answered from backend/.data/intermagnet_cache when the day
is already there). Basemap tiles are read from fig/cache/esri only;
missing tiles are fetched only when SEMINAR_FETCH_TILES=1.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIG = HERE / "fig"
CACHE = FIG / "cache"
FIG.mkdir(exist_ok=True)
CACHE.mkdir(exist_ok=True)

ROOT = Path(os.environ.get("MAGNETIC_ROOT", r"C:\magnetic"))
# observatory days already downloaded by the program live with the working tree
os.environ.setdefault("MAGNETIC_INTERMAGNET_CACHE_DIR", r"C:\magnetic\backend\.data\intermagnet_cache")
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

FRESH = "--fresh" in sys.argv or os.environ.get("SEMINAR_FRESH") == "1"
FETCH_TILES = os.environ.get("SEMINAR_FETCH_TILES") == "1"
# 시추 위치는 그림에 넣지 않는다(기본). 넣으려면 SEMINAR_SHOW_BOREHOLES=1.
SHOW_BOREHOLES = os.environ.get("SEMINAR_SHOW_BOREHOLES") == "1"
DPI = 200


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def code_version() -> str:
    """What was run: MAGNETIC_CODE_VERSION if given, else git's answer for ROOT."""
    given = os.environ.get("MAGNETIC_CODE_VERSION")
    if given:
        return given
    try:
        head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=20).stdout.strip()
        dirty = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "--", "backend", "magcore"], capture_output=True, text=True, timeout=20).stdout.strip()
        return f"{head}{' + 작업 트리의 미커밋 변경' if dirty else ''}" if head else "unknown"
    except Exception:  # noqa: BLE001 - not a git checkout
        return "unknown"


def setup_matplotlib():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager

    for f in font_manager.findSystemFonts():
        if "malgun" in f.lower():
            font_manager.fontManager.addfont(f)
    plt.rcParams["font.family"] = "Malgun Gothic"
    plt.rcParams["axes.unicode_minus"] = False
    return plt


def client():
    import app  # noqa: F401 - sys.path shim + magcore data dir
    from fastapi.testclient import TestClient

    from app.main import app as fastapi_app

    return TestClient(fastapi_app)


def project(pid):
    from app.store import store

    return store.get(pid)


def run_all(funcs):
    """One failing figure must not stop the rest; returns the names that failed."""
    import traceback

    failed = []
    for fn in funcs:
        try:
            fn()
            log("ok", fn.__name__)
        except Exception as exc:  # noqa: BLE001
            failed.append(fn.__name__)
            log("FAILED", fn.__name__, repr(exc))
            traceback.print_exc()
    return failed
