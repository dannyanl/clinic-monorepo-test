import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { StatCard } from "@/components/ui/Card";

describe("StatCard", () => {
  it("renders label, value, and hint", () => {
    render(<StatCard label="Patients" value={42} hint="+5 today" />);
    expect(screen.getByText("Patients")).toBeInTheDocument();
    expect(screen.getByText("42")).toBeInTheDocument();
    expect(screen.getByText("+5 today")).toBeInTheDocument();
  });

  it("renders without hint", () => {
    render(<StatCard label="Revenue" value="$1,200" />);
    expect(screen.getByText("Revenue")).toBeInTheDocument();
    expect(screen.getByText("$1,200")).toBeInTheDocument();
  });

  it("hint is not in DOM when not provided", () => {
    const { container } = render(<StatCard label="Count" value={0} />);
    const hints = container.querySelectorAll(".text-slate-500");
    // Only the label should have text-slate-500, no hint element
    expect(hints.length).toBe(1);
  });
});
