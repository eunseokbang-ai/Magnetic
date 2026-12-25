import { describe, expect, it } from "vitest";
import { droneFormatLabel, droneFormatsText } from "./droneFormats";

describe("drone file format labels", () => {
  it("has a label for every format the loader recognises", () => {
    // backend io_/drone_loader.py, _FORMAT_PARSERS
    for (const format of ["sensys_r3_raw", "sensys_r3_asc", "microinfinity", "sensys_r1", "generic"]) {
      expect(droneFormatLabel(format), format).not.toBe("그 밖의 형식");
      expect(droneFormatLabel(format)).not.toContain(format);
    }
    expect(droneFormatLabel("generic")).toBe("일반 로거 CSV (Geometrics MagArrow 등)");
  });

  it("does not show the key of a format it does not know", () => {
    expect(droneFormatLabel("brand_new_logger")).toBe("그 밖의 형식");
  });

  it("joins the formats of several files, each once", () => {
    expect(droneFormatsText(["generic", "sensys_r1"])).toBe("일반 로거 CSV (Geometrics MagArrow 등), SENSYS MagDrone R1");
    expect(droneFormatsText(["x", "y"])).toBe("그 밖의 형식");
    expect(droneFormatsText(undefined)).toBe("");
  });
});
