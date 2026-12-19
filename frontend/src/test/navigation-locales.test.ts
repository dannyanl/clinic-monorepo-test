import { describe, expect, it } from "vitest";
import en from "../i18n/locales/en";
import es from "../i18n/locales/es";
import fr from "../i18n/locales/fr";
import pt from "../i18n/locales/pt";

const navigationLabels = ["nav.support", "nav.my_health", "nav.my_documents"] as const;
const dictionaries = { en, es, fr, pt };

describe("primary navigation translations", () => {
  it.each(Object.entries(dictionaries))("%s has localized support and patient navigation labels", (_language, dictionary) => {
    for (const key of navigationLabels) {
      expect(dictionary[key]).toBeTruthy();
      expect(dictionary[key]).not.toBe(key);
    }
  });
});
