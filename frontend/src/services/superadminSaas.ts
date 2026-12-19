import { api } from "./api";

export interface SaaSOverview {
  tenants_total: number; tenants_active: number; subscriptions_active: number;
  subscriptions_trialing: number; subscriptions_past_due: number; subscriptions_canceled_30d: number;
  mrr_by_currency: Record<string, number>; arr_by_currency: Record<string, number>;
  collected_30d_by_currency: Record<string, number>; currency_note: string;
}
export interface SaaSSubscriptionRow {
  id: number; tenant_id: number; tenant_name: string; tenant_slug: string; tenant_status: string;
  plan_code: string; plan_name: string; status: string; billing_interval: string; currency: string;
  monthly_price_cents: number | null; yearly_price_cents: number | null;
  current_period_end: string | null; cancel_at_period_end: boolean; created_at: string | null;
}
export interface SaaSInvoiceRow {
  id: number; tenant_name: string; tenant_slug: string; invoice_number: string | null;
  status: string; amount_due_cents: number; amount_paid_cents: number; currency: string;
  hosted_invoice_url: string | null; invoice_pdf_url: string | null; due_at: string | null;
  paid_at: string | null; created_at: string | null;
}
export interface SaaSUsageRow {
  tenant_id: number; tenant_name: string; tenant_slug: string; metric: string; quantity: number;
  period_start: string; period_end: string;
}
export const getSaaSOverview = () => api.get<SaaSOverview>("/superadmin/saas/overview").then(r=>r.data);
export const listSaaSSubscriptions = () => api.get<{total:number;items:SaaSSubscriptionRow[]}>("/superadmin/saas/subscriptions").then(r=>r.data);
export const listSaaSInvoices = () => api.get<{total:number;items:SaaSInvoiceRow[]}>("/superadmin/saas/invoices").then(r=>r.data);
export const listSaaSUsage = () => api.get<{total:number;items:SaaSUsageRow[]}>("/superadmin/saas/usage").then(r=>r.data);
