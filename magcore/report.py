"""Generates a human-readable Markdown processing report summarizing every
step actually applied to a project - what corrections ran, their key
numbers, and (if computed) grid/inversion/Euler results. Markdown rather
than PDF: no extra native-dependency PDF library needed, it's portable
(opens in any text editor, renders on GitHub), and any user who wants a
PDF can convert it in one step (browser print, pandoc, etc)."""
from __future__ import annotations

from datetime import datetime, timezone


def _fmt(value, digits=2, unit="") -> str:
    if value is None:
        return "N/A"
    if isinstance(value, float):
        return f"{value:.{digits}f}{unit}"
    return f"{value}{unit}"


def generate_report_markdown(
    drone_summary: dict | None,
    base_summary: dict | None,
    process_summary: dict | None,
    last_params: dict | None,
    inversion_summary: dict | None,
    euler_summary: dict | None,
    target_summary: dict | None = None,
    repeatability_summary: dict | None = None,
    multiscale_edges_summary: dict | None = None,
    qc_certificate: dict | None = None,
    candidate_notes: list | None = None,
    repeat_pass_summary: dict | None = None,
    geology_stats: dict | None = None,
) -> str:
    lines: list[str] = []
    lines.append("# 드론 자력탐사 자료 처리 보고서")
    lines.append("")
    lines.append(f"생성 시각: {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    lines.append("")

    lines.append("## 1. 원본 자료")
    lines.append("")
    if drone_summary:
        lines.append(f"- 드론 자력 포인트 수: {drone_summary.get('n_points')}")
        tr = drone_summary.get("time_range") or [None, None]
        lines.append(f"- 비행 시간범위: {tr[0]} ~ {tr[1]}")
        mr = drone_summary.get("mag_range") or [None, None]
        lines.append(f"- 원시 자력값 범위: {_fmt(mr[0])} ~ {_fmt(mr[1])} nT")
    else:
        lines.append("- 드론 자료 없음")
    lines.append("")
    if base_summary:
        lines.append(f"- 베이스(일변화) 포인트 수: {base_summary.get('n_points')}")
        tr = base_summary.get("time_range") or [None, None]
        lines.append(f"- 베이스 시간범위: {tr[0]} ~ {tr[1]}")
    else:
        lines.append("- 베이스 자료 없음")
    lines.append("")

    if not process_summary:
        lines.append("_자료 처리가 아직 실행되지 않았습니다._")
        return "\n".join(lines) + "\n"

    # The settings as JSON run to about 190 lines - two screens between the
    # survey summary and the first result when they sat here. A reader wants
    # what was applied (section 3); the full settings are for rerunning the
    # processing, so they go to the end as an appendix.
    lines.append("## 2. 처리 파라미터")
    lines.append("")
    lines.append("- 실제로 적용된 보정과 그 값은 아래 **3. 적용된 보정**에 있습니다.")
    lines.append("- 같은 처리를 다시 하는 데 필요한 설정 전체는 보고서 끝의 **부록. 처리 파라미터 전체 (JSON)**에 있습니다.")
    lines.append("")

    lines.append("## 3. 적용된 보정")
    lines.append("")

    gl = process_summary.get("gps_mag_lag")
    if gl and gl.get("lag_seconds"):
        lines.append(f"- **GPS-자력계 시간 오프셋 보정**: {gl['lag_seconds']}초 적용 (경계 {gl['n_points_dropped']}개 포인트 제외)")
    else:
        lines.append("- GPS-자력계 시간 오프셋 보정: 미적용")

    dsp = process_summary.get("despike")
    if dsp and dsp.get("enabled"):
        lines.append(f"- **스파이크 제거**: {dsp['n_spikes_removed']}개 제거 ({_fmt(dsp['pct_spikes_removed'])}%)")
    else:
        lines.append("- 스파이크 제거: 미적용")

    hec = process_summary.get("heading_effect_calibration")
    if hec and hec.get("enabled") and hec.get("applied"):
        source_label = "업로드된 캘리브레이션 비행" if hec.get("calibration_source") == "uploaded_file" else "측선 턴 구간 자동 추출"
        q = hec.get("quality_check") or {}
        quality_label = "PASS" if hec.get("quality_pass") else "FAIL (신뢰도 낮음)"
        lines.append(
            f"- **헤딩효과 캘리브레이션 보정** (Zhang et al. 2022, 자료 출처: {source_label}): "
            f"캘리브레이션 {hec.get('n_calibration_points')}개 포인트로 측선 {hec.get('n_survey_points_corrected')}개 포인트 보정 "
            f"({_fmt(hec.get('pct_survey_points_corrected'))}%, 평균 보정량 {_fmt(hec.get('mean_abs_correction_nt'))} nT, "
            f"외삽 {hec.get('n_survey_points_extrapolated')}개)"
        )
        if q.get("available"):
            lines.append(
                f"  - 캘리브레이션 품질 검증(교차검증): {quality_label} — 잔차 표준편차 {_fmt(q.get('residual_std_nt'))} nT "
                f"(기준값 {_fmt(hec.get('quality_threshold_nt'))} nT, peak-to-peak {_fmt(q.get('residual_p2p_nt'))} nT)"
            )
        if hec.get("coverage_warning"):
            lines.append(f"  - ⚠ {hec['coverage_warning']}")
    elif hec and hec.get("enabled") and hec.get("reason"):
        lines.append(f"- 헤딩효과 캘리브레이션 보정: 미적용 ({hec['reason']})")
    elif hec and hec.get("enabled"):
        lines.append("- 헤딩효과 캘리브레이션 보정: 미적용 (캘리브레이션 자료 없음)")
    else:
        lines.append("- 헤딩효과 캘리브레이션 보정: 미적용")

    sw = process_summary.get("sway_detection")
    if sw and sw.get("enabled") and sw.get("available"):
        lines.append(
            f"- **IMU 흔들림(스웨이) 검출**: {sw.get('n_points_excluded')}개 포인트 제외 "
            f"({_fmt(sw.get('pct_points_flagged'))}%, 신호: {sw.get('signal_used')})"
        )
    elif sw and sw.get("enabled"):
        lines.append("- IMU 흔들림(스웨이) 검출: 사용 설정됨이나 원본 파일에 자이로/가속도 데이터 없음 (미적용)")
    else:
        lines.append("- IMU 흔들림(스웨이) 검출: 미적용")

    base_qc = process_summary.get("base_qc")
    if base_qc:
        lines.append(
            f"- **베이스 자료 QC**: 설치구간 {base_qc.get('n_trimmed_start')}건, 회수구간 {base_qc.get('n_trimmed_end')}건 트림, "
            f"중간 스파이크 {base_qc.get('n_spikes_removed')}건 제거 "
            f"({base_qc.get('n_points_raw')} → {base_qc.get('n_points_corrected')} 포인트)"
        )

    diurnal = process_summary.get("diurnal")
    if diurnal:
        overlap_note = "정상 (비행-베이스 시간 겹침)" if diurnal.get("has_overlap") else "⚠ 베이스와 비행 시간이 겹치지 않음"
        lines.append(f"- **일변화 보정**: {overlap_note}, 기준값 {_fmt(diurnal.get('base_reference_value'))} nT")
        unsupported = diurnal.get("pct_extrapolated") or 0.0
        if diurnal.get("has_overlap") and unsupported > 0.05:
            lines.append(
                f"  - ⚠ 측점의 {unsupported:.1f}%는 베이스 기록이 없는 시간(기록 시작 전·종료 후, 또는 기록 중간의 10분 넘는 공백)에 "
                "측정되었습니다 - 그 구간의 일변화 보정값은 앞뒤 기록을 이어 붙인 것이라 근거가 없습니다."
            )

    hc = process_summary.get("heading_correction")
    if hc and hc.get("applied"):
        lines.append(f"- **헤딩(비행방향) 보정**: 오프셋 {_fmt(hc.get('offset_nt'))} nT (매칭 {hc.get('n_matched_pairs')}쌍 중 조용한 {hc.get('n_quiet_pairs')}쌍 사용)")
    elif hc:
        lines.append(f"- 헤딩 보정: 미적용 ({hc.get('reason') or '해당 없음'})")

    cl = process_summary.get("crossover_leveling")
    if cl and cl.get("applied"):
        lines.append(
            f"- **타이라인(교차점) 보정**: 측선 {cl.get('n_survey_lines_corrected')}개 보정, "
            f"교차점 {cl.get('n_crossovers')}개, RMS {_fmt(cl.get('rms_before_nt'))} → {_fmt(cl.get('rms_after_nt'))} nT"
        )
    elif cl:
        lines.append(f"- 타이라인 보정: 미적용 ({cl.get('reason') or '해당 없음'})")

    hn = process_summary.get("height_normalization")
    if hn and hn.get("applied"):
        alt = hn.get("altitude") or {}
        cs = hn.get("correction_stats") or {}
        ratio = hn.get("misfit_ratio")
        lines.append(
            f"- **비행 고도 정규화**: 측점 고도 {_fmt(alt.get('min_m'), 1)}~{_fmt(alt.get('max_m'), 1)} m"
            f"(표준편차 {_fmt(alt.get('std_m'), 1)} m)의 값을 기준 고도 {_fmt(hn.get('z_ref_m'), 1)} m로 통일. "
            f"등가층 쌍극자 {hn.get('n_sources')}개, 맞춤 오차 {_fmt(hn.get('fit_rms_nt'))} nT rms"
            + (f" (자료 변동의 {_fmt(100 * ratio, 0)}%)" if ratio is not None else "")
            + f", 보정량 중앙값 {_fmt(cs.get('median_abs_nt'))} nT, 최대 {_fmt(cs.get('max_abs_nt'))} nT"
        )
        for warning in hn.get("warnings") or []:
            lines.append(f"  - ⚠ {warning}")
    else:
        lines.append("- 비행 고도 정규화: 미적용")

    nq = process_summary.get("noise_qc")
    if nq and nq.get("available"):
        lines.append(
            f"- **노이즈 QC (정규화 4th/8th difference)**: 전체 RMS 4th={_fmt(nq.get('overall_rms_4th_diff_nt'), 3)} nT, "
            f"8th={_fmt(nq.get('overall_rms_8th_diff_nt'), 3)} nT (샘플링 {_fmt(nq.get('sample_rate_hz'), 1)} Hz, "
            f"기준참고값 {_fmt(nq.get('reference_threshold_4th_diff_nt'), 3)} nT) - 이상 측선 {nq.get('n_lines_flagged')}개 플래그됨"
        )
    else:
        lines.append("- 노이즈 QC (4th/8th difference): 미적용")

    sq = process_summary.get("sampling_qc")
    if sq and sq.get("available"):
        lines.append(
            f"- **샘플링 거리 QC**: 중앙값 {_fmt(sq.get('median_distance_m'))} m, 최대 {_fmt(sq.get('max_distance_m'))} m "
            f"(허용기준 {_fmt(sq.get('gap_tolerance_m'), 0)} m 초과 구간 {sq.get('n_gaps_exceeding_tolerance')}개, "
            f"{_fmt(sq.get('pct_gaps_exceeding_tolerance'))}%)"
        )

    flc = process_summary.get("file_level_check")
    if flc and flc.get("available"):
        if flc.get("flagged_any"):
            offenders = ", ".join(
                f"파일#{f['source_file_index']} ({_fmt(f['deviation_nt'])} nT)" for f in flc["files"] if f["flagged"]
            )
            lines.append(f"- ⚠ **파일 간 레벨 불일치** (같은 곳을 겹쳐 난 구간에서 비교): {offenders} - 베이스 위치 변경 등 확인 필요")
        elif flc.get("n_compared", flc.get("n_files")) == 0:
            lines.append(f"- 파일 간 레벨 불일치: 비교 불가 ({flc.get('n_files')}개 파일 중 같은 곳을 겹쳐 난 파일이 없음)")
        else:
            lines.append(
                f"- 파일 간 레벨 불일치: 없음 ({flc.get('n_files')}개 파일 중 같은 곳을 겹쳐 난 "
                f"{flc.get('n_compared', flc.get('n_files'))}개를 겹친 구간에서 비교)"
            )
    lines.append("")

    lines.append("## 4. 측선 판별 결과")
    lines.append("")
    lines.append(f"- 총 포인트 수: {process_summary.get('n_points')}")
    lines.append(f"- 검출된 측선 수: {process_summary.get('n_lines')}")
    lines.append(f"- 유효(사용) 포인트 수: {process_summary.get('n_kept')}")
    lines.append(f"- 자동 제외 포인트 수: {process_summary.get('n_excluded_auto')}")
    lines.append(f"- 수동 포함/제외: +{process_summary.get('n_manual_included')} / -{process_summary.get('n_manual_excluded')}")
    lines.append(f"- 주 측선 방향: {_fmt(process_summary.get('dominant_azimuth_deg'))}°")
    lines.append(f"- 측선 간격: {_fmt(process_summary.get('line_spacing_m'))} m")
    lines.append(f"- 복각(Inclination): {_fmt(process_summary.get('inclination_deg'))}°, 편각(Declination): {_fmt(process_summary.get('declination_deg'))}°")
    lines.append("")

    lines.append("## 5. 자력값 통계 (유효 포인트 기준)")
    lines.append("")
    for label, key in [("자력 이상 (nT)", "anomaly_stats"), ("TMI (nT)", "tmi_stats")]:
        stats = process_summary.get(key)
        if stats:
            lines.append(f"- **{label}**: min {_fmt(stats.get('min'))}, max {_fmt(stats.get('max'))}, mean {_fmt(stats.get('mean'))}, std {_fmt(stats.get('std'))}")
    lines.append("")

    # ------------------------------------------------ what the operator did
    # to the data by hand, and what the survey's own repeats say. These
    # are the parts of a delivery a reviewer asks about first, because
    # they are the parts that were decided rather than computed.
    removals = process_summary.get("source_removals") or []
    rp = process_summary.get("repeat_pass_leveling") or {}
    if removals or candidate_notes or repeat_pass_summary or rp.get("applied"):
        lines.append("## 5-1. 편집 및 레벨링 이력")
        lines.append("")
        if repeat_pass_summary:
            n_pairs = repeat_pass_summary.get("n_pairs", 0)
            if n_pairs:
                lines.append(
                    f"- **재비행 구간 비교**: {n_pairs}쌍, 총 {repeat_pass_summary.get('total_overlap_m', 0) / 1000:.2f} km. "
                    f"레벨 차이 중앙값 {_fmt(repeat_pass_summary.get('median_offset_nt'))} nT"
                    + (f" → 보정 후 {_fmt(repeat_pass_summary.get('median_offset_after_nt'))} nT" if repeat_pass_summary.get('median_offset_after_nt') is not None else "")
                    + f", 상수 보정 후 잔차(반복도) {_fmt(repeat_pass_summary.get('median_residual_rms_nt'))} nT rms"
                )
            else:
                lines.append("- 재비행 구간 비교: 같은 구간을 두 번 비행한 자료 없음")
        if rp.get("applied"):
            offsets = rp.get("offsets") or {}
            lines.append(
                "- **비행 간 레벨 보정 적용**: "
                + ", ".join(f"비행 {k} {float(v):+.2f} nT" for k, v in offsets.items())
            )
        if removals:
            lines.append(f"- **지상 구조물 모델 차감**: {len(removals)}건")
            lines.append("")
            lines.append("| # | 쌍극자 수 | 깊이(m) | 맞춤 오차(nT) | 자료 변동(nT) | 최대 차감(nT) | 경고 |")
            lines.append("|---|---|---|---|---|---|---|")
            for i, r in enumerate(removals, start=1):
                warn = "; ".join(r.get("warnings") or []) or "-"
                lines.append(
                    f"| {i} | {r.get('n_sources')} | {_fmt(r.get('depth_m'), 1)} | {_fmt(r.get('fit_rms_nt'), 1)} | "
                    f"{_fmt(r.get('data_rms_nt'), 0)} | {_fmt(r.get('peak_model_nt'), 0)} | {warn} |"
                )
            lines.append("")
        n_smoothed = process_summary.get("n_manual_smoothed")
        if n_smoothed:
            lines.append(f"- 측선방향 보간으로 대체한 측점: {n_smoothed}개")
        if candidate_notes:
            labels = {"structure": "지상구조물", "geology": "지질", "hold": "보류"}
            lines.append(f"- **이상 후보 판정 이력**: {len(candidate_notes)}건")
            lines.append("")
            lines.append("| 위도 | 경도 | 판정 | 첨두(nT) | 깊이(m) | 자화 | 제거 방식 | 메모 |")
            lines.append("|---|---|---|---|---|---|---|---|")
            for n in sorted(candidate_notes, key=lambda n: n.get("decided_at", 0.0)):
                mag = {"induced": "유도", "remanent": "잔류", "unclear": "보류"}.get(n.get("magnetization"), "-")
                method = {"model": "모델 차감", "interpolate": "보간"}.get(n.get("removed_method"), "-")
                lines.append(
                    f"| {_fmt(n.get('lat'), 5)} | {_fmt(n.get('lon'), 5)} | {labels.get(n.get('verdict'), n.get('verdict'))} | "
                    f"{_fmt(n.get('peak_anomaly_nt'), 0)} | {_fmt(n.get('depth_m'), 0)} | {mag} | {method} | {n.get('note') or ''} |"
                )
            lines.append("")
        lines.append("")

    if geology_stats and geology_stats.get("units"):
        lines.append("## 5-2. 지질 단위별 자력 이상 통계")
        lines.append("")
        rep = geology_stats.get("report") or {}
        lines.append(
            f"- 출처: KIGAM 지오빅데이터 오픈플랫폼 지질도 1:{geology_stats.get('scale', '50k').replace('k', '000').replace('m', ',000,000')}"
            f" (도폭: {', '.join(rep.get('sheets') or []) or '-'}), 측점 {rep.get('n_points')}개 중 지질도 밖 {rep.get('n_outside')}개"
        )
        lines.append("")
        lines.append("| 기호 | 암상 | 시대 | 측점 | 측선 | 평균(nT) | 표준편차(nT) | 중앙값(nT) | P10~P90(nT) | 해석신호 |")
        lines.append("|---|---|---|---|---|---|---|---|---|---|")
        for u in geology_stats["units"]:
            lines.append(
                f"| {u['symbol']} | {u['name']} | {u.get('age') or '-'} | {u['n_points']} | {u['n_lines']} | "
                f"{_fmt(u['mean_nt'], 1)} | {_fmt(u['std_nt'], 1)} | {_fmt(u['median_nt'], 1)} | "
                f"{_fmt(u['p10_nt'], 0)}~{_fmt(u['p90_nt'], 0)} | {_fmt(u.get('mean_signal'), 3) if u.get('mean_signal') is not None else '-'} |"
            )
        lines.append("")

    line_rows = process_summary.get("lines") or []
    if line_rows:
        lines.append("## 6. 측선별 요약")
        lines.append("")
        lines.append("| 측선 | 포인트 수 | 길이(m) | 방향그룹 | 헤딩보정(nT) |")
        lines.append("|---|---|---|---|---|")
        for l in line_rows:
            lines.append(
                f"| #{l.get('line_id')} | {l.get('n_points')} | {_fmt(l.get('length_m'), 0)} | "
                f"{l.get('heading_group') or '-'} | {_fmt(l.get('heading_shift_nt'))} |"
            )
        lines.append("")

    if inversion_summary:
        lines.append("## 7. 3차원 역산 결과")
        lines.append("")
        lines.append(f"- 관측점 수: {inversion_summary.get('n_obs')}, 활성 셀 수: {inversion_summary.get('n_active_cells')}")
        lines.append(f"- RMS 오차: {_fmt(inversion_summary.get('rms_misfit_nt'))} nT")
        lines.append(f"- 셀 크기: {_fmt(inversion_summary.get('cell_size_m'))} m, 레이어 수: {inversion_summary.get('n_layers')}")
        lines.append(f"- 탐사 심도: {_fmt(inversion_summary.get('depth_extent_m'))} m")
        if inversion_summary.get("resolution_warning"):
            lines.append(f"- ⚠ {inversion_summary['resolution_warning']}")
        if (inversion_summary.get("remanence_check") or {}).get("warning"):
            lines.append(f"- ⚠ {inversion_summary['remanence_check']['warning']}")
        lines.append("")

    if euler_summary:
        lines.append("## 8. 오일러 디컨볼루션 결과")
        lines.append("")
        lines.append(f"- 구조지수: {euler_summary.get('structural_index')}")
        lines.append(f"- 해의 개수: {euler_summary.get('n_solutions')}")
        if euler_summary.get("n_low_confidence"):
            lines.append(f"- 그중 보간에 기댄 해(신뢰도 {euler_summary.get('low_confidence_threshold')} 미만): {euler_summary['n_low_confidence']}개")
        if euler_summary.get("altitude_warning"):
            lines.append(f"- ⚠ {euler_summary['altitude_warning']}")
        ds = euler_summary.get("depth_stats")
        if ds:
            lines.append(f"- 추정 심도 범위: {_fmt(ds.get('min'))} ~ {_fmt(ds.get('max'))} m (평균 {_fmt(ds.get('mean'))} m)")
        lines.append("")

    if target_summary:
        lines.append("## 9. 근지표 표적탐지 결과 (쌍극자 피팅)")
        lines.append("")
        lines.append(
            "⚠ 쌍극자 모멘트는 상대적인 철질량 크기 등급일 뿐이며, 자력탐사만으로 표적의 종류(지뢰/포탄/전차 등)를 "
            "특정할 수 없습니다. 최소금속 물체는 신호가 거의 없어 탐지되지 않을 수 있습니다. 실제 위치 확인·처리는 "
            "반드시 전문 인력이 현장에서 검증해야 합니다."
        )
        lines.append("")
        lines.append(f"- 탐지된 표적 후보 수: {target_summary.get('n_targets')}")
        lines.append(f"- 진폭 임계값: {_fmt(target_summary.get('amplitude_threshold_nt'))} nT, 탐지 격자 크기: {_fmt(target_summary.get('cell_size_m'))} m")
        targets = target_summary.get("targets") or []
        if targets:
            lines.append("")
            lines.append("| 위도 | 경도 | 심도(m) | 쌍극자모멘트(A·m²) | 크기등급 | 첨두이상(nT) | 적합도 |")
            lines.append("|---|---|---|---|---|---|---|")
            for t in targets:
                lines.append(
                    f"| {_fmt(t.get('lat'), 5)} | {_fmt(t.get('lon'), 5)} | {_fmt(t.get('depth_m'))} | "
                    f"{_fmt(t.get('moment_am2'))} | {t.get('size_class')} | {_fmt(t.get('peak_anomaly_nt'))} | "
                    f"{_fmt(t.get('fit_quality'))} |"
                )
        lines.append("")

    if repeatability_summary and repeatability_summary.get("available"):
        lines.append("## 10. 반복측선(Repeatability) 분석 결과")
        lines.append("")
        lines.append(
            f"- 반복 그룹 수: {repeatability_summary.get('n_groups')}, 총 통과 횟수: {repeatability_summary.get('n_passes_total')}"
        )
        lines.append(
            f"- 전체 노이즈 봉투: 1σ {_fmt(repeatability_summary.get('overall_noise_1sigma_nt'))} nT, "
            f"2σ {_fmt(repeatability_summary.get('overall_noise_2sigma_nt'))} nT, "
            f"3σ {_fmt(repeatability_summary.get('overall_noise_3sigma_nt'))} nT"
        )
        lines.append("")

    if multiscale_edges_summary and multiscale_edges_summary.get("n_points"):
        lines.append("## 11. 멀티스케일 엣지 검출(Worming) 결과")
        lines.append("")
        lines.append(
            f"- 검출된 엣지 포인트 수: {multiscale_edges_summary.get('n_points')} "
            f"(상향연속 고도: {multiscale_edges_summary.get('heights_m')})"
        )
        lines.append("")

    if qc_certificate:
        overall = {"pass": "✅ PASS", "fail": "❌ FAIL", "not_evaluated": "평가 불가"}.get(qc_certificate.get("overall_status"), "-")
        lines.append("## 12. 표준 QC 인증서")
        lines.append("")
        lines.append(f"- **종합 결과: {overall}** ({qc_certificate.get('n_pass')} PASS / {qc_certificate.get('n_fail')} FAIL / {qc_certificate.get('n_not_evaluated')} 평가 불가)")
        lines.append("")
        lines.append("| 항목 | 측정값 | 허용기준 | 결과 | 비고 |")
        lines.append("|---|---|---|---|---|")
        status_label = {"pass": "PASS", "fail": "FAIL", "not_evaluated": "평가 불가"}
        for c in qc_certificate.get("criteria", []):
            value = c["value"]
            value_str = f"{_fmt(value)}{c['unit']}" if isinstance(value, float) else ("N/A" if value is None else f"{value}{c['unit']}")
            threshold = c["threshold"]
            threshold_str = "-" if threshold is None else (f"{_fmt(threshold)}{c['unit']}" if isinstance(threshold, float) else str(threshold))
            lines.append(f"| {c['name']} | {value_str} | {threshold_str} | {status_label.get(c['status'], c['status'])} | {c['detail']} |")
        lines.append("")

    import json

    lines.append("## 부록. 처리 파라미터 전체 (JSON)")
    lines.append("")
    lines.append("```json")
    lines.append(json.dumps(last_params or {}, ensure_ascii=False, indent=2))
    lines.append("```")
    lines.append("")

    return "\n".join(lines) + "\n"
