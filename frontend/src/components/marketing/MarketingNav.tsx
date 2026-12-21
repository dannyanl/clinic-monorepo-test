import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Menu, X } from "lucide-react";
import { useAuthStore } from "../../store/authStore";
import { useI18n } from "../../i18n";
import api from "../../services/api";

type PublicPlan = {
  code: string;
  monthly_price_cents: number | null;
  yearly_price_cents: number | null;
};

export default function MarketingNav() {
  const { t } = useI18n();
  const user = useAuthStore((s) => s.user);
  const [starterIsFree, setStarterIsFree] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  useEffect(() => {
    let mounted = true;
    api.get<PublicPlan[]>("/billing/plans")
      .then((response) => {
        const starter = response.data.find((plan) => plan.code === "starter");
        if (mounted) {
          setStarterIsFree(Boolean(
            starter
            && starter.monthly_price_cents === 0
            && starter.yearly_price_cents === 0,
          ));
        }
      })
      .catch(() => {
        if (mounted) setStarterIsFree(false);
      });
    return () => { mounted = false; };
  }, []);

  return (
    <header className="sticky top-0 z-30 backdrop-blur bg-white/75 border-b border-ink-200/60">
      <div className="container-wide flex flex-wrap items-center justify-between gap-y-3 py-3">
        <Link to="/" className="flex items-center gap-2 group">
          <div className="w-9 h-9 rounded-xl bg-brand-gradient grid place-items-center shadow-md group-hover:shadow-lg transition">
            <svg viewBox="0 0 24 24" className="w-5 h-5 text-white" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round">
              <path d="M12 5v14M5 12h14" />
            </svg>
          </div>
          <div className="font-display text-xl font-extrabold tracking-tight">Clinix</div>
        </Link>
        <nav className="hidden md:flex items-center gap-6 text-sm font-medium text-ink-600">
          <a href="#features" className="hover:text-ink-900">{t("landing.features.title")}</a>
          <a href="#pricing" className="hover:text-ink-900">{t("landing.pricing.title")}</a>
          <a href="#security" className="hover:text-ink-900">Security</a>
        </nav>
        <div className="flex items-center gap-2">
          <button type="button" className="btn-ghost btn-sm md:hidden" aria-label={mobileMenuOpen ? "Close navigation menu" : "Open navigation menu"} aria-expanded={mobileMenuOpen} aria-controls="marketing-mobile-navigation" onClick={() => setMobileMenuOpen((open) => !open)}>
            {mobileMenuOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
          </button>
          {user ? (
            <Link to="/dashboard" className="btn-gradient btn-sm">{t("nav.dashboard")}</Link>
          ) : (
            <>
              <Link to="/login" className="btn-ghost btn-sm">{t("landing.hero.login")}</Link>
              {starterIsFree && (
                <Link to="/register" className="btn-gradient btn-sm">Create account</Link>
              )}
            </>
          )}
        </div>
        {mobileMenuOpen && (
          <nav id="marketing-mobile-navigation" aria-label="Main navigation" className="basis-full md:hidden border-t border-ink-100 pt-3 flex flex-col gap-1 text-sm font-medium text-ink-700">
            <a href="#features" onClick={() => setMobileMenuOpen(false)} className="rounded-lg px-3 py-2 hover:bg-ink-50">{t("landing.features.title")}</a>
            <a href="#pricing" onClick={() => setMobileMenuOpen(false)} className="rounded-lg px-3 py-2 hover:bg-ink-50">{t("landing.pricing.title")}</a>
            <a href="#security" onClick={() => setMobileMenuOpen(false)} className="rounded-lg px-3 py-2 hover:bg-ink-50">Security</a>
          </nav>
        )}
      </div>
    </header>
  );
}
