import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, FileText, RefreshCw, Wallet } from "lucide-react";
import { Spinner } from "../../components/ui/Spinner";
import { listAppointments } from "../../services/appointments";
import {
  createAppointmentInvoice,
  listClinicServices,
} from "../../services/clinicalWorkflow";
import {
  downloadClinicInvoicePdf,
  listClinicInvoices,
  recordClinicInvoicePayment,
} from "../../services/clinicInvoices";
import type { Appointment } from "../../types";

type PaymentMethod = "cash" | "card" | "bank_transfer" | "insurance" | "online" | "other";

export default function ClinicInvoices() {
  const qc = useQueryClient();
  const [appointmentId, setAppointmentId] = useState("");
  const [selectedServiceIds, setSelectedServiceIds] = useState<number[]>([]);
  const [taxRate, setTaxRate] = useState("0");
  const [discount, setDiscount] = useState("0");
  const [dueDate, setDueDate] = useState("");
  const [notes, setNotes] = useState("");
  const [paymentFor, setPaymentFor] = useState<number | null>(null);
  const [paymentAmount, setPaymentAmount] = useState("");
  const [paymentMethod, setPaymentMethod] = useState<PaymentMethod>("cash");
  const [error, setError] = useState("");

  const invoices = useQuery({ queryKey: ["clinic-invoices"], queryFn: listClinicInvoices });
  const appointments = useQuery({
    queryKey: ["clinic-invoices", "completed-appointments"],
    queryFn: () => listAppointments({ status: "completed", page_size: 200 }),
  });
  const services = useQuery({
    queryKey: ["clinic-invoices", "clinic-services"],
    queryFn: listClinicServices,
  });

  const invoicedAppointmentIds = useMemo(
    () => new Set((invoices.data ?? []).map((invoice) => invoice.appointment_id).filter(
      (id): id is number => typeof id === "number",
    )),
    [invoices.data],
  );
  const billableAppointments = useMemo(
    () => (appointments.data ?? []).filter((appointment) => !invoicedAppointmentIds.has(appointment.id)),
    [appointments.data, invoicedAppointmentIds],
  );
  const selectedAppointment = billableAppointments.find((item) => item.id === Number(appointmentId));
  const bookedServicePrice = selectedAppointment?.clinic_service_price_snapshot == null
    ? null : Number(selectedAppointment.clinic_service_price_snapshot);
  const bookedServiceCurrency = selectedAppointment?.clinic_service_currency_snapshot?.toUpperCase() ?? null;
  const selectedServices = useMemo(
    () => (services.data ?? []).filter((service) =>
      selectedServiceIds.includes(service.id) && service.id !== selectedAppointment?.clinic_service_id
    ),
    [services.data, selectedServiceIds, selectedAppointment?.clinic_service_id],
  );
  const currencies = new Set([
    ...(bookedServiceCurrency ? [bookedServiceCurrency] : []),
    ...selectedServices.map((service) => service.currency.toUpperCase()),
  ]);
  const mixedCurrencies = currencies.size > 1;
  const currency = bookedServiceCurrency ?? selectedServices[0]?.currency.toUpperCase() ?? "";
  const subtotal = (bookedServicePrice ?? 0) + selectedServices.reduce((sum, service) => sum + Number(service.price), 0);
  const hasInvoiceLines = bookedServicePrice !== null || selectedServices.length > 0;
  const tax = subtotal * (Math.min(100, Math.max(0, Number(taxRate) || 0)) / 100);
  const total = subtotal + tax - Math.max(0, Number(discount) || 0);
  const numericTaxRate = Number(taxRate);
  const numericDiscount = Number(discount);
  const validTaxRate = Number.isFinite(numericTaxRate) && numericTaxRate >= 0 && numericTaxRate <= 100;
  const validDiscount = Number.isFinite(numericDiscount) && numericDiscount >= 0 && numericDiscount <= subtotal + tax;
  const outstanding = (invoice: { total: string; amount_paid: string }) =>
    Math.max(0, Number(invoice.total) - Number(invoice.amount_paid));

  const create = useMutation({
    mutationFn: () => createAppointmentInvoice(Number(appointmentId), {
      service_ids: selectedServices.map((service) => service.id),
      tax_rate: taxRate || "0",
      discount_total: discount || "0",
      due_date: dueDate || undefined,
      notes: notes.trim() || undefined,
    }),
    onSuccess: () => {
      setAppointmentId("");
      setSelectedServiceIds([]);
      setTaxRate("0");
      setDiscount("0");
      setDueDate("");
      setNotes("");
      setError("");
      void qc.invalidateQueries({ queryKey: ["clinic-invoices"] });
    },
    onError: (e: any) => setError(e?.response?.data?.detail ?? "No se pudo emitir la factura desde la cita."),
  });

  const pay = useMutation({
    mutationFn: () => recordClinicInvoicePayment(paymentFor!, {
      amount: Number(paymentAmount), method: paymentMethod,
    }),
    onSuccess: () => {
      setPaymentFor(null);
      setPaymentAmount("");
      setError("");
      void qc.invalidateQueries({ queryKey: ["clinic-invoices"] });
    },
    onError: (e: any) => setError(e?.response?.data?.detail ?? "No se pudo registrar el cobro."),
  });

  function toggleService(id: number) {
    setSelectedServiceIds((current) =>
      current.includes(id) ? current.filter((item) => item !== id) : [...current, id],
    );
  }

  async function downloadPdf(id: number, number: string) {
    try {
      const blob = await downloadClinicInvoicePdf(id);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `${number}.pdf`;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (e: any) {
      setError(e?.response?.data?.detail ?? "No se pudo descargar la factura.");
    }
  }

  function appointmentLabel(appointment: Appointment) {
    const date = new Date(appointment.starts_at).toLocaleString();
    return `${date} · ${appointment.patient_name || `Paciente #${appointment.patient_id}`} · ${appointment.doctor_name || `Médico #${appointment.doctor_id}`}`;
  }

  const canCreate = Boolean(
    appointmentId &&
    hasInvoiceLines &&
    !mixedCurrencies &&
    total >= 0 &&
    validTaxRate &&
    validDiscount &&
    !create.isPending &&
    !invoices.isLoading &&
    !invoices.isError &&
    !appointments.isLoading &&
    !appointments.isError &&
    !services.isLoading &&
    !services.isError,
  );

  return (
    <div className="max-w-6xl mx-auto p-4 md:p-8 space-y-6">
      <header className="flex flex-wrap justify-between items-center gap-3">
        <div>
          <h1 className="text-2xl font-bold flex items-center gap-2"><FileText className="w-6 h-6" /> Facturación clínica</h1>
          <p className="text-sm text-ink-500">Facturas de pacientes, pagos y saldos pendientes. Separado de la suscripción SaaS.</p>
        </div>
        <button className="btn-secondary inline-flex items-center gap-2" onClick={() => {
          void invoices.refetch();
          void appointments.refetch();
          void services.refetch();
        }}><RefreshCw className="w-4 h-4" /> Actualizar</button>
      </header>

      {error && <p role="alert" className="rounded-lg bg-rose-50 text-rose-700 p-3 text-sm">{error}</p>}

      <section className="card p-5 space-y-4">
        <div>
          <h2 className="font-semibold">Nueva factura desde una cita</h2>
          <p className="text-sm text-ink-500">Solo aparecen citas completadas que todavía no tienen factura.</p>
        </div>

        {invoices.isError && <p role="alert" className="text-sm text-rose-700">No se pudo verificar si las citas ya tienen factura. La emisión queda bloqueada hasta recuperar la lista.</p>}
        {appointments.isLoading ? <div className="py-4 flex justify-center"><Spinner /></div> : (
          <label className="block text-sm">
            Cita completada
            <select className="select mt-1 w-full" value={appointmentId} onChange={(event) => {
              setAppointmentId(event.target.value);
              setSelectedServiceIds([]);
              setError("");
            }}>
              <option value="">Selecciona una cita</option>
              {billableAppointments.map((appointment) => (
                <option key={appointment.id} value={appointment.id}>{appointmentLabel(appointment)}</option>
              ))}
            </select>
          </label>
        )}
        {appointments.isError && <p role="alert" className="text-sm text-rose-700">No se pudieron cargar las citas completadas.</p>}
        {!appointments.isLoading && !appointments.isError && billableAppointments.length === 0 && (
          <p className="text-sm text-ink-500">No hay citas completadas pendientes de facturar.</p>
        )}

        {selectedAppointment?.clinic_service_name_snapshot && (
          <div className="rounded-lg border border-brand-200 bg-brand-50 p-3 text-sm">
            <p className="font-semibold">Servicio reservado (precio histórico)</p>
            <p>{selectedAppointment.clinic_service_name_snapshot} · {selectedAppointment.clinic_service_duration_snapshot ?? selectedAppointment.duration_minutes} min</p>
            {bookedServicePrice !== null && <p className="font-semibold">{bookedServiceCurrency} {bookedServicePrice.toFixed(2)}</p>}
            <p className="text-xs text-ink-500">Se incluirá automáticamente; no se volverá a cobrar como servicio adicional.</p>
          </div>
        )}
        <div className="space-y-2">
          <h3 className="text-sm font-semibold">Servicios adicionales</h3>
          {services.isLoading ? <div className="py-3 flex justify-center"><Spinner /></div> : (
            <div className="grid sm:grid-cols-2 gap-2">
              {(services.data ?? []).filter((service) => service.id !== selectedAppointment?.clinic_service_id).map((service) => (
                <label key={service.id} className="flex items-start gap-3 rounded-lg border border-ink-100 p-3 text-sm">
                  <input
                    type="checkbox"
                    className="mt-1"
                    checked={selectedServiceIds.includes(service.id)}
                    onChange={() => toggleService(service.id)}
                  />
                  <span className="min-w-0 flex-1">
                    <span className="block font-medium">{service.name}</span>
                    <span className="block text-ink-500">{service.category} · {service.duration_minutes} min</span>
                    <span className="block font-semibold">{service.currency.toUpperCase()} {Number(service.price).toFixed(2)}</span>
                  </span>
                </label>
              ))}
            </div>
          )}
          {services.isError && <p role="alert" className="text-sm text-rose-700">No se pudo cargar el catálogo de servicios. Comprueba los permisos de facturación.</p>}
          {!services.isLoading && !services.isError && (services.data ?? []).length === 0 && (
            <p className="text-sm text-ink-500">No hay servicios activos en el catálogo. El administrador debe configurarlos primero.</p>
          )}
        </div>

        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <label className="text-sm">Impuesto (%)<input className="input mt-1" type="number" min="0" max="100" step="0.01" value={taxRate} onChange={(event) => setTaxRate(event.target.value)} /></label>
          <label className="text-sm">Descuento ({currency || "moneda"})<input className="input mt-1" type="number" min="0" step="0.01" value={discount} onChange={(event) => setDiscount(event.target.value)} /></label>
          <label className="text-sm">Vencimiento<input className="input mt-1" type="date" value={dueDate} onChange={(event) => setDueDate(event.target.value)} /></label>
          <label className="text-sm">Notas<input className="input mt-1" maxLength={2000} value={notes} onChange={(event) => setNotes(event.target.value)} /></label>
        </div>

        {hasInvoiceLines && (
          <div className="rounded-lg bg-ink-50 p-4 text-sm space-y-1">
            {mixedCurrencies && <p className="text-rose-700" role="alert">No se pueden mezclar servicios de monedas diferentes.</p>}
            {!validTaxRate && <p className="text-rose-700" role="alert">El impuesto debe estar entre 0 y 100 %.</p>}
            {!validDiscount && <p className="text-rose-700" role="alert">El descuento no puede ser negativo ni superar el importe facturable.</p>}
            <div className="flex justify-between"><span>Subtotal estimado</span><strong>{currency} {subtotal.toFixed(2)}</strong></div>
            <div className="flex justify-between"><span>Impuestos estimados</span><strong>{currency} {tax.toFixed(2)}</strong></div>
            <div className="flex justify-between"><span>Descuento</span><strong>-{currency} {Math.max(0, Number(discount) || 0).toFixed(2)}</strong></div>
            <div className="flex justify-between border-t border-ink-200 pt-2 text-base"><span>Total estimado</span><strong>{currency} {total.toFixed(2)}</strong></div>
            <p className="text-xs text-ink-500">El servidor utiliza el precio histórico de la reserva y los precios actuales de los servicios adicionales.</p>
          </div>
        )}

        <button className="btn-primary" disabled={!canCreate} onClick={() => create.mutate()}>
          {create.isPending ? "Emitiendo…" : "Emitir factura"}
        </button>
      </section>

      <section className="card p-0 overflow-hidden">
        <div className="px-5 py-4 border-b border-ink-100"><h2 className="font-semibold">Facturas emitidas</h2></div>
        {invoices.isLoading ? <div className="p-8 flex justify-center"><Spinner /></div> : invoices.isError ? (
          <p role="alert" className="p-5 text-sm text-rose-700">No se pudieron cargar las facturas.</p>
        ) : (invoices.data ?? []).length === 0 ? <p className="p-5 text-sm text-ink-500">Todavía no hay facturas clínicas.</p> : (
          <div className="overflow-x-auto"><table className="w-full text-sm min-w-[760px]">
            <thead className="bg-ink-50 text-left text-xs uppercase text-ink-500"><tr>
              <th className="px-4 py-3">Factura</th><th className="px-4 py-3">Paciente</th><th className="px-4 py-3">Cita</th><th className="px-4 py-3">Fecha</th><th className="px-4 py-3">Total</th><th className="px-4 py-3">Pagado</th><th className="px-4 py-3">Saldo</th><th className="px-4 py-3">Estado</th><th className="px-4 py-3">Acción</th>
            </tr></thead><tbody>
              {(invoices.data ?? []).map((invoice) => <tr key={invoice.id} className="border-t border-ink-100">
                <td className="px-4 py-3 font-medium">{invoice.invoice_number}</td>
                <td className="px-4 py-3">#{invoice.patient_id}</td>
                <td className="px-4 py-3">{invoice.appointment_id ? `#${invoice.appointment_id}` : "—"}</td>
                <td className="px-4 py-3">{invoice.issue_date}</td>
                <td className="px-4 py-3">{invoice.currency} {Number(invoice.total).toFixed(2)}</td>
                <td className="px-4 py-3">{Number(invoice.amount_paid).toFixed(2)}</td>
                <td className="px-4 py-3 font-semibold">{outstanding(invoice).toFixed(2)}</td>
                <td className="px-4 py-3 capitalize">{invoice.status.replace("_", " ")}</td>
                <td className="px-4 py-3 flex gap-2">
                  <button className="btn-secondary btn-sm inline-flex items-center gap-1" onClick={() => void downloadPdf(invoice.id, invoice.invoice_number)}><Download className="w-3 h-3" /> PDF</button>
                  {outstanding(invoice) > 0 && invoice.status !== "void" && <button className="btn-secondary btn-sm inline-flex items-center gap-1" onClick={() => {
                    setError("");
                    setPaymentFor(invoice.id);
                    setPaymentAmount(outstanding(invoice).toFixed(2));
                  }}><Wallet className="w-3 h-3" /> Cobrar</button>}
                </td>
              </tr>)}
            </tbody>
          </table></div>
        )}
      </section>

      {paymentFor !== null && <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4">
        <div className="card w-full max-w-md space-y-4">
          <h2 className="font-semibold">Registrar pago · Factura #{paymentFor}</h2>
          <label className="block text-sm">Importe<input className="input mt-1" type="number" min="0.01" step="0.01" value={paymentAmount} onChange={(event) => setPaymentAmount(event.target.value)} /></label>
          <label className="block text-sm">Método<select className="select mt-1" value={paymentMethod} onChange={(event) => setPaymentMethod(event.target.value as PaymentMethod)}><option value="cash">Efectivo</option><option value="card">Tarjeta</option><option value="bank_transfer">Transferencia</option><option value="insurance">Seguro</option><option value="online">Online</option><option value="other">Otro</option></select></label>
          <div className="flex justify-end gap-2">
            <button className="btn-secondary" onClick={() => setPaymentFor(null)}>Cancelar</button>
            <button className="btn-primary" disabled={!paymentAmount || Number(paymentAmount) <= 0 || pay.isPending} onClick={() => pay.mutate()}>{pay.isPending ? "Registrando…" : "Registrar pago"}</button>
          </div>
        </div>
      </div>}
    </div>
  );
}
