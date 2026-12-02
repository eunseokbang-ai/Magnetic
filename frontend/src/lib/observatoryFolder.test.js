import { describe, expect, it } from "vitest";
import { describeDays, observatoryCsvName, observatoryWarnings, pickObservatoryFiles } from "./observatoryFolder";

describe("observatoryWarnings for a downloaded record", () => {
  it("names the days the service did not have and points at the download, not a folder", () => {
    const summary = {
      source: { downloaded: true, dates_not_available: ["2026-11-12"], days: [{ date: "2026-11-11", coverage_frac: 1 }] },
      flight_coverage: [{ date: "2026-11-11", covered_frac: 1 }, { date: "2026-11-12", covered_frac: 0 }],
    };
    const texts = observatoryWarnings(summary).map((w) => w.text);
    expect(texts[0]).toContain("11-12 (0%)");
    expect(texts[0]).toContain("다시 내려받거나");
    expect(texts[0]).not.toContain("폴더에 넣고 다시 선택하세요");
    expect(texts.some((t) => t.includes("자료 서버에서 받지 못한 날: 11-12"))).toBe(true);
  });

  it("keeps the folder wording for a picked folder", () => {
    const summary = { source: { days: [] }, flight_coverage: [{ date: "2026-11-12", covered_frac: 0 }] };
    expect(observatoryWarnings(summary)[0].text).toContain("폴더에 넣고 다시 선택하세요");
  });
});

describe("observatoryCsvName", () => {
  it("is the observatory code with the first and last day", () => {
    const days = ["2026-11-12", "2026-11-03", "2026-11-10"].map((date) => ({ date }));
    expect(observatoryCsvName({ iaga_code: "CYG", days })).toBe("cyg_base_20261103_20261112.csv");
    expect(observatoryCsvName({ iaga_code: "CYG", days: [{ date: "2026-11-03" }] })).toBe("cyg_base_20261103.csv");
    expect(observatoryCsvName({})).toBe("observatory_base.csv");
  });
});

describe("pickObservatoryFiles", () => {
  it("keeps the observatory's day files and leaves the rest of the folder", () => {
    const folder = [
      { name: "readme.txt" },
      { name: "cyg20261110pmin.min" },
      { name: "cyg20261103pmin.min" },
      { name: "CYG20261103PSEC.SEC" },
      { name: "desktop.ini" },
    ];
    const { files, nIgnored } = pickObservatoryFiles(folder);
    expect(files.map((f) => f.name)).toEqual(["cyg20261103pmin.min", "CYG20261103PSEC.SEC", "cyg20261110pmin.min"]);
    expect(nIgnored).toBe(2);
  });

  it("returns nothing for an empty or unrelated folder", () => {
    expect(pickObservatoryFiles([]).files).toEqual([]);
    expect(pickObservatoryFiles([{ name: "a.csv" }]).files).toEqual([]);
    expect(pickObservatoryFiles(null).files).toEqual([]);
  });
});

describe("describeDays", () => {
  it("joins consecutive days and keeps separate ones apart", () => {
    const days = ["2026-11-12", "2026-11-03", "2026-11-10", "2026-11-11"].map((date) => ({ date }));
    expect(describeDays(days)).toBe("11-03, 11-10 ~ 11-12");
  });
});

describe("observatoryWarnings", () => {
  const day = (date, extra = {}) => ({ date, coverage_frac: 1, scalar_disagreement: null, ...extra });

  it("says nothing when every flight day is covered and the record is whole", () => {
    const summary = {
      source: { type: "observatory_files", days: [day("2026-11-03")], files_not_used: [], files_skipped: [] },
      flight_coverage: [{ date: "2026-11-03", covered_frac: 1 }],
    };
    expect(observatoryWarnings(summary)).toEqual([]);
  });

  it("names the flight day whose file is not in the folder", () => {
    const summary = {
      source: { type: "observatory_files", days: [day("2026-11-03")] },
      flight_coverage: [
        { date: "2026-11-03", covered_frac: 1 },
        { date: "2026-11-10", covered_frac: 0 },
      ],
    };
    const w = observatoryWarnings(summary);
    expect(w).toHaveLength(1);
    expect(w[0].level).toBe("error");
    expect(w[0].text).toContain("11-10 (0%)");
    expect(w[0].text).not.toContain("11-03");
  });

  it("reports a day taken from X/Y/Z, a day with holes, and files it did not use", () => {
    const summary = {
      source: {
        type: "observatory_files",
        days: [
          day("2026-11-11", { scalar_disagreement: { p95_nt: 5.5, max_nt: 9.52 } }),
          day("2026-11-12", { coverage_frac: 0.8 }),
        ],
        files_not_used: ["cyg20261111pmin.min"],
        files_skipped: [{ name: "notes.min", reason: "x" }],
      },
      flight_coverage: null,
    };
    const texts = observatoryWarnings(summary).map((w) => w.text);
    expect(texts.some((t) => t.includes("11-11") && t.includes("9.5 nT"))).toBe(true);
    expect(texts.some((t) => t.includes("11-12") && t.includes("80%"))).toBe(true);
    expect(texts.some((t) => t.includes("cyg20261111pmin.min"))).toBe(true);
    expect(texts.some((t) => t.includes("notes.min"))).toBe(true);
  });

  it("is safe on a summary without a source (a plain base log)", () => {
    expect(observatoryWarnings({ n_points: 10, source: null })).toEqual([]);
    expect(observatoryWarnings(null)).toEqual([]);
  });
});

describe("observatoryWarnings: gaps in the scalar record", () => {
  it("says which days had F filled from X/Y/Z", () => {
    const summary = {
      source: { type: "observatory_files", days: [
        { date: "2026-11-10", coverage_frac: 1, scalar_disagreement: null, n_filled_from_vector: 240 },
        { date: "2026-11-11", coverage_frac: 1, scalar_disagreement: null, n_filled_from_vector: 0 },
      ] },
    };
    const w = observatoryWarnings(summary);
    expect(w).toHaveLength(1);
    expect(w[0].level).toBe("info");
    expect(w[0].text).toContain("11-10 (240개)");
    expect(w[0].text).not.toContain("11-11");
  });
});
