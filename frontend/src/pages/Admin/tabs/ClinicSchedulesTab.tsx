import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Clock, Plus, Trash2 } from "lucide-react";
import { Spinner } from "../../../components/ui/Spinner";
import { listStaff, listDoctorSchedules, replaceDoctorSchedules, type DoctorScheduleInput } from "../../../services/staff";
import { listLocations } from "../../../services/admin";

const weekdays = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"];

export default function ClinicSchedulesTab() {
  const qc = useQueryClient();
  const { data: staff = [] } = useQuery({ queryKey: ["staff", "schedule-doctors"], queryFn: () => listStaff({ role: "doctor" }) });
  const doctors = useMemo(() => staff.filter(x=>x.doctor_id), [staff]);
  const [doctorId, setDoctorId] = useState<number | "">("");
  const [weekday, setWeekday] = useState(0);
  const [start, setStart] = useState("09:00");
  const [end, setEnd] = useState("17:00");
  const [slot, setSlot] = useState(30);
  const [locationId, setLocationId] = useState<number | "">("");
  const [error, setError] = useState("");
  const { data: locations = [] } = useQuery({ queryKey: ["locations"], queryFn: listLocations });
  const schedules = useQuery({
    queryKey: ["doctor-schedules", doctorId],
    queryFn: () => listDoctorSchedules(Number(doctorId)),
    enabled: !!doctorId,
  });
  const save = useMutation({
    mutationFn: (rows: DoctorScheduleInput[]) => replaceDoctorSchedules(Number(doctorId), rows),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["doctor-schedules", doctorId] }); setError(""); },
    onError: (e: any) => setError(e?.response?.data?.detail || "No se pudo guardar la agenda."),
  });
  function add() {
    if (!doctorId || end <= start) { setError("Selecciona un profesional y un horario válido."); return; }
    const current = schedules.data || [];
    const next = [...current.map(({weekday,start_time,end_time,slot_minutes,location_id})=>({weekday,start_time,end_time,slot_minutes,location_id})),
      { weekday, start_time: start, end_time: end, slot_minutes: slot, location_id: locationId === "" ? null : Number(locationId) }];
    save.mutate(next);
  }
  function remove(index: number) {
    const next = (schedules.data || []).filter((_,i)=>i!==index).map(({weekday,start_time,end_time,slot_minutes,location_id})=>({weekday,start_time,end_time,slot_minutes,location_id}));
    save.mutate(next);
  }
  const grouped = weekdays.map((label,index)=>({label,rows:(schedules.data || []).map((row,i)=>({...row,index:i})).filter(row=>row.weekday===index)}));
  return <div className="space-y-5">
    <div><h2 className="text-xl font-bold">Horarios y disponibilidad</h2><p className="text-sm text-ink-500">Configura los bloques semanales de atención de cada profesional y sede.</p></div>
    <div className="card grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
      <div className="sm:col-span-2 lg:col-span-3"><label className="label">Profesional</label><select className="select" value={doctorId} onChange={e=>setDoctorId(e.target.value ? Number(e.target.value) : "")}><option value="">Selecciona un médico</option>{doctors.map(d=><option key={d.doctor_id} value={d.doctor_id}>{d.full_name}</option>)}</select></div>
      <div><label className="label">Día</label><select className="select" value={weekday} onChange={e=>setWeekday(Number(e.target.value))}>{weekdays.map((day,i)=><option key={i} value={i}>{day}</option>)}</select></div>
      <div><label className="label">Desde</label><input className="input" type="time" value={start} onChange={e=>setStart(e.target.value)}/></div>
      <div><label className="label">Hasta</label><input className="input" type="time" value={end} onChange={e=>setEnd(e.target.value)}/></div>
      <div><label className="label">Duración de cada cita</label><select className="select" value={slot} onChange={e=>setSlot(Number(e.target.value))}>{[10,15,20,30,40,45,60,90,120].map(n=><option key={n} value={n}>{n} minutos</option>)}</select></div>
      <div><label className="label">Sede</label><select className="select" value={locationId} onChange={e=>setLocationId(e.target.value ? Number(e.target.value) : "")}><option value="">Todas las sedes</option>{locations.map(l=><option key={l.id} value={l.id}>{l.name}</option>)}</select></div>
      <div className="flex items-end"><button className="btn-primary w-full" disabled={!doctorId || save.isPending || end<=start} onClick={add}><Plus className="w-4 h-4"/> Agregar horario</button></div>
      {error && <p className="sm:col-span-3 text-sm text-rose-600">{error}</p>}
    </div>
    {!doctorId ? <p className="text-sm text-ink-500">Selecciona un profesional para consultar su disponibilidad.</p> : schedules.isLoading ? <Spinner/> : schedules.isError ? <p className="text-sm text-rose-600">No se pudo cargar la agenda.</p> : <div className="space-y-3">
      {grouped.map(group=><section key={group.label} className="card"><h3 className="font-bold mb-2">{group.label}</h3>{group.rows.length ? <div className="space-y-2">{group.rows.map(row=><div key={row.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-ink-50 p-3"><div className="flex items-center gap-3"><Clock className="w-4 h-4 text-brand-600"/><div><b className="text-sm">{row.start_time.slice(0,5)} – {row.end_time.slice(0,5)}</b><p className="text-xs text-ink-500">{row.slot_minutes} min por cita · {locations.find(l=>l.id===row.location_id)?.name || "Todas las sedes"}</p></div></div><button className="btn-ghost btn-sm text-rose-600" disabled={save.isPending} onClick={()=>remove(row.index)}><Trash2 className="w-4 h-4"/> Quitar</button></div>)}</div> : <p className="text-sm text-ink-400">Sin horarios configurados.</p>}</section>)}
    </div>}
  </div>;
}
