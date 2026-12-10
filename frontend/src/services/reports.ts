import { api } from "./api";
import type { DashboardMetrics } from "../types";

export async function getDashboard(): Promise<DashboardMetrics> {
  const { data } = await api.get<DashboardMetrics>("/reports/dashboard");
  return data;
}

export async function getDoctorDashboard(): Promise<{
  appointments_today: number;
  appointments_this_week: number;
  total_patients: number;
  revenue_month: number;
  pending_to_confirm: number;
}> {
  const { data } = await api.get("/reports/doctor-dashboard");
  return data;
}

export interface OccupancyReport {
  doctor_id: number;
  doctor_name: string;
  total_slots: number;
  booked_slots: number;
  /** Ratio in the range 0..1. */
  occupancy_rate: number;
}

export interface CancellationReport {
  period_start: string;
  period_end: string;
  total: number;
  cancelled: number;
  no_show: number;
  /** Ratio in the range 0..1; includes cancellations and no-shows. */
  cancellation_rate: number;
}

export interface RevenueReport {
  period_start: string;
  period_end: string;
  total_revenue: number;
  by_doctor: Record<string, number>;
}

export async function getOccupancy(date_from: string, date_to: string): Promise<OccupancyReport[]> {
  const { data } = await api.get("/reports/occupancy", { params: { date_from, date_to } });
  return data;
}

export async function getCancellations(date_from: string, date_to: string): Promise<CancellationReport> {
  const { data } = await api.get("/reports/cancellations", { params: { date_from, date_to } });
  return data;
}

export async function getRevenue(date_from: string, date_to: string): Promise<RevenueReport> {
  const { data } = await api.get("/reports/revenue", { params: { date_from, date_to } });
  return data;
}

export async function getNpsAggregate(): Promise<{
  avg_score: number;
  promoters: number;
  passives: number;
  detractors: number;
  total: number;
  nps_score: number;
}> {
  const { data } = await api.get("/surveys/admin/aggregate");
  return data;
}

export function buildExportUrl(
  type: "appointments_csv" | "appointments_xlsx" | "appointments_pdf" | "patients_csv",
  params?: Record<string, string>
): string {
  const map: Record<string, string> = {
    appointments_csv: "/export/appointments.csv",
    appointments_xlsx: "/export/appointments.xlsx",
    appointments_pdf: "/export/appointments.pdf",
    patients_csv: "/export/patients.csv",
  };
  const base = `/api/v1${map[type]}`;
  if (!params) return base;
  const qs = new URLSearchParams(params).toString();
  return qs ? `${base}?${qs}` : base;
}
