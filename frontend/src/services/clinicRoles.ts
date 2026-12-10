import { api } from "./api";

export interface Permission {
  id?: number;
  resource: string;
  can_read: boolean;
  can_write: boolean;
  can_delete: boolean;
  can_export: boolean;
}

export interface ClinicRole {
  id: number;
  tenant_id: number;
  name: string;
  description?: string;
  is_active: boolean;
  role_key?: string;
  permissions: Permission[];
}

export const RESOURCES = [
  { key: "patients", label: "Pacientes" },
  { key: "doctors", label: "Médicos" },
  { key: "appointments", label: "Turnos" },
  { key: "medical_records", label: "Historia clínica" },
  { key: "inventory", label: "Inventario" },
  { key: "reports", label: "Reportes" },
  { key: "payments", label: "Pagos" },
  { key: "insurance", label: "Seguros" },
  { key: "admin", label: "Administración" },
  { key: "users", label: "Usuarios y personal" },
];

export const SYSTEM_BASE_ROLES = [
  { key: "doctor", label: "Médico / Doctor" },
  { key: "receptionist", label: "Recepcionista" },
  { key: "nurse", label: "Enfermero/a" },
  { key: "pharmacist", label: "Farmacéutico/a" },
];

export async function listClinicRoles(): Promise<ClinicRole[]> {
  const { data } = await api.get<ClinicRole[]>("/clinic-roles");
  return data;
}

export async function createClinicRole(payload: {
  name: string;
  description?: string;
  role_key?: string;
  permissions: Omit<Permission, "id">[];
}): Promise<ClinicRole> {
  const { data } = await api.post<ClinicRole>("/clinic-roles", payload);
  return data;
}

export async function updateClinicRole(
  id: number,
  payload: {
    name: string;
    description?: string;
    permissions: Omit<Permission, "id">[];
  }
): Promise<ClinicRole> {
  const { data } = await api.patch<ClinicRole>(`/clinic-roles/${id}`, payload);
  return data;
}

export async function deleteClinicRole(id: number): Promise<void> {
  await api.delete(`/clinic-roles/${id}`);
}
