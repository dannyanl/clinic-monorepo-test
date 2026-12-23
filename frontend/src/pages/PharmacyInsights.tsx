import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, BarChart3, RefreshCw, ShieldCheck } from "lucide-react";
import api from "../services/api";
import { useAuth } from "../hooks/useAuth";

type AuditEvent = { id: number; user_id: number | null; action: string; resource: string; resource_id: number | null; purpose: string | null; created_at: string };

type Dashboard = {
  period_days: number;
  date_from: string;
  date_to: string;
  stock: {
    products_with_batches: number;
    on_hand_units: string;
    expired_units: string;
    expiring_30d_units: string;
    at_risk_products: Array<{
      product_id: number; sku: string; name: string; on_hand: string;
      expired_quantity: string; expiring_30d_quantity: string;
      next_expiry: string | null; severity: string;
    }>;
  };
  sales_by_currency: Array<{
    currency: string; sale_count: number; gross_sales: string;
    refunds: string; net_sales: string;
  }>;
  limitations: string[];
};

export default function PharmacyInsights() {
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [days, setDays] = useState(30);
  const { user } = useAuth();
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([]);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const response = await api.get<Dashboard>("/pharmacy/insights/dashboard", { params: { days } });
      setData(response.data);
      if (user?.role === "admin") {
        const auditResponse = await api.get<{ events: AuditEvent[] }>("/pharmacy/insights/audit", { params: { limit: 50 } });
        setAuditEvents(auditResponse.data.events);
      } else {
        setAuditEvents([]);
      }
    } catch (err: any) {
      setError(err?.response?.data?.detail || "No se pudo cargar el panel de inteligencia farmacéutica.");
    } finally {
      setLoading(false);
    }
  }, [days, user?.role]);

  useEffect(() => { void load(); }, [load]);

  const metric = (label: string, value: string, detail: string, danger = false) => (
    <div className="rounded-2xl border border-ink-200 bg-white p-4">
      <div className="text-sm text-ink-500">{label}</div>
      <div className={`mt-2 text-2xl font-bold tabular-nums ${danger ? "text-rose-700" : "text-ink-900"}`}>{value}</div>
      <div className="mt-1 text-xs text-ink-500">{detail}</div>
    </div>
  );

  return (
    <div className="p-4 md:p-8 space-y-6 max-w-7xl mx-auto">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2 text-brand-700"><BarChart3 className="w-5 h-5" /><span className="text-sm font-semibold">Farmacia Clínica</span></div>
          <h1 className="text-2xl font-bold text-ink-900 mt-1">Inteligencia farmacéutica</h1>
          <p className="text-sm text-ink-500 mt-1">Inventario en riesgo, vencimientos y rendimiento del punto de venta.</p>
        </div>
        <div className="flex items-center gap-2">
          <select aria-label="Período de análisis" className="input" value={days} onChange={e => setDays(Number(e.target.value))}>
            <option value={7}>7 días</option><option value={30}>30 días</option><option value={60}>60 días</option><option value={90}>90 días</option>
          </select>
          <button className="btn-secondary" onClick={() => void load()} disabled={loading}><RefreshCw className="w-4 h-4" /> Actualizar</button>
        </div>
      </div>

      {error && <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 text-rose-800 p-3 text-sm">{error}</div>}
      {loading && <div className="text-sm text-ink-500">Cargando indicadores...</div>}
      {data && !loading && <>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {metric("Unidades registradas", data.stock.on_hand_units, `${data.stock.products_with_batches} productos con lotes`)}
          {metric("Unidades vencidas", data.stock.expired_units, "Requieren bloqueo y disposición", Number(data.stock.expired_units) > 0)}
          {metric("Vencen en 30 días", data.stock.expiring_30d_units, "Priorizar revisión FEFO", Number(data.stock.expiring_30d_units) > 0)}
          {metric("Productos en riesgo", String(data.stock.at_risk_products.length), "Vencidos o próximos a vencer", data.stock.at_risk_products.length > 0)}
        </div>

        <section className="rounded-2xl border border-ink-200 bg-white overflow-hidden">
          <div className="p-4 border-b border-ink-100 flex items-center gap-2"><AlertTriangle className="w-4 h-4 text-amber-600" /><h2 className="font-semibold">Alertas de lotes</h2></div>
          {data.stock.at_risk_products.length === 0 ? <p className="p-4 text-sm text-ink-500">No hay lotes vencidos o con vencimiento dentro de 30 días.</p> :
            <div className="overflow-x-auto"><table className="w-full text-sm">
              <thead className="bg-ink-50 text-left text-ink-500"><tr><th className="p-3">Producto</th><th className="p-3">SKU</th><th className="p-3">Existencia</th><th className="p-3">Vencidas</th><th className="p-3">Vencen ≤30 días</th><th className="p-3">Próximo vencimiento</th></tr></thead>
              <tbody>{data.stock.at_risk_products.map(item => <tr key={item.product_id} className="border-t border-ink-100">
                <td className="p-3 font-medium">{item.name}</td><td className="p-3">{item.sku}</td><td className="p-3 tabular-nums">{item.on_hand}</td>
                <td className="p-3 tabular-nums">{item.expired_quantity}</td><td className="p-3 tabular-nums">{item.expiring_30d_quantity}</td><td className="p-3">{item.next_expiry || "—"}</td>
              </tr>)}</tbody>
            </table></div>}
        </section>

        <section className="rounded-2xl border border-ink-200 bg-white overflow-hidden">
          <div className="p-4 border-b border-ink-100"><h2 className="font-semibold">Ventas y devoluciones por moneda</h2><p className="text-xs text-ink-500">{data.date_from} — {data.date_to}</p></div>
          {data.sales_by_currency.length === 0 ? <p className="p-4 text-sm text-ink-500">No hay ventas en el período seleccionado.</p> :
            <div className="overflow-x-auto"><table className="w-full text-sm">
              <thead className="bg-ink-50 text-left text-ink-500"><tr><th className="p-3">Moneda</th><th className="p-3">Ventas</th><th className="p-3">Bruto</th><th className="p-3">Devoluciones</th><th className="p-3">Neto</th></tr></thead>
              <tbody>{data.sales_by_currency.map(row => <tr key={row.currency} className="border-t border-ink-100"><td className="p-3 font-semibold">{row.currency}</td><td className="p-3">{row.sale_count}</td><td className="p-3">{row.gross_sales}</td><td className="p-3">{row.refunds}</td><td className="p-3 font-semibold">{row.net_sales}</td></tr>)}</tbody>
            </table></div>}
        </section>

        {user?.role === "admin" && <section className="rounded-2xl border border-ink-200 bg-white overflow-hidden">
          <div className="p-4 border-b border-ink-100"><h2 className="font-semibold">Auditoría de accesos farmacéuticos</h2><p className="text-xs text-ink-500">Solo eventos de acceso a información clínica; los identificadores de pacientes y datos de red están ocultos.</p></div>
          {auditEvents.length === 0 ? <p className="p-4 text-sm text-ink-500">No hay eventos de acceso farmacéutico registrados.</p> :
            <div className="overflow-x-auto"><table className="w-full text-sm"><thead className="bg-ink-50 text-left text-ink-500"><tr><th className="p-3">Fecha</th><th className="p-3">Usuario</th><th className="p-3">Acción</th><th className="p-3">Recurso</th><th className="p-3">Referencia</th></tr></thead>
              <tbody>{auditEvents.map(event => <tr key={event.id} className="border-t border-ink-100"><td className="p-3">{new Date(event.created_at).toLocaleString()}</td><td className="p-3">{event.user_id ?? "—"}</td><td className="p-3">{event.action}</td><td className="p-3">{event.resource}</td><td className="p-3">{event.resource_id ?? "—"}</td></tr>)}</tbody></table></div>}
        </section>}

        <section className="rounded-2xl border border-amber-200 bg-amber-50 p-4">
          <div className="flex items-center gap-2 font-semibold text-amber-900"><ShieldCheck className="w-4 h-4" /> Alcance y limitaciones</div>
          <ul className="list-disc pl-5 mt-2 space-y-1 text-xs text-amber-900">{data.limitations.map(item => <li key={item}>{item}</li>)}</ul>
        </section>
      </>}
    </div>
  );
}
