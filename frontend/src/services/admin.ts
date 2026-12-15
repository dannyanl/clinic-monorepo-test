import api from "./api";
import type { User, Specialty } from "../types";

export interface Location {
  id: number;
  name: string;
  address?: string | null;
  phone?: string | null;
  timezone: string;
  tenant_id: number;

}

// ─── Specialties ────────────────────────────────────────────
export const listSpecialties = () =>
  api.get<Specialty[]>("/specialties/").then((r) => r.data);

export const createSpecialty = (data: { name: string; description?: string }) =>
  api.post<Specialty>("/specialties/", data).then((r) => r.data);

export const updateSpecialty = (id: number, data: Partial<{ name: string; description: string }>) =>
  api.patch<Specialty>(`/specialties/${id}`, data).then((r) => r.data);

export const deleteSpecialty = (id: number) =>
  api.delete(`/specialties/${id}`);

// ─── Locations ───────────────────────────────────────────────
export const listLocations = () =>
  api.get<Location[]>("/locations").then((r) => r.data);

export const createLocation = (data: { name: string; address?: string; phone?: string }) =>
  api.post<Location>("/locations", data).then((r) => r.data);

export const updateLocation = (id: number, data: Partial<Location>) =>
  api.patch<Location>(`/locations/${id}`, data).then((r) => r.data);

export const deleteLocation = (id: number) =>
  api.delete(`/locations/${id}`);

// ─── Clinic service catalog ──────────────────────────────────
export interface ClinicService {
  id: number; tenant_id: number; name: string; description?: string | null;
  category: string; duration_minutes: number; price: string | number;
  currency: string; is_active: boolean;
}
export const listClinicServices = (includeInactive = true) =>
  api.get<ClinicService[]>("/clinic-services", { params: { include_inactive: includeInactive } }).then(r => r.data);
export const createClinicService = (data: Omit<ClinicService, "id" | "tenant_id" | "is_active">) =>
  api.post<ClinicService>("/clinic-services", data).then(r => r.data);
export const updateClinicService = (id: number, data: Partial<Omit<ClinicService, "id" | "tenant_id">>) =>
  api.patch<ClinicService>(`/clinic-services/${id}`, data).then(r => r.data);
export const archiveClinicService = (id: number) =>
  api.delete<ClinicService>(`/clinic-services/${id}`).then(r => r.data);

// ─── Users ───────────────────────────────────────────────────
export const listUsers = () =>
  api.get<User[]>("/users/").then((r) => r.data);

export const updateUser = (id: number, data: Partial<{ full_name: string; role: string; is_active: boolean; phone: string; clinic_role_id?: number | null }>) =>
  api.patch<User>(`/users/${id}`, data).then((r) => r.data);

// ─── Admin logs ──────────────────────────────────────────────
export const listLogs = () =>
  api.get<any[]>("/admin/logs").then((r) => r.data);

export interface ClinicOperations {
  period: { from: string; to: string };
  appointments: { total: number; completed: number; cancelled: number; no_show: number; pending: number; confirmed: number; checked_in: number; completion_rate: number; no_show_rate: number };
  staff: { total: number; active: number; inactive: number };
  doctors: { doctor_id: number; doctor_name: string; appointments: number; completed: number; no_show: number }[];
  locations: { location_id: number; location_name: string; appointments: number }[];
}
export const getClinicOperations = (from: string, to: string) =>
  api.get<ClinicOperations>("/reports/clinic-operations", { params: { from_date: from, to_date: to } }).then(r => r.data);
