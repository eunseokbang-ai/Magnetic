import { describe, expect, it } from "vitest";
import { errorDetailText, validationText } from "./apiErrors";

describe("validationText", () => {
  it("names the field by its label on screen and says what is wrong with it", () => {
    const d = { type: "greater_than", loc: ["body", "cell_size_m"], msg: "Input should be greater than 0", ctx: { gt: 0 } };
    expect(validationText(d)).toBe("셀 크기(m): 0보다 커야 합니다");
  });

  it("uses the field's own name when it has no label, and skips list indexes", () => {
    expect(validationText({ type: "missing", loc: ["body", "some_new_field"], msg: "Field required" })).toBe("some_new_field: 값이 필요합니다");
    expect(validationText({ type: "float_parsing", loc: ["body", "polygon", 3, 0], msg: "x" })).toBe("다각형: 숫자여야 합니다");
  });

  it("keeps the server's wording for a message it does not know", () => {
    expect(validationText({ type: "value_error", loc: ["body", "vmin"], msg: "vmin must be below vmax" })).toBe("표시 범위 최소: vmin must be below vmax");
  });
});

describe("errorDetailText", () => {
  it("passes a plain message through", () => {
    expect(errorDetailText({ detail: "자료 처리를 먼저 실행하세요." }, "Bad Request")).toBe("자료 처리를 먼저 실행하세요.");
  });

  it("joins validation entries under one lead", () => {
    const detail = [
      { type: "greater_than", loc: ["body", "cell_size_m"], msg: "m", ctx: { gt: 0 } },
      { type: "less_than_equal", loc: ["body", "microlevel_strength"], msg: "m", ctx: { le: 1 } },
    ];
    expect(errorDetailText({ detail }, "x")).toBe("입력값을 확인하세요 — 셀 크기(m): 0보다 커야 합니다; 마이크로레벨링 강도: 1 이하여야 합니다");
  });

  it("falls back to the status text when the body says nothing", () => {
    expect(errorDetailText(null, "Internal Server Error")).toBe("Internal Server Error");
    expect(errorDetailText("<html>", "Bad Gateway")).toBe("Bad Gateway");
  });
});
