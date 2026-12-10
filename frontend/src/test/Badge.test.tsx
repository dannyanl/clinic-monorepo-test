import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { Badge } from "@/components/ui/Badge";

describe("Badge", () => {
  it("renders children text", () => {
    render(<Badge>Active</Badge>);
    expect(screen.getByText("Active")).toBeInTheDocument();
  });

  it("applies custom className", () => {
    const { container } = render(<Badge className="bg-red-100">Red</Badge>);
    const span = container.firstChild as HTMLElement;
    expect(span.className).toContain("bg-red-100");
    expect(span.className).toContain("rounded-md");
  });

  it("has default styling", () => {
    const { container } = render(<Badge>Tag</Badge>);
    const span = container.firstChild as HTMLElement;
    expect(span.className).toContain("inline-flex");
    expect(span.tagName).toBe("SPAN");
  });
});
