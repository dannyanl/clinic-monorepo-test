/**
 * PostConsultationModal — aparece cuando el médico completa una consulta.
 * Permite registrar historia clínica, recetas y emitir certificados médicos.
 */
import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ClipboardList, Pill, FileCheck, Plus, Trash2, Check,
  Printer, ExternalLink, AlertCircle,
} from "lucide-react";
import Modal from "../ui/Modal";
import { Spinner } from "../ui/Spinner";
import { api } from "../../services/api";

interface Prescription {
  drug: string;
  dosage: string;
  frequency: string;
  duration: string;
  instructions: string;
}

interface Appointment {
  id: number;
  doctor_id: number;
  patient_id: number;
  patient_name?: string;
  appointment_type?: string;
  status?: string;
}

interface Props {
  appointment: Appointment | null;
  onClose: () => void;
}

const CERT_TYPES = [
  { value: "work",       label: "Aptitud laboral" },
  { value: "sick_leave", label: "Licencia por enfermedad" },
  { value: "sport",      label: "Aptitud deportiva" },
  { value: "study",      label: "Aptitud escolar/universitaria" },
  { value: "travel",     label: "Apto para viaje" },
  { value: "other",      label: "Certificado general" },
];

const EMPTY_RX: Prescription = { drug: "", dosage: "", frequency: "", duration: "", instructions: "" };

const DEFAULT_CERT_CONTENT = (patientName: string, purpose: string) =>
  `El/La suscripto/a, médico/a matriculado/a, certifica que el/la Sr./Sra. ${patientName} ` +
  `ha sido evaluado/a en consulta médica en el día de la fecha.\n\n` +
  `${purpose ? `Se certifica: ${purpose}.\n\n` : ""}` +
  `Se extiende el presente certificado a pedido del/la interesado/a para ser presentado donde corresponda.`;

type Tab = "ehr" | "rx" | "cert";

export default function PostConsultationModal({ appointment, onClose }: Props) {
  const qc = useQueryClient();
  const [tab, setTab] = useState<Tab>("ehr");
  const [savedEhrId, setSavedEhrId] = useState<number | null>(null);
  const [savedCertId, setSavedCertId] = useState<number | null>(null);

  const [ehr, setEhr] = useState({
    chief_complaint: "",
    diagnosis: "",
    icd10_code: "",
    treatment_plan: "",
    notes: "",
  });

  const [prescriptions, setPrescriptions] = useState<Prescription[]>([{ ...EMPTY_RX }]);

  const [cert, setCert] = useState({
    certificate_type: "work",
    purpose: "",
    valid_days: "30",
    content: "",
  });

  const [err, setErr] = useState<string | null>(null);

  const existingRecord = useQuery({
    queryKey: ["ehr-appointment", appointment?.id],
    queryFn: async () => {
      const { data } = await api.get<{ id: number; appointment_id?: number | null }[]>(
        `/medical-records/patient/${appointment!.patient_id}`,
      );
      return data.find((record) => record.appointment_id === appointment!.id) ?? null;
    },
    enabled: !!appointment,
  });

  useEffect(() => {
    if (existingRecord.data) {
      setSavedEhrId(existingRecord.data.id);
      setTab("rx");
    }
  }, [existingRecord.data]);

  // ── Save EHR record ────────────────────────────────────────────────────────
  const saveEhr = useMutation({
    mutationFn: async () => {
      const payload = {
        patient_id: appointment!.patient_id,
        appointment_id: appointment!.id,
        ...ehr,
        prescriptions: prescriptions.filter((p) => p.drug.trim()),
      };
      const { data } = await api.post<{ id: number }>("/medical-records", payload);
      return data;
    },
    onSuccess: (data) => {
      setSavedEhrId(data.id);
      qc.invalidateQueries({ queryKey: ["medical-records"] });
      qc.invalidateQueries({ queryKey: ["ehr-appointment", appointment?.id] });
      setTab("rx");
    },
    onError: (e: any) => setErr(e?.response?.data?.detail ?? "Error al guardar la historia clínica"),
  });

  // ── Save certificate ───────────────────────────────────────────────────────
  const saveCert = useMutation({
    mutationFn: async () => {
      const payload = {
        patient_id: appointment!.patient_id,
        appointment_id: appointment!.id,
        certificate_type: cert.certificate_type,
        purpose: cert.purpose || undefined,
        content: cert.content ||
          DEFAULT_CERT_CONTENT(appointment?.patient_name ?? "el/la paciente", cert.purpose),
        valid_days: cert.valid_days ? Number(cert.valid_days) : undefined,
      };
      const { data } = await api.post<{ id: number }>("/certificates", payload);
      return data;
    },
    onSuccess: (data) => {
      setSavedCertId(data.id);
      qc.invalidateQueries({ queryKey: ["certificates"] });
    },
    onError: (e: any) => setErr(e?.response?.data?.detail ?? "Error al emitir el certificado"),
  });

  // ── Mark appointment complete ──────────────────────────────────────────────
  const completeAppt = useMutation({
    mutationFn: async () => {
      // Re-read the authoritative server state immediately before completion.
      // The modal may have stayed open while another user changed the appointment.
      const { data: current } = await api.get<{ id: number; status: string }>(
        `/appointments/${appointment!.id}`,
      );
      if (current.status === "completed") {
        return current;
      }
      if (current.status !== "checked_in") {
        const labels: Record<string, string> = {
          pending: "pendiente",
          confirmed: "confirmada (falta el check-in de recepción)",
          cancelled: "cancelada",
          no_show: "marcada como inasistencia",
        };
        throw new Error(
          `La cita ya no está en atención: ${labels[current.status] ?? current.status}. Actualiza la lista y vuelve a abrir la consulta.`,
        );
      }
      return api.patch(`/appointments/${appointment!.id}`, { status: "completed" });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["appointments"] });
      qc.invalidateQueries({ queryKey: ["ehr", appointment?.patient_id] });
      onClose();
    },
    onError: (e: any) => {
      qc.invalidateQueries({ queryKey: ["appointments"] });
      setErr(e?.response?.data?.detail ?? e?.message ?? "No se pudo finalizar la consulta");
    },
  });

  function addRx() { setPrescriptions([...prescriptions, { ...EMPTY_RX }]); }
  function removeRx(i: number) { setPrescriptions(prescriptions.filter((_, j) => j !== i)); }
  function updateRx(i: number, field: keyof Prescription, val: string) {
    setPrescriptions(prescriptions.map((p, j) => j === i ? { ...p, [field]: val } : p));
  }

  function populateCertContent() {
    if (!cert.content) {
      setCert((c) => ({
        ...c,
        content: DEFAULT_CERT_CONTENT(appointment?.patient_name ?? "el/la paciente", c.purpose),
      }));
    }
  }

  if (!appointment) return null;

  const TABS: { id: Tab; label: string; icon: typeof ClipboardList }[] = [
    { id: "ehr",  label: "Historia clínica",  icon: ClipboardList },
    { id: "rx",   label: "Receta médica",      icon: Pill },
    { id: "cert", label: "Certificado",        icon: FileCheck },
  ];

  return (
    <Modal open={!!appointment} onClose={onClose} title="Completar consulta" size="xl">
      <div className="space-y-4">
        {/* Patient banner */}
        <div className="bg-brand-50 border border-brand-200 rounded-xl px-4 py-2.5 text-sm text-brand-800 font-semibold">
          Paciente: {appointment.patient_name ?? `#${appointment.patient_id}`}
          {savedEhrId && (
            <span className="ml-3 font-normal text-emerald-700">
              ✓ Historia guardada (HC #{savedEhrId})
            </span>
          )}
          {savedCertId && (
            <span className="ml-3 font-normal text-emerald-700">
              ✓ Certificado emitido
            </span>
          )}
        </div>

        {/* Tabs */}
        <div className="flex gap-1 bg-ink-100 p-1 rounded-xl">
          {TABS.map(({ id, label, icon: Icon }) => (
            <button key={id} onClick={() => { setErr(null); setTab(id); }}
              className={`flex items-center gap-2 px-3 py-1.5 rounded-lg text-sm font-semibold flex-1 justify-center transition ${
                tab === id ? "bg-white shadow-sm text-brand-700" : "text-ink-600 hover:text-ink-900"
              }`}>
              <Icon className="w-3.5 h-3.5" /> {label}
            </button>
          ))}
        </div>

        {/* ── EHR Tab ────────────────────────────────── */}
        {tab === "ehr" && (
          <div className="space-y-4">
            <div>
              <label className="label">Motivo de consulta</label>
              <input className="input" value={ehr.chief_complaint}
                onChange={(e) => setEhr({ ...ehr, chief_complaint: e.target.value })}
                placeholder="Cefalea, dolor abdominal, control de rutina…" />
            </div>
            <div className="grid sm:grid-cols-2 gap-4">
              <div>
                <label className="label">Diagnóstico</label>
                <textarea className="input" rows={3} value={ehr.diagnosis}
                  onChange={(e) => setEhr({ ...ehr, diagnosis: e.target.value })}
                  placeholder="Diagnóstico clínico…" />
              </div>
              <div>
                <label className="label">Código ICD-10 (opcional)</label>
                <input className="input" value={ehr.icd10_code}
                  onChange={(e) => setEhr({ ...ehr, icd10_code: e.target.value })}
                  placeholder="J06.9, K92.1…" />
                <p className="text-xs text-ink-400 mt-1">
                  Clasificación Internacional de Enfermedades — OMS.
                </p>
              </div>
            </div>
            <div>
              <label className="label">Plan de tratamiento</label>
              <textarea className="input" rows={3} value={ehr.treatment_plan}
                onChange={(e) => setEhr({ ...ehr, treatment_plan: e.target.value })}
                placeholder="Reposo, medicación, estudios complementarios…" />
            </div>
            <div>
              <label className="label">Notas clínicas adicionales</label>
              <textarea className="input" rows={2} value={ehr.notes}
                onChange={(e) => setEhr({ ...ehr, notes: e.target.value })}
                placeholder="Observaciones internas del médico…" />
            </div>

            {/* Inline prescriptions in EHR tab */}
            <div className="border-t border-ink-100 pt-4">
              <div className="flex items-center justify-between mb-3">
                <span className="text-sm font-semibold text-ink-700 flex items-center gap-1.5">
                  <Pill className="w-4 h-4 text-brand-600" /> Prescripciones
                </span>
                <button className="btn-ghost btn-sm" onClick={addRx}>
                  <Plus className="w-3.5 h-3.5" /> Agregar
                </button>
              </div>
              <div className="space-y-3">
                {prescriptions.map((p, i) => (
                  <div key={i} className="bg-ink-50 rounded-xl p-3 space-y-2 border border-ink-200">
                    <div className="flex items-center gap-2">
                      <input className="input flex-1" placeholder="Medicamento *" value={p.drug}
                        onChange={(e) => updateRx(i, "drug", e.target.value)} />
                      <button className="btn-ghost p-1.5 text-rose-500" onClick={() => removeRx(i)}>
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                    <div className="grid grid-cols-3 gap-2">
                      <input className="input text-sm" placeholder="Dosis (ej. 500mg)" value={p.dosage}
                        onChange={(e) => updateRx(i, "dosage", e.target.value)} />
                      <input className="input text-sm" placeholder="Frecuencia (ej. c/8h)" value={p.frequency}
                        onChange={(e) => updateRx(i, "frequency", e.target.value)} />
                      <input className="input text-sm" placeholder="Duración (ej. 7 días)" value={p.duration}
                        onChange={(e) => updateRx(i, "duration", e.target.value)} />
                    </div>
                    <input className="input text-sm" placeholder="Instrucciones (ej. tomar con alimentos)"
                      value={p.instructions}
                      onChange={(e) => updateRx(i, "instructions", e.target.value)} />
                  </div>
                ))}
              </div>
            </div>

            {err && (
              <div className="text-sm text-rose-600 bg-rose-50 rounded-lg px-3 py-2 flex items-center gap-2">
                <AlertCircle className="w-4 h-4" /> {err}
              </div>
            )}
            <div className="flex gap-2 justify-end">
              <button className="btn-secondary" onClick={onClose}>Cancelar</button>
              <button className="btn-primary" disabled={saveEhr.isPending || !!savedEhrId || existingRecord.isLoading || existingRecord.isError}
                onClick={() => saveEhr.mutate()}>
                {existingRecord.isLoading ? <><Spinner /> Comprobando expediente…</> : saveEhr.isPending ? <><Spinner /> Guardando…</> :
                 savedEhrId ? <><Check className="w-4 h-4" /> Guardado</> :
                 <><ClipboardList className="w-4 h-4" /> Guardar HC y continuar</>}
              </button>
            </div>
          </div>
        )}

        {/* ── Prescriptions Tab ──────────────────────── */}
        {tab === "rx" && (
          <div className="space-y-4">
            <p className="text-sm text-ink-500">
              Las recetas se guardaron junto con la historia clínica. Podés descargar el PDF aquí:
            </p>
            {savedEhrId ? (
              <a
                href={`/api/v1/medical-records/${savedEhrId}/pdf`}
                target="_blank"
                rel="noopener noreferrer"
                className="btn-primary w-full justify-center"
              >
                <Printer className="w-4 h-4" /> Descargar receta médica (PDF)
              </a>
            ) : (
              <div className="text-ink-400 text-sm bg-ink-50 rounded-xl p-4 text-center">
                Primero guardá la historia clínica en la pestaña anterior.
              </div>
            )}
            <div className="border-t border-ink-100 pt-4">
              <p className="text-xs text-ink-400">
                La receta incluye firma digital del médico y código QR de verificación.
                Es válida para su presentación en farmacias adheridas.
              </p>
            </div>
            <div className="flex gap-2 justify-end">
              <button className="btn-secondary" onClick={() => setTab("ehr")}>← Anterior</button>
              <button className="btn-primary" onClick={() => { setErr(null); setTab("cert"); }}>
                Certificado médico →
              </button>
            </div>
          </div>
        )}

        {/* ── Certificate Tab ────────────────────────── */}
        {tab === "cert" && (
          <div className="space-y-4">
            <div className="grid sm:grid-cols-2 gap-4">
              <div>
                <label className="label">Tipo de certificado *</label>
                <select className="select" value={cert.certificate_type}
                  onChange={(e) => setCert({ ...cert, certificate_type: e.target.value })}>
                  {CERT_TYPES.map((t) => (
                    <option key={t.value} value={t.value}>{t.label}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="label">Vigencia (días)</label>
                <input className="input" type="number" min={1} max={365}
                  value={cert.valid_days}
                  onChange={(e) => setCert({ ...cert, valid_days: e.target.value })} />
              </div>
            </div>
            <div>
              <label className="label">Propósito / destino del certificado</label>
              <input className="input" value={cert.purpose}
                onChange={(e) => setCert({ ...cert, purpose: e.target.value })}
                placeholder="Presentar en empresa, institución educativa, club deportivo…" />
            </div>
            <div>
              <label className="label">Texto del certificado</label>
              <div className="flex gap-2 mb-1">
                <button className="btn-ghost btn-sm text-xs" onClick={populateCertContent}>
                  Generar texto automático
                </button>
              </div>
              <textarea className="input font-mono text-sm" rows={7} value={cert.content}
                onChange={(e) => setCert({ ...cert, content: e.target.value })}
                placeholder="El/La suscripto/a médico/a certifica que…" />
            </div>
            {err && (
              <div className="text-sm text-rose-600 bg-rose-50 rounded-lg px-3 py-2 flex items-center gap-2">
                <AlertCircle className="w-4 h-4" /> {err}
              </div>
            )}
            {savedCertId && (
              <a
                href={`/api/v1/certificates/${savedCertId}/html`}
                target="_blank"
                rel="noopener noreferrer"
                className="btn-secondary w-full justify-center"
              >
                <ExternalLink className="w-4 h-4" /> Abrir certificado para imprimir
              </a>
            )}
            <div className="flex gap-2 justify-end flex-wrap">
              <button className="btn-secondary" onClick={() => setTab("rx")}>← Receta</button>
              {!savedCertId && (
                <button className="btn-secondary" disabled={saveCert.isPending}
                  onClick={() => saveCert.mutate()}>
                  {saveCert.isPending ? <><Spinner /> Emitiendo…</> :
                   <><FileCheck className="w-4 h-4" /> Emitir certificado</>}
                </button>
              )}
              <button className="btn-primary" disabled={!savedEhrId || completeAppt.isPending}
                title={!savedEhrId ? "Guarda primero la historia clínica" : undefined}
                onClick={() => completeAppt.mutate()}>
                {completeAppt.isPending ? <Spinner /> :
                 <><Check className="w-4 h-4" /> Finalizar consulta</>}
              </button>
            </div>
          </div>
        )}
      </div>
    </Modal>
  );
}
