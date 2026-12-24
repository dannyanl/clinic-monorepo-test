import { api } from "./api";

export type PatientClinic = {
  tenant_id: number;
  tenant_slug: string;
  tenant_name: string;
  network_id: number | null;
  status: string;
  source: string;
  is_primary: boolean;
  is_active: boolean;
};

export type TransferCandidate = {
  resource_type: string;
  record_id: string;
  summary: string;
  recorded_at?: string | null;
  preview: Record<string, unknown>;
  preview_checksum: string;
};
export type TransferRequest = { id: number; patient_id?: number; source_tenant_id: number; destination_tenant_id: number; status: string; submitted_at: string; expires_at: string; clarification_message?: string | null };
export type ImportedRecord = { id: number; patient_id?: number; source_tenant_id: number; source_resource_type: string; source_record_id: string; payload: Record<string, unknown>; checksum_sha256: string; provenance: Record<string, unknown>; imported_at: string };

export async function getMyClinics(): Promise<PatientClinic[]> {
  const { data } = await api.get("/patients/me/clinics");
  return data;
}

export async function createRecordTransfer(input: { destination_tenant_id: number; reason?: string; consent_confirmed: boolean; idempotency_key: string }) {
  const { data } = await api.post("/patient-record-transfers/requests", input);
  return data;
}
export async function getMyRecordTransfers(): Promise<TransferRequest[]> {
  const { data } = await api.get("/patient-record-transfers/requests/me");
  return data;
}
export async function getTransferInbox(): Promise<TransferRequest[]> {
  const { data } = await api.get("/patient-record-transfers/origin/inbox");
  return data;
}
export type TransferCandidatePage = { items: TransferCandidate[]; offset: number; limit: number; total: number; has_more: boolean };
export async function getTransferCandidates(id: number, offset = 0): Promise<TransferCandidatePage> {
  const { data } = await api.get(`/patient-record-transfers/origin/${id}/available-records`, { params: { offset, limit: 100 } });
  return data;
}
export async function decideRecordTransfer(id: number, input: { decision: "approve" | "reject" | "clarification"; selections?: { resource_type: string; record_id: string; preview_checksum: string }[]; message?: string }) {
  const { data } = await api.post(`/patient-record-transfers/origin/${id}/decision`, input);
  return data;
}
type ImportedRecordPage = { items: ImportedRecord[]; offset: number; limit: number; total: number; has_more: boolean };

async function getAllImportedPages(endpoint: string): Promise<ImportedRecord[]> {
  const items: ImportedRecord[] = [];
  let offset = 0;
  let hasMore = true;
  while (hasMore) {
    const { data } = await api.get<ImportedRecordPage>(endpoint, { params: { offset, limit: 100 } });
    if (!Array.isArray(data.items)) throw new Error("Invalid imported-record page response");
    items.push(...data.items);
    offset = data.offset + data.items.length;
    hasMore = Boolean(data.has_more);
    if (data.items.length === 0 && hasMore) throw new Error("Imported-record pagination did not advance");
  }
  return items;
}

export async function getImportedRecords(): Promise<ImportedRecord[]> {
  return getAllImportedPages("/patient-record-transfers/destination/imports");
}

export async function getClinicalImportedRecords(): Promise<ImportedRecord[]> {
  return getAllImportedPages("/patient-record-transfers/destination/clinical-imports");
}

export type TransferredAttachment = {
  id: number;
  transferred_record_id: number;
  file_name: string;
  mime_type: string;
  file_size: number;
  checksum_sha256: string;
  provenance: Record<string, unknown>;
  created_at: string;
};

type TransferredAttachmentPage = {
  items: TransferredAttachment[];
  offset: number;
  limit: number;
  total: number;
  has_more: boolean;
};

export async function approveTransferredAttachment(requestId: number, documentId: number) {
  const { data } = await api.post(
    `/patient-record-transfers/origin/${requestId}/attachments/${documentId}/approve`,
  );
  return data;
}

export async function getTransferredAttachments(): Promise<TransferredAttachment[]> {
  const items: TransferredAttachment[] = [];
  let offset = 0;
  let hasMore = true;
  while (hasMore) {
    const { data } = await api.get<TransferredAttachmentPage>(
      "/patient-record-transfers/destination/attachments",
      { params: { offset, limit: 100 } },
    );
    if (!Array.isArray(data.items)) throw new Error("Invalid transferred-attachment page response");
    items.push(...data.items);
    offset = data.offset + data.items.length;
    hasMore = Boolean(data.has_more);
    if (data.items.length === 0 && hasMore) throw new Error("Transferred-attachment pagination did not advance");
  }
  return items;
}

export async function downloadTransferredAttachment(attachmentId: number, fileName: string) {
  const { data } = await api.get(
    `/patient-record-transfers/destination/attachments/${attachmentId}/download`,
    { responseType: "blob" },
  );
  const url = URL.createObjectURL(data);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = fileName || "medical-attachment";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

export type PendingTransferredAttachment = {
  request_id: number;
  document_id: number;
  patient_id: number;
  destination_tenant_id: number;
  source_tenant_id: number;
  file_name: string;
  mime_type: string | null;
  file_size: number | null;
};

type PendingTransferredAttachmentPage = {
  items: PendingTransferredAttachment[];
  offset: number;
  limit: number;
  total: number;
  has_more: boolean;
};

export async function getPendingTransferredAttachments(): Promise<PendingTransferredAttachment[]> {
  const items: PendingTransferredAttachment[] = [];
  let offset = 0;
  let hasMore = true;
  while (hasMore) {
    const { data } = await api.get<PendingTransferredAttachmentPage>(
      "/patient-record-transfers/origin/pending-attachments",
      { params: { offset, limit: 100 } },
    );
    if (!Array.isArray(data.items)) throw new Error("Invalid pending-attachment page response");
    items.push(...data.items);
    offset = data.offset + data.items.length;
    hasMore = Boolean(data.has_more);
    if (data.items.length === 0 && hasMore) throw new Error("Pending-attachment pagination did not advance");
  }
  return items;
}
