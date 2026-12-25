# -*- coding: utf-8 -*-
"""영상에 쓸 실제 탐사 자료를 실행 중인 DroneMag Studio(검증 서버)에서 받아 둔다.

    python data_fetch.py <프로젝트 id> [주소]

가사도 탐사(보정 파일 41편 + 청양 관측소 4일 + DEM)를 올려 처리한 프로젝트를 가리킨다.
받는 것: 처리된 측점, 자기이상 격자와 파생 격자(값 그대로의 GeoTIFF), 300 m 상향 연속,
오일러 해, 청양 관측소 시계열, 3차원 역산(자화율 덩어리). → D:\\dronemag_promo_work\\data
"""
import json
import os
import sys
import time

import httpx

PID = sys.argv[1]
B = sys.argv[2] if len(sys.argv) > 2 else "http://127.0.0.1:8102"
OUT = r"D:\dronemag_promo_work\data"
os.makedirs(OUT, exist_ok=True)
c = httpx.Client(timeout=3600)
P = f"{B}/api/projects/{PID}"


def save(name, r):
    r.raise_for_status()
    open(os.path.join(OUT, name), "wb").write(r.content)
    print(name, len(r.content) // 1024, "KB", flush=True)


t0 = time.time()
save("points.csv", c.get(f"{P}/points/csv"))
save("base.json", c.get(f"{P}/base/timeseries"))
G = {"cell_size_m": 10.0}
save("grid_anomaly.tif", c.post(f"{P}/grid/geotiff", json=G))
for tr, extra in (("rtp", {}), ("as", {}), ("1vd", {}), ("tilt", {}), ("thdr", {}),
                  ("upward_continuation", {"continuation_height_m": 300.0})):
    r = c.post(f"{P}/transform/geotiff", json={**G, "transform": tr, **extra})
    if r.status_code != 200:
        print(tr, r.status_code, r.text[:300], flush=True)
        continue
    save(f"grid_{tr}.tif", r)
r = c.post(f"{P}/euler-deconvolution", json={})
print("euler", r.status_code, flush=True)
if r.status_code == 200:
    open(os.path.join(OUT, "euler.json"), "w", encoding="utf-8").write(json.dumps(r.json()))
print("before inversion", round(time.time() - t0), "s", flush=True)
r = c.post(f"{P}/inversion", json={"dem_geoid_offset_m": 19.17})
print("inversion", r.status_code, round(time.time() - t0), "s", flush=True)
if r.status_code == 200:
    s = r.json()
    open(os.path.join(OUT, "inversion_summary.json"), "w", encoding="utf-8").write(json.dumps(s, ensure_ascii=False))
    save("inversion.npz", c.get(f"{P}/inversion/export"))
