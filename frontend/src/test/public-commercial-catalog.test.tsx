import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import api from "../services/api";
import Landing from "../pages/Public/Landing";

vi.mock("../services/api", () => ({
  default: { get: vi.fn() },
}));

const starterPlan = {
  id: 1,
  code: "starter",
  name: "Starter",
  description: "Initial clinic plan",
  currency: "USD",
  monthly_price_cents: 0,
  yearly_price_cents: 0,
  max_staff: 5,
  max_doctors: 2,
  max_patients: 250,
  max_appointments_month: 500,
  features: ["patient_management", "appointments", "custom_domains", "priority_support"],
};

describe("public commercial catalog", () => {
  beforeEach(() => {
    vi.mocked(api.get).mockReset();
  });

  it("renders current catalog values and hides unsupported feature claims", async () => {
    vi.mocked(api.get).mockResolvedValue({ data: [starterPlan] } as never);
    render(<MemoryRouter><Landing /></MemoryRouter>);

    const registrationLinks = await screen.findAllByRole("link", { name: /Create a Starter account/ });
    expect(registrationLinks).toHaveLength(3);
    expect(screen.getByText("5 staff members")).toBeInTheDocument();
    expect(screen.getByText("250 patients")).toBeInTheDocument();
    expect(screen.getByText("Patient management")).toBeInTheDocument();
    expect(screen.queryByText(/custom domains|priority support/i)).not.toBeInTheDocument();
  });

  it("does not advertise registration when Starter is not free", async () => {
    vi.mocked(api.get).mockResolvedValue({
      data: [{ ...starterPlan, monthly_price_cents: null, yearly_price_cents: null }],
    } as never);
    render(<MemoryRouter><Landing /></MemoryRouter>);

    const unavailableMessages = await screen.findAllByText(/Starter registration is currently unavailable/);
    expect(unavailableMessages).toHaveLength(2);
    expect(screen.queryByText(/Try free for 14 days|free trial/i)).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Create a Starter account/ })).not.toBeInTheDocument();
    expect(screen.getByText("Price not configured")).toBeInTheDocument();
  });
});
