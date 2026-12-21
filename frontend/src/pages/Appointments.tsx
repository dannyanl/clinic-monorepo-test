import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Calendar, Plus, Clock, Video, Check, X,
  ExternalLink, ChevronDown, ChevronUp, AlertCircle,
} from "lucide-react";
import { format, parseISO, isToday, isTomorrow, isPast } from "date-fns";
import { es } from "date-fns/locale";
import Modal from "../components/ui/Modal";
import { Spinner } from "../components/ui/Spinner";
import { api } from "../services/api";
import { useAuthStore } from "../store/authStore";
import { useI18n } from "../i18n";
import PostConsultationModal from "../components/consultation/PostConsultationModal";

const APPT_STATUS_LABEL: Record<string, string> = {
  pending: "Pendiente", confirmed: "Confirmado", cancelled: "Cancelado",
  completed: "Completado", no_show: "No asistió", checked_in: "En sala",
};
const APPT_STATUS_COLOR: Record<string, string> = {
  pending: "badge-amber", confirmed: "badge-blue", cancelled: "badge-rose",
  completed: "badge-green", no_show: "badge-ink", checked_in: "badge-violet",
};

const APPT_TYPES = [
  { value: "consultation",  label: "Consulta",        duration: 30 },
  { value: "follow_up",     label: "Seguimiento",     duration: 20 },
  { value: "telemedicine",  label: "Teleconsulta",    duration: 30 },
  { value: "procedure",     label: "Procedimiento",   duration: 60 },
  { value: "surgery",       label: "Cirugía",         duration: 120 },
  { value: "emergency",     label: "Urgencia",        duration: 45 },
  { value: "lab",           label: "Laboratorio",     duration: 15 },
  { value: "other",         label: "Otro",            duration: 30 },
];

interface Doctor { id: number; full_name: string; specialty?: { name: string }; }
interface Patient { id: number; full_name: string; }
interface Slot { starts_at: string; ends_at: string; available: boolean; }
interface Appointment {
  id: number; doctor_id: number; patient_id: number;
  starts_at: string; ends_at: string; status: string;
  reason?: string; notes?: string;
  appointment_type?: string; duration_minutes?: number;
  is_telemedicine: boolean; telemedicine_url?: string;
  doctor_name?: string; patient_name?: string;
}

export default function Appointments() {
  const { t } = useI18n();
  const role = useAuthStore((s) => s.user?.role);
  const isPatient = role === "patient";
  const isAdmin = role === "admin" || role === "receptionist";
  const isDoctor = role === "doctor";
  const qc = useQueryClient();

  const [statusFilter, setStatusFilter] = useState("");
  const [createOpen, setCreateOpen] = useState(false);
  const [expanded, setExpanded] = useState<number | null>(null);
  const [consultationAppointment, setConsultationAppointment] = useState<Appointment | null>(null);

  // Booking form
  const [form, setForm] = useState({
    doctor_id: "",
    patient_id: "",
    day: "",
    slot: "",
    appointment_type: "consultation",
    reason: "",
    patient_notes: "",
    is_telemedicine: false,
  });
  const [err, setErr] = useState<string | null>(null);

  const appointments = useQuery({
    queryKey: ["appointments", statusFilter],
    queryFn: () =>
      api.get<Appointment[]>("/appointments", {
        params: statusFilter ? { status: statusFilter } : {},
      }).then((r) => r.data),
  });

  const doctors = useQuery<Doctor[]>({
    queryKey: ["doctors"],
    queryFn: () => api.get<Doctor[]>("/doctors/").then((r) => r.data),
    enabled: createOpen || isAdmin,
  });

  const patients = useQuery<Patient[]>({
    queryKey: ["patients-all"],
    queryFn: () => api.get<Patient[]>("/patients/").then((r) => r.data),
    enabled: (createOpen || isAdmin) && !isPatient,
  });

  const slots = useQuery<Slot[]>({
    queryKey: ["slots", form.doctor_id, form.day, form.appointment_type],
    queryFn: () =>
      api.get<Slot[]>("/appointments/slots", {
        params: {
          doctor_id: Number(form.doctor_id),
          day: form.day,
          appointment_type: form.appointment_type,
        },
      }).then((r) => r.data),
    enabled: !!form.doctor_id && !!form.day,
  });

  const bookAppt = useMutation({
    mutationFn: () => {
      const isTele = form.is_telemedicine || form.appointment_type === "telemedicine";
      return api.post<Appointment>("/appointments", {
        doctor_id: Number(form.doctor_id),
        patient_id: form.patient_id ? Number(form.patient_id) : undefined,
        starts_at: form.slot,
        appointment_type: form.appointment_type,
        reason: form.reason || undefined,
        patient_notes: form.patient_notes || undefined,
        is_telemedicine: isTele,
      }).then((r) => r.data);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["appointments"] });
      setCreateOpen(false);
      setForm({ doctor_id:"", patient_id:"", day:"", slot:"", appointment_type:"consultation",
        reason:"", patient_notes:"", is_telemedicine:false });
    },
    onError: (e: any) => setErr(e?.response?.data?.detail ?? "No se pudo reservar el turno"),
  });

  const updateStatus = useMutation({
    mutationFn: ({ id, status }: { id: number; status: string }) =>
      api.patch(`/appointments/${id}`, { status }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["appointments"] });
    },
  });

  const checkIn = useMutation({
    mutationFn: (id: number) => api.post(`/appointments/${id}/check-in`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["appointments"] }),
  });

  function dateLabel(iso: string): string {
    const d = parseISO(iso);
    if (isToday(d)) return "Hoy";
    if (isTomorrow(d)) return "Mañana";
    return format(d, "EEEE d MMM", { locale: es });
  }

  const appts = appointments.data ?? [];
  const filtered = appts; // already filtered by API

  // Decide if telemedicine should be forced
  const isTeleType = form.appointment_type === "telemedicine";

  return (
    <div className="page-shell max-w-5xl animate-fade-in space-y-6">
      <header className="flex flex-col md:flex-row md:items-end md:justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold">{t("nav.appointments")}</h1>
          <p className="text-sm text-ink-500">Tus turnos médicos</p>
        </div>
        <div className="flex gap-2 flex-wrap">
          <select
            className="select w-44"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
          >
            <option value="">Todos los estados</option>
            {Object.entries(APPT_STATUS_LABEL).map(([v, l]) => (
              <option key={v} value={v}>{l}</option>
            ))}
          </select>
          <button className="btn-gradient" onClick={() => { setErr(null); setCreateOpen(true); }}>
            <Plus className="w-4 h-4" /> Nuevo turno
          </button>
        </div>
      </header>

      {appointments.isLoading && <div className="card flex justify-center py-8"><Spinner /></div>}
      {appointments.isError && <div role="alert" className="card text-sm text-rose-600">No se pudieron cargar los turnos. Actualiza la página e inténtalo de nuevo.</div>}
      {!appointments.isLoading && !appointments.isError && filtered.length === 0 && (
        <div className="card text-center py-12 text-ink-400">
          <Calendar className="w-10 h-10 mx-auto mb-3 text-ink-300" />
          <div className="font-semibold mb-1">Sin turnos</div>
          <p className="text-sm">Reservá tu primer turno con el botón de arriba.</p>
        </div>
      )}

      <div className="space-y-3">
        {!appointments.isError && filtered.map((a) => {
          const starts = parseISO(a.starts_at);
          const isPastAppt = isPast(parseISO(a.ends_at));
          // Show join button if telemedicine and appointment is upcoming (within 15 min or started)
          const msUntilStart = starts.getTime() - Date.now();
          const showJoin = a.is_telemedicine && a.telemedicine_url &&
            a.status !== "cancelled" && msUntilStart < 15 * 60 * 1000;

          return (
            <div key={a.id} className={`card border transition ${
              a.status === "cancelled" ? "opacity-60 border-ink-200" :
              isPastAppt ? "border-ink-200" : "border-transparent hover:border-brand-300"
            }`}>
              <div className="flex items-start gap-4">
                {/* Date block */}
                <div className="flex-shrink-0 w-14 text-center">
                  <div className="text-2xl font-extrabold text-brand-700 leading-none">
                    {format(starts, "d")}
                  </div>
                  <div className="text-xs text-ink-500 uppercase font-semibold">
                    {format(starts, "MMM", { locale: es })}
                  </div>
                </div>

                {/* Info */}
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className={`badge ${APPT_STATUS_COLOR[a.status] ?? "badge"}`}>
                      {APPT_STATUS_LABEL[a.status] ?? a.status}
                    </span>
                    {a.is_telemedicine && (
                      <span className="badge badge-blue flex items-center gap-1">
                        <Video className="w-3 h-3" /> Teleconsulta
                      </span>
                    )}
                    {a.appointment_type && a.appointment_type !== "consultation" && (
                      <span className="badge badge-violet text-xs">
                        {APPT_TYPES.find(t => t.value === a.appointment_type)?.label ?? a.appointment_type}
                      </span>
                    )}
                  </div>
                  <div className="mt-1 font-semibold">
                    {a.doctor_name ? `Dr/a. ${a.doctor_name}` : `Paciente: ${a.patient_name ?? "—"}`}
                  </div>
                  <div className="flex items-center gap-3 text-sm text-ink-500 mt-0.5 flex-wrap">
                    <span className="flex items-center gap-1">
                      <Clock className="w-3.5 h-3.5" />
                      {format(starts, "HH:mm")} – {format(parseISO(a.ends_at), "HH:mm")}
                      {a.duration_minutes && <span className="text-ink-400">({a.duration_minutes} min)</span>}
                    </span>
                    <span>{dateLabel(a.starts_at)}</span>
                    {a.reason && <span className="text-ink-400 truncate max-w-xs">{a.reason}</span>}
                  </div>
                </div>

                {/* Actions */}
                <div className="flex items-center gap-2 flex-shrink-0">
                  {/* Teleconsult join button */}
                  {showJoin && (
                    <a
                      href={a.telemedicine_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="btn-gradient btn-sm flex items-center gap-1.5 animate-pulse"
                    >
                      <Video className="w-3.5 h-3.5" /> Entrar
                    </a>
                  )}
                  {/* Staff-only quick actions */}
                  {(isAdmin || isDoctor) && a.status === "pending" && (
                    <button
                      className="btn-secondary btn-sm"
                      disabled={updateStatus.isPending}
                      onClick={() => updateStatus.mutate({ id: a.id, status: "confirmed" })}
                    >
                      <Check className="w-3.5 h-3.5" /> Confirmar
                    </button>
                  )}
                  {(isAdmin || isDoctor) && a.status === "confirmed" && (
                    <button
                      className="btn-secondary btn-sm"
                      disabled={checkIn.isPending}
                      onClick={() => checkIn.mutate(a.id)}
                    >
                      <Check className="w-3.5 h-3.5" /> Check-in
                    </button>
                  )}
                  {isDoctor && a.status === "checked_in" && (
                    <button
                      className="btn-primary btn-sm"
                      onClick={() => setConsultationAppointment(a)}
                    >
                      <Check className="w-3.5 h-3.5" /> Atender
                    </button>
                  )}
                  <button
                    className="btn-ghost btn-sm p-1.5"
                    onClick={() => setExpanded(expanded === a.id ? null : a.id)}
                  >
                    {expanded === a.id
                      ? <ChevronUp className="w-4 h-4 text-ink-400" />
                      : <ChevronDown className="w-4 h-4 text-ink-400" />}
                  </button>
                </div>
              </div>

              {/* Expanded detail */}
              {expanded === a.id && (
                <div className="mt-4 pt-4 border-t border-ink-100 space-y-3">
                  {a.notes && (
                    <div className="text-sm">
                      <span className="font-semibold text-ink-700">Notas: </span>
                      <span className="text-ink-600">{a.notes}</span>
                    </div>
                  )}
                  {a.is_telemedicine && a.telemedicine_url && (
                    <div className="bg-brand-50 border border-brand-200 rounded-xl px-4 py-3">
                      <div className="flex items-center gap-2 mb-2">
                        <Video className="w-4 h-4 text-brand-600" />
                        <span className="font-semibold text-brand-800 text-sm">Sala de videollamada</span>
                      </div>
                      <a
                        href={a.telemedicine_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="btn-primary btn-sm w-full justify-center"
                      >
                        <ExternalLink className="w-3.5 h-3.5" /> Abrir sala de videollamada
                      </a>
                      <p className="text-xs text-brand-600 mt-2">
                        La sala estará disponible al momento del turno. No se requiere instalación.
                      </p>
                    </div>
                  )}
                  <div className="flex gap-2 flex-wrap">
                    {a.status !== "cancelled" && a.status !== "completed" && (
                      <button
                        className="btn-secondary btn-sm text-rose-600"
                        onClick={() => updateStatus.mutate({ id: a.id, status: "cancelled" })}
                      >
                        <X className="w-3.5 h-3.5" /> Cancelar turno
                      </button>
                    )}

                  </div>
                </div>
              )}
            </div>
          );
        })}
      </div>

      <PostConsultationModal
        key={consultationAppointment?.id ?? "closed"}
        appointment={consultationAppointment}
        onClose={() => setConsultationAppointment(null)}
      />

      {/* Create appointment modal */}
      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title="Reservar turno" size="lg">
        <div className="space-y-5">
          {/* Step 1: Type */}
          <div>
            <label className="label font-semibold">Tipo de consulta *</label>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 mt-1">
              {APPT_TYPES.map((t) => (
                <button
                  key={t.value}
                  onClick={() => setForm({
                    ...form, appointment_type: t.value,
                    is_telemedicine: t.value === "telemedicine",
                  })}
                  className={`px-3 py-2 rounded-xl text-xs font-semibold border transition ${
                    form.appointment_type === t.value
                      ? "border-brand-500 bg-brand-50 text-brand-700"
                      : "border-ink-200 text-ink-600 hover:border-brand-300"
                  }`}
                >
                  {t.value === "telemedicine" && <Video className="w-3 h-3 inline mr-1" />}
                  {t.label}
                  <div className="text-ink-400 font-normal">{t.duration} min</div>
                </button>
              ))}
            </div>
          </div>

          {/* Telemedicine notice */}
          {(form.is_telemedicine || isTeleType) && (
            <div className="bg-brand-50 border border-brand-200 rounded-xl px-4 py-3 text-sm text-brand-800 flex items-start gap-2">
              <Video className="w-4 h-4 mt-0.5 flex-shrink-0" />
              <div>
                <strong>Teleconsulta por videollamada.</strong> Se generará un enlace privado de
                videollamada (Jitsi). Lo recibirás por email y también aparecerá aquí antes del turno.
                No necesitás instalar ninguna aplicación.
              </div>
            </div>
          )}

          {/* Doctor */}
          <div>
            <label className="label">Médico *</label>
            <select className="select" value={form.doctor_id}
              onChange={(e) => setForm({ ...form, doctor_id: e.target.value, slot: "" })}>
              <option value="">— Seleccionar médico —</option>
              {(doctors.data ?? []).map((d) => (
                <option key={d.id} value={d.id}>
                  {d.full_name} {d.specialty?.name ? `— ${d.specialty.name}` : ""}
                </option>
              ))}
            </select>
          </div>

          {/* Patient (staff only) */}
          {!isPatient && (
            <div>
              <label className="label">Paciente *</label>
              <select className="select" value={form.patient_id}
                onChange={(e) => setForm({ ...form, patient_id: e.target.value })}>
                <option value="">— Seleccionar paciente —</option>
                {(patients.data ?? []).map((p) => (
                  <option key={p.id} value={p.id}>{p.full_name}</option>
                ))}
              </select>
            </div>
          )}

          {/* Day */}
          <div>
            <label className="label">Fecha *</label>
            <input
              type="date"
              className="input"
              min={new Date().toISOString().split("T")[0]}
              value={form.day}
              onChange={(e) => setForm({ ...form, day: e.target.value, slot: "" })}
            />
          </div>

          {/* Slots */}
          {form.doctor_id && form.day && (
            <div>
              <label className="label">Horario disponible *</label>
              {slots.isLoading ? (
                <Spinner />
              ) : (slots.data ?? []).filter((s) => s.available).length === 0 ? (
                <div className="text-sm text-ink-500 flex items-center gap-2 py-2">
                  <AlertCircle className="w-4 h-4 text-amber-500" />
                  Sin horarios disponibles este día.
                </div>
              ) : (
                <div className="grid grid-cols-3 sm:grid-cols-5 gap-2 max-h-44 overflow-y-auto">
                  {(slots.data ?? []).filter((s) => s.available).map((s) => (
                    <button
                      key={s.starts_at}
                      onClick={() => setForm({ ...form, slot: s.starts_at })}
                      className={`px-2 py-1.5 text-sm rounded-xl border font-mono font-semibold transition ${
                        form.slot === s.starts_at
                          ? "border-brand-500 bg-brand-50 text-brand-700"
                          : "border-ink-200 text-ink-600 hover:border-brand-300"
                      }`}
                    >
                      {format(parseISO(s.starts_at), "HH:mm")}
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Reason */}
          <div>
            <label className="label">Motivo</label>
            <input className="input" value={form.reason}
              onChange={(e) => setForm({ ...form, reason: e.target.value })}
              placeholder="Dolor de cabeza, control anual…" />
          </div>

          {/* Patient notes */}
          <div>
            <label className="label">Notas para el médico</label>
            <textarea className="input" rows={2} value={form.patient_notes}
              onChange={(e) => setForm({ ...form, patient_notes: e.target.value })}
              placeholder="Alergias conocidas, síntomas adicionales…" />
          </div>

          {err && (
            <div className="text-sm text-rose-600 bg-rose-50 rounded-lg px-3 py-2 flex items-center gap-2">
              <AlertCircle className="w-4 h-4" /> {err}
            </div>
          )}

          <div className="flex gap-2 justify-end pt-1">
            <button className="btn-secondary" onClick={() => setCreateOpen(false)}>Cancelar</button>
            <button
              className="btn-primary"
              disabled={!form.doctor_id || !form.slot || (!isPatient && !form.patient_id) || bookAppt.isPending}
              onClick={() => bookAppt.mutate()}
            >
              {bookAppt.isPending ? <><Spinner /> Reservando…</> : <><Check className="w-4 h-4" /> Confirmar turno</>}
            </button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
