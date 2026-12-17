import { useI18n } from "../../i18n";

export function Spinner() {
  const { t } = useI18n();
  return (
    <div role="status" aria-label={t("common.loading")} aria-live="polite" className="inline-block w-5 h-5 border-2 border-slate-300 border-t-brand-600 rounded-full animate-spin"><span className="sr-only">{t("common.loading")}</span></div>
  );
}
