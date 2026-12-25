"""Method figure for the seminar: flight-height normalisation on the
program's own synthetic (backend/tests/synthetic_hill_survey.py), the
same case test_height_normalization.py measures (7.07 -> 0.43 nT).

A terrain-following flight over +-30 m of relief, everything dipoles, so
the field at the reference altitude is known exactly. Output:
fig/method_height_norm.png and fig/methods_summary.json.
"""
from __future__ import annotations

import json
import time

import numpy as np

from fig_common import DPI, FIG, code_version, log, setup_matplotlib

plt = setup_matplotlib()

from magcore.height_normalization import fit_height_normalization  # noqa: E402
from tests.synthetic_hill_survey import DEC, INC, LINE_SPACING, hill_survey, true_field  # noqa: E402


def rms(a):
    return float(np.sqrt(np.mean(np.square(a))))


x, y, z, line_id, anomaly = hill_survey(noise_nt=0.3)
z_ref = float(np.median(z))
truth = true_field(x, y, np.full(len(x), z_ref))
t0 = time.time()
model = fit_height_normalization(x, y, z, anomaly, INC, DEC, LINE_SPACING)
seconds = time.time() - t0
corr = model.correction(x, y, z)
before, after = anomaly - truth, anomaly + corr - truth
summary = {"code_version": code_version(), "run_at": time.strftime("%Y-%m-%d %H:%M"),
           "synthetic": "backend/tests/synthetic_hill_survey.py (측선 50 m, 대지 고도 50 m, 지형 기복 ±30 m, 잡음 0.3 nT)",
           "n_points": int(len(x)), "altitude_range_m": [float(z.min()), float(z.max())], "z_ref_m": z_ref,
           "rms_error_before_nt": rms(before), "rms_error_after_nt": rms(after), "ratio": rms(after) / rms(before),
           "max_abs_error_before_nt": float(np.abs(before).max()), "max_abs_error_after_nt": float(np.abs(after).max()),
           "fit_rms_nt": float(model.fit_rms_nt), "n_layers": len(model.layers), "fit_seconds": round(seconds, 1)}

fig, axes = plt.subplots(1, 3, figsize=(15, 4.9))
lim = float(np.percentile(np.abs(before), 99))
specs = [(z, f"센서 고도: {z.min():.0f} ~ {z.max():.0f} m (지형을 따라 비행)", "고도 (m)", "terrain", None),
         (before, f"정규화 전: 기준 고도의 참값과의 차 (rms {rms(before):.2f} nT)", "nT", "RdBu_r", lim),
         (after, f"정규화 후 (rms {rms(after):.2f} nT)", "nT", "RdBu_r", lim)]
for ax, (v, title, unit, cmap, m) in zip(axes, specs):
    kw = {"vmin": -m, "vmax": m} if m else {}
    sc = ax.scatter(x[::2] / 1000, y[::2] / 1000, c=v[::2], s=14, marker="s", cmap=cmap, linewidth=0, rasterized=True, **kw)
    ax.set_title(title, fontsize=11)
    ax.set_xlabel("동 (km)"); ax.set_aspect("equal")
    cb = plt.colorbar(sc, ax=ax, fraction=0.046, pad=0.03)
    cb.set_label(unit, fontsize=9)
axes[0].set_ylabel("북 (km)")
fig.tight_layout()
fig.savefig(FIG / "method_height_norm.png", dpi=DPI)
plt.close(fig)
(FIG / "methods_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
log("done:", json.dumps(summary, ensure_ascii=False))
