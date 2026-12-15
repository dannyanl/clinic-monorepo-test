import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Download, FileText, Plus, Receipt, Wallet } from "lucide-react";

import Modal from "../components/ui/Modal";
import { Spinner } from "../components/ui/Spinner";
import { listAppointments } from "../services/appointments";
import {
  downloadClinicInvoicePdf,
  listClinicInvoices,
  recordClinicInvoicePayment,
  type ClinicInvoice,
} from "../services/clinicInvoices";
import {
  createAppointmentInvoice,
  listClinicServices,
} from "../services/clinicalWorkflow";
import { useAuthStore } from "../store/authStore";
import { useI18n } from "../i18n";

type PaymentMethod = "cash" | "card" | "bank_transfer" | "insurance" | "other";

function money(value: string | number, currency: string) {
  return new Intl.NumberFormat(undefined, { style: "currency", currency }).format(Number(value));
}

export default function Payments() {
  const { t } = useI18n();
  const qc = useQueryClient();
  const role = useAuthStore((s) => s.user?.role);
  const canManage = role === "admin" || role === "receptionist";

  const [appointmentId, setAppointmentId] = useState("");
  const [serviceIds, setServiceIds] = useState<number[]>([]);
  const [taxRate, setTaxRate] = useState("0.00");
  const [discountTotal, setDiscountTotal] = useState("0.00");
  const [formError, setFormError] = useState("");
  const [paymentInvoice, setPaymentInvoice] = useState<ClinicInvoice | null>(null);
  const [paymentAmount, setPaymentAmount] = useState("");
  const [paymentMethod, setPaymentMethod] = useState<PaymentMethod>("cash");
  const [paymentReference, setPaymentReference] = useState("");

  const invoicesQuery = useQuery({
    queryKey: ["clinic-invoices"],
    queryFn: listClinicInvoices,
    enabled: canManage,
  });
  const appointmentsQuery = useQuery({
    queryKey: ["appointments-for-invoicing"],
    queryFn: listAppointments,
    enabled: canManage,
  });
  const servicesQuery = useQuery({
    queryKey: ["clinic-services"],
    queryFn: listClinicServices,
    enabled: canManage,
  });

  const invoices = invoicesQuery.data ?? [];
  const services = (servicesQuery.data ?? []).filter((service) => service.is_active);
  const invoicedAppointmentIds = useMemo(
    () => new Set(invoices.map((invoice) => invoice.appointment_id).filter((id): id is number => id !== null && id !== undefined)),
    [invoices],
  );
  const completedUnbilled = (appointmentsQuery.data ?? []).filter(
    (appointment) => appointment.status === "completed" && !invoicedAppointmentIds.has(appointment.id),
  );

  const createInvoice = useMutation({
    mutationFn: () => {
      if (!appointmentId || serviceIds.length === 0) {
        throw new Error("Selecciona una consulta y al menos un servicio.");
      }
      return createAppointmentInvoice(Number(appointmentId), {
        service_ids: serviceIds,
        tax_rate: taxRate,
        discount_total: discountTotal,
      });
    },
    onSuccess: async () => {
      setAppointmentId("");
      setServiceIds([]);
      setTaxRate("0.00");
      setDiscountTotal("0.00");
      setFormError("");
      await qc.invalidateQueries({ queryKey: ["clinic-invoices"] });
    },
    onError: (error: any) => setFormError(error?.response?.data?.detail ?? error.message ?? t("common.error")),
  });

  const collectPayment = useMutation({
    mutationFn: () => {
      if (!paymentInvoice) throw new Error("Selecciona una factura.");
      return recordClinicInvoicePayment(paymentInvoice.id, {
        amount: Number(paymentAmount),
        method: paymentMethod,
        reference: paymentReference.trim() || undefined,
      });
    },
    onSuccess: async () => {
      setPaymentInvoice(null);
      setPaymentAmount("");
      setPaymentReference("");
      await qc.invalidateQueries({ queryKey: ["clinic-invoices"] });
    },
    onError: (error: any) => setFormError(error?.response?.data?.detail ?? t("common.error")),
  });

  async function downloadInvoice(invoice: ClinicInvoice) {
    try {
      const blob = await downloadClinicInvoicePdf(invoice.id);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `${invoice.invoice_number}.pdf`;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (error: any) {
      setFormError(error?.response?.data?.detail ?? t("common.error"));
    }
  }

  if (!canManage) {
    return <div className="p-6"><div className="card text-sm text-ink-500">La facturación está disponible para administración y recepción.</div></div>;
  }

  const loading = invoicesQuery.isLoading || appointmentsQuery.isLoading || servicesQuery.isLoading;

  return (
    <div className="p-6 md:p-10 max-w-6xl mx-auto animate-fade-in space-y-6">
      <header>
        <div className="flex items-center gap-3 mb-1">
          <Wallet className="w-6 h-6 text-brand-600" />
          <h1 className="text-3xl font-extrabold">{t("payments.title")}</h1>
        </div>
        <p className="text-sm text-ink-500">Facturación clínica, cobros parciales y saldos pendientes.</p>
      </header>

      <section className="card space-y-4">
        <div className="flex items-center gap-2 font-bold">
          <Plus className="w-5 h-5 text-brand-600" /> Crear factura desde consulta completada
        </div>
        {appointmentsQuery.isLoading || servicesQuery.isLoading ? <Spinner /> : (
          <>
            {completedUnbilled.length === 0 ? (
              <p className="text-sm text-ink-500">No hay consultas completadas pendientes de facturación.</p>
            ) : (
              <div className="grid md:grid-cols-2 gap-3">
                <label className="text-sm md:col-span-2">Consulta completada *
                  <select className="select mt-1" value={appointmentId} onChange={(event) => setAppointmentId(event.target.value)}>
                    <option value="">Seleccionar consulta</option>
                    {completedUnbilled.map((appointment) => (
                      <option key={appointment.id} value={appointment.id}>
                        #{appointment.id} · {appointment.patient_name ?? `Paciente #${appointment.patient_id}`} · {new Date(appointment.starts_at).toLocaleString()}
                      </option>
                    ))}
                  </select>
                </label>
                <div className="md:col-span-2">
                  <div className="text-sm font-semibold mb-2">Servicios a facturar *</div>
                  {services.length === 0 ? (
                    <p className="text-sm text-amber-700">Primero crea servicios activos en Administración de clínica → Catálogo de servicios.</p>
                  ) : (
                    <div className="grid sm:grid-cols-2 gap-2">
                      {services.map((service) => (
                        <label key={service.id} className="flex items-start gap-2 rounded-lg border border-ink-200 p-3 text-sm">
                          <input
                            type="checkbox"
                            checked={serviceIds.includes(service.id)}
                            onChange={(event) => setServiceIds((current) =>
                              event.target.checked ? [...current, service.id] : current.filter((id) => id !== service.id)
                            )}
                          />
                          <span className="min-w-0 flex-1">
                            <span className="block font-semibold">{service.name}</span>
                            <span className="text-xs text-ink-500">{service.category} · {service.duration_minutes} min</span>
                          </span>
                          <span className="font-semibold whitespace-nowrap">{money(service.price, service.currency)}</span>
                        </label>
                      ))}
                    </div>
                  )}
                </div>
                <label className="text-sm">Impuesto (%)
                  <input className="input mt-1" type="number" min="0" max="100" step="0.01" value={taxRate} onChange={(event) => setTaxRate(event.target.value)} />
                </label>
                <label className="text-sm">Descuento
                  <input className="input mt-1" type="number" min="0" step="0.01" value={discountTotal} onChange={(event) => setDiscountTotal(event.target.value)} />
                </label>
              </div>
            )}
            {formError && <p role="alert" className="text-sm text-rose-600">{formError}</p>}
            <div className="flex justify-end">
              <button
                className="btn-primary"
                disabled={!appointmentId || serviceIds.length === 0 || createInvoice.isPending || services.length === 0}
                onClick={() => createInvoice.mutate()}
              >
                {createInvoice.isPending ? <Spinner /> : <><Receipt className="w-4 h-4" /> Crear factura</>}
              </button>
            </div>
          </>
        )}
      </section>

      <section className="space-y-3">
        <div className="flex items-center justify-between gap-3">
          <h2 className="text-xl font-bold flex items-center gap-2"><FileText className="w-5 h-5" /> Facturas</h2>
          <span className="text-sm text-ink-500">{invoices.length} registradas</span>
        </div>
        {loading ? <Spinner /> : invoicesQuery.isError ? (
          <div className="card text-sm text-rose-600">No se pudieron cargar las facturas.</div>
        ) : invoices.length === 0 ? (
          <div className="card text-sm text-ink-500">Todavía no hay facturas emitidas.</div>
        ) : (
          <div className="space-y-3">
            {invoices.map((invoice) => {
              const balance = Math.max(0, Number(invoice.total) - Number(invoice.amount_paid));
              return (
                <article key={invoice.id} className="card space-y-3">
                  <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
                    <div>
                      <div className="font-bold">{invoice.invoice_number}</div>
                      <div className="text-xs text-ink-500">
                        Paciente #{invoice.patient_id} · Consulta {invoice.appointment_id ? `#${invoice.appointment_id}` : "manual"} · {new Date(invoice.created_at).toLocaleDateString()}
                      </div>
                    </div>
                    <span className={`badge ${invoice.status === "paid" ? "badge-green" : invoice.status === "void" ? "badge-rose" : "badge-amber"}`}>
                      {invoice.status.replaceAll("_", " ")}
                    </span>
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-sm">
                    <div><div className="text-xs text-ink-500">Subtotal</div><strong>{money(invoice.subtotal, invoice.currency)}</strong></div>
                    <div><div className="text-xs text-ink-500">Impuestos</div><strong>{money(invoice.tax_total, invoice.currency)}</strong></div>
                    <div><div className="text-xs text-ink-500">Total</div><strong>{money(invoice.total, invoice.currency)}</strong></div>
                    <div><div className="text-xs text-ink-500">Saldo pendiente</div><strong>{money(balance, invoice.currency)}</strong></div>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button className="btn-secondary btn-sm" onClick={() => downloadInvoice(invoice)}>
                      <Download className="w-3.5 h-3.5" /> Descargar PDF
                    </button>
                    {balance > 0 && invoice.status !== "void" && (
                      <button className="btn-primary btn-sm" onClick={() => {
                        setFormError("");
                        setPaymentInvoice(invoice);
                        setPaymentAmount(balance.toFixed(2));
                      }}>
                        <CheckCircle2 className="w-3.5 h-3.5" /> Registrar cobro
                      </button>
                    )}
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </section>

      <Modal open={paymentInvoice !== null} onClose={() => setPaymentInvoice(null)} title="Registrar cobro" size="md">
        {paymentInvoice && (
          <div className="space-y-4">
            <div className="rounded-lg bg-ink-50 p-3 text-sm">
              <div className="font-semibold">{paymentInvoice.invoice_number}</div>
              <div className="text-ink-500">Saldo pendiente: {money(Number(paymentInvoice.total) - Number(paymentInvoice.amount_paid), paymentInvoice.currency)}</div>
            </div>
            <label className="label">Importe
              <input className="input mt-1" type="number" min="0.01" max={(Number(paymentInvoice.total) - Number(paymentInvoice.amount_paid)).toFixed(2)} step="0.01" value={paymentAmount} onChange={(event) => setPaymentAmount(event.target.value)} />
            </label>
            <label className="label">Método de pago
              <select className="select mt-1" value={paymentMethod} onChange={(event) => setPaymentMethod(event.target.value as PaymentMethod)}>
                <option value="cash">Efectivo</option>
                <option value="card">Tarjeta</option>
                <option value="bank_transfer">Transferencia bancaria</option>
                <option value="insurance">Seguro médico</option>
                <option value="other">Otro</option>
              </select>
            </label>
            <label className="label">Referencia (opcional)
              <input className="input mt-1" maxLength={120} value={paymentReference} onChange={(event) => setPaymentReference(event.target.value)} />
            </label>
            {formError && <p role="alert" className="text-sm text-rose-600">{formError}</p>}
            <div className="flex justify-end gap-2">
              <button className="btn-secondary" onClick={() => setPaymentInvoice(null)}>Cancelar</button>
              <button
                className="btn-primary"
                disabled={collectPayment.isPending || !paymentAmount || Number(paymentAmount) <= 0 || Number(paymentAmount) > Number(paymentInvoice.total) - Number(paymentInvoice.amount_paid)}
                onClick={() => collectPayment.mutate()}
              >
                {collectPayment.isPending ? <Spinner /> : "Guardar cobro"}
              </button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
