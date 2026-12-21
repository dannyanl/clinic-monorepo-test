import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, CalendarClock, ClipboardList, Plus, Save, Lock, Stethoscope } from "lucide-react";

import { Spinner } from "../components/ui/Spinner";
import { listPatients } from "../services/patients";
import api from "../services/api";
import { useAuthStore } from "../store/authStore";
import { useI18n } from "../i18n";

type Diagnosis = { id: number; code_system: string; code: string; display: string; is_primary: boolean };
type Order = { id: number; order_type: string; description: string; status: string; priority: string };
type Vital = {
  id: number; systolic_bp: number | null; diastolic_bp: number | null; heart_rate: number | null;
  respiratory_rate: number | null; temperature_c: number | null; oxygen_saturation: number | null;
  weight_kg: number | null; height_cm: number | null; pain_score: number | null; recorded_at: string;
};
type Encounter = {
  id: number; patient_id: number; doctor_id: number; appointment_id: number | null;
  encounter_type: string; status: string; chief_complaint: string | null;
  clinical_summary: string | null; assessment: string | null; treatment_plan: string | null;
  history_present_illness: string | null; medical_history: string | null; surgical_history: string | null;
  family_history: string | null; medication_history: string | null; physical_exam: string | null;
  patient_instructions: string | null; follow_up_plan: string | null; follow_up_at: string | null;
  closed_at: string | null; created_at: string; diagnoses: Diagnosis[]; orders: Order[];
  procedures: { id: number; name: string; status: string; order_id: number | null }[];
  referrals: { id: number; reason: string; urgency: string; status: string }[];
  vitals: Vital[];
};
type DoctorOption = { id: number; full_name: string };

const TYPES = ["consultation", "follow_up", "telemedicine", "emergency", "inpatient", "surgery", "procedure", "laboratory", "imaging", "outpatient"];
const EMPTY_CONSULTATION = {
  chief_complaint: "", clinical_summary: "", history_present_illness: "", medical_history: "",
  surgical_history: "", family_history: "", medication_history: "", physical_exam: "",
  assessment: "", treatment_plan: "", patient_instructions: "", follow_up_plan: "", follow_up_at: "",
};
const EMPTY_VITALS = {
  systolic_bp: "", diastolic_bp: "", heart_rate: "", respiratory_rate: "", temperature_c: "",
  oxygen_saturation: "", weight_kg: "", height_cm: "", pain_score: "",
};

export default function ClinicalEncounters() {
  const { t } = useI18n();
  const role = useAuthStore((s) => s.user?.role);
  const isAdmin = role === "admin";
  const canCreate = role === "admin" || role === "doctor";
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [form, setForm] = useState({
    patient_id: "", doctor_id: "", appointment_id: "", encounter_type: "consultation",
    status: "draft", chief_complaint: "", clinical_summary: "", assessment: "", treatment_plan: "",
    diagnosis_code_system: "ICD-10", diagnosis_code: "", diagnosis_display: "",
    order_type: "laboratory", order_description: "", order_priority: "routine",
    procedure_name: "", referral_reason: "",
  });
  const [consultation, setConsultation] = useState(EMPTY_CONSULTATION);
  const [vitals, setVitals] = useState(EMPTY_VITALS);

  const patients = useQuery({ queryKey: ["patients-all"], queryFn: () => listPatients(), enabled: canCreate });
  const doctors = useQuery({
    queryKey: ["doctors"], queryFn: () => api.get<DoctorOption[]>("/doctors/").then((r) => r.data),
    enabled: isAdmin && open,
  });
  const encounters = useQuery({
    queryKey: ["clinical-encounters"],
    queryFn: () => api.get<Encounter[]>("/encounters", { params: { limit: 100 } }).then((r) => r.data),
  });

  const refresh = () => qc.invalidateQueries({ queryKey: ["clinical-encounters"] });
  const create = useMutation({
    mutationFn: () => api.post<Encounter>("/encounters", {
      patient_id: Number(form.patient_id),
      ...(isAdmin ? { doctor_id: Number(form.doctor_id) } : {}),
      ...(form.appointment_id ? { appointment_id: Number(form.appointment_id) } : {}),
      encounter_type: form.encounter_type, status: form.status,
      chief_complaint: form.chief_complaint || undefined,
      clinical_summary: form.clinical_summary || undefined,
      assessment: form.assessment || undefined,
      treatment_plan: form.treatment_plan || undefined,
      diagnoses: form.diagnosis_code.trim() && form.diagnosis_display.trim() ? [{
        code_system: form.diagnosis_code_system, code: form.diagnosis_code.trim(),
        display: form.diagnosis_display.trim(), is_primary: true,
      }] : [],
      orders: form.order_description.trim() ? [{
        order_type: form.order_type, description: form.order_description.trim(), priority: form.order_priority,
      }] : [],
      procedures: form.procedure_name.trim() ? [{
        name: form.procedure_name.trim(), ...(form.order_description.trim() ? { order_index: 0 } : {}),
      }] : [],
      referrals: form.referral_reason.trim() ? [{ reason: form.referral_reason.trim(), urgency: "routine" }] : [],
    }).then((r) => r.data),
    onSuccess: () => { refresh(); setOpen(false); setError(""); },
    onError: (e: any) => setError(e?.response?.data?.detail || t("common.error")),
  });
  const saveConsultation = useMutation({
    mutationFn: () => api.patch<Encounter>(`/encounters/${selectedId}/consultation`, {
      ...consultation, follow_up_at: consultation.follow_up_at || null,
    }).then((r) => r.data),
    onSuccess: () => { refresh(); setError(""); },
    onError: (e: any) => setError(e?.response?.data?.detail?.message || e?.response?.data?.detail || t("common.error")),
  });
  const saveVitals = useMutation({
    mutationFn: () => api.post<Encounter>(`/encounters/${selectedId}/vitals`,
      Object.fromEntries(Object.entries(vitals).filter(([, value]) => value !== "").map(([key, value]) => [key, Number(value)]))
    ).then((r) => r.data),
    onSuccess: () => { refresh(); setVitals(EMPTY_VITALS); setError(""); },
    onError: (e: any) => setError(e?.response?.data?.detail || t("common.error")),
  });
  const closeConsultation = useMutation({
    mutationFn: () => api.post<Encounter>(`/encounters/${selectedId}/close`).then((r) => r.data),
    onSuccess: () => { refresh(); setSelectedId(null); setError(""); },
    onError: (e: any) => setError(e?.response?.data?.detail?.message || e?.response?.data?.detail || t("common.error")),
  });

  const inputClass = "w-full rounded-xl border border-ink-200 bg-white px-3 py-2.5 text-sm text-ink-900 outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100";
  const labelClass = "mb-1 block text-xs font-semibold text-ink-600";
  const textField = (key: keyof typeof consultation, label: string, rows = 2) => (
    <label key={key}><span className={labelClass}>{label}</span>
      <textarea className={inputClass} rows={rows} value={consultation[key]}
        onChange={(e) => setConsultation({ ...consultation, [key]: e.target.value })} />
    </label>
  );
  const numberField = (key: keyof typeof vitals, label: string) => (
    <label key={key}><span className={labelClass}>{label}</span>
      <input type="number" step="any" className={inputClass} value={vitals[key]}
        onChange={(e) => setVitals({ ...vitals, [key]: e.target.value })} />
    </label>
  );

  return (
    <div className="page-shell max-w-6xl animate-fade-in space-y-6">
      <header className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-display font-bold text-ink-900">{t("encounters.title")}</h1>
          <p className="mt-1 text-sm text-ink-500">{t("encounters.subtitle")}</p>
        </div>
        {canCreate && <button onClick={() => setOpen(!open)} className="inline-flex items-center justify-center gap-2 rounded-xl bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-700">
          <Plus className="h-4 w-4" /> {t("encounters.new")}
        </button>}
      </header>

      {open && canCreate && (
        <form onSubmit={(e) => { e.preventDefault(); setError(""); create.mutate(); }} className="rounded-2xl border border-ink-200 bg-white p-5 shadow-sm space-y-4">
          <div className="flex items-center gap-2 text-sm font-bold text-ink-800"><ClipboardList className="h-4 w-4" /> {t("encounters.new")}</div>
          {error && <p role="alert" className="rounded-lg bg-rose-50 p-3 text-sm text-rose-700">{error}</p>}
          <div className="grid gap-3 md:grid-cols-3">
            <label><span className={labelClass}>{t("encounters.patient")}</span>
              <select required className={inputClass} value={form.patient_id} onChange={(e) => setForm({ ...form, patient_id: e.target.value })}>
                <option value="">{t("encounters.select_patient")}</option>
                {(patients.data || []).map((p) => <option key={p.id} value={p.id}>{p.full_name} · #{p.id}</option>)}
              </select>
            </label>
            {isAdmin && <label><span className={labelClass}>{t("encounters.doctor")}</span>
              <select required className={inputClass} value={form.doctor_id} onChange={(e) => setForm({ ...form, doctor_id: e.target.value })}>
                <option value="">{t("encounters.select_doctor")}</option>
                {(doctors.data || []).map((d) => <option key={d.id} value={d.id}>{d.full_name}</option>)}
              </select>
            </label>}
            <label><span className={labelClass}>{t("encounters.appointment")}</span>
              <input type="number" min="1" className={inputClass} value={form.appointment_id} onChange={(e) => setForm({ ...form, appointment_id: e.target.value })} placeholder={t("encounters.appointment_optional")} />
            </label>
            <label><span className={labelClass}>{t("encounters.type")}</span>
              <select className={inputClass} value={form.encounter_type} onChange={(e) => setForm({ ...form, encounter_type: e.target.value })}>
                {TYPES.map((type) => <option key={type} value={type}>{t(("encounters.type." + type) as any)}</option>)}
              </select>
            </label>
            <label><span className={labelClass}>{t("encounters.status")}</span>
              <select className={inputClass} value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}>
                <option value="draft">{t("encounters.status.draft")}</option>
                <option value="in_progress">{t("encounters.status.in_progress")}</option>
              </select>
            </label>
          </div>
          <div className="grid gap-3 md:grid-cols-2">
            <label><span className={labelClass}>{t("encounters.chief_complaint")}</span><textarea className={inputClass} rows={2} value={form.chief_complaint} onChange={(e) => setForm({ ...form, chief_complaint: e.target.value })} /></label>
            <label><span className={labelClass}>{t("encounters.summary")}</span><textarea className={inputClass} rows={2} value={form.clinical_summary} onChange={(e) => setForm({ ...form, clinical_summary: e.target.value })} /></label>
            <label><span className={labelClass}>{t("encounters.assessment")}</span><textarea className={inputClass} rows={2} value={form.assessment} onChange={(e) => setForm({ ...form, assessment: e.target.value })} /></label>
            <label><span className={labelClass}>{t("encounters.treatment")}</span><textarea className={inputClass} rows={2} value={form.treatment_plan} onChange={(e) => setForm({ ...form, treatment_plan: e.target.value })} /></label>
          </div>
          <section className="rounded-xl bg-ink-50 p-4 space-y-3">
            <h2 className="text-sm font-bold text-ink-800">{t("encounters.diagnosis")}</h2>
            <div className="grid gap-3 md:grid-cols-3">
              <input className={inputClass} aria-label={t("encounters.code_system")} value={form.diagnosis_code_system} onChange={(e) => setForm({ ...form, diagnosis_code_system: e.target.value })} />
              <input className={inputClass} aria-label={t("encounters.code")} placeholder={t("encounters.code")} value={form.diagnosis_code} onChange={(e) => setForm({ ...form, diagnosis_code: e.target.value })} />
              <input className={inputClass} aria-label={t("encounters.diagnosis_name")} placeholder={t("encounters.diagnosis_name")} value={form.diagnosis_display} onChange={(e) => setForm({ ...form, diagnosis_display: e.target.value })} />
            </div>
          </section>
          <section className="rounded-xl bg-ink-50 p-4 space-y-3">
            <h2 className="text-sm font-bold text-ink-800">{t("encounters.orders")}</h2>
            <div className="grid gap-3 md:grid-cols-3">
              <select className={inputClass} value={form.order_type} onChange={(e) => setForm({ ...form, order_type: e.target.value })}>
                {["laboratory", "imaging", "medication", "procedure", "referral", "other"].map((type) => <option key={type} value={type}>{t(("encounters.order." + type) as any)}</option>)}
              </select>
              <input className={inputClass} placeholder={t("encounters.order_description")} value={form.order_description} onChange={(e) => setForm({ ...form, order_description: e.target.value })} />
              <select className={inputClass} value={form.order_priority} onChange={(e) => setForm({ ...form, order_priority: e.target.value })}>
                <option value="routine">{t("encounters.priority.routine")}</option>
                <option value="urgent">{t("encounters.priority.urgent")}</option>
                <option value="stat">{t("encounters.priority.stat")}</option>
              </select>
            </div>
          </section>
          <div className="grid gap-3 md:grid-cols-2">
            <label><span className={labelClass}>{t("encounters.procedure")}</span><input className={inputClass} value={form.procedure_name} onChange={(e) => setForm({ ...form, procedure_name: e.target.value })} /></label>
            <label><span className={labelClass}>{t("encounters.referral")}</span><input className={inputClass} value={form.referral_reason} onChange={(e) => setForm({ ...form, referral_reason: e.target.value })} /></label>
          </div>
          <div className="flex flex-wrap justify-end gap-2">
            <button type="button" onClick={() => setOpen(false)} className="rounded-xl border border-ink-200 px-4 py-2 text-sm font-semibold text-ink-700">{t("common.cancel")}</button>
            <button type="submit" disabled={create.isPending} className="rounded-xl bg-brand-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">{create.isPending ? t("common.saving") : t("encounters.save")}</button>
          </div>
        </form>
      )}

      {error && !open && <p role="alert" className="rounded-lg bg-rose-50 p-3 text-sm text-rose-700">{error}</p>}
      {encounters.isLoading ? <div className="flex justify-center py-16"><Spinner /></div> : encounters.isError ? (
        <div role="alert" className="rounded-xl bg-rose-50 p-4 text-sm text-rose-700">{t("common.error")}</div>
      ) : !encounters.data?.length ? (
        <div className="rounded-2xl border border-dashed border-ink-300 bg-white p-10 text-center">
          <Activity className="mx-auto h-8 w-8 text-ink-400" />
          <p className="mt-3 font-semibold text-ink-800">{t("encounters.empty")}</p>
        </div>
      ) : (
        <div className="space-y-3">
          {encounters.data.map((item) => (
            <article key={item.id} className="rounded-2xl border border-ink-200 bg-white p-4 shadow-sm">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="font-semibold text-ink-900">{t(("encounters.type." + item.encounter_type) as any)} · #{item.id}</div>
                  <div className="mt-1 text-xs text-ink-500">{new Date(item.created_at).toLocaleString()} · {t("encounters.patient")} #{item.patient_id}</div>
                  {item.chief_complaint && <p className="mt-2 text-sm text-ink-700">{item.chief_complaint}</p>}
                </div>
                <span className="rounded-full bg-brand-50 px-3 py-1 text-xs font-semibold text-brand-700">{t(("encounters.status." + item.status) as any)}</span>
              </div>
              <div className="mt-3 flex flex-wrap gap-2 text-xs text-ink-600">
                <span className="rounded-lg bg-ink-50 px-2 py-1">{item.diagnoses.length} {t("encounters.diagnosis").toLowerCase()}</span>
                <span className="rounded-lg bg-ink-50 px-2 py-1">{item.orders.length} {t("encounters.orders").toLowerCase()}</span>
                <span className="rounded-lg bg-ink-50 px-2 py-1">{item.procedures.length} {t("encounters.procedure").toLowerCase()}</span>
                <span className="rounded-lg bg-ink-50 px-2 py-1">{item.referrals.length} {t("encounters.referral").toLowerCase()}</span>
                <span className="rounded-lg bg-ink-50 px-2 py-1">{item.vitals?.length || 0} {t("consultation.vitals").toLowerCase()}</span>
              </div>
              {item.diagnoses.length > 0 && <p className="mt-2 text-sm text-ink-700">{item.diagnoses.map((d) => d.code + " — " + d.display).join("; ")}</p>}
              {item.orders.length > 0 && <p className="mt-1 text-sm text-ink-600"><CalendarClock className="mr-1 inline h-3.5 w-3.5" />{item.orders.map((o) => o.description).join("; ")}</p>}
              {item.vitals?.[0] && <p className="mt-2 text-xs text-ink-500">{t("consultation.latest_vitals")}: {item.vitals[0].systolic_bp ?? "—"}/{item.vitals[0].diastolic_bp ?? "—"} · HR {item.vitals[0].heart_rate ?? "—"} · SpO₂ {item.vitals[0].oxygen_saturation ?? "—"}%</p>}
              {canCreate && item.status !== "completed" && (
                <button type="button" className="mt-3 inline-flex items-center gap-2 rounded-xl border border-ink-200 px-3 py-2 text-sm font-semibold text-ink-700 hover:bg-ink-50"
                  onClick={() => {
                    setSelectedId(item.id);
                    setError("");
                    setConsultation({
                      chief_complaint: item.chief_complaint || "", clinical_summary: item.clinical_summary || "",
                      history_present_illness: item.history_present_illness || "", medical_history: item.medical_history || "",
                      surgical_history: item.surgical_history || "", family_history: item.family_history || "",
                      medication_history: item.medication_history || "", physical_exam: item.physical_exam || "",
                      assessment: item.assessment || "", treatment_plan: item.treatment_plan || "",
                      patient_instructions: item.patient_instructions || "", follow_up_plan: item.follow_up_plan || "",
                      follow_up_at: item.follow_up_at ? item.follow_up_at.slice(0, 16) : "",
                    });
                  }}>
                  <Stethoscope className="h-4 w-4" /> {t("consultation.open_workspace")}
                </button>
              )}
              {item.status === "completed" && <span className="mt-3 inline-flex items-center gap-2 text-xs font-semibold text-ink-500"><Lock className="h-3.5 w-3.5" /> {t("consultation.locked")}</span>}

              {selectedId === item.id && (
                <div className="mt-4 space-y-4 border-t border-ink-100 pt-4">
                  <h2 className="font-semibold text-ink-900">{t("consultation.workspace")}</h2>
                  <div className="grid gap-3 md:grid-cols-2">
                    {textField("chief_complaint", t("encounters.chief_complaint"))}
                    {textField("history_present_illness", t("consultation.hpi"), 3)}
                    {textField("medical_history", t("consultation.medical_history"))}
                    {textField("surgical_history", t("consultation.surgical_history"))}
                    {textField("family_history", t("consultation.family_history"))}
                    {textField("medication_history", t("consultation.medication_history"))}
                    {textField("physical_exam", t("consultation.physical_exam"), 3)}
                    {textField("clinical_summary", t("encounters.summary"))}
                    {textField("assessment", t("encounters.assessment"), 3)}
                    {textField("treatment_plan", t("encounters.treatment"), 3)}
                    {textField("patient_instructions", t("consultation.patient_instructions"), 3)}
                    {textField("follow_up_plan", t("consultation.follow_up_plan"))}
                  </div>
                  <label className="block max-w-sm"><span className={labelClass}>{t("consultation.follow_up_at")}</span>
                    <input type="datetime-local" className={inputClass} value={consultation.follow_up_at}
                      onChange={(e) => setConsultation({ ...consultation, follow_up_at: e.target.value })} />
                  </label>
                  <div className="rounded-xl bg-ink-50 p-4 space-y-3">
                    <h3 className="text-sm font-bold text-ink-800">{t("consultation.vitals")}</h3>
                    <div className="grid gap-3 sm:grid-cols-3">
                      {numberField("systolic_bp", t("consultation.systolic_bp"))}
                      {numberField("diastolic_bp", t("consultation.diastolic_bp"))}
                      {numberField("heart_rate", t("consultation.heart_rate"))}
                      {numberField("respiratory_rate", t("consultation.respiratory_rate"))}
                      {numberField("temperature_c", t("consultation.temperature"))}
                      {numberField("oxygen_saturation", t("consultation.oxygen"))}
                      {numberField("weight_kg", t("consultation.weight"))}
                      {numberField("height_cm", t("consultation.height"))}
                      {numberField("pain_score", t("consultation.pain"))}
                    </div>
                    <button type="button" disabled={saveVitals.isPending || Object.values(vitals).every((v) => !v)}
                      onClick={() => saveVitals.mutate()} className="rounded-xl border border-ink-300 bg-white px-3 py-2 text-sm font-semibold text-ink-700 disabled:opacity-50">
                      {t("consultation.save_vitals")}
                    </button>
                  </div>
                  <div className="flex flex-wrap justify-between gap-2">
                    <button type="button" onClick={() => setSelectedId(null)} className="rounded-xl border border-ink-200 px-3 py-2 text-sm font-semibold text-ink-700">{t("common.cancel")}</button>
                    <div className="flex flex-wrap gap-2">
                      <button type="button" disabled={saveConsultation.isPending} onClick={() => saveConsultation.mutate()}
                        className="inline-flex items-center gap-2 rounded-xl bg-brand-600 px-3 py-2 text-sm font-semibold text-white disabled:opacity-50">
                        <Save className="h-4 w-4" /> {t("consultation.save_note")}
                      </button>
                      <button type="button" disabled={closeConsultation.isPending} onClick={() => closeConsultation.mutate()}
                        className="inline-flex items-center gap-2 rounded-xl bg-ink-900 px-3 py-2 text-sm font-semibold text-white disabled:opacity-50">
                        <Lock className="h-4 w-4" /> {t("consultation.close")}
                      </button>
                    </div>
                  </div>
                </div>
              )}
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
