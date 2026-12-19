import { useCallback, useEffect, useState } from "react";
import { CreditCard, ExternalLink, Loader2, RefreshCw } from "lucide-react";
import api from "../../services/api";

type Plan = {
  id: number; code: string; name: string; description?: string;
  currency: string; monthly_price_cents: number | null; yearly_price_cents: number | null;
  max_staff: number | null; max_doctors: number | null; max_patients: number | null;
  max_appointments_month: number | null; features: string[];
};
type Subscription = {
  id: number; status: string; billing_interval: string;
  current_period_start?: string | null; current_period_end?: string | null;
  cancel_at_period_end: boolean; can_cancel: boolean; trial_ends_at?: string | null;
};
type Invoice = {
  id: number; invoice_number?: string | null; status: string;
  amount_due_cents: number; amount_paid_cents: number; currency: string;
  hosted_invoice_url?: string | null; invoice_pdf_url?: string | null; created_at: string;
};
type Usage = { plan: string; usage: Record<string, number | string>; limits: Record<string, number | null> };

const money = (cents: number | null, currency: string) => cents === null
  ? "Precio por configurar"
  : new Intl.NumberFormat(undefined, { style: "currency", currency }).format(cents / 100);
const numberLabel = (value: number | null | undefined) => value == null ? "Sin límite" : value.toLocaleString();

export default function BillingPage() {
  const [plans, setPlans] = useState<Plan[]>([]);
  const [subscription, setSubscription] = useState<Subscription | null>(null);
  const [currentPlan, setCurrentPlan] = useState<Plan | null>(null);
  const [usage, setUsage] = useState<Usage | null>(null);
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [interval, setInterval] = useState<"month" | "year">("month");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [p, s, u, i] = await Promise.all([
        api.get<Plan[]>("/billing/plans"),
        api.get("/billing/subscription"),
        api.get<Usage>("/billing/usage"),
        api.get<Invoice[]>("/billing/invoices"),
      ]);
      setPlans(p.data);
      setSubscription(s.data.subscription);
      setCurrentPlan(s.data.plan);
      setUsage(u.data);
      setInvoices(i.data);
    } catch (e: any) {
      setError(e?.response?.data?.detail ?? "No se pudo cargar la información de facturación.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  async function checkout(plan: Plan) {
    setBusy(plan.code);
    setError("");
    try {
      const response = await api.post("/billing/checkout", { plan_code: plan.code, interval });
      if (response.data.checkout_url) window.location.assign(response.data.checkout_url);
      else await load();
    } catch (e: any) {
      setError(e?.response?.data?.detail ?? "No se pudo iniciar la suscripción.");
    } finally {
      setBusy("");
    }
  }

  async function changePlan(plan: Plan) {
    setBusy(plan.code);
    setError("");
    try {
      await api.post("/billing/change-plan", { plan_code: plan.code, interval });
      await load();
    } catch (e: any) {
      const detail = e?.response?.data?.detail;
      setError(typeof detail === "string" ? detail : detail?.message ?? "No se pudo cambiar el plan.");
    } finally {
      setBusy("");
    }
  }

  async function portal() {
    setBusy("portal");
    try {
      const response = await api.post("/billing/portal");
      window.location.assign(response.data.url);
    } catch (e: any) {
      setError(e?.response?.data?.detail ?? "No se pudo abrir el portal de facturación.");
      setBusy("");
    }
  }

  async function cancel() {
    if (!window.confirm("¿Programar la cancelación al final del período ya pagado?")) return;
    setBusy("cancel");
    try {
      await api.post("/billing/cancel");
      await load();
    } catch (e: any) {
      setError(e?.response?.data?.detail ?? "No se pudo programar la cancelación.");
    } finally {
      setBusy("");
    }
  }

  if (loading) return <div className="p-8 flex justify-center"><Loader2 className="animate-spin" /></div>;

  return (
    <div className="max-w-6xl mx-auto p-4 md:p-8 space-y-7">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Plan y facturación</h1>
          <p className="text-sm text-ink-500">Administra la suscripción y revisa el consumo de tu clínica.</p>
        </div>
        <button onClick={() => void load()} className="btn-secondary inline-flex items-center gap-2"><RefreshCw className="w-4 h-4" /> Actualizar</button>
      </header>
      {error && <p role="alert" className="rounded-lg bg-rose-50 text-rose-700 p-3 text-sm">{error}</p>}
      <section className="card p-5 space-y-3">
        <div className="flex items-center gap-2"><CreditCard className="w-5 h-5" /><h2 className="font-semibold">Suscripción actual</h2></div>
        <div className="flex flex-wrap justify-between gap-3">
          <div>
            <p className="text-xl font-bold">{currentPlan?.name ?? "Sin plan"}</p>
            <p className="text-sm text-ink-500">Estado: {subscription?.status ?? "Plan heredado / gratuito"}</p>
            {subscription?.current_period_end && <p className="text-sm text-ink-500">Próxima fecha de fin: {new Date(subscription.current_period_end).toLocaleDateString()}</p>}
            {subscription?.cancel_at_period_end && <p className="text-sm text-amber-700">Cancelación programada al final del período.</p>}
          </div>
          <div className="flex flex-wrap gap-2">
            {subscription?.can_cancel && <button onClick={() => void portal()} disabled={!!busy} className="btn-secondary" >Gestionar pago</button>}
            {subscription?.can_cancel && !subscription.cancel_at_period_end && <button onClick={() => void cancel()} disabled={!!busy} className="btn-secondary">Cancelar al final del período</button>}
          </div>
        </div>
      </section>
      <section className="card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="font-semibold">Consumo del período</h2>
          <span className="text-sm text-ink-500">Plan: {usage?.plan ?? "—"}</span>
        </div>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          {[
            ["Personal", "staff"], ["Doctores", "doctors"], ["Pacientes", "patients"], ["Citas este mes", "appointments_month"],
          ].map(([label, key]) => (
            <div key={key} className="rounded-lg border border-ink-100 p-3">
              <p className="text-xs text-ink-500">{label}</p>
              <p className="text-lg font-semibold">{Number(usage?.usage?.[key] ?? 0).toLocaleString()} / {numberLabel(usage?.limits?.[key])}</p>
            </div>
          ))}
        </div>
      </section>
      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="font-semibold">Planes disponibles</h2>
          <div className="flex rounded-lg border p-1 text-sm">
            <button className={interval === "month" ? "bg-brand-600 text-white rounded px-3 py-1" : "px-3 py-1"} onClick={() => setInterval("month")}>Mensual</button>
            <button className={interval === "year" ? "bg-brand-600 text-white rounded px-3 py-1" : "px-3 py-1"} onClick={() => setInterval("year")}>Anual</button>
          </div>
        </div>
        <div className="grid md:grid-cols-2 xl:grid-cols-4 gap-4">
          {plans.map(plan => {
            const price = interval === "month" ? plan.monthly_price_cents : plan.yearly_price_cents;
            const active = currentPlan?.code === plan.code
              && subscription?.status !== "canceled"
              && (!subscription || subscription.billing_interval === interval);
            const canChange = !!subscription?.can_cancel
              && ["active", "trialing"].includes(subscription.status)
              && !active;
            return <article key={plan.id} className="card p-5 space-y-3">
              <h3 className="text-lg font-bold">{plan.name}</h3>
              <p className="text-sm text-ink-500 min-h-10">{plan.description}</p>
              <p className="text-2xl font-bold">{money(price, plan.currency)}<span className="text-xs font-normal text-ink-500">{price === 0 ? "" : interval === "month" ? " / mes" : " / año"}</span></p>
              <ul className="text-sm space-y-1 text-ink-600">
                <li>{numberLabel(plan.max_staff)} miembros del personal</li>
                <li>{numberLabel(plan.max_doctors)} doctores</li>
                <li>{numberLabel(plan.max_patients)} pacientes</li>
                <li>{numberLabel(plan.max_appointments_month)} citas / mes</li>
              </ul>
              <button className="btn-gradient w-full" disabled={!!busy || active || price === null} onClick={() => void (canChange ? changePlan(plan) : checkout(plan))}>
                {busy === plan.code ? <Loader2 className="w-4 h-4 animate-spin" /> : active ? "Plan actual" : price === null ? "Próximamente" : canChange ? "Cambiar plan" : "Seleccionar plan"}
              </button>
            </article>;
          })}
        </div>
      </section>
      <section className="card p-5 space-y-3">
        <h2 className="font-semibold">Facturas</h2>
        {invoices.length === 0 ? <p className="text-sm text-ink-500">Todavía no hay facturas.</p> : invoices.map(invoice => (
          <div key={invoice.id} className="flex flex-wrap justify-between gap-3 border-b last:border-0 py-3">
            <div><p className="font-medium">{invoice.invoice_number || `Factura #${invoice.id}`}</p><p className="text-xs text-ink-500">{new Date(invoice.created_at).toLocaleDateString()} · {invoice.status}</p></div>
            <div className="flex items-center gap-3"><strong>{money(invoice.amount_paid_cents, invoice.currency)}</strong>{invoice.hosted_invoice_url && <a href={invoice.hosted_invoice_url} target="_blank" rel="noreferrer" className="text-brand-700 inline-flex items-center gap-1 text-sm">Abrir <ExternalLink className="w-3 h-3" /></a>}</div>
          </div>
        ))}
      </section>
    </div>
  );
}
