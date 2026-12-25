import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import ErrorBoundary from "../components/ErrorBoundary";

function BrokenScreen(): never {
  throw new Error("Sensitive patient details must never appear in the UI");
}

describe("ErrorBoundary", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("shows a safe recovery message without exposing the thrown error", () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);

    render(
      <ErrorBoundary>
        <BrokenScreen />
      </ErrorBoundary>,
    );

    expect(screen.getByRole("alert")).toHaveTextContent("Algo salió mal");
    expect(
      screen.queryByText(/Sensitive patient details must never appear in the UI/),
    ).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Recargar página" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Ir al Dashboard" })).toBeInTheDocument();
  });
});
