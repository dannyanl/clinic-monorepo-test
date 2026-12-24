import { api } from "./api";
import type { AuthTokens, User } from "../types";

export async function login(
  email: string,
  password: string,
  totp_code?: string
): Promise<AuthTokens> {
  const payload: Record<string, string> = { email, password };
  if (totp_code) payload.totp_code = totp_code;
  const { data } = await api.post<AuthTokens>("/auth/login", payload);
  return data;
}

export async function refreshAccessToken(refresh_token: string): Promise<AuthTokens> {
  const { data } = await api.post<AuthTokens>("/auth/refresh", { refresh_token });
  return data;
}

export async function register(payload: {
  email: string;
  password: string;
  full_name: string;
  phone?: string;
  dni?: string;
  birth_date?: string;
  role?: string;
}): Promise<AuthTokens> {
  const { data } = await api.post<AuthTokens>("/auth/register", payload);
  return data;
}

export async function registerPatient(payload: {
  email: string;
  password: string;
  full_name: string;
  phone?: string;
  tenant_id?: number;
  dni?: string;
  identity_country_code?: string;
  birth_date?: string;
}): Promise<AuthTokens> {
  const { data } = await api.post<AuthTokens>("/auth/register/patient", payload);
  return data;
}

export async function registerAdmin(payload: {
  email: string;
  password: string;
  full_name: string;
  phone?: string;
  clinic_name: string;
  clinic_address?: string;
  clinic_city?: string;
  clinic_country?: string;
  clinic_phone?: string;
  clinic_lat?: number;
  clinic_lng?: number;
  timezone?: string;
  default_currency?: string;
  default_lang?: string;
}): Promise<{ detail: string }> {
  const { data } = await api.post<{ detail: string }>("/auth/register/admin", payload);
  return data;
}

export async function registerStaff(payload: {
  email: string;
  password: string;
  full_name: string;
  phone?: string;
  role: string;
  clinic_role_id?: number;
}): Promise<AuthTokens> {
  const { data } = await api.post<AuthTokens>("/auth/register/staff", payload);
  return data;
}

export async function resendEmailVerification(email: string): Promise<{ detail: string }> {
  const { data } = await api.post<{ detail: string }>("/auth/email/resend", { email });
  return data;
}

export async function getMe(): Promise<User> {
  const { data } = await api.get<User>("/auth/me");
  return data;
}

export async function updateMe(
  userId: number,
  payload: { full_name?: string; phone?: string }
): Promise<User> {
  const { data } = await api.patch<User>(`/users/${userId}`, payload);
  return data;
}

export async function changePassword(payload: {
  current_password: string;
  new_password: string;
}): Promise<void> {
  await api.post("/auth/password/change", payload);
}
