import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight, BarChart3, Building2, CalendarDays, Check, ClipboardList,
  FileText, Lock, Package, ShieldCheck, Stethoscope, Users, Video,
} from "lucide-react";

import MarketingNav from "../../components/marketing/MarketingNav";
import MarketingFooter from "../../components/marketing/MarketingFooter";
import { useI18n } from "../../i18n";
import api from "../../services/api";

const FEATURES = [
  {
    icon: CalendarDays,
    title: "Appointment management",
    description: "Coordinate schedules, bookings, waiting lists and appointment follow-up in one workspace.",
  },
  {
    icon: Stethoscope,
    title: "Clinical records",
    description: "Keep patient histories, encounters, diagnoses, prescriptions and structured vital signs together.",
  },
  {
    icon: Users,
    title: "Patient and team workflows",
    description: "Give clinicians, reception teams and patients role-appropriate access to the tools they need.",
  },
  {
    icon: BarChart3,
    title: "Clinic operations",
    description: "Review operational indicators, appointment activity, revenue and clinic performance.",
  },
  {
    icon: FileText,
    title: "Documents and consent",
    description: "Manage patient documents, versioned consent records and auditable clinical workflows.",
  },
  {
    icon: Video,
    title: "Connected care",
    description: "Support telemedicine workflows and patient communications where enabled by the clinic plan.",
  },
];

type PublicPlan = {
  id: number;
  code: string;
  name: string;
  description?: string | null;
  currency: string;
  monthly_price_cents: number | null;
  yearly_price_cents: number | null;
  max_staff: number | null;
  max_doctors: number | null;
  max_patients: number | null;
  max_appointments_month: number | null;
  features: string[];
};

const FEATURE_LABELS: Record<string, string> = {
  patient_management: "Patient management",
  appointments: "Appointment scheduling",
  medical_records: "Medical records",
  reports: "Operational reports",
  telemedicine: "Telemedicine workflows",
  inventory: "Inventory workflows",
  insurance: "Insurance claim workflows",
  custom_domains: "Custom domains",
  priority_support: "Priority support",
};

const capacityLabel = (value: number | null, unit: string, planCode: string) =>
  value === null
    ? planCode === "enterprise" ? `Negotiated capacity for ${unit}` : `Limit not configured for ${unit}`
    : `${value.toLocaleString()} ${unit}`;

const priceLabel = (cents: number | null, currency: string, interval: "month" | "year") => {
  if (cents === null) return "Price not configured";
  if (cents === 0) return "Free";
  const amount = new Intl.NumberFormat(undefined, {
    style: "currency",
    currency,
    maximumFractionDigits: 2,
  }).format(cents / 100);
  return `${amount} / ${interval === "month" ? "month" : "year"}`;
};


const SECURITY_CONTROLS = [
  "Tenant-scoped access controls",
  "Two-factor authentication (TOTP)",
  "Auditable access to patient information",
  "Protected medical document workflows",
  "Session invalidation and account security controls",
  "Data export and privacy workflows",
];

export default function Landing() {
  const { t } = useI18n();
  const [plans, setPlans] = useState<PublicPlan[]>([]);
  const [plansLoading, setPlansLoading] = useState(true);
  const [plansUnavailable, setPlansUnavailable] = useState(false);

  const starterPlan = plans.find((plan) => plan.code === "starter");
  const starterIsFree = Boolean(
    starterPlan
    && starterPlan.monthly_price_cents === 0
    && starterPlan.yearly_price_cents === 0,
  );

  useEffect(() => {
    let mounted = true;
    api.get<PublicPlan[]>("/billing/plans")
      .then((response) => {
        if (mounted) setPlans(response.data);
      })
      .catch(() => {
        if (mounted) setPlansUnavailable(true);
      })
      .finally(() => {
        if (mounted) setPlansLoading(false);
      });
    return () => { mounted = false; };
  }, []);

  return (
    <div className="min-h-screen flex flex-col">
      <MarketingNav />

      <main>
        <section className="relative overflow-hidden bg-soft-gradient">
          <div className="absolute inset-0 bg-grid opacity-50 pointer-events-none" />
          <div className="container-wide relative py-20 md:py-28 grid lg:grid-cols-2 gap-12 items-center">
            <div>
              <span className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white border border-ink-200 text-xs font-semibold text-ink-700 shadow-sm">
                <Building2 className="w-4 h-4 text-brand-600" />
                Clinic operations platform
              </span>
              <h1 className="mt-5 text-4xl md:text-6xl font-extrabold leading-tight tracking-tight">
                One workspace for <span className="text-gradient">better clinic operations.</span>
              </h1>
              <p className="mt-5 text-lg text-ink-600 max-w-xl">
                Clinix brings appointments, clinical records, patient workflows, billing and operational reporting into a secure, multi-clinic platform.
              </p>
              <div className="mt-8 flex flex-wrap gap-3">
                {starterIsFree ? (
                  <Link to="/register" className="btn-gradient btn-lg">
                    Create a Starter account <ArrowRight className="w-4 h-4" />
                  </Link>
                ) : (
                  <span className="btn-secondary btn-lg" role="status">
                    {plansLoading ? "Loading registration availability…" : "Starter registration is currently unavailable"}
                  </span>
                )}
              </div>
              <p className="mt-5 text-sm text-ink-500">
                {starterIsFree
                  ? "Starter is currently free. Paid-plan enrollment remains unavailable until the sales and billing processes are approved."
                  : "Review the active plan catalog below. Registration availability follows the published Starter plan."}
              </p>
            </div>
            <div className="card-glass p-5 md:p-7 shadow-card">
              <div className="flex items-center justify-between border-b border-ink-200/70 pb-4">
                <div>
                  <p className="text-xs uppercase tracking-wider text-ink-500 font-semibold">Clinic workspace</p>
                  <h2 className="font-display text-xl font-bold mt-1">Daily operations</h2>
                </div>
                <div className="w-10 h-10 rounded-xl bg-brand-gradient grid place-items-center">
                  <ClipboardList className="w-5 h-5 text-white" />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3 py-5">
                {[
                  ["Appointments", "Scheduling and follow-up"],
                  ["Clinical records", "Patient history and encounters"],
                  ["Patient portal", "Documents and health information"],
                  ["Reports", "Operational visibility"],
                ].map(([title, detail]) => (
                  <div key={title} className="rounded-xl border border-ink-200 bg-white p-4">
                    <p className="font-semibold text-sm">{title}</p>
                    <p className="text-xs text-ink-500 mt-1">{detail}</p>
                  </div>
                ))}
              </div>
              <div className="rounded-xl bg-brand-50 border border-brand-100 p-4">
                <p className="text-sm font-semibold text-brand-900">Designed for multi-clinic operations</p>
                <p className="text-xs text-brand-800 mt-1">Separate clinic workspaces, role-based access and centralized platform administration.</p>
              </div>
            </div>
          </div>
        </section>

        <section id="features" className="section">
          <div className="container-wide">
            <div className="text-center max-w-2xl mx-auto mb-12">
              <span className="badge-blue">Platform capabilities</span>
              <h2 className="mt-3 text-3xl md:text-4xl font-extrabold">{t("landing.features.title")}</h2>
              <p className="mt-3 text-ink-600">
                Core workflows for clinical teams, clinic administrators and patients, with capabilities controlled by role and subscription plan.
              </p>
            </div>
            <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-5">
              {FEATURES.map(({ icon: Icon, title, description }) => (
                <article key={title} className="card-hover">
                  <div className="w-11 h-11 rounded-xl bg-brand-gradient grid place-items-center shadow-md mb-4">
                    <Icon className="w-5 h-5 text-white" />
                  </div>
                  <h3 className="font-display text-lg font-bold mb-1.5">{title}</h3>
                  <p className="text-sm text-ink-600 leading-relaxed">{description}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        <section id="security" className="section bg-ink-900 text-white">
          <div className="container-wide grid lg:grid-cols-2 gap-12 items-center">
            <div>
              <span className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white/10 text-xs font-semibold">
                <ShieldCheck className="w-4 h-4" /> Security and privacy controls
              </span>
              <h2 className="mt-4 text-3xl md:text-4xl font-extrabold">Patient information deserves disciplined protection.</h2>
              <p className="mt-4 text-ink-300 max-w-xl">
                Clinix includes layered access controls and auditable workflows designed to help clinics manage sensitive information responsibly. Legal compliance depends on each customer's configuration, contracts, jurisdiction and operating practices.
              </p>
            </div>
            <div className="grid sm:grid-cols-2 gap-3">
              {SECURITY_CONTROLS.map((item) => (
                <div key={item} className="flex items-start gap-3 rounded-xl border border-white/10 bg-white/5 p-4">
                  <Lock className="w-5 h-5 text-brand-300 flex-shrink-0 mt-0.5" />
                  <span className="text-sm text-ink-100">{item}</span>
                </div>
              ))}
            </div>
            <p className="lg:col-span-2 text-xs text-ink-400">
              Clinix does not claim HIPAA, GDPR, SOC 2 or ISO 27001 certification. Compliance and certification claims require separate legal review and independent evidence.
            </p>
          </div>
        </section>

        <section id="pricing" className="section bg-soft-gradient">
          <div className="container-wide">
            <div className="text-center max-w-2xl mx-auto mb-12">
              <span className="badge-green">Plans</span>
              <h2 className="mt-3 text-3xl md:text-4xl font-extrabold">{t("landing.pricing.title")}</h2>
              <p className="mt-3 text-ink-600">
                Start with Starter or contact the team to configure a paid subscription for your clinic.
              </p>
            </div>
            {plansLoading ? (
              <p className="text-center text-sm text-ink-500" role="status">Loading current plan information…</p>
            ) : plansUnavailable ? (
              <p className="text-center text-sm text-ink-500" role="status">
                Plan information is temporarily unavailable. Registration is paused until the active catalog can be verified.
              </p>
            ) : plans.length === 0 ? (
              <p className="text-center text-sm text-ink-500" role="status">No plans are currently published.</p>
            ) : (
              <div className="grid md:grid-cols-2 xl:grid-cols-4 gap-5 items-stretch">
                {plans.map((plan) => {
                  const isStarter = plan.code === "starter" && starterIsFree;
                  const featureNames = plan.features
                    .filter((feature) => Boolean(FEATURE_LABELS[feature]))
                    .map((feature) => FEATURE_LABELS[feature]);
                  return (
                    <article key={plan.id} className={`card flex flex-col ${isStarter ? "ring-2 ring-brand-500 shadow-card" : ""}`}>
                      <h3 className="font-display text-xl font-bold">{plan.name}</h3>
                      <p className="text-sm text-ink-500 mt-2 min-h-[3rem]">{plan.description}</p>
                      <div className="mt-5 space-y-1">
                        <p className="text-lg font-bold">{priceLabel(plan.monthly_price_cents, plan.currency, "month")}</p>
                        {plan.yearly_price_cents !== null && plan.yearly_price_cents !== 0 && (
                          <p className="text-sm text-ink-500">{priceLabel(plan.yearly_price_cents, plan.currency, "year")}</p>
                        )}
                      </div>
                      <div className="mt-5">
                        <p className="text-xs font-bold uppercase tracking-wider text-ink-500">Plan capacity</p>
                        <ul className="mt-2 space-y-2">
                          {[
                            capacityLabel(plan.max_staff, "staff members", plan.code),
                            capacityLabel(plan.max_doctors, "doctors", plan.code),
                            capacityLabel(plan.max_patients, "patients", plan.code),
                            capacityLabel(plan.max_appointments_month, "appointments per month", plan.code),
                          ].map((limit) => (
                            <li key={limit} className="flex items-start gap-2 text-sm text-ink-700">
                              <Check className="w-4 h-4 text-emerald-600 mt-0.5 flex-shrink-0" /> {limit}
                            </li>
                          ))}
                        </ul>
                      </div>
                      <div className="mt-5 flex-1">
                        <p className="text-xs font-bold uppercase tracking-wider text-ink-500">Included capabilities</p>
                        <ul className="mt-2 space-y-2">
                          {featureNames.map((feature) => (
                            <li key={feature} className="text-sm text-ink-600">{feature}</li>
                          ))}
                        </ul>
                      </div>
                      {isStarter ? (
                        <Link to="/register" className="mt-6 btn-gradient w-full justify-center">Create a Starter account</Link>
                      ) : (
                        <p className="mt-6 text-xs text-ink-500 text-center">
                          Online enrollment is not enabled. Official sales contact has not been published.
                        </p>
                      )}
                    </article>
                  );
                })}
              </div>
            )}
            <p className="text-xs text-ink-500 text-center mt-6">
              Plan prices, limits and capabilities are loaded from the active catalog. Paid-plan enrollment remains unavailable until the official sales and billing processes are approved.
            </p>
          </div>
        </section>

        <section className="section">
          <div className="container-wide grid md:grid-cols-3 gap-5">
            {[
              { icon: Stethoscope, title: "Independent practices", description: "Organize appointments, patient records and day-to-day clinic tasks." },
              { icon: Building2, title: "Clinics and medical centers", description: "Coordinate clinicians, reception, administration and patient services." },
              { icon: Package, title: "Healthcare groups", description: "Manage multiple clinic workspaces with centralized platform administration." },
            ].map(({ icon: Icon, title, description }) => (
              <article key={title} className="card-hover">
                <Icon className="w-7 h-7 text-brand-600 mb-3" />
                <h3 className="font-display font-bold text-lg">{title}</h3>
                <p className="text-sm text-ink-600 mt-2">{description}</p>
              </article>
            ))}
          </div>
        </section>

        <section className="section">
          <div className="container-wide">
            <div className="rounded-3xl bg-brand-gradient text-white p-10 md:p-16 text-center shadow-card relative overflow-hidden">
              <div className="absolute inset-0 bg-grid opacity-15" />
              <div className="relative">
                <h2 className="text-3xl md:text-5xl font-extrabold">See how Clinix can support your clinic.</h2>
                <p className="mt-4 text-white/85 max-w-2xl mx-auto">
                  Review the platform capabilities and create a Starter account. Paid-plan sales and product demonstrations will be enabled after official contact details are confirmed.
                </p>
                <div className="mt-8 flex justify-center">
                  {starterIsFree ? (
                    <Link to="/register" className="btn-lg bg-white text-brand-700 hover:bg-ink-50">Create a Starter account <ArrowRight className="w-4 h-4" /></Link>
                  ) : (
                    <span className="text-sm text-white/90" role="status">Starter registration is currently unavailable.</span>
                  )}
                </div>
              </div>
            </div>
          </div>
        </section>
      </main>

      <MarketingFooter />
    </div>
  );
}
