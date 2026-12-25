import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Activity, CreditCard, FileText, TrendingUp } from "lucide-react";
import {
  getSaaSOverview, listSaaSSubscriptions, listSaaSInvoices, listSaaSUsage,
} from "../../services/superadminSaas";

const money = (value: number, currency: string) => new Intl.NumberFormat(undefined, {
  style: "currency", currency, maximumFractionDigits: 0,
}).format(value);

export default function SuperAdminSaaSPanel() {
  const [tab, setTab] = useState<"overview" | "subscriptions" | "invoices" | "usage">("overview");
  const overview = useQuery({ queryKey: ["superadmin-saas-overview"], queryFn: getSaaSOverview });
  const subscriptions = useQuery({ queryKey: ["superadmin-saas-subscriptions"], queryFn: listSaaSSubscriptions, enabled: tab === "subscriptions" });
  const invoices = useQuery({ queryKey: ["superadmin-saas-invoices"], queryFn: listSaaSInvoices, enabled: tab === "invoices" });
  const usage = useQuery({ queryKey: ["superadmin-saas-usage"], queryFn: listSaaSUsage, enabled: tab === "usage" });
  const data = overview.data;
  const tabs = [
    ["overview", "Resumen", TrendingUp],
    ["subscriptions", "Suscripciones", CreditCard],
    ["invoices", "Facturas", FileText],
    ["usage", "Uso y límites", Activity],
  ] as const;
  return <section className="card space-y-5">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div><h2 className="text-xl font-extrabold">Control SaaS</h2><p className="text-sm text-ink-500">Indicadores de negocio y operación de la plataforma. Sin datos clínicos.</p></div>
      <div className="flex max-w-full flex-nowrap gap-2 overflow-x-auto pb-1">
        {tabs.map(([key, label, Icon]) => <button key={key} onClick={() => setTab(key)} className={`btn-sm rounded-lg px-3 py-2 flex items-center gap-1.5 ${tab === key ? "bg-brand-600 text-white" : "btn-secondary"}`}><Icon className="w-4 h-4" />{label}</button>)}
      </div>
    </div>
    {overview.isLoading ? <p className="text-sm text-ink-500">Cargando indicadores…</p> : overview.isError ? <p className="text-sm text-rose-600">No se pudieron cargar los indicadores SaaS.</p> : data && tab === "overview" && <>
      <div className="grid grid-cols-1 min-[420px]:grid-cols-2 lg:grid-cols-4 gap-3">
        <Metric label="Suscripciones activas" value={data.subscriptions_active} />
        <Metric label="En período de prueba" value={data.subscriptions_trialing} />
        <Metric label="Pagos pendientes" value={data.subscriptions_past_due} />
        <Metric label="Cancelaciones · 30 días" value={data.subscriptions_canceled_30d} />
      </div>
      <div className="grid md:grid-cols-3 gap-4">
        <MoneyGroup title="MRR" values={data.mrr_by_currency} />
        <MoneyGroup title="ARR estimado" values={data.arr_by_currency} />
        <MoneyGroup title="Cobrado · 30 días" values={data.collected_30d_by_currency} />
      </div>
      <p className="text-xs text-ink-500">{data.currency_note} Clínicas activas: {data.tenants_active} / {data.tenants_total}.</p>
    </>}
    {tab === "subscriptions" && <DataState loading={subscriptions.isLoading} error={subscriptions.isError} empty={!subscriptions.data?.items.length}>
      <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="text-left text-ink-500"><th className="p-2">Clínica</th><th className="p-2">Plan</th><th className="p-2">Estado</th><th className="p-2">Ciclo</th><th className="p-2">Próximo fin</th></tr></thead><tbody>{subscriptions.data?.items.map(x=><tr key={x.id} className="border-t border-ink-100"><td className="p-2"><b>{x.tenant_name}</b><div className="text-xs text-ink-500">{x.tenant_slug}</div></td><td className="p-2">{x.plan_name}</td><td className="p-2">{x.status}{x.cancel_at_period_end ? " · cancela al cierre" : ""}</td><td className="p-2">{x.billing_interval === "year" ? "Anual" : "Mensual"}</td><td className="p-2">{x.current_period_end ? new Date(x.current_period_end).toLocaleDateString() : "—"}</td></tr>)}</tbody></table></div>
    </DataState>}
    {tab === "invoices" && <DataState loading={invoices.isLoading} error={invoices.isError} empty={!invoices.data?.items.length}>
      <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="text-left text-ink-500"><th className="p-2">Clínica</th><th className="p-2">Factura</th><th className="p-2">Estado</th><th className="p-2">Pagado</th><th className="p-2">Documento</th></tr></thead><tbody>{invoices.data?.items.map(x=><tr key={x.id} className="border-t border-ink-100"><td className="p-2">{x.tenant_name}</td><td className="p-2">{x.invoice_number || `#${x.id}`}</td><td className="p-2">{x.status}</td><td className="p-2">{money(x.amount_paid_cents,x.currency)}</td><td className="p-2">{x.hosted_invoice_url ? <a className="text-brand-600 underline" href={x.hosted_invoice_url} target="_blank" rel="noreferrer">Abrir factura</a> : "—"}</td></tr>)}</tbody></table></div>
    </DataState>}
    {tab === "usage" && <DataState loading={usage.isLoading} error={usage.isError} empty={!usage.data?.items.length}>
      <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="text-left text-ink-500"><th className="p-2">Clínica</th><th className="p-2">Métrica</th><th className="p-2">Cantidad</th><th className="p-2">Período</th></tr></thead><tbody>{usage.data?.items.map((x,i)=><tr key={`${x.tenant_id}-${x.metric}-${x.period_start}-${i}`} className="border-t border-ink-100"><td className="p-2">{x.tenant_name}</td><td className="p-2">{x.metric}</td><td className="p-2 font-semibold">{x.quantity}</td><td className="p-2">{new Date(x.period_start).toLocaleDateString()} – {new Date(x.period_end).toLocaleDateString()}</td></tr>)}</tbody></table></div>
    </DataState>}
  </section>;
}

function Metric({label,value}:{label:string;value:number}) { return <div className="rounded-xl bg-ink-50 p-4"><div className="text-xl sm:text-2xl font-extrabold tabular-nums break-words">{value}</div><div className="text-xs text-ink-500">{label}</div></div>; }
function MoneyGroup({title,values}:{title:string;values:Record<string,number>}) { return <div className="rounded-xl border border-ink-100 p-4"><h3 className="font-bold mb-2">{title}</h3>{Object.keys(values).length ? Object.entries(values).map(([currency,value])=><div key={currency} className="flex flex-wrap justify-between gap-1 text-sm"><span>{currency}</span><b>{money(value,currency)}</b></div>) : <span className="text-sm text-ink-400">Sin datos</span>}</div>; }
function DataState({loading,error,empty,children}:{loading:boolean;error:boolean;empty:boolean;children:React.ReactNode}) { if(loading)return <p className="text-sm text-ink-500">Cargando…</p>; if(error)return <p className="text-sm text-rose-600">Error al cargar los datos.</p>; if(empty)return <p className="text-sm text-ink-500">No hay registros para mostrar.</p>; return <>{children}</>; }
