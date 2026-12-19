import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileCheck, CheckCircle, ClipboardList } from "lucide-react";

import { Spinner } from "../../components/ui/Spinner";
import Modal from "../../components/ui/Modal";
import {
  getConsentTemplate,
  listConsentTemplates,
  myConsents,
  signConsent,
  type ConsentTemplateSummary,
  type SignedConsent,
} from "../../services/consents";
import { useAuthStore } from "../../store/authStore";
import { useI18n } from "../../i18n";
import { listAppointments } from "../../services/appointments";

export default function ConsentsPage() {
  const { t } = useI18n();
  const role = useAuthStore((s) => s.user?.role);
  const qc = useQueryClient();
  const [viewingId, setViewingId] = useState<number | null>(null);
  const [signatureText, setSignatureText] = useState("");
  const [appointmentId, setAppointmentId] = useState("");
  const [err, setErr] = useState<string | null>(null);

  const appointmentsQuery = useQuery({
    queryKey: ["consents", "appointments"],
    queryFn: () => listAppointments({ page_size: 100 }),
    enabled: role === "patient",
  });
  const templatesQuery = useQuery({
    queryKey: ["consent-templates"],
    queryFn: listConsentTemplates,
  });
  const templates: ConsentTemplateSummary[] = templatesQuery.data ?? [];

  const templateQuery = useQuery({
    queryKey: ["consent-template", viewingId],
    queryFn: () => getConsentTemplate(viewingId!),
    enabled: viewingId !== null,
  });

  const signedQuery = useQuery({
    queryKey: ["my-consents"],
    queryFn: myConsents,
    enabled: role === "patient",
  });
  const signed: SignedConsent[] = signedQuery.data ?? [];

  const sign = useMutation({
    mutationFn: ({ templateId, signature, appointment }: { templateId: number; signature: string; appointment: number | null }) =>
      signConsent(templateId, signature, appointment),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["my-consents"] });
      setViewingId(null);
      setSignatureText("");
      setAppointmentId("");
      setErr(null);
    },
    onError: (e: any) => setErr(e?.response?.data?.detail ?? t("common.error")),
  });

  const isAlreadySigned = (templateId: number, version: number) =>
    signed.some((item) => item.template_id === templateId && item.template_version === version);

  const viewing = templateQuery.data;
  const canSign = role === "patient" && viewing
    && !isAlreadySigned(viewing.id, viewing.version)
    && signatureText.trim().length > 0;

  return (
    <div className="p-6 md:p-10 max-w-4xl mx-auto animate-fade-in space-y-6">
      <header>
        <h1 className="text-3xl font-extrabold flex items-center gap-2">
          <FileCheck className="w-8 h-8 text-brand-600" /> {t("consents.title")}
        </h1>
        <p className="text-sm text-ink-500">{t("consents.subtitle")}</p>
      </header>

      {role === "patient" && (
        <section>
          <h2 className="text-lg font-bold mb-3 flex items-center gap-2">
            <ClipboardList className="w-5 h-5 text-emerald-600" /> {t("consents.signed")}
          </h2>
          {signedQuery.isLoading ? <Spinner /> : signed.length === 0 ? (
            <div className="card text-ink-500 text-sm text-center py-4">{t("consents.noConsents")}</div>
          ) : (
            <div className="space-y-2">
              {signed.map((item) => (
                <div key={item.id} className="flex items-center gap-3 px-4 py-3 rounded-xl bg-emerald-50 border border-emerald-200">
                  <CheckCircle className="w-5 h-5 text-emerald-600 flex-shrink-0" />
                  <div>
                    <div className="font-semibold text-emerald-800">Documento #{item.template_id}</div>
                    <div className="text-xs text-emerald-600">
                      Versión {item.template_version} · {new Date(item.signed_at).toLocaleString()}{item.appointment_id ? ` · Cita #${item.appointment_id}` : ""}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      <section>
        <h2 className="text-lg font-bold mb-3">
          {role === "patient" ? t("consents.pending") : t("consents.title")}
        </h2>
        {templatesQuery.isLoading ? <Spinner /> : templatesQuery.isError ? (
          <div className="card text-sm text-rose-600">{t("common.error")}</div>
        ) : templates.length === 0 ? (
          <div className="card text-ink-500 text-sm text-center py-6">{t("consents.noConsents")}</div>
        ) : (
          <div className="space-y-3">
            {templates.map((template) => {
              const alreadySigned = isAlreadySigned(template.id, template.version);
              return (
                <div key={template.id} className="card flex items-start gap-4">
                  <div className={`w-10 h-10 rounded-xl grid place-items-center flex-shrink-0 ${alreadySigned ? "bg-emerald-100" : "bg-brand-100"}`}>
                    {alreadySigned
                      ? <CheckCircle className="w-5 h-5 text-emerald-600" />
                      : <FileCheck className="w-5 h-5 text-brand-600" />}
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="font-bold">{template.title}</div>
                    <div className="text-xs text-ink-500 mt-1">Código: {template.code} · Versión {template.version}</div>
                    {alreadySigned && (
                      <div className="text-xs text-emerald-600 mt-1 font-semibold">✓ {t("consents.signed")}</div>
                    )}
                  </div>
                  <button className="btn-secondary btn-sm" onClick={() => {
                    setErr(null);
                    setSignatureText("");
                    setAppointmentId("");
                    setViewingId(template.id);
                  }}>
                    {alreadySigned ? t("consents.view") : role === "patient" ? "Leer y firmar" : t("consents.view")}
                  </button>
                </div>
              );
            })}
          </div>
        )}
      </section>

      <Modal
        open={viewingId !== null}
        onClose={() => { setViewingId(null); setSignatureText(""); setErr(null); }}
        title={viewing?.title ?? t("consents.title")}
        size="lg"
      >
        <div className="space-y-4">
          {templateQuery.isLoading ? <Spinner /> : templateQuery.isError ? (
            <div className="text-sm text-rose-600">{t("common.error")}</div>
          ) : viewing ? (
            <>
              <div className="text-xs text-ink-500">Código: {viewing.code} · Versión {viewing.version}</div>
              <div className="prose prose-sm max-w-none text-ink-700 bg-ink-50 rounded-xl p-4 max-h-80 overflow-y-auto text-sm leading-relaxed whitespace-pre-wrap">
                {viewing.body}
              </div>
              {role === "patient" && !isAlreadySigned(viewing.id, viewing.version) && (
                <div className="border-t border-ink-100 pt-4 space-y-2">
                  <label className="label">{t("consents.signatureLabel")}</label>
                  <label className="block text-sm">Cita relacionada (opcional)
                    <select className="select mt-1 w-full" value={appointmentId} onChange={event => setAppointmentId(event.target.value)}>
                      <option value="">Consentimiento general</option>
                      {(appointmentsQuery.data ?? []).map(item => <option key={item.id} value={item.id}>{new Date(item.starts_at).toLocaleString()} · Cita #{item.id}</option>)}
                    </select>
                  </label>
                  <input
                    className="input"
                    value={signatureText}
                    onChange={(event) => setSignatureText(event.target.value)}
                    maxLength={255}
                    placeholder="Escribe tu nombre completo como firma"
                    autoComplete="name"
                  />
                  <p className="text-xs text-ink-500">
                    Al firmar confirmas que has leído y aceptado esta versión del documento.
                  </p>
                </div>
              )}
              {isAlreadySigned(viewing.id, viewing.version) && (
                <div className="text-sm text-emerald-700 bg-emerald-50 rounded-lg p-3">
                  Esta versión ya está firmada.
                </div>
              )}
            </>
          ) : null}
          {err && <div className="text-sm text-rose-600 bg-rose-50 rounded-lg px-3 py-2">{err}</div>}
          <div className="flex justify-end gap-2">
            <button className="btn-secondary" onClick={() => setViewingId(null)}>{t("common.close")}</button>
            {canSign && (
              <button
                className="btn-primary"
                disabled={sign.isPending}
                onClick={() => sign.mutate({ templateId: viewing.id, signature: signatureText.trim(), appointment: appointmentId ? Number(appointmentId) : null })}
              >
                {sign.isPending ? <Spinner /> : <><CheckCircle className="w-4 h-4" /> {t("consents.signBtn")}</>}
              </button>
            )}
          </div>
        </div>
      </Modal>
    </div>
  );
}
