import { api } from "./api";

export interface AdminPlan {
  id: number; code: string; name: string; description: string | null; currency: string;
  monthly_price_cents: number | null; yearly_price_cents: number | null;
  max_staff: number | null; max_doctors: number | null; max_patients: number | null;
  max_appointments_month: number | null; features: string[]; is_active: boolean;
  sort_order: number; available_monthly: boolean; available_yearly: boolean;
}
export interface GlobalUser {
  id: number; email: string; full_name: string; role: string; tenant_id: number | null;
  tenant_name: string | null; is_active: boolean; is_blocked: boolean;
  email_verified: boolean; two_factor_enabled: boolean; deleted_at: string | null; created_at: string | null;
}
export interface AuditEvent {
  id: number; actor_id: number | null; action: string; entity: string | null;
  entity_id: number | null; ip: string | null; created_at: string | null;
}
export interface OperationsOverview {
  clinics_total: number; clinics_active: number; clinics_suspended: number;
  clinics_pending_deletion: number; users_locked: number; audit_events_24h: number;
  subscriptions_past_due: number;
}
export const listAdminPlans = () => api.get<AdminPlan[]>("/billing/admin/plans").then(r => r.data);
export const createAdminPlan = (data: Partial<AdminPlan> & { code: string; name: string }) =>
  api.post<AdminPlan>("/billing/admin/plans", data).then(r => r.data);
export const updateAdminPlan = (id: number, data: Partial<AdminPlan>) =>
  api.patch<AdminPlan>(`/billing/admin/plans/${id}`, data).then(r => r.data);
export const listGlobalUsers = (params: { q?: string; status?: string; limit?: number; offset?: number }) =>
  api.get<{ total: number; items: GlobalUser[] }>("/superadmin/users", { params }).then(r => r.data);
export const updateGlobalUserStatus = (id: number, data: { is_active: boolean; is_blocked: boolean }) =>
  api.patch(`/superadmin/users/${id}/status`, data).then(r => r.data);
export const listGlobalAudit = (params: { action?: string; entity?: string; limit?: number; offset?: number }) =>
  api.get<{ total: number; items: AuditEvent[] }>("/superadmin/audit", { params }).then(r => r.data);
export const getOperationsOverview = () =>
  api.get<OperationsOverview>("/superadmin/operations/overview").then(r => r.data);

export interface SupportTicketRow {
  id: number; tenant_id: number | null; tenant_name: string | null;
  created_by_id: number | null; created_by_email: string | null;
  subject: string; description: string; category: string; priority: string; status: string;
  assigned_to_id: number | null; messages: { author_id: number; author_role: string; message: string; created_at: string }[];
  created_at: string | null; updated_at: string | null;
}
export interface PlatformSettings {
  maintenance_mode: boolean; public_registration_enabled: boolean; announcement_enabled: boolean;
  announcement_message: string; default_language: "en" | "es" | "pt" | "fr";
}
export const listSupportTickets = (params: { status?: string; limit?: number; offset?: number }) =>
  api.get<{ total: number; items: SupportTicketRow[] }>("/superadmin/support/tickets", { params }).then(r => r.data);
export const updateSupportTicket = (id: number, data: { status?: string; priority?: string; assigned_to_id?: number | null; message?: string }) =>
  api.patch(`/superadmin/support/tickets/${id}`, data).then(r => r.data);
export const getPlatformSettings = () =>
  api.get<PlatformSettings>("/superadmin/settings").then(r => r.data);
export const updatePlatformSettings = (data: Partial<PlatformSettings>) =>
  api.patch<PlatformSettings>("/superadmin/settings", data).then(r => r.data);

export interface MySupportTicket {
  id: number; subject: string; category: string; priority: string; status: string;
  messages: { author_id: number; author_role: string; message: string; created_at: string }[];
  created_at: string | null; updated_at: string | null;
}
export const createSupportTicket = (data: { subject: string; description: string; category: string }) =>
  api.post("/support/tickets", data).then(r => r.data);
export const listMySupportTickets = () =>
  api.get<MySupportTicket[]>("/support/tickets/mine").then(r => r.data);
