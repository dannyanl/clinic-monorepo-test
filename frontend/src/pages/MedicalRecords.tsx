import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Plus, FileText, Download, ChevronDown, ChevronUp, Upload,
  Paperclip, Trash2, FolderOpen, FilePlus,
} from "lucide-react";
import { useSearchParams } from "react-router-dom";

import { Spinner } from "../components/ui/Spinner";
import Modal from "../components/ui/Modal";
import { listRecordsForPatient, createRecord, getPrescriptionPDF, type MedicalRecord } from "../services/ehr";
import { listPatients, getMyPatient } from "../services/patients";
import { uploadFile, listPatientFiles, deleteFile, fileDownloadUrl } from "../services/files";
import {
  listPatientDocuments, uploadPatientDocument, deletePatientDocument,
  type PatientDocument,
} from "../services/patientDocuments";
import { useAuthStore } from "../store/authStore";
import { useI18n } from "../i18n";
import { api } from "../services/api";

export default function MedicalRecords() {
  const { t } = useI18n();
  const role = useAuthStore((s) => s.user?.role);
  const isDoctor = role === "doctor";
  const isAdmin = role === "admin";
  const isPatient = role === "patient";
  const canCreate = isDoctor || isAdmin;
  const qc = useQueryClient();
  const [params] = useSearchParams();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const docInputRef = useRef<HTMLInputElement>(null);

  const [selectedPatient, setSelectedPatient] = useState<number | "">(
    params.get("patient") ? Number(params.get("patient")) : ""
  );
  const [expanded, setExpanded] = useState<number | null>(null);
  const [createOpen, setCreateOpen] = useState(false);
  const [filesOpen, setFilesOpen] = useState(false);
  const [docsOpen, setDocsOpen] = useState(false);
  const [uploadingRecordId, setUploadingRecordId] = useState<number | null>(null);
  const [docForm, setDocForm] = useState({ title: "", description: "", document_date: "" });
  const [form, setForm] = useState({
    patient_id: "", chief_complaint: "", diagnosis: "",
    treatment_plan: "", notes: "", drug: "", dosage: "", frequency: "",
    doctor_id: "", systolic_bp_mm_hg: "", diastolic_bp_mm_hg: "", heart_rate_bpm: "",
    respiratory_rate_min: "", temperature_celsius: "", oxygen_saturation_pct: "",
    weight_kg: "", height_cm: "",
  });
  const [prescriptions, setPrescriptions] = useState<{ drug: string; dosage: string; frequency: string }[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [uploadBusy, setUploadBusy] = useState(false);
  const [docUploadBusy, setDocUploadBusy] = useState(false);

  const myPatient = useQuery({ queryKey: ["my-patient"], queryFn: getMyPatient, enabled: isPatient });
  const patientId = isPatient ? myPatient.data?.id : (selectedPatient || undefined);

  const records = useQuery({
    queryKey: ["ehr", patientId],
    queryFn: () => listRecordsForPatient(patientId!),
    enabled: !!patientId,
  });

  const doctors = useQuery<{ id: number; full_name: string }[]>({
    queryKey: ["doctors"],
    queryFn: () => api.get<{ id: number; full_name: string }[]>("/doctors/").then(r => r.data),
    enabled: isAdmin && createOpen,
  });

  const allPatients = useQuery({
    queryKey: ["patients-all"],
    queryFn: () => listPatients(),
    enabled: canCreate,
  });

  const patientFiles = useQuery({
    queryKey: ["patient-files", patientId],
    queryFn: () => listPatientFiles(patientId!),
    enabled: !!patientId && filesOpen,
  });

  // Patient-uploaded history documents
  const patientDocs = useQuery({
    queryKey: ["patient-docs", patientId],
    queryFn: () => listPatientDocuments(patientId!),
    enabled: !!patientId && (docsOpen || isPatient),
  });

  const save = useMutation({
    mutationFn: () => createRecord({
      patient_id: Number(form.patient_id || patientId),
      doctor_id: isAdmin && form.doctor_id ? Number(form.doctor_id) : undefined,
      chief_complaint: form.chief_complaint || undefined,
      diagnosis: form.diagnosis || undefined,
      treatment_plan: form.treatment_plan || undefined,
      notes: form.notes || undefined,
      systolic_bp_mm_hg: form.systolic_bp_mm_hg ? Number(form.systolic_bp_mm_hg) : undefined,
      diastolic_bp_mm_hg: form.diastolic_bp_mm_hg ? Number(form.diastolic_bp_mm_hg) : undefined,
      heart_rate_bpm: form.heart_rate_bpm ? Number(form.heart_rate_bpm) : undefined,
      respiratory_rate_min: form.respiratory_rate_min ? Number(form.respiratory_rate_min) : undefined,
      temperature_celsius: form.temperature_celsius ? Number(form.temperature_celsius) : undefined,
      oxygen_saturation_pct: form.oxygen_saturation_pct ? Number(form.oxygen_saturation_pct) : undefined,
      weight_kg: form.weight_kg ? Number(form.weight_kg) : undefined,
      height_cm: form.height_cm ? Number(form.height_cm) : undefined,
      prescriptions: prescriptions.length ? prescriptions : undefined,
    }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["ehr"] });
      setCreateOpen(false);
      setPrescriptions([]);
      setForm({ patient_id: "", doctor_id: "", chief_complaint: "", diagnosis: "", treatment_plan: "", notes: "", drug: "", dosage: "", frequency: "", systolic_bp_mm_hg: "", diastolic_bp_mm_hg: "", heart_rate_bpm: "", respiratory_rate_min: "", temperature_celsius: "", oxygen_saturation_pct: "", weight_kg: "", height_cm: "" });
    },
    onError: (e: any) => setErr(e?.response?.data?.detail ?? t("common.error")),
  });

  const delFile = useMutation({
    mutationFn: deleteFile,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["patient-files"] }),
  });

  const delDoc = useMutation({
    mutationFn: deletePatientDocument,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["patient-docs"] }),
  });

  function addPrescription() {
    if (!form.drug) return;
    setPrescriptions([...prescriptions, { drug: form.drug, dosage: form.dosage, frequency: form.frequency }]);
    setForm({ ...form, drug: "", dosage: "", frequency: "" });
  }

  async function downloadPDF(recordId: number) {
    try {
      const blob = await getPrescriptionPDF(recordId);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a"); a.href = url; a.download = `prescription-${recordId}.pdf`; a.click();
      URL.revokeObjectURL(url);
    } catch { alert(t("common.error")); }
  }

  async function handleFileUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file || !patientId) return;
    setUploadBusy(true);
    try {
      await uploadFile(file, uploadingRecordId ?? undefined, Number(patientId));
      qc.invalidateQueries({ queryKey: ["patient-files"] });
      qc.invalidateQueries({ queryKey: ["ehr"] });
    } catch (err: any) {
      alert(err?.response?.data?.detail || t("common.error"));
    } finally {
      setUploadBusy(false);
      setUploadingRecordId(null);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  }

  async function handleDocUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file || !patientId || !docForm.title) return;
    setDocUploadBusy(true);
    try {
      await uploadPatientDocument(
        Number(patientId), file, docForm.title,
        docForm.description || undefined,
        docForm.document_date || undefined,
      );
      qc.invalidateQueries({ queryKey: ["patient-docs"] });
      setDocForm({ title: "", description: "", document_date: "" });
      if (docInputRef.current) docInputRef.current.value = "";
    } catch (err: any) {
      alert(err?.response?.data?.detail || t("common.error"));
    } finally {
      setDocUploadBusy(false);
    }
  }

  const MIME_ICONS: Record<string, string> = {
    "application/pdf": "📄",
    "image/jpeg": "🖼️",
    "image/png": "🖼️",
    "image/webp": "🖼️",
  };

  return (
    <div className="page-shell max-w-5xl animate-fade-in space-y-6">
      <header className="flex flex-col md:flex-row md:items-end md:justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold">{t("records.title")}</h1>
          <p className="text-sm text-ink-500">{t("records.subtitle")}</p>
        </div>
        <div className="flex gap-2 flex-wrap">
          {patientId && (
            <>
              {canCreate && (
                <button className="btn-secondary" onClick={() => { setFilesOpen(true); }}>
                  <Paperclip className="w-4 h-4" /> {t("records.patientFiles")}
                </button>
              )}
              <button className="btn-secondary" onClick={() => setDocsOpen(true)}>
                <FolderOpen className="w-4 h-4" /> Mis documentos
              </button>
            </>
          )}
          {canCreate && (
            <button className="btn-gradient" onClick={() => { setErr(null); setCreateOpen(true); }}>
              <Plus className="w-4 h-4" /> {t("records.newConsult")}
            </button>
          )}
        </div>
      </header>

      {/* Patient document quick-upload strip for patients */}
      {isPatient && patientId && (
        <div className="card bg-brand-50 border-brand-200">
          <div className="flex items-center justify-between mb-3">
            <div>
              <div className="font-semibold text-brand-800 flex items-center gap-2">
                <FilePlus className="w-4 h-4" /> Subir documento médico
              </div>
              <div className="text-xs text-brand-600">Análisis, estudios, interconsultas, etc.</div>
            </div>
          </div>
          <div className="grid sm:grid-cols-3 gap-3">
            <div>
              <label className="label text-brand-700">Título *</label>
              <input className="input" value={docForm.title}
                onChange={e => setDocForm({...docForm, title: e.target.value})}
                placeholder="Radiografía de tórax" />
            </div>
            <div>
              <label className="label text-brand-700">Fecha del documento</label>
              <input className="input" type="date" value={docForm.document_date}
                onChange={e => setDocForm({...docForm, document_date: e.target.value})} />
            </div>
            <div>
              <label className="label text-brand-700">Descripción</label>
              <input className="input" value={docForm.description}
                onChange={e => setDocForm({...docForm, description: e.target.value})}
                placeholder="Notas opcionales" />
            </div>
          </div>
          <div className="mt-3 flex gap-2">
            <button
              className="btn-primary btn-sm"
              disabled={!docForm.title || docUploadBusy}
              onClick={() => docInputRef.current?.click()}
            >
              {docUploadBusy ? <><Spinner /> Subiendo…</> : <><Upload className="w-3.5 h-3.5" /> Seleccionar archivo</>}
            </button>
            <span className="text-xs text-brand-600 self-center">PDF, imágenes, Word. Máx 20 MB.</span>
          </div>
          <input ref={docInputRef} type="file" className="hidden"
            accept=".pdf,.jpg,.jpeg,.png,.webp,.doc,.docx"
            onChange={handleDocUpload} />
        </div>
      )}

      {/* Patient selector for staff */}
      {canCreate && (
        <div className="card">
          <label className="label">{t("records.selectPatient")}</label>
          <select className="select max-w-md" value={selectedPatient}
            onChange={(e) => setSelectedPatient(e.target.value ? Number(e.target.value) : "")}>
            <option value="">— {t("records.selectPatient")} —</option>
            {(allPatients.data ?? []).map((p) => <option key={p.id} value={p.id}>{p.full_name}</option>)}
          </select>
        </div>
      )}

      {!patientId && role !== "patient" && (
        <div className="card text-ink-500 text-sm">{t("records.noPatient")}</div>
      )}
      {isPatient && myPatient.isLoading && <Spinner />}
      {isPatient && !myPatient.isLoading && !myPatient.data && (
        <div className="card text-ink-500 text-sm">{t("records.noProfile")}</div>
      )}

      {records.isLoading && <Spinner />}
      {records.data && records.data.length === 0 && (
        <div className="card text-ink-500 text-sm">{t("records.noRecords")}</div>
      )}
      {(records.data ?? []).map((r: MedicalRecord) => (
        <div key={r.id} className="card">
          <button className="w-full flex items-center justify-between" onClick={() => setExpanded(expanded === r.id ? null : r.id)}>
            <div className="flex items-center gap-3">
              <FileText className="w-5 h-5 text-brand-600" />
              <div className="text-left">
                <div className="font-bold">{r.chief_complaint || t("records.medConsult")}</div>
                <div className="text-xs text-ink-500">{new Date(r.created_at).toLocaleString()}</div>
              </div>
            </div>
            <div className="flex items-center gap-2">
              {canCreate && (
                <button onClick={(e) => { e.stopPropagation(); setUploadingRecordId(r.id); fileInputRef.current?.click(); }}
                  className="btn-ghost btn-sm p-1.5" title={t("records.uploadFile")}>
                  <Upload className="w-3.5 h-3.5 text-ink-500" />
                </button>
              )}
              {r.prescriptions?.length > 0 && (
                <button onClick={(e) => { e.stopPropagation(); downloadPDF(r.id); }}
                  className="btn-secondary btn-sm" title={t("records.downloadPrescription")}>
                  <Download className="w-3.5 h-3.5" /> {t("records.downloadPrescription")}
                </button>
              )}
              {expanded === r.id ? <ChevronUp className="w-4 h-4 text-ink-400" /> : <ChevronDown className="w-4 h-4 text-ink-400" />}
            </div>
          </button>

          {expanded === r.id && (
            <div className="mt-4 pt-4 border-t border-ink-100 space-y-3 text-sm">
              {r.diagnosis && <div><span className="font-semibold text-ink-800">{t("records.diagnosis")}:</span> <span className="text-ink-700">{r.diagnosis}</span></div>}
              {(r.systolic_bp_mm_hg != null || r.heart_rate_bpm != null || r.respiratory_rate_min != null || r.temperature_celsius != null || r.oxygen_saturation_pct != null || r.weight_kg != null || r.height_cm != null) && (
                <section className="rounded-xl border border-ink-200 bg-ink-50 p-3 space-y-2">
                  <div className="font-semibold text-ink-800">Signos vitales</div>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-sm">
                    {r.systolic_bp_mm_hg != null && r.diastolic_bp_mm_hg != null && <div><div className="text-xs text-ink-500">Presión arterial</div><strong>{r.systolic_bp_mm_hg}/{r.diastolic_bp_mm_hg} mmHg</strong></div>}
                    {r.heart_rate_bpm != null && <div><div className="text-xs text-ink-500">Frecuencia cardíaca</div><strong>{r.heart_rate_bpm} lpm</strong></div>}
                    {r.respiratory_rate_min != null && <div><div className="text-xs text-ink-500">Frecuencia respiratoria</div><strong>{r.respiratory_rate_min} rpm</strong></div>}
                    {r.temperature_celsius != null && <div><div className="text-xs text-ink-500">Temperatura</div><strong>{r.temperature_celsius} °C</strong></div>}
                    {r.oxygen_saturation_pct != null && <div><div className="text-xs text-ink-500">Saturación O₂</div><strong>{r.oxygen_saturation_pct}%</strong></div>}
                    {r.weight_kg != null && <div><div className="text-xs text-ink-500">Peso</div><strong>{r.weight_kg} kg</strong></div>}
                    {r.height_cm != null && <div><div className="text-xs text-ink-500">Talla</div><strong>{r.height_cm} cm</strong></div>}
                    {r.bmi != null && <div><div className="text-xs text-ink-500">IMC calculado</div><strong>{r.bmi} kg/m²</strong></div>}
                  </div>
                </section>
              )}

              {r.treatment_plan && <div><span className="font-semibold text-ink-800">{t("records.treatment")}:</span> <span className="text-ink-700">{r.treatment_plan}</span></div>}
              {r.notes && <div><span className="font-semibold text-ink-800">{t("records.notes")}:</span> <span className="text-ink-600 italic">{r.notes}</span></div>}
              {r.prescriptions?.length > 0 && (
                <div>
                  <div className="font-semibold text-ink-800 mb-1">{t("records.prescriptions")}:</div>
                  <ul className="space-y-1">
                    {r.prescriptions.map((p, i) => (
                      <li key={i} className="flex items-center gap-2 bg-brand-50 rounded-lg px-3 py-2">
                        <span className="font-semibold text-brand-800">{p.drug}</span>
                        {p.dosage && <span className="text-brand-700">· {p.dosage}</span>}
                        {p.frequency && <span className="text-brand-600">· {p.frequency}</span>}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {r.attachments?.length > 0 && (
                <div>
                  <div className="font-semibold text-ink-800 mb-1">{t("records.attachments")}:</div>
                  <div className="flex flex-wrap gap-2">
                    {r.attachments.map((a) => (
                      <a key={a.id} href={fileDownloadUrl(a.id)}
                        className="flex items-center gap-1.5 text-xs bg-ink-100 hover:bg-ink-200 rounded-lg px-3 py-1.5 text-ink-700 font-medium transition">
                        <Paperclip className="w-3 h-3" /> {a.filename}
                      </a>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      ))}

      <input ref={fileInputRef} type="file" className="hidden" onChange={handleFileUpload}
        accept=".pdf,.jpg,.jpeg,.png,.doc,.docx,.xls,.xlsx" />
      {uploadBusy && (
        <div className="fixed bottom-4 right-4 bg-white shadow-lg rounded-xl px-4 py-3 flex items-center gap-2 text-sm text-brand-700 border border-brand-200">
          <Spinner /> {t("records.uploading")}
        </div>
      )}

      {/* Staff-visible patient files modal */}
      <Modal open={filesOpen} onClose={() => setFilesOpen(false)} title={t("records.patientFiles")} size="md">
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <p className="text-sm text-ink-500">{t("records.allFiles")}</p>
            <button className="btn-secondary btn-sm" onClick={() => { setUploadingRecordId(null); fileInputRef.current?.click(); }}>
              <Upload className="w-3.5 h-3.5" /> {t("records.uploadFile")}
            </button>
          </div>
          {patientFiles.isLoading ? <Spinner /> : (patientFiles.data ?? []).length === 0 ? (
            <div className="text-ink-400 text-sm py-4 text-center">{t("records.noFiles")}</div>
          ) : (
            <div className="space-y-2">
              {(patientFiles.data ?? []).map((f) => (
                <div key={f.id} className="flex items-center justify-between px-4 py-3 bg-ink-50 rounded-xl border border-ink-200">
                  <div className="flex items-center gap-3">
                    <Paperclip className="w-4 h-4 text-ink-400" />
                    <div>
                      <div className="font-medium text-sm">{f.filename}</div>
                      <div className="text-xs text-ink-400">{(f.size / 1024).toFixed(1)} KB · {new Date(f.created_at).toLocaleDateString()}</div>
                    </div>
                  </div>
                  <div className="flex gap-2">
                    <a href={fileDownloadUrl(f.id)} className="btn-secondary btn-sm" download><Download className="w-3.5 h-3.5" /></a>
                    {canCreate && (
                      <button className="btn-ghost btn-sm p-1.5 text-rose-500" onClick={() => delFile.mutate(f.id)}>
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </Modal>

      {/* Patient-uploaded history documents modal */}
      <Modal open={docsOpen} onClose={() => setDocsOpen(false)} title="Documentos médicos del paciente" size="md">
        <div className="space-y-3">
          {isPatient && (
            <div className="bg-brand-50 border border-brand-200 rounded-xl px-4 py-3 text-sm text-brand-700">
              Subí tus análisis, estudios, radiografías o cualquier documento médico. Solo vos y los médicos de tu clínica pueden verlos.
            </div>
          )}
          {patientDocs.isLoading ? <Spinner /> : (patientDocs.data ?? []).length === 0 ? (
            <div className="text-ink-400 text-sm py-4 text-center flex flex-col items-center gap-2">
              <FolderOpen className="w-8 h-8 text-ink-300" />
              Sin documentos cargados aún.
            </div>
          ) : (
            <div className="space-y-2">
              {(patientDocs.data ?? []).map((d: PatientDocument) => (
                <div key={d.id} className="flex items-start justify-between px-4 py-3 bg-ink-50 rounded-xl border border-ink-200">
                  <div className="flex items-start gap-3">
                    <span className="text-2xl">{MIME_ICONS[d.mime_type ?? ""] ?? "📎"}</span>
                    <div>
                      <div className="font-semibold text-sm">{d.title}</div>
                      <div className="text-xs text-ink-500">{d.file_name}</div>
                      {d.document_date && (
                        <div className="text-xs text-ink-400">{new Date(d.document_date).toLocaleDateString()}</div>
                      )}
                      {d.description && <div className="text-xs text-ink-500 mt-0.5 italic">{d.description}</div>}
                      <div className="text-xs text-ink-400">Subido: {new Date(d.created_at).toLocaleDateString()}</div>
                    </div>
                  </div>
                  <button className="btn-ghost btn-sm p-1.5 text-rose-500 flex-shrink-0"
                    onClick={() => delDoc.mutate(d.id)}>
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      </Modal>

      {/* Create record modal */}
      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title={t("records.createModal.title")} size="lg">
        <div className="space-y-4">
          {isAdmin && (
            <div>
              <label className="label">Médico responsable *</label>
              <select className="select" value={form.doctor_id}
                onChange={e => setForm({...form, doctor_id:e.target.value})}>
                <option value="">Selecciona el médico responsable</option>
                {(doctors.data ?? []).map(d => <option key={d.id} value={d.id}>{d.full_name}</option>)}
              </select>
            </div>
          )}
          {canCreate && (
            <div>
              <label className="label">{t("consents.patient")} *</label>
              <select className="select" value={form.patient_id || (patientId ?? "")}
                onChange={(e) => setForm({ ...form, patient_id: e.target.value })}>
                <option value="">{t("insurance.selectProvider")}</option>
                {(allPatients.data ?? []).map((p) => <option key={p.id} value={p.id}>{p.full_name}</option>)}
              </select>
            </div>
          )}
          <div>
            <label className="label">{t("records.chiefComplaint")}</label>
            <input className="input" value={form.chief_complaint} onChange={(e) => setForm({ ...form, chief_complaint: e.target.value })} placeholder={t("records.chiefComplaintPh")} />
          </div>
          <div>
            <label className="label">{t("records.diagnosis")}</label>
            <textarea className="input" rows={2} value={form.diagnosis} onChange={(e) => setForm({ ...form, diagnosis: e.target.value })} placeholder={t("records.diagnosisPh")} />
          </div>
          <div>
            <label className="label">{t("records.treatment")}</label>
            <textarea className="input" rows={2} value={form.treatment_plan} onChange={(e) => setForm({ ...form, treatment_plan: e.target.value })} placeholder={t("records.treatmentPh")} />
          </div>
          <div>
            <label className="label">{t("records.notes")}</label>
            <textarea className="input" rows={2} value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} placeholder={t("records.notesPh")} />
          </div>
          <section className="border border-ink-200 rounded-xl p-4 space-y-3">
            <div>
              <div className="font-semibold text-sm">Signos vitales</div>
              <p className="text-xs text-ink-500">Registra solo las mediciones tomadas durante esta consulta.</p>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <label className="text-xs text-ink-600">PA sistólica (mmHg)<input className="input mt-1" type="number" min="40" max="300" value={form.systolic_bp_mm_hg} onChange={e => setForm({...form, systolic_bp_mm_hg:e.target.value})} /></label>
              <label className="text-xs text-ink-600">PA diastólica (mmHg)<input className="input mt-1" type="number" min="20" max="200" value={form.diastolic_bp_mm_hg} onChange={e => setForm({...form, diastolic_bp_mm_hg:e.target.value})} /></label>
              <label className="text-xs text-ink-600">Frecuencia cardíaca (lpm)<input className="input mt-1" type="number" min="20" max="250" value={form.heart_rate_bpm} onChange={e => setForm({...form, heart_rate_bpm:e.target.value})} /></label>
              <label className="text-xs text-ink-600">Frecuencia respiratoria (rpm)<input className="input mt-1" type="number" min="4" max="80" value={form.respiratory_rate_min} onChange={e => setForm({...form, respiratory_rate_min:e.target.value})} /></label>
              <label className="text-xs text-ink-600">Temperatura (°C)<input className="input mt-1" type="number" min="25" max="45" step="0.1" value={form.temperature_celsius} onChange={e => setForm({...form, temperature_celsius:e.target.value})} /></label>
              <label className="text-xs text-ink-600">Saturación O₂ (%)<input className="input mt-1" type="number" min="50" max="100" step="0.1" value={form.oxygen_saturation_pct} onChange={e => setForm({...form, oxygen_saturation_pct:e.target.value})} /></label>
              <label className="text-xs text-ink-600">Peso (kg)<input className="input mt-1" type="number" min="0.2" max="500" step="0.1" value={form.weight_kg} onChange={e => setForm({...form, weight_kg:e.target.value})} /></label>
              <label className="text-xs text-ink-600">Talla (cm)<input className="input mt-1" type="number" min="20" max="250" step="0.1" value={form.height_cm} onChange={e => setForm({...form, height_cm:e.target.value})} /></label>
            </div>
          </section>
          <div className="border border-ink-200 rounded-xl p-4 space-y-3">
            <div className="font-semibold text-sm">{t("records.prescriptions")}</div>
            {prescriptions.map((p, i) => (
              <div key={i} className="flex items-center gap-2 bg-brand-50 rounded-lg px-3 py-2 text-sm">
                <span className="font-semibold">{p.drug}</span>
                {p.dosage && <span>· {p.dosage}</span>}
                {p.frequency && <span>· {p.frequency}</span>}
                <button className="ml-auto text-rose-500" onClick={() => setPrescriptions(prescriptions.filter((_, j) => j !== i))}>✕</button>
              </div>
            ))}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              <input className="input" value={form.drug} onChange={(e) => setForm({ ...form, drug: e.target.value })} placeholder={`${t("records.drug")} *`} />
              <input className="input" value={form.dosage} onChange={(e) => setForm({ ...form, dosage: e.target.value })} placeholder={t("records.dosage")} />
              <input className="input" value={form.frequency} onChange={(e) => setForm({ ...form, frequency: e.target.value })} placeholder={t("records.frequency")} />
            </div>
            <button className="btn-secondary btn-sm" onClick={addPrescription} disabled={!form.drug}>{t("records.addPrescription")}</button>
          </div>
          {err && <div className="text-sm text-rose-600">{err}</div>}
          <div className="flex gap-2 justify-end pt-2">
            <button className="btn-secondary" onClick={() => setCreateOpen(false)}>{t("common.cancel")}</button>
            <button className="btn-primary" onClick={() => save.mutate()} disabled={save.isPending || !(form.patient_id || patientId) || (isAdmin && !form.doctor_id)}>
              {save.isPending ? t("records.saving") : t("records.saveConsult")}
            </button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
