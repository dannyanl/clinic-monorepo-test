import { api } from "./api";

export interface CertificateOut {
  id: number;
  patient_id: number;
  doctor_id: number;
  appointment_id?: number;
  certificate_type: string;
  purpose?: string;
  content: string;
  valid_days?: number;
  serial_number: string;
  is_revoked: boolean;
  issued_at: string;
  expires_at?: string;
  doctor_name?: string;
  patient_name?: string;
  tenant_name?: string;
}

export interface CertificateCreate {
  patient_id: number;
  appointment_id?: number;
  certificate_type?: string;
  purpose?: string;
  content: string;
  valid_days?: number;
}

export const listCertificates = async (params?: { patient_id?: number }) =>
  api.get<CertificateOut[]>("/certificates", { params }).then((r) => r.data);

export const getCertificate = async (id: number) =>
  api.get<CertificateOut>(`/certificates/${id}`).then((r) => r.data);

export const createCertificate = async (payload: CertificateCreate) =>
  api.post<CertificateOut>("/certificates", payload).then((r) => r.data);

export const revokeCertificate = async (id: number) =>
  api.post<CertificateOut>(`/certificates/${id}/revoke`).then((r) => r.data);

export const getCertificatePrintUrl = (id: number) =>
  `/api/v1/certificates/${id}/html`;
