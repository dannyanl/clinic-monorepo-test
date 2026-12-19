import api from "./api";

export interface Tenant {
  id: number;
  name: string;
  subdomain: string;
  plan: string;
  is_active: boolean;
  created_at: string;
  support_email?: string;
}

export const listTenants = (): Promise<Tenant[]> =>
  api.get<Tenant[]>("/tenants").then((r) => r.data);

export const getCurrentTenant = (): Promise<Tenant> =>
  api.get<Tenant>("/tenants/current").then((r) => r.data);

export const updateTenant = (
  id: number,
  data: { name?: string; plan?: string; is_active?: boolean; support_email?: string }
): Promise<Tenant> =>
  api.patch<Tenant>(`/tenants/${id}`, data).then((r) => r.data);


export interface ClinicOnboarding {
  tenant_id: number;
  slug: string;
  name: string;
  timezone: string;
  default_currency: string;
  default_lang: string;
  address_line?: string | null;
  city?: string | null;
  country?: string | null;
  phone?: string | null;
  onboarding_completed: boolean;
}

export const getClinicOnboarding = (): Promise<ClinicOnboarding> =>
  api.get<ClinicOnboarding>("/tenants/onboarding").then((r) => r.data);

export const completeClinicOnboarding = (
  data: Omit<ClinicOnboarding, "tenant_id" | "slug" | "onboarding_completed">
): Promise<ClinicOnboarding> =>
  api.put<ClinicOnboarding>("/tenants/onboarding", data).then((r) => r.data);
