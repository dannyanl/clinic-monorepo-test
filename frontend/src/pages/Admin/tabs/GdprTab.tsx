import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Shield, CheckCircle, XCircle, Clock, Eye, Save, Search } from "lucide-react";
import { Spinner } from "../../../components/ui/Spinner";
import Modal from "../../../components/ui/Modal";
import {
  listDataRequests,
  resolveDataRequest,
  startReviewDataRequest,
  listRetentionPolicies,
  saveRetentionPolicy,
  previewRetentionPolicy,
  type DataRequest,
  type RetentionPreview,
} from "../../../services/compliance";

const STATUS_LABEL: Record<string, string> = {
  pending: "Pendiente",
  in_review: "En revisión",
  approved: "Aprobada; pendiente de entrega",
  completed: "Completada",
  rejected: "Rechazada",
  retained: "Acceso revocado; datos conservados",
};
const STATUS_COLOR: Record<string, string> = {
  pending: "badge-amber",
  in_review: "badge-blue",
  approved: "badge-blue",
  completed: "badge-green",
  rejected: "badge-rose",
  retained: "badge-amber",
};
const TYPE_LABEL: Record<string, string> = {
  export: "Exportación",
  rectification: "Rectificación",
  delete: "Supresión / cierre",
};
const RETENTION_CATEGORIES = [
  { id: "appointments", label: "Citas" },
  { id: "medical_records", label: "Historias clínicas" },
  { id: "patient_documents", label: "Documentos médicos" },
  { id: "consent_signatures", label: "Consentimientos firmados" },
  { id: "billing_records", label: "Facturación" },
  { id: "audit_logs", label: "Auditorías de acceso" },
];

type Draft = { retention_days: number; enabled: boolean; legal_hold: boolean; notes: string };

export default function GdprTab() {
  const qc = useQueryClient();
  const [resolving, setResolving] = useState<DataRequest | null>(null);
  const [notes, setNotes] = useState("");
  const [action, setAction] = useState<"approved" | "rejected">("approved");
  const [err, setErr] = useState<string | null>(null);
  const [drafts, setDrafts] = useState<Record<string, Draft>>({});
  const [previews, setPreviews] = useState<Record<string, RetentionPreview>>({});
  const [previewError, setPreviewError] = useState<string | null>(null);

  const { data: requests = [], isLoading } = useQuery({
    queryKey: ["data-requests"],
    queryFn: listDataRequests,
  });
  const { data: policies = [], isLoading: policiesLoading } = useQuery({
    queryKey: ["retention-policies"],
    queryFn: listRetentionPolicies,
  });

  useEffect(() => {
    setDrafts((current) => {
      const next = { ...current };
      for (const category of RETENTION_CATEGORIES) {
        const policy = policies.find((item) => item.category === category.id);
        if (!next[category.id]) {
          next[category.id] = {
            retention_days: policy?.retention_days ?? 0,
            enabled: policy?.enabled ?? false,
            legal_hold: policy?.legal_hold ?? false,
            notes: policy?.notes ?? "",
          };
        }
      }
      return next;
    });
  }, [policies]);

  async function openForReview(item: DataRequest) {
    setErr(null);
    try {
      await startReviewDataRequest(item.id);
      await qc.invalidateQueries({ queryKey: ["data-requests"] });
      setResolving(item);
      setAction("approved");
      setNotes("");
    } catch (e: any) {
      setErr(e?.response?.data?.detail ?? "No se pudo iniciar la revisión");
    }
  }

  const resolve = useMutation({
    mutationFn: () => resolveDataRequest(resolving!.id, {
      status: action,
      decision_notes: notes || undefined,
    }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["data-requests"] });
      setResolving(null);
      setNotes("");
    },
    onError: (e: any) => setErr(e?.response?.data?.detail ?? "Error al revisar la solicitud"),
  });

  const savePolicy = useMutation({
    mutationFn: ({ category, draft }: { category: string; draft: Draft }) =>
      saveRetentionPolicy(category, draft),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["retention-policies"] }),
    onError: (e: any) => setPreviewError(e?.response?.data?.detail ?? "No se pudo guardar la política"),
  });

  const pending = requests.filter((r) => ["pending", "in_review"].includes(r.status));
  const resolved = requests.filter((r) => ["approved", "completed", "rejected", "retained"].includes(r.status));

  function updateDraft(category: string, patch: Partial<Draft>) {
    setDrafts((current) => ({
      ...current,
      [category]: { ...(current[category] ?? { retention_days: 0, enabled: false, legal_hold: false, notes: "" }), ...patch },
    }));
  }

  async function preview(category: string) {
    setPreviewError(null);
    try {
      const result = await previewRetentionPolicy(category);
      setPreviews((current) => ({ ...current, [category]: result }));
    } catch (e: any) {
      setPreviewError(e?.response?.data?.detail ?? "Guarda primero la política para poder previsualizarla.");
    }
  }

  return (
    <div className="space-y-8">
      <section>
        <div className="mb-5">
          <h2 className="text-xl font-bold flex items-center gap-2">
            <Shield className="w-5 h-5 text-brand-600" /> Solicitudes de privacidad
          </h2>
          <p className="text-sm text-ink-500">
            Revisa exportaciones, correcciones y solicitudes de supresión. Cada decisión queda auditada.
          </p>
        </div>
        {err && !resolving && <div role="alert" className="text-sm text-rose-700 bg-rose-50 rounded-lg px-3 py-2 mb-3">{err}</div>}

        {isLoading ? <Spinner /> : (
          <div className="space-y-6">
            <div>
              <h3 className="font-bold mb-3 text-ink-700 flex items-center gap-2">
                <Clock className="w-4 h-4 text-amber-500" /> Pendientes de revisión ({pending.length})
              </h3>
              {pending.length === 0 ? (
                <div className="card text-ink-500 text-sm text-center py-6">No hay solicitudes pendientes.</div>
              ) : (
                <div className="space-y-2">
                  {pending.map((r) => (
                    <div key={r.id} className="card flex flex-col sm:flex-row sm:items-center gap-4">
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="font-semibold">{r.user_email ?? `Usuario #${r.user_id}`}</span>
                          <span className="badge-blue text-xs">{TYPE_LABEL[r.kind] ?? r.kind}</span>
                          <span className={`badge ${STATUS_COLOR[r.status] ?? "badge-blue"} text-xs`}>{STATUS_LABEL[r.status] ?? r.status}</span>
                        </div>
                        <div className="text-xs text-ink-400 mt-1">Solicitado: {new Date(r.created_at).toLocaleString()}</div>
                        {r.requested_changes && (
                          <pre className="text-xs text-ink-600 mt-2 rounded bg-ink-50 p-2 whitespace-pre-wrap break-words">
                            {JSON.stringify(r.requested_changes, null, 2)}
                          </pre>
                        )}
                        {r.notes && <p className="text-xs text-ink-500 mt-1">{r.notes}</p>}
                      </div>
                      <button
                        className="btn-primary btn-sm flex items-center gap-1.5 self-start"
                        onClick={() => void openForReview(r)}>
                        <Eye className="w-3.5 h-3.5" /> Revisar
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {resolved.length > 0 && (
              <div>
                <h3 className="font-bold mb-3 text-ink-700">Historial ({resolved.length})</h3>
                <div className="card p-0 overflow-hidden">
                  <table className="w-full text-sm">
                    <thead className="bg-ink-50 text-ink-600 text-xs uppercase">
                      <tr>
                        <th className="text-left px-4 py-3">Usuario</th>
                        <th className="text-left px-4 py-3">Tipo</th>
                        <th className="text-left px-4 py-3">Estado</th>
                        <th className="text-left px-4 py-3">Resuelto</th>
                      </tr>
                    </thead>
                    <tbody>
                      {resolved.map((r) => (
                        <tr key={r.id} className="border-t border-ink-100">
                          <td className="px-4 py-3">{r.user_email ?? `#${r.user_id}`}</td>
                          <td className="px-4 py-3">{TYPE_LABEL[r.kind] ?? r.kind}</td>
                          <td className="px-4 py-3"><span className={`badge ${STATUS_COLOR[r.status]}`}>{STATUS_LABEL[r.status]}</span></td>
                          <td className="px-4 py-3 text-ink-500">{r.resolved_at ? new Date(r.resolved_at).toLocaleDateString() : "—"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}
      </section>

      <section className="space-y-4">
        <div>
          <h2 className="text-xl font-bold flex items-center gap-2"><Shield className="w-5 h-5 text-brand-600" /> Retención de datos</h2>
          <p className="text-sm text-ink-500">
            Configura plazos por categoría según las obligaciones aplicables a tu clínica. Las políticas solo generan vistas previas; no borran registros.
          </p>
        </div>
        {policiesLoading ? <Spinner /> : RETENTION_CATEGORIES.map(({ id, label }) => {
          const draft = drafts[id] ?? { retention_days: 0, enabled: false, legal_hold: false, notes: "" };
          const previewResult = previews[id];
          return (
            <div key={id} className="card space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="font-semibold">{label}</h3>
                <span className="text-xs text-ink-500">Revisión manual; sin borrado automático</span>
              </div>
              <div className="grid sm:grid-cols-3 gap-3">
                <label className="text-sm">Conservar durante (días)
                  <input className="input mt-1" type="number" min={1} max={36500}
                    value={draft.retention_days || ""}
                    placeholder="Sin definir"
                    onChange={(e) => updateDraft(id, { retention_days: Number(e.target.value) })} />
                </label>
                <label className="flex items-center gap-2 text-sm mt-2">
                  <input type="checkbox" checked={draft.enabled}
                    onChange={(e) => updateDraft(id, { enabled: e.target.checked })} />
                  Política activa
                </label>
                <label className="flex items-center gap-2 text-sm mt-2">
                  <input type="checkbox" checked={draft.legal_hold}
                    onChange={(e) => updateDraft(id, { legal_hold: e.target.checked })} />
                  Retención legal / bloqueo
                </label>
              </div>
              <label className="block text-sm">Notas de la clínica
                <textarea className="input mt-1" rows={2} maxLength={2000} value={draft.notes}
                  onChange={(e) => updateDraft(id, { notes: e.target.value })} />
              </label>
              <div className="flex flex-wrap gap-2">
                <button className="btn-primary btn-sm flex items-center gap-1.5"
                  onClick={() => savePolicy.mutate({ category: id, draft })}
                  disabled={savePolicy.isPending || !Number.isInteger(draft.retention_days) || draft.retention_days < 1 || draft.retention_days > 36500}>
                  <Save className="w-3.5 h-3.5" /> Guardar política
                </button>
                <button className="btn-secondary btn-sm flex items-center gap-1.5" onClick={() => void preview(id)}>
                  <Search className="w-3.5 h-3.5" /> Vista previa
                </button>
              </div>
              {previewResult && (
                <div className="rounded-lg bg-ink-50 p-3 text-sm">
                  <p><strong>{previewResult.candidate_count}</strong> registros anteriores al corte de {new Date(previewResult.cutoff).toLocaleDateString()}.</p>
                  <p className="text-xs text-ink-500 mt-1">{previewResult.detail}</p>
                  <p className="text-xs font-semibold mt-1">Borrado realizado: No</p>
                </div>
              )}
            </div>
          );
        })}
        {previewError && <div role="alert" className="text-sm text-rose-600">{previewError}</div>}
      </section>

      <Modal open={resolving !== null} onClose={() => setResolving(null)} title="Revisar solicitud de privacidad" size="sm">
        <div className="space-y-4">
          <p className="text-sm text-ink-600">
            {resolving?.kind === "delete"
              ? "Aprobar revoca el acceso del usuario y oculta su perfil; no elimina automáticamente historias clínicas, consentimientos, facturas ni auditorías."
              : resolving?.kind === "rectification"
                ? "Aprobar aplica únicamente los campos personales permitidos. No modifica diagnósticos ni notas clínicas."
                : "Aprobar habilita la descarga de los datos por el propio usuario."}
          </p>
          <div>
            <label className="label">Decisión</label>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <button type="button" onClick={() => setAction("approved")}
                className={`flex items-center gap-2 px-4 py-3 rounded-xl border-2 font-semibold text-sm transition ${action === "approved" ? "border-emerald-500 bg-emerald-50 text-emerald-700" : "border-ink-200 hover:border-emerald-300"}`}>
                <CheckCircle className="w-4 h-4 text-emerald-600" /> Aprobar
              </button>
              <button type="button" onClick={() => setAction("rejected")}
                className={`flex items-center gap-2 px-4 py-3 rounded-xl border-2 font-semibold text-sm transition ${action === "rejected" ? "border-rose-500 bg-rose-50 text-rose-700" : "border-ink-200 hover:border-rose-300"}`}>
                <XCircle className="w-4 h-4 text-rose-600" /> Rechazar
              </button>
            </div>
          </div>
          <div>
            <label className="label">Justificación / notas de decisión</label>
            <textarea className="input" rows={3} value={notes} onChange={(e) => setNotes(e.target.value)}
              placeholder="Registra la verificación y los motivos de la decisión." />
          </div>
          {err && <div role="alert" className="text-sm text-rose-600 bg-rose-50 rounded-lg px-3 py-2">{err}</div>}
          <div className="flex gap-2 justify-end">
            <button className="btn-secondary" onClick={() => setResolving(null)}>Cancelar</button>
            <button className="btn-primary" onClick={() => resolve.mutate()} disabled={resolve.isPending}>
              {resolve.isPending ? "Guardando…" : "Confirmar decisión"}
            </button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
