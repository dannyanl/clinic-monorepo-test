import api from "./api";

export interface Prescription {
  id?: number;
  drug: string;
  dosage?: string;
  frequency?: string;
  duration?: string;
  instructions?: string;
}

export interface MedicalRecord {
  id: number;
  patient_id: number;
  doctor_id: number;
  appointment_id?: number | null;
  chief_complaint?: string | null;
  diagnosis?: string | null;
  treatment_plan?: string | null;
  notes?: string | null;
  systolic_bp_mm_hg?: number | null;
  diastolic_bp_mm_hg?: number | null;
  heart_rate_bpm?: number | null;
  respiratory_rate_min?: number | null;
  temperature_celsius?: number | null;
  oxygen_saturation_pct?: number | null;
  weight_kg?: number | null;
  height_cm?: number | null;
  bmi?: number | null;
  created_at: string;
  prescriptions: Prescription[];
  attachments: { id: number; filename: string; url?: string }[];
}

export const listRecordsForPatient = (patientId: number): Promise<MedicalRecord[]> =>
  api.get<MedicalRecord[]>(`/medical-records/patient/${patientId}`).then((r) => r.data);

export const getRecord = (id: number): Promise<MedicalRecord> =>
  api.get<MedicalRecord>(`/medical-records/${id}`).then((r) => r.data);

export const createRecord = (data: {
  patient_id: number;
  doctor_id?: number;
  appointment_id?: number;
  chief_complaint?: string;
  diagnosis?: string;
  treatment_plan?: string;
  notes?: string;
  systolic_bp_mm_hg?: number;
  diastolic_bp_mm_hg?: number;
  heart_rate_bpm?: number;
  respiratory_rate_min?: number;
  temperature_celsius?: number;
  oxygen_saturation_pct?: number;
  weight_kg?: number;
  height_cm?: number;
  prescriptions?: Omit<Prescription, "id">[];
}): Promise<MedicalRecord> =>
  api.post<MedicalRecord>("/medical-records", data).then((r) => r.data);

export const updateRecord = (id: number, data: Partial<{
  chief_complaint: string; diagnosis: string; treatment_plan: string; notes: string;
  prescriptions: Omit<Prescription, "id">[];
}>): Promise<MedicalRecord> =>
  api.patch<MedicalRecord>(`/medical-records/${id}`, data).then((r) => r.data);

export const getPrescriptionPDF = (recordId: number): Promise<Blob> =>
  api.get(`/medical-records/${recordId}/prescription.pdf`, { responseType: "blob" }).then((r) => r.data);
