import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileCheck, Plus, Edit3, CheckCircle } from "lucide-react";
import { Spinner } from "../../../components/ui/Spinner";
import Modal from "../../../components/ui/Modal";
import {
  createConsentTemplate,
  getConsentTemplate,
  listConsentTemplates,
  updateConsentTemplate,
  type ConsentTemplate,
  type ConsentTemplateSummary,
} from "../../../services/consents";

export default function ConsentTemplatesTab() {
  const qc = useQueryClient();
  const [modal, setModal] = useState(false);
  const [editing, setEditing] = useState<ConsentTemplate | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [form, setForm] = useState({ code: "", title: "", body: "" });
  const [err, setErr] = useState<string | null>(null);

  const { data: templates = [], isLoading } = useQuery({
    queryKey: ["consent-templates"],
    queryFn: listConsentTemplates,
  });

  const save = useMutation({
    mutationFn: () => editing
      ? updateConsentTemplate(editing.id, {
          code: editing.code,
          title: form.title,
          body: form.body,
          version: editing.version + 1,
        })
      : createConsentTemplate({
          code: form.code.trim(),
          title: form.title,
          body: form.body,
          version: 1,
        }),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["consent-templates"] });
      setModal(false);
      setEditing(null);
    },
    onError: (e: any) => setErr(e?.response?.data?.detail ?? "Error al guardar"),
  });

  function openCreate() {
    setForm({ code: "", title: "", body: "" });
    setEditing(null);
    setErr(null);
    setModal(true);
  }

  async function openEdit(template: ConsentTemplateSummary) {
    setErr(null);
    setLoadingDetail(true);
    try {
      const detail = await getConsentTemplate(template.id);
      setEditing(detail);
      setForm({ code: detail.code, title: detail.title, body: detail.body });
      setModal(true);
    } catch (e: any) {
      setErr(e?.response?.data?.detail ?? "No se pudo cargar la plantilla.");
    } finally {
      setLoadingDetail(false);
    }
  }

  return (
    <>
      <div className="flex items-center justify-between mb-5 gap-3">
        <div>
          <h2 className="text-xl font-bold flex items-center gap-2">
            <FileCheck className="w-5 h-5 text-brand-600" /> Plantillas de consentimiento
          </h2>
          <p className="text-sm text-ink-500">Documentos versionados que los pacientes leen y firman.</p>
        </div>
        <button className="btn-gradient" onClick={openCreate}>
          <Plus className="w-4 h-4" /> Nueva plantilla
        </button>
      </div>

      {err && !modal && <div role="alert" className="text-sm text-rose-600 mb-3">{err}</div>}
      {isLoading ? <Spinner /> : templates.length === 0 ? (
        <div className="card text-ink-500 text-sm text-center py-8">Sin plantillas configuradas. Crea la primera.</div>
      ) : (
        <div className="space-y-3">
          {templates.map((template: ConsentTemplateSummary) => (
            <div key={template.id} className="card flex items-start gap-4">
              <div className="w-10 h-10 rounded-xl grid place-items-center flex-shrink-0 bg-brand-100">
                <FileCheck className="w-5 h-5 text-brand-600" />
              </div>
              <div className="flex-1 min-w-0">
                <div className="font-bold">{template.title}</div>
                <div className="text-xs text-ink-500 mt-1">Código: {template.code} · Versión {template.version}</div>
              </div>
              <button className="btn-secondary btn-sm" disabled={loadingDetail} onClick={() => openEdit(template)}>
                {loadingDetail ? <Spinner /> : <><Edit3 className="w-3.5 h-3.5" /> Nueva versión</>}
              </button>
            </div>
          ))}
        </div>
      )}

      <Modal
        open={modal}
        onClose={() => { setModal(false); setEditing(null); }}
        title={editing ? `Nueva versión de ${editing.title}` : "Nueva plantilla de consentimiento"}
        size="lg"
      >
        <div className="space-y-4">
          <div>
            <label className="label">Código único *</label>
            <input
              className="input"
              value={form.code}
              disabled={!!editing}
              onChange={(event) => setForm({ ...form, code: event.target.value })}
              placeholder="consentimiento-general"
              maxLength={64}
            />
          </div>
          <div>
            <label className="label">Título *</label>
            <input
              className="input"
              value={form.title}
              onChange={(event) => setForm({ ...form, title: event.target.value })}
              placeholder="Consentimiento informado general"
              maxLength={200}
            />
          </div>
          <div>
            <label className="label">Texto completo *</label>
            <textarea
              className="input text-sm leading-relaxed"
              rows={10}
              value={form.body}
              onChange={(event) => setForm({ ...form, body: event.target.value })}
              placeholder="Texto íntegro del consentimiento informado…"
              maxLength={20000}
            />
            <p className="text-xs text-ink-400 mt-1">{form.body.length} caracteres</p>
          </div>
          {editing && (
            <p className="text-xs text-ink-500">
              Se guardará como versión {editing.version + 1}. Las firmas anteriores conservarán su versión y contenido originales.
            </p>
          )}
          {err && <div role="alert" className="text-sm text-rose-600 bg-rose-50 rounded-lg px-3 py-2">{err}</div>}
          <div className="flex gap-2 justify-end">
            <button className="btn-secondary" onClick={() => setModal(false)}>Cancelar</button>
            <button
              className="btn-primary"
              onClick={() => save.mutate()}
              disabled={save.isPending || !form.code.trim() || !form.title.trim() || !form.body.trim()}
            >
              {save.isPending ? <Spinner /> : <><CheckCircle className="w-4 h-4" /> {editing ? "Publicar versión" : "Crear plantilla"}</>}
            </button>
          </div>
        </div>
      </Modal>
    </>
  );
}
