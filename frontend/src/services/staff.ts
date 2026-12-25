import { api } from "./api";

export interface StaffMember {
  id: number;
  full_name: string;
  email: string;
  phone?: string;
  role: string;
  clinic_role_id?: number;
  is_active: boolean;
  created_at: string;
  doctor_id?: number;
  specialty?: string;
  location_id?: number | null;
  location_name?: string | null;
}

export interface StaffCreatePayload {
  email: string;
  full_name: string;
  phone?: string;
  password: string;
  role?: string;
  clinic_role_id?: number;
  specialty_id?: number;
  license_number?: string;
  bio?: string;
  consultation_fee?: number;
  location_id?: number | null;
}

export interface StaffUpdatePayload {
  full_name?: string;
  phone?: string;
  role?: string;
  clinic_role_id?: number;
  is_active?: boolean;
  location_id?: number | null;
}

export const listStaff = (params?: {
  role?: string;
  q?: string;
  include_inactive?: boolean;
}): Promise<StaffMember[]> =>
  api.get<StaffMember[]>("/staff", { params }).then((r) => r.data);

export const createStaff = (data: StaffCreatePayload): Promise<StaffMember> =>
  api.post<StaffMember>("/staff", data).then((r) => r.data);

export const updateStaff = (id: number, data: StaffUpdatePayload): Promise<StaffMember> =>
  api.patch<StaffMember>(`/staff/${id}`, data).then((r) => r.data);

export const toggleStaff = (id: number): Promise<StaffMember> =>
  api.post<StaffMember>(`/staff/${id}/toggle`).then((r) => r.data);

export const removeStaff = (id: number): Promise<void> =>
  api.delete(`/staff/${id}`).then(() => undefined);

export interface DoctorSchedule {
  id: number; doctor_id: number; weekday: number; start_time: string;
  end_time: string; slot_minutes: number; location_id: number | null;
}
export type DoctorScheduleInput = Omit<DoctorSchedule, "id" | "doctor_id">;
export const listDoctorSchedules = (doctorId: number): Promise<DoctorSchedule[]> =>
  api.get<DoctorSchedule[]>(`/doctors/${doctorId}/schedules`).then(r => r.data);
export const replaceDoctorSchedules = (doctorId: number, schedules: DoctorScheduleInput[]): Promise<DoctorSchedule[]> =>
  api.put<DoctorSchedule[]>(`/doctors/${doctorId}/schedules`, schedules).then(r => r.data);
