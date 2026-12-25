import { describe, expect, it } from "vitest";
import { DEFAULT_TRANSFORM_EXTRA_PARAMS } from "../appDefaults";
import { changedSettings, exportStem, overlayRequestParams } from "./gridRequest";

const state = (over = {}) => ({
  valueField: "anomaly", gridCellSize: 10, gridMethod: "linear", gridMaxDistance: null,
  alongLineSmooth: true, alongLineSmoothWavelength: null, cmapName: "RdYlBu_r",
  manualRange: { enabled: false, vmin: -5, vmax: 5 }, hillshade: false, hillshadeAzimuth: 315,
  hillshadeAltitude: 45, hillshadeExaggeration: 3, showContours: true, contourInterval: null,
  contourNLevels: 10, stretch: "linear", transformExtraParams: DEFAULT_TRANSFORM_EXTRA_PARAMS, ...over,
});

describe("overlayRequestParams", () => {
  it("sends the manual range only while it is switched on", () => {
    expect(overlayRequestParams("none", state()).vmin).toBeNull();
    const on = overlayRequestParams("none", state({ manualRange: { enabled: true, vmin: -5, vmax: 5 } }));
    expect([on.vmin, on.vmax]).toEqual([-5, 5]);
  });

  it("gives the plain grid only the derived settings that change the base grid", () => {
    const grid = overlayRequestParams("none", state());
    expect(grid.regional_removal).toBe("none");
    expect("continuation_height_m" in grid).toBe(false);
    const derived = overlayRequestParams("as", state());
    expect(derived.continuation_height_m).toBeNull();          // the default: the server takes two cells
    expect(derived.derivative_presmooth).toBe(true);
  });
});

describe("changedSettings", () => {
  it("is empty when nothing was touched", () => {
    const shown = overlayRequestParams("as", state());
    expect(changedSettings(shown, overlayRequestParams("as", state()), "as")).toEqual([]);
  });

  it("names a changed cell size and background removal", () => {
    const shown = overlayRequestParams("none", state());
    const now = overlayRequestParams(
      "none",
      state({ gridCellSize: 5, transformExtraParams: { ...DEFAULT_TRANSFORM_EXTRA_PARAMS, regional_removal: "plane" } }),
    );
    expect(changedSettings(shown, now, "none")).toEqual(["셀 크기", "광역 배경 제거"]);
  });

  it("groups colour, shading and contour changes under one name", () => {
    const shown = overlayRequestParams("none", state());
    const now = overlayRequestParams("none", state({ hillshade: true, stretch: "equalize", contourNLevels: 20 }));
    expect(changedSettings(shown, now, "none")).toEqual(["색 · 음영 · 등고선"]);
  });

  it("ignores a setting that only another derived grid reads", () => {
    const shown = overlayRequestParams("as", state());
    const extra = { ...DEFAULT_TRANSFORM_EXTRA_PARAMS, continuation_height_m: 50 };
    const now = overlayRequestParams("as", state({ transformExtraParams: extra }));
    expect(changedSettings(shown, now, "as")).toEqual([]);
    const up = overlayRequestParams("upward_continuation", state());
    expect(changedSettings(up, overlayRequestParams("upward_continuation", state({ transformExtraParams: extra })), "upward_continuation"))
      .toEqual(["상향연속 높이"]);
  });
});

describe("exportStem", () => {
  it("names the file after what is shown and its cell size", () => {
    expect(exportStem("none", { value: "anomaly", cell_size_m: 10 })).toBe("anomaly_10m");
    expect(exportStem("as", { value: "anomaly", cell_size_m: 5 })).toBe("as_5m");
  });
});
