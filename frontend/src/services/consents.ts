import api from "./api";

export interface ConsentTemplate {
  id: number;
  code: string;
  title: string;
  body: string;
  version: number;
}

export interface ConsentTemplateSummary {
  id: number;
  code: string;
  title: string;
  version: number;
}

export interface SignedConsent {
  id: number;
  template_id: number;
  template_version: number;
  signed_at: string;
}

export const listConsentTemplates = (): Promise<ConsentTemplateSummary[]> =>
  api.get<ConsentTemplateSummary[]>("/consents/templates").then((r) => r.data);

export const getConsentTemplate = (id: number): Promise<ConsentTemplate> =>
  api.get<ConsentTemplate>(`/consents/templates/${id}`).then((r) => r.data);

export const createConsentTemplate = (data: {
  code: string;
  title: string;
  body: string;
  version?: number;
}): Promise<{ id: number; version: number }> =>
  api.post("/consents/templates", { version: 1, ...data }).then((r) => r.data);

export const updateConsentTemplate = (
  id: number,
  data: { code: string; title: string; body: string; version: number }
): Promise<{ id: number; version: number }> =>
  api.put(`/consents/templates/${id}`, data).then((r) => r.data);

export const signConsent = (
  templateId: number,
  signatureText: string,
): Promise<{ id: number; template_id: number; template_version: number; signed_at: string }> =>
  api.post("/consents/sign", {
    template_id: templateId,
    signature_text: signatureText,
  }).then((r) => r.data);

export const myConsents = (): Promise<SignedConsent[]> =>
  api.get<SignedConsent[]>("/consents/me").then((r) => r.data);
