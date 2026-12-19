import api from "./api";

export type DataRequestKind = "export" | "rectification" | "delete";
export type DataRequestStatus = "pending" | "in_review" | "approved" | "completed" | "rejected" | "retained";

export interface DataRequest {
  id: number;
  user_id: number;
  user_email?: string | null;
  kind: DataRequestKind;
  type?: DataRequestKind;
  status: DataRequestStatus;
  notes?: string | null;
  requested_changes?: Record<string, unknown> | null;
  decision_notes?: string | null;
  created_at: string;
  reviewed_at?: string | null;
  resolved_at?: string | null;
}

export interface PendingPolicy {
  id: number;
  kind: string;
  version: string;
  content?: string;
  effective_at?: string;
}

export interface RetentionPolicy {
  id?: number;
  category: string;
  retention_days: number;
  enabled: boolean;
  legal_hold: boolean;
  notes?: string | null;
  updated_at?: string | null;
  enforcement_mode: "manual_review_only";
}

export interface RetentionPreview {
  category: string;
  enabled: boolean;
  legal_hold: boolean;
  blocked_by_legal_hold: boolean;
  retention_days: number;
  cutoff: string;
  candidate_count: number;
  deletion_performed: false;
  enforcement_mode: "manual_review_only";
  detail: string;
}

export const listDataRequests = (): Promise<DataRequest[]> =>
  api.get<DataRequest[]>("/compliance/data-requests").then((r) => r.data);

export const listMyDataRequests = (): Promise<DataRequest[]> =>
  api.get<DataRequest[]>("/compliance/me/data-requests").then((r) => r.data);

export const createDataRequest = (
  data: { kind: DataRequestKind; notes?: string; requested_changes?: Record<string, unknown> }
): Promise<{ id: number; kind: DataRequestKind; status: DataRequestStatus }> =>
  api.post("/compliance/data-requests", data).then((r) => r.data);

export const resolveDataRequest = (
  id: number,
  data: { status: "approved" | "rejected"; decision_notes?: string }
): Promise<Pick<DataRequest, "id" | "kind" | "status" | "decision_notes">> =>
  api.post(`/compliance/data-requests/${id}/review`, data).then((r) => r.data);

export const getPendingPolicies = (): Promise<PendingPolicy[]> =>
  api.get<PendingPolicy[]>("/compliance/policies/me/pending").then((r) => r.data);

export const acceptPolicy = (policyId: number): Promise<void> =>
  api.post("/compliance/policies/accept", { policy_id: policyId }).then(() => undefined);

export const listRetentionPolicies = (): Promise<RetentionPolicy[]> =>
  api.get<RetentionPolicy[]>("/compliance/retention-policies").then((r) => r.data);

export const saveRetentionPolicy = (
  category: string,
  data: { retention_days: number; enabled: boolean; legal_hold: boolean; notes?: string }
): Promise<RetentionPolicy> =>
  api.put<RetentionPolicy>(`/compliance/retention-policies/${category}`, data).then((r) => r.data);

export const previewRetentionPolicy = (category: string): Promise<RetentionPreview> =>
  api.post<RetentionPreview>(`/compliance/retention-policies/${category}/preview`).then((r) => r.data);

export const startReviewDataRequest = (id: number): Promise<Pick<DataRequest, "id" | "kind" | "status" | "reviewed_at">> =>
  api.post(`/compliance/data-requests/${id}/start-review`).then((r) => r.data);
