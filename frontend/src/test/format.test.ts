import { describe, it, expect } from "vitest";
import { fmtDate, statusLabel, statusColor } from "@/utils/format";

describe("fmtDate", () => {
  it("formats a valid ISO date (returns formatted string)", () => {
    const result = fmtDate("2025-06-15T10:30:00Z");
    expect(result).toMatch(/^\d{2}\/\d{2}\/\d{4} \d{2}:\d{2}$/);
  });

  it("formats with custom pattern", () => {
    const result = fmtDate("2025-06-15T12:00:00Z", "yyyy-MM-dd");
    expect(result).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  });

  it("returns raw string on invalid input", () => {
    expect(fmtDate("not-a-date")).toBe("not-a-date");
  });

  it("returns raw string on empty input", () => {
    expect(fmtDate("")).toBe("");
  });
});

describe("statusLabel", () => {
  it("returns Spanish label for known status", () => {
    expect(statusLabel("pending")).toBe("Pendiente");
    expect(statusLabel("confirmed")).toBe("Confirmado");
    expect(statusLabel("cancelled")).toBe("Cancelado");
    expect(statusLabel("completed")).toBe("Completado");
    expect(statusLabel("no_show")).toBe("No asistió");
    expect(statusLabel("checked_in")).toBe("En sala");
  });

  it("returns raw string for unknown status", () => {
    expect(statusLabel("unknown")).toBe("unknown");
  });
});

describe("statusColor", () => {
  it("returns tailwind classes for known status", () => {
    expect(statusColor("pending")).toContain("amber");
    expect(statusColor("confirmed")).toContain("emerald");
    expect(statusColor("cancelled")).toContain("rose");
    expect(statusColor("completed")).toContain("sky");
  });

  it("returns default slate for unknown status", () => {
    expect(statusColor("unknown")).toContain("slate");
  });
});
