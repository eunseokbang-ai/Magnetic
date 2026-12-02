// "청양 베이스 자료 이용": which files of a picked folder are observatory
// data, and how the result reads back.
//
// A geomagnetic observatory hands out one IAGA-2002 file per day, named
// like cyg20261103pmin.min (1-minute) or cyg20261103psec.sec (1-second).
// A folder picker returns everything under the folder, subfolders
// included, so only these are sent; the server reads the format itself and
// names anything it could not use.
const OBSERVATORY_FILE = /\.(min|sec)$/i;

export function isObservatoryFileName(name) {
  return OBSERVATORY_FILE.test(name || "");
}

export function pickObservatoryFiles(fileList) {
  const all = Array.from(fileList || []);
  const files = all.filter((f) => isObservatoryFileName(f.name));
  files.sort((a, b) => a.name.localeCompare(b.name));
  return { files, nIgnored: all.length - files.length };
}

// The day list of an uploaded folder as short text: "11-03, 11-10 ~ 11-12"
// (consecutive days are joined).
export function describeDays(days) {
  const dates = (days || []).map((d) => d.date).sort();
  const runs = [];
  for (const iso of dates) {
    const last = runs[runs.length - 1];
    if (last && Date.parse(iso) - Date.parse(last[1]) === 86400000) last[1] = iso;
    else runs.push([iso, iso]);
  }
  const short = (iso) => iso.slice(5);
  return runs.map(([a, b]) => (a === b ? short(a) : `${short(a)} ~ ${short(b)}`)).join(", ");
}

// The name the joined record is saved under: the observatory code and the
// first and last day, e.g. cyg_base_20261103_20261112.csv (the server
// builds the same name - project_observatory.py::export_observatory_files_csv).
export function observatoryCsvName(source) {
  const days = (source?.days || []).map((d) => d.date.replaceAll("-", "")).sort();
  const code = (source?.iaga_code || "observatory").toLowerCase();
  if (days.length === 0) return `${code}_base.csv`;
  const span = days.length === 1 ? days[0] : `${days[0]}_${days[days.length - 1]}`;
  return `${code}_base_${span}.csv`;
}

// What the user has to know before processing: flight days the folder does
// not cover, days with holes, days where the scalar record was set aside.
export function observatoryWarnings(summary) {
  const out = [];
  const source = summary?.source || {};
  const uncovered = (summary?.flight_coverage || []).filter((c) => c.covered_frac < 0.99);
  if (uncovered.length > 0) {
    out.push({
      level: "error",
      text:
        `비행한 날 중 베이스 자료가 모자란 날: ${uncovered
          .map((c) => `${c.date.slice(5)} (${Math.round(c.covered_frac * 100)}%)`)
          .join(", ")} — ${
          source.downloaded
            ? "자료 서버에 그 날짜가 아직 없거나 연결이 끊겼습니다. 잠시 뒤 다시 내려받거나, 직접 받은 파일이 있으면 폴더 선택으로 넣으세요."
            : "그 날짜 파일을 폴더에 넣고 다시 선택하세요."
        }`,
    });
  }
  if ((source.dates_not_available || []).length > 0) {
    out.push({
      level: "warn",
      text: `자료 서버에서 받지 못한 날: ${source.dates_not_available.map((d) => d.slice(5)).join(", ")} (추정해서 채우지 않았습니다)`,
    });
  }
  for (const d of source.days || []) {
    if (d.coverage_frac != null && d.coverage_frac < 0.95) {
      out.push({ level: "warn", text: `${d.date.slice(5)}: 하루 중 ${Math.round(d.coverage_frac * 100)}%만 기록되어 있습니다 (결측).` });
    }
    if (d.scalar_disagreement) {
      out.push({
        level: "warn",
        text:
          `${d.date.slice(5)}: 파일의 총자력(F) 값이 같은 파일의 X·Y·Z 성분과 최대 ` +
          `${d.scalar_disagreement.max_nt.toFixed(1)} nT 어긋나 있어(스칼라 센서 교란), 이 날은 X·Y·Z로 계산한 총자력을 사용했습니다.`,
      });
    }
  }
  const filled = (source.days || []).filter((d) => d.n_filled_from_vector > 0);
  if (filled.length > 0) {
    out.push({
      level: "info",
      text: `총자력(F) 값이 빠진 구간을 같은 파일의 X·Y·Z로 메운 날: ${filled.map((d) => `${d.date.slice(5)} (${d.n_filled_from_vector}개)`).join(", ")}`,
    });
  }
  if ((source.files_not_used || []).length > 0) {
    out.push({ level: "info", text: `같은 날의 더 촘촘한 파일이 있어 쓰지 않은 파일: ${source.files_not_used.join(", ")}` });
  }
  if ((source.files_skipped || []).length > 0) {
    out.push({ level: "info", text: `관측소 자료 형식이 아니어서 건너뛴 파일: ${source.files_skipped.map((f) => f.name).join(", ")}` });
  }
  return out;
}
