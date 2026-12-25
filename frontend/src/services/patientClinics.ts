import { api } from "./api";

export interface PatientClinic {
  tenant_id: number;
  tenant_slug: string;
  tenant_name: string;
  network_id: number | null;
  status: "active" | "revoked";
  source: "home" | "network" | "patient_opt_in";
  is_primary: boolean;
  is_active: boolean;
}

export interface PatientClinicSwitch {
  access_token: string;
  refresh_token: string;
  token_type: string;
  active_tenant_id: number;
  active_tenant_name: string;
  active_tenant_slug: string;
}

export async function getMyPatientClinics(): Promise<PatientClinic[]> {
  const { data } = await api.get<PatientClinic[]>("/patients/me/clinics");
  return data;
}

export async function linkPatientClinic(tenantId: number, current_password: string): Promise<PatientClinic> {
  const { data } = await api.post<PatientClinic>(`/patients/me/clinics/${tenantId}`, { current_password });
  return data;
}

export async function activatePatientClinic(tenantId: number): Promise<PatientClinicSwitch> {
  const { data } = await api.post<PatientClinicSwitch>(`/patients/me/clinics/${tenantId}/activate`);
  return data;
}
