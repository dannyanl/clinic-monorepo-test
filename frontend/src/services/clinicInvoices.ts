import api from "./api";

export interface ClinicInvoiceItem {
  id: number; description: string; quantity: string; unit_price: string;
  tax_rate: string; line_subtotal: string; line_tax: string; line_total: string;
}
export interface ClinicInvoice {
  id: number; patient_id: number; appointment_id?: number | null;
  invoice_number: string; currency: string; status: string;
  subtotal: string; tax_total: string; discount_total: string; total: string;
  amount_paid: string; issue_date: string; due_date?: string | null;
  notes?: string | null; created_at: string; items: ClinicInvoiceItem[];
}
export const listClinicInvoices = (): Promise<ClinicInvoice[]> =>
  api.get<ClinicInvoice[]>("/clinic-invoices", { params: { page_size: 200 } }).then(r => r.data);
export const createClinicInvoice = (data: {
  patient_id: number; currency: string; due_date?: string;
  items: { description: string; quantity: number; unit_price: number; tax_rate: number }[];
}): Promise<ClinicInvoice> =>
  api.post<ClinicInvoice>("/clinic-invoices", data).then(r => r.data);
export const recordClinicInvoicePayment = (id: number, data: {
  amount: number; method: "cash" | "card" | "bank_transfer" | "insurance" | "online" | "other"; reference?: string;
}): Promise<{ status: string; amount_paid: string; balance_due: string }> =>
  api.post(`/clinic-invoices/${id}/payments`, data).then(r => r.data);

export const downloadClinicInvoicePdf = (id: number): Promise<Blob> =>
  api.get(`/clinic-invoices/${id}/pdf`, { responseType: "blob" }).then(r => r.data);
