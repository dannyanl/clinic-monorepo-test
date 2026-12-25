import api from "./api";

export interface ClinicService {
  id: number;
  name: string;
  description?: string | null;
  category: string;
  duration_minutes: number;
  price: string;
  currency: string;
  is_active: boolean;
}

export interface AppointmentInvoice {
  id: number;
  appointment_id: number | null;
  patient_id: number;
  invoice_number: string;
  currency: string;
  status: string;
  subtotal: string;
  tax_total: string;
  discount_total: string;
  total: string;
  amount_paid: string;
  items: Array<{
    id: number;
    description: string;
    quantity: string;
    unit_price: string;
    tax_rate: string;
    line_subtotal: string;
    line_tax: string;
    line_total: string;
  }>;
}

/** Active services from the current clinic only. */
export const listClinicServices = (): Promise<ClinicService[]> =>
  api.get<ClinicService[]>("/clinic-services").then((response) => response.data);

/**
 * Creates the clinic invoice from the active catalog after the appointment is
 * completed. Prices are read and recalculated by the server, never trusted
 * from browser input.
 */
export const createAppointmentInvoice = (
  appointmentId: number,
  payload: {
    service_ids: number[];
    tax_rate?: string;
    discount_total?: string;
    due_date?: string;
    notes?: string;
  },
): Promise<AppointmentInvoice> =>
  api.post<AppointmentInvoice>(
    `/clinic-invoices/from-appointment/${appointmentId}`,
    payload,
  ).then((response) => response.data);
