import { afterEach, describe, expect, it } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import LangSwitcher from "../components/ui/LangSwitcher";
import { SUPPORTED_LANGS, useI18n } from "../i18n";

afterEach(() => {
  cleanup();
  useI18n.getState().setLang("en");
});

describe("language switcher", () => {
  it("only offers languages with frontend dictionaries", () => {
    expect(SUPPORTED_LANGS.map(({ code }) => code)).toEqual(["en", "es", "pt", "fr"]);
  });

  it("opens with keyboard-accessible native disclosure and changes locale", () => {
    render(<LangSwitcher />);
    const summary = screen.getByText("en").closest("summary");
    expect(summary).not.toBeNull();
    fireEvent.click(summary!);

    const spanish = screen.getByRole("button", { name: /Español/ });
    expect(spanish).toBeVisible();
    fireEvent.click(spanish);

    expect(useI18n.getState().lang).toBe("es");
    expect(document.documentElement.lang).toBe("es");
  });
});
