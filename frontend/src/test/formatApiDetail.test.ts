import { describe, it, expect } from "vitest";
import formatApiDetail from "@/utils/formatApiDetail";

describe("formatApiDetail", () => {
  it("returns null for falsy input", () => {
    expect(formatApiDetail(null)).toBeNull();
    expect(formatApiDetail(undefined)).toBeNull();
    expect(formatApiDetail("")).toBeNull();
  });

  it("returns string input directly", () => {
    expect(formatApiDetail("error occurred")).toBe("error occurred");
  });

  it("formats array of message objects", () => {
    const input = [{ msg: "field required" }, { message: "invalid value" }];
    expect(formatApiDetail(input)).toBe("field required; invalid value");
  });

  it("formats array with string items", () => {
    expect(formatApiDetail(["a", "b"])).toBe("a; b");
  });

  it("formats object with detail property", () => {
    expect(formatApiDetail({ detail: "Not found" })).toBe("Not found");
  });

  it("formats object with msg property", () => {
    expect(formatApiDetail({ msg: "Invalid" })).toBe("Invalid");
  });

  it("formats object with message property", () => {
    expect(formatApiDetail({ message: "Failed" })).toBe("Failed");
  });

  it("stringifies plain objects", () => {
    const result = formatApiDetail({ foo: "bar" });
    expect(result).toContain("foo");
    expect(result).toContain("bar");
  });

  it("handles numeric input", () => {
    expect(formatApiDetail(42)).toBe("42");
  });
});
