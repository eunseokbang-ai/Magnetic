"""The processing report with its figures: what the project draws of
itself, and the Word / HTML / PDF documents made of that - see
magcore/report_document.py. Part of store.Project.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from magcore import progress
from magcore.report_document import grid_figure, label, lines_figure, series_figure, to_docx, to_html, to_pdf

from magcore.inversion import near_surface_susceptibility

from .models import GridRequest, TransformRequest
from .project_common import ProjectError, _as_job
from .project_grids import SCREEN_DERIVED_FIELDS, SCREEN_GRID_FIELDS, _CONTINUATION_TRANSFORMS

# A report map does not need the screen's finest grid, and a 10 Hz survey
# over several km2 at 2 m cells is millions of them: the cell is a quarter
# of the line spacing, coarsened until the grid fits this many cells.
REPORT_MAX_CELLS = 600_000


class ReportMixin:
    def _report_cell_size(self) -> float:
        cell = max(2.0, float(self.line_spacing_m or 20.0) / 4.0)
        active = self.processed.loc[self._active_mask()]
        area = float(np.ptp(active["x"])) * float(np.ptp(active["y"]))
        while area / (cell * cell) > REPORT_MAX_CELLS:
            cell *= 1.5
        return round(cell, 1)

    def _report_grid_settings(self) -> tuple[dict, bool]:
        """The grid settings the report's maps are made with, and whether
        they are the screen's. With a grid made on the map they are that
        grid's (Project.screen_grid_settings): its cell size,
        interpolation, background removal and derivative options. With
        none made yet they are the defaults of a grid request at the
        report's own cell size (_report_cell_size)."""
        saved = {k: v for k, v in (self.screen_grid_settings or {}).items() if k in SCREEN_GRID_FIELDS + SCREEN_DERIVED_FIELDS}
        if saved.get("cell_size_m"):
            return TransformRequest(transform="as", **saved).model_dump(include=set(SCREEN_GRID_FIELDS + SCREEN_DERIVED_FIELDS)), True
        defaults = TransformRequest(transform="as", cell_size_m=self._report_cell_size())
        return defaults.model_dump(include=set(SCREEN_GRID_FIELDS + SCREEN_DERIVED_FIELDS)), False

    def _report_conditions(self, settings: dict, from_screen: bool, transform: str | None = None) -> str:
        """One sentence for a caption: what this map was made with."""
        method = {"linear": "선형 보간", "nearest": "최근접 보간", "cubic": "3차 보간", "spline": "스플라인 보간", "minimum_curvature": "최소곡률", "boxing": "박스 평균"}.get(settings["method"], settings["method"])
        ko = [f"셀 {settings['cell_size_m']:g} m", method]
        en = [f"cell {settings['cell_size_m']:g} m", f"{settings['method']} interpolation"]
        if settings.get("max_distance_m"):
            ko.append(f"보간 반경 {settings['max_distance_m']:g} m"); en.append(f"search radius {settings['max_distance_m']:g} m")
        if not settings.get("along_line_smooth", True):
            ko.append("측선방향 평활 없음"); en.append("no along-line smoothing")
        removal = settings.get("regional_removal", "none")
        if removal != "none":
            name = {"level": "수준(중앙값)", "plane": "1차 추세면", "quadratic": "2차 추세면"}[removal]
            ko.append(f"광역 배경 제거: {name}"); en.append(f"regional removed: {removal}")
        if settings.get("microlevel_pre_apply"):
            ko.append("마이크로레벨링 적용"); en.append("micro-levelled")
        if transform is not None:
            # what actually ran, as the screen's own notes report it - an
            # option can be on and still not apply to this transform
            req = TransformRequest(transform=transform, value="anomaly", **settings)
            cell_m = float(settings["cell_size_m"])
            if self._rtp_derivation_report(req).get("applied"):
                ko.append("RTP한 격자에서 계산"); en.append("computed from the RTP grid")
            if req.equivalent_source_factor and transform in _CONTINUATION_TRANSFORMS and self._equivalent_source_depth(req, cell_m) is not None:
                ko.append(f"등가 소스층(측선 간격의 {req.equivalent_source_factor:g}배 깊이)")
                en.append(f"equivalent-source layer ({req.equivalent_source_factor:g} line spacings deep)")
            if self._presmooth_report(req, cell_m).get("applied"):
                ko.append("측선직각 평활"); en.append("across-line pre-smoothing")
            if req.boundary_margin_mode == "mask":
                ko.append("경계 여백 가림"); en.append("edge margin masked")
        source_ko = "지도에서 마지막으로 만든 격자와 같은 조건" if from_screen else "지도에서 격자를 만든 적이 없어 기본 조건"
        source_en = "as last gridded on the map" if from_screen else "defaults; no grid was made on the map"
        return label(f"조건({source_ko}): {', '.join(ko)}.", f"Made with ({source_en}): {', '.join(en)}.")

    def report_figures(self) -> list[dict]:
        """The maps of this project a report needs, each as {key, title,
        caption, png, after}: `after` is the report section it belongs
        under. Drawn from the data as it stands now, through the code the
        screen's own grids go through, with the settings of the grid last
        put on the map (see _report_grid_settings) - so a map in the report
        is the map that was looked at, and each caption says with what it
        was made. Only those the project can support (no RTP without a
        field direction, no base station plot without a base record)."""
        if self.processed is None:
            raise ProjectError("자료 처리를 먼저 실행하세요.")
        df = self.processed
        active = self._active_mask().to_numpy()
        settings, from_screen = self._report_grid_settings()
        cell = settings["cell_size_m"]
        figures: list[dict] = []
        grid_req = GridRequest(value="anomaly", **{k: v for k, v in settings.items() if k in SCREEN_GRID_FIELDS})

        def derived(transform: str):
            """A derived grid as the screen makes it, and the grid it lies on."""
            return self._export_values(TransformRequest(transform=transform, value="anomaly", **settings), True)

        def made_with(transform: str | None = None) -> str:
            return self._report_conditions(settings, from_screen, transform)

        def add(key, title, caption, png, after):
            figures.append({"key": key, "title": title, "caption": caption, "png": png, "after": after})

        progress.report("측선도", 0.05)
        add("lines", label("측선과 측점", "Flight lines and readings"),
            label(f"색은 자력 이상(nT), 회색은 처리에서 제외된 측점(선회·이착륙·수동 제외). 측선 {int(df.loc[active, 'line_id'].nunique())}개, 유효 측점 {int(active.sum()):,}개.",
                  f"Colour: anomaly (nT); grey: readings left out. {int(df.loc[active, 'line_id'].nunique())} lines, {int(active.sum()):,} readings."),
            lines_figure(df["x"].to_numpy(), df["y"].to_numpy(), df["anomaly"].to_numpy(), active, label("측선과 측점", "Flight lines and readings"), "nT"),
            "4.")

        progress.report("격자 보간", 0.2)
        values, grid = self._export_values(grid_req, False)
        removed = settings.get("regional_removal", "none") != "none"
        anomaly_title = label("자력 이상도 (광역 배경 제거)", "Magnetic anomaly (regional removed)") if removed else label("자력 이상도", "Magnetic anomaly")
        add("anomaly", anomaly_title,
            label(f"등치선 포함. 색 범위는 2~98 백분위. {made_with()}", f"With contours. Colour range: 2nd-98th percentile. {made_with()}"),
            grid_figure(values, grid.easting, grid.northing, anomaly_title, "nT", contours=True), "5.")

        if self.inclination_deg is not None:
            progress.report("극자화 변환", 0.4)
            rtp, _ = derived("rtp")
            add("rtp", label("극자화 변환 (RTP)", "Reduction to the pole"),
                label(f"복각 {self.inclination_deg:.1f}°, 편각 {self.declination_deg:.1f}°. 유도자화를 가정한 변환이다. {made_with('rtp')}",
                      f"Inclination {self.inclination_deg:.1f} deg, declination {self.declination_deg:.1f} deg; assumes induced magnetization. {made_with('rtp')}"),
                grid_figure(rtp, grid.easting, grid.northing, label("극자화 변환 (RTP)", "Reduction to the pole"), "nT", contours=True), "5.")
        progress.report("미분 산출물", 0.55)
        asig, _ = derived("as")
        add("as", label("해석신호 (AS)", "Analytic signal"),
            label(f"자화 방향과 무관하게 소스 위에서 커지는 양. {made_with('as')}", f"Peaks over sources whatever their magnetization direction. {made_with('as')}"),
            grid_figure(asig, grid.easting, grid.northing, label("해석신호 (AS)", "Analytic signal"), "nT/m", cmap="magma", symmetric=False), "5.")
        vd, _ = derived("1vd")
        add("1vd", label("1차 수직미분", "First vertical derivative"),
            label(f"얕은 소스와 경계를 강조한다. {made_with('1vd')}", f"Sharpens shallow sources and edges. {made_with('1vd')}"),
            grid_figure(vd, grid.easting, grid.northing, label("1차 수직미분", "First vertical derivative"), "nT/m"), "5.")

        progress.report("격자 신뢰도", 0.7)
        # of the anomaly grid as gridded (the interpolation settings above)
        grid = self._grid_for("anomaly", cell, settings["method"], settings.get("max_distance_m"),
                              settings.get("along_line_smooth", True), settings.get("along_line_smooth_wavelength_m"))
        confidence = self._apply_display_boundary(self._grid_confidence(grid, settings.get("max_distance_m")), grid)
        add("confidence", label("격자 신뢰도", "Grid confidence"),
            label("1 = 측점 바로 위, 0 = 보간에만 의존. 위 지도들을 어디까지 믿을지의 기준.", "1 = on a reading, 0 = interpolation only."),
            grid_figure(confidence, grid.easting, grid.northing, label("격자 신뢰도", "Grid confidence"), "0-1", cmap="RdYlGn", symmetric=False, vmin=0.0, vmax=1.0), "5.")

        if self.base_raw is not None and len(self.base_raw):
            progress.report("베이스 기록", 0.8)
            raw = self.base_raw.sort_values("timestamp")
            series = [(label("기록", "recorded"), _hours(raw["timestamp"]), raw["mag"].to_numpy())]
            if self.base_processed is not None and len(self.base_processed):
                used = self.base_processed.sort_values("timestamp")
                series.append((label("보정에 쓴 값", "used"), _hours(used["timestamp"], raw["timestamp"].min()), used["mag"].to_numpy()))
            add("base", label("베이스(일변화) 기록", "Base station record"),
                label(f"기록 {len(raw):,}점. 가로축은 첫 기록부터의 시간.", f"{len(raw):,} samples; time from the first sample."),
                series_figure(series, label("베이스(일변화) 기록", "Base station record"), label("시간 (h)", "Time (h)"), "nT"), "3.")

        if self.inversion_result is not None:
            progress.report("역산 단면", 0.9)
            result = self.inversion_result
            chi = result.susceptibility
            # only cells with data above them, as on screen (the padding
            # ring outside the survey is solved but is not a result)
            # the first cell under the ground in each column: layer 0 alone
            # is nearly empty when the mesh follows terrain
            top = near_surface_susceptibility(result) if chi.ndim == 3 else None
            stale = self.is_stale("inversion_result")
            if top is not None and np.isfinite(top).any():
                add("inversion", label("역산 자화율 (지표 바로 아래 칸)", "Inverted susceptibility (first cell below ground)"),
                    label("측점 아래 각 지점에서 지표 바로 아래 칸의 값. 유도자화만 가정한 역산이다(보고서의 잔류자화 확인 참조)."
                          + (" 주의: 이 역산은 측점 자료를 마지막으로 바꾸기 전에 계산한 것이다 - 현재 자료로 다시 실행해야 한다." if stale else ""),
                          "The first model cell below the ground at each place. Induced magnetization assumed."
                          + (" Note: computed before the readings were last changed; rerun on the current data." if stale else "")),
                    grid_figure(top, result.mesh.x_centers, result.mesh.y_centers, label("역산 자화율 (지표 바로 아래 칸)", "Inverted susceptibility (first cell below ground)"),
                                "SI", cmap="viridis", symmetric=False), "7.")
        return figures

    def _report_summary_lines(self) -> list[str]:
        s = self.process_summary()
        d = self.drone_summary()
        a = s.get("anomaly_stats") or {}
        boundary = s.get("auto_boundary") or {}
        lines = [
            label(f"측점 {d.get('n_points', 0):,}개 · 측선 {s.get('n_lines')}개 · 유효 측점 {s.get('n_kept', 0):,}개", f"{d.get('n_points', 0):,} readings, {s.get('n_lines')} lines, {s.get('n_kept', 0):,} kept"),
            label(f"비행 시간: {(d.get('time_range') or ['', ''])[0][:19]} ~ {(d.get('time_range') or ['', ''])[1][:19]}", f"Flown: {(d.get('time_range') or ['', ''])[0][:19]} - {(d.get('time_range') or ['', ''])[1][:19]}"),
            label(f"측선 간격 {s.get('line_spacing_m') or 0:.1f} m · 좌표계 EPSG:{s.get('utm_epsg')}", f"Line spacing {s.get('line_spacing_m') or 0:.1f} m, EPSG:{s.get('utm_epsg')}"),
            label(f"자력 이상: {a.get('min', 0):.1f} ~ {a.get('max', 0):.1f} nT (표준편차 {a.get('std', 0):.1f} nT)", f"Anomaly: {a.get('min', 0):.1f} to {a.get('max', 0):.1f} nT (std {a.get('std', 0):.1f} nT)"),
        ]
        if boundary.get("area_km2"):
            lines.append(label(f"조사 면적 {boundary['area_km2']:.3f} km²", f"Area {boundary['area_km2']:.3f} km2"))
        lines.append("")
        lines.append(label("이 PDF는 그림 모음입니다. 보정 내역과 수치 전체는 Word·HTML 보고서에 있습니다.", "Figures only; the full text is in the Word and HTML reports."))
        return lines

    @_as_job("보고서 만들기")
    def generate_report_document(self, fmt: str) -> bytes:
        """The report with figures, as "docx", "html" or "pdf"."""
        if fmt not in ("docx", "html", "pdf"):
            raise ProjectError(f"알 수 없는 보고서 형식입니다: {fmt}")
        with progress.span(0.0, 0.9):
            figures = self.report_figures()
        progress.report("문서 조립", 0.92)
        if fmt == "pdf":
            return to_pdf(self._report_summary_lines(), figures)
        markdown = self.generate_report()
        return to_docx(markdown, figures) if fmt == "docx" else to_html(markdown, figures)


def _hours(timestamps: pd.Series, origin=None) -> np.ndarray:
    origin = timestamps.min() if origin is None else origin
    return ((timestamps - origin).dt.total_seconds() / 3600.0).to_numpy()
