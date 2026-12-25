import { afterEach, describe, expect, it } from "vitest";
import { useI18n } from "../i18n";

describe("document language synchronization", () => {
  afterEach(() => {
    localStorage.removeItem("clinic-lang");
    useI18n.getState().setLang("en");
  });

  it("updates the document language when the user changes locale", () => {
    useI18n.getState().setLang("pt");
    expect(document.documentElement.lang).toBe("pt");
  });

  it("restores the document language from the persisted locale", () => {
    localStorage.setItem(
      "clinic-lang",
      JSON.stringify({ state: { lang: "fr" }, version: 0 }),
    );

    useI18n.persist.rehydrate();

    expect(useI18n.getState().lang).toBe("fr");
    expect(document.documentElement.lang).toBe("fr");
  });
});
