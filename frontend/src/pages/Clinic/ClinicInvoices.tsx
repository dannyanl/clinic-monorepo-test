import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, FileText, Plus, RefreshCw, Wallet } from "lucide-react";
import { Spinner } from "../../components/ui/Spinner";
import { createClinicInvoice, downloadClinicInvoicePdf, listClinicInvoices, recordClinicInvoicePayment } from "../../services/clinicInvoices";

export default function ClinicInvoices() {
  const qc = useQueryClient();
  const [patientId, setPatientId] = useState("");
  const [description, setDescription] = useState("Consulta médica");
  const [price, setPrice] = useState("");
  const [currency, setCurrency] = useState("USD");
  const [dueDate, setDueDate] = useState("");
  const [paymentFor, setPaymentFor] = useState<number | null>(null);
  const [paymentAmount, setPaymentAmount] = useState("");
  const [paymentMethod, setPaymentMethod] = useState<"cash" | "card" | "bank_transfer" | "insurance" | "online" | "other">("cash");
  const [error, setError] = useState("");
  const invoices = useQuery({ queryKey: ["clinic-invoices"], queryFn: listClinicInvoices });
  const create = useMutation({
    mutationFn: () => createClinicInvoice({
      patient_id: Number(patientId), currency, due_date: dueDate || undefined,
      items: [{ description, quantity: 1, unit_price: Number(price), tax_rate: 0 }],
    }),
    onSuccess: () => { setPatientId(""); setPrice(""); setDueDate(""); setError(""); qc.invalidateQueries({ queryKey: ["clinic-invoices"] }); },
    onError: (e: any) => setError(e?.response?.data?.detail ?? "No se pudo crear la factura."),
  });
  const pay = useMutation({
    mutationFn: () => recordClinicInvoicePayment(paymentFor!, { amount: Number(paymentAmount), method: paymentMethod }),
    onSuccess: () => { setPaymentFor(null); setPaymentAmount(""); setError(""); qc.invalidateQueries({ queryKey: ["clinic-invoices"] }); },
    onError: (e: any) => setError(e?.response?.data?.detail ?? "No se pudo registrar el cobro."),
  });
  async function downloadPdf(id: number, number: string) {
    try {
      const blob = await downloadClinicInvoicePdf(id);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url; anchor.download = `${number}.pdf`; anchor.click();
      URL.revokeObjectURL(url);
    } catch (e: any) { setError(e?.response?.data?.detail ?? "No se pudo descargar la factura."); }
  }
  const outstanding = useMemo(() => (invoice: any) =>
    Math.max(0, Number(invoice.total) - Number(invoice.amount_paid)), []);
  return (
    <div className="max-w-6xl mx-auto p-4 md:p-8 space-y-6">
      <header className="flex flex-wrap justify-between items-center gap-3">
        <div><h1 className="text-2xl font-bold flex items-center gap-2"><FileText className="w-6 h-6" /> Facturación clínica</h1>
          <p className="text-sm text-ink-500">Facturas de pacientes, pagos y saldos pendientes. Separado de la suscripción SaaS.</p></div>
        <button className="btn-secondary inline-flex items-center gap-2" onClick={() => void invoices.refetch()}><RefreshCw className="w-4 h-4" /> Actualizar</button>
      </header>
      {error && <p role="alert" className="rounded-lg bg-rose-50 text-rose-700 p-3 text-sm">{error}</p>}
      <section className="card p-5 space-y-4">
        <h2 className="font-semibold flex items-center gap-2"><Plus className="w-4 h-4" /> Nueva factura</h2>
        <div className="grid sm:grid-cols-2 lg:grid-cols-5 gap-3">
          <label className="text-sm">ID del paciente<input className="input mt-1" type="number" min="1" value={patientId} onChange={e => setPatientId(e.target.value)} /></label>
          <label className="text-sm">Concepto<input className="input mt-1" maxLength={255} value={description} onChange={e => setDescription(e.target.value)} /></label>
          <label className="text-sm">Importe<input className="input mt-1" type="number" min="0.01" step="0.01" value={price} onChange={e => setPrice(e.target.value)} /></label>
          <label className="text-sm">Moneda<select className="select mt-1" value={currency} onChange={e => setCurrency(e.target.value)}><option>USD</option><option>EUR</option><option>GBP</option><option>CAD</option><option>MXN</option><option>BRL</option></select></label>
          <label className="text-sm">Vencimiento<input className="input mt-1" type="date" value={dueDate} onChange={e => setDueDate(e.target.value)} /></label>
        </div>
        <button className="btn-primary" disabled={!patientId || Number(patientId) <= 0 || !description.trim() || !price || Number(price) < 0 || create.isPending} onClick={() => create.mutate()}>
          {create.isPending ? "Creando…" : "Emitir factura"}
        </button>
      </section>
      <section className="card p-0 overflow-hidden">
        <div className="px-5 py-4 border-b border-ink-100"><h2 className="font-semibold">Facturas emitidas</h2></div>
        {invoices.isLoading ? <div className="p-8 flex justify-center"><Spinner /></div> : (invoices.data ?? []).length === 0 ? <p className="p-5 text-sm text-ink-500">Todavía no hay facturas clínicas.</p> : (
          <div className="overflow-x-auto"><table className="w-full text-sm min-w-[760px]">
            <thead className="bg-ink-50 text-left text-xs uppercase text-ink-500"><tr>
              <th className="px-4 py-3">Factura</th><th className="px-4 py-3">Paciente</th><th className="px-4 py-3">Fecha</th><th className="px-4 py-3">Total</th><th className="px-4 py-3">Pagado</th><th className="px-4 py-3">Saldo</th><th className="px-4 py-3">Estado</th><th className="px-4 py-3">Acción</th>
            </tr></thead><tbody>
              {(invoices.data ?? []).map(invoice => <tr key={invoice.id} className="border-t border-ink-100">
                <td className="px-4 py-3 font-medium">{invoice.invoice_number}</td><td className="px-4 py-3">#{invoice.patient_id}</td>
                <td className="px-4 py-3">{invoice.issue_date}</td><td className="px-4 py-3">{invoice.currency} {Number(invoice.total).toFixed(2)}</td>
                <td className="px-4 py-3">{Number(invoice.amount_paid).toFixed(2)}</td><td className="px-4 py-3 font-semibold">{outstanding(invoice).toFixed(2)}</td>
                <td className="px-4 py-3 capitalize">{invoice.status.replace("_", " ")}</td>
                <td className="px-4 py-3 flex gap-2">{<button className="btn-secondary btn-sm inline-flex items-center gap-1" onClick={() => void downloadPdf(invoice.id, invoice.invoice_number)}><Download className="w-3 h-3" /> PDF</button>}{outstanding(invoice) > 0 && invoice.status !== "void" && <button className="btn-secondary btn-sm inline-flex items-center gap-1" onClick={() => { setError(""); setPaymentFor(invoice.id); setPaymentAmount(outstanding(invoice).toFixed(2)); }}><Wallet className="w-3 h-3" /> Cobrar</button>}</td>
              </tr>)}
            </tbody></table></div>
        )}
      </section>
      {paymentFor !== null && <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4">
        <div className="card w-full max-w-md space-y-4"><h2 className="font-semibold">Registrar pago · Factura #{paymentFor}</h2>
          <label className="block text-sm">Importe<input className="input mt-1" type="number" min="0.01" step="0.01" value={paymentAmount} onChange={e => setPaymentAmount(e.target.value)} /></label>
          <label className="block text-sm">Método<select className="select mt-1" value={paymentMethod} onChange={e => setPaymentMethod(e.target.value as typeof paymentMethod)}><option value="cash">Efectivo</option><option value="card">Tarjeta</option><option value="bank_transfer">Transferencia</option><option value="insurance">Seguro</option><option value="online">Online</option><option value="other">Otro</option></select></label>
          <div className="flex justify-end gap-2"><button className="btn-secondary" onClick={() => setPaymentFor(null)}>Cancelar</button><button className="btn-primary" disabled={!paymentAmount || Number(paymentAmount) <= 0 || pay.isPending} onClick={() => pay.mutate()}>Registrar pago</button></div>
        </div>
      </div>}
    </div>
  );
}
