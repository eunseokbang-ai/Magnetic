import { describe, expect, it } from "vitest";
import {
  RESULT_INFO, formatValue, legendTitle, pointsShareOverlayScale, resultInfo, resultName, shownResultKind, statDigits, valueDigits,
} from "./resultLabels";

describe("what a result is called and measured in", () => {
  it("gives the derivatives, the angles and susceptibility their own unit", () => {
    expect(resultInfo("anomaly")).toMatchObject({ name: "자력 이상", unit: "nT" });
    expect(resultInfo("as").unit).toBe("nT/m");
    expect(resultInfo("1vd").unit).toBe("nT/m");
    expect(resultInfo("2vd").unit).toBe("nT/m²");
    expect(resultInfo("dxy").unit).toBe("nT/m²");
    expect(resultInfo("tilt").unit).toBe("°");
    expect(resultInfo("theta").unit).toBe("°");
    expect(resultInfo("inversion_slice")).toMatchObject({ name: "자화율", unit: "SI" });
  });

  it("covers every derived grid the backend takes", () => {
    // models.TransformName
    const transforms = ["rtp", "rte", "1vd", "2vd", "as", "thdr", "tilt", "theta", "dx", "dy", "dxx", "dyy", "dxy", "dxz", "dyz", "upward_continuation", "detrend", "microlevel"];
    for (const t of transforms) expect(RESULT_INFO[t], t).toBeTruthy();
  });

  it("never shows an unknown key or a guessed unit", () => {
    expect(resultInfo("some_new_grid")).toEqual({ name: "결과", unit: "" });
  });

  it("names the plain grid and the derived ones for buttons, not by their key", () => {
    expect(resultName("none")).toBe("그리드");
    expect(resultName("upward_continuation")).toBe("상향연속");
    expect(resultName("inversion_slice")).toBe("역산 단면");
  });
});

describe("shownResultKind", () => {
  it("is the derived grid while its image is on the map", () => {
    expect(shownResultKind({ overlay: {}, activeTransform: "as", valueField: "anomaly" })).toBe("as");
    expect(shownResultKind({ overlay: {}, activeTransform: "inversion_slice", valueField: "anomaly" })).toBe("inversion_slice");
  });

  it("is the base value for the plain grid", () => {
    expect(shownResultKind({ overlay: {}, activeTransform: "none", valueField: "tmi" })).toBe("tmi");
  });

  it("goes back to the base value when the image is gone, whatever was shown last", () => {
    // the map shows the survey points then: a legend still saying AS would name them wrongly
    expect(shownResultKind({ overlay: null, activeTransform: "as", valueField: "tmi" })).toBe("tmi");
  });
});

describe("pointsShareOverlayScale", () => {
  it("lets the points take the image's scale only when it is their own quantity", () => {
    expect(pointsShareOverlayScale("anomaly", null)).toBe(true);
    expect(pointsShareOverlayScale("anomaly", { vmin: -5, vmax: 5 })).toBe(true);
    expect(pointsShareOverlayScale("tmi", { regional_removal: { method: "none" } })).toBe(true);
    expect(pointsShareOverlayScale("as", { vmin: 0, vmax: 2 })).toBe(false);
    expect(pointsShareOverlayScale("inversion_slice", {})).toBe(false);
    expect(pointsShareOverlayScale("anomaly", { regional_removal: { method: "plane" } })).toBe(false);
  });
});

describe("legendTitle", () => {
  it("is the result's name", () => {
    expect(legendTitle("anomaly", null)).toBe("자력 이상");
    expect(legendTitle("as", {})).toBe("AS");
  });

  it("says which layer an inversion slice is, without a unit of its own", () => {
    const title = legendTitle("inversion_slice", { elevation_m: 123.4, layer_index: 2, n_layers: 8 });
    expect(title).toBe("역산 자화율 — 고도 약 123 m (레이어 2/7)");
    expect(legendTitle("inversion_slice", {})).toContain("고도 약 ? m");
  });
});

describe("decimals", () => {
  it("stay at one for ranges of tens of nT and more, as the legend always printed", () => {
    expect(valueDigits("anomaly", -250, 250)).toBe(1);
    expect(valueDigits("anomaly", 0, 50)).toBe(1);
    expect(statDigits("anomaly", -250, 250)).toBe(2);
  });

  it("grow as the range shrinks, so a derivative grid does not print as 0.0", () => {
    expect(valueDigits("as", 0, 0.5)).toBe(3);
    expect(valueDigits("2vd", -0.004, 0.004)).toBe(5);
    expect(valueDigits("2vd", 0, 1e-12)).toBe(6);       // capped
    expect(formatValue(0.0123, valueDigits("as", 0, 0.5))).toBe("0.012");
  });

  it("are fixed for susceptibility", () => {
    expect(valueDigits("inversion_slice", 0, 0.05)).toBe(4);
    expect(statDigits("inversion_slice", 0, 0.05)).toBe(4);
    expect(formatValue(0.0123, 4)).toBe("0.0123");
  });

  it("fall back to one for an empty or unknown range", () => {
    expect(valueDigits("anomaly", 3, 3)).toBe(1);
    expect(valueDigits("anomaly", undefined, undefined)).toBe(1);
  });

  it("print a dash for a missing value", () => {
    expect(formatValue(null, 2)).toBe("-");
    expect(formatValue(undefined, 2)).toBe("-");
    expect(formatValue(NaN, 2)).toBe("-");
  });
});
