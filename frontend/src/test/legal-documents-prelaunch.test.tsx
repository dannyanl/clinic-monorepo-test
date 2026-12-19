import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import PrivacyPolicy from "../pages/Public/PrivacyPolicy";
import TermsAndConditions from "../pages/Public/TermsAndConditions";

describe("pre-launch legal document safeguards", () => {
  it.each([
    ["privacy information", PrivacyPolicy],
    ["terms and conditions", TermsAndConditions],
  ])("%s does not publish unverified legal identity or compliance claims", (_name, Page) => {
    render(<MemoryRouter><Page /></MemoryRouter>);

    expect(screen.getByRole("heading", { level: 1 })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("has not been approved for publication");
    expect(screen.getByText(/This notice is not a privacy policy or a contract/)).toBeInTheDocument();
    expect(screen.queryByText(/Clinix Health Technologies S\.A\.|privacy@clinix\.health|legal@clinix\.health|HIPAA|GDPR certified/i)).not.toBeInTheDocument();
  });
});
