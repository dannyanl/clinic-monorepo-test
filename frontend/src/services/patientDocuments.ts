import { api } from "./api";

export interface PatientDocument {
  id: number;
  patient_id: number;
  appointment_id?: number | null;
  title: string;
  description?: string;
  file_name: string;
  file_size?: number;
  mime_type?: string;
  document_date?: string;
  created_at: string;
}

export async function listPatientDocuments(patientId: number): Promise<PatientDocument[]> {
  const { data } = await api.get<PatientDocument[]>(
    `/patient-documents/patient/${patientId}`
  );
  return data;
}

export async function uploadPatientDocument(
  patientId: number,
  file: File,
  title: string,
  description?: string,
  documentDate?: string,
  appointmentId?: number | null
): Promise<{ id: number; title: string; file_name: string }> {
  const form = new FormData();
  form.append("patient_id", String(patientId));
  form.append("title", title);
  form.append("file", file);
  if (description) form.append("description", description);
  if (documentDate) form.append("document_date", documentDate);
  if (appointmentId) form.append("appointment_id", String(appointmentId));
  const { data } = await api.post("/patient-documents", form, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return data;
}

export async function downloadPatientDocument(id: number): Promise<Blob> {
  const { data } = await api.get<Blob>(`/patient-documents/${id}/download`, {
    responseType: "blob",
  });
  return data;
}

export async function deletePatientDocument(id: number): Promise<void> {
  await api.delete(`/patient-documents/${id}`);
}
