import { api } from "./api";

export interface CertificateVerifyResult {
  found: boolean;
  serial_number: string;
  status: "valid" | "expired" | "revoked" | "not_found";
  certificate_type?: string | null;
  certificate_type_label?: string | null;
  issued_at?: string | null;
  expires_at?: string | null;
  doctor_name?: string | null;
  tenant_name?: string | null;
}

export const verifyCertificate = (serial: string) =>
  api.get<CertificateVerifyResult>(`/verify-certificate/${encodeURIComponent(serial.trim())}`).then(r => r.data);
