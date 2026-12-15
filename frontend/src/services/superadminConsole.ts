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
