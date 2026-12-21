import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, Activity, Clock3, RefreshCw, Stethoscope } from "lucide-react";
import api from "../services/api";
import { useAuthStore } from "../store/authStore";
import { Spinner } from "../components/ui/Spinner";

type Encounter = { id:number; patient_id:number; encounter_type:string; status:string };
type Event = { id:number; event_type:string; description:string; acuity:number|null; occurred_at:string };
type Visit = { id:number; encounter_id:number; patient_id:number; triage_system:string; acuity:number; status:string; chief_complaint:string; triage_notes:string|null; arrival_at:string; assigned_doctor_id:number|null; disposition:string|null; events:Event[] };
const field = "w-full rounded-xl border border-ink-200 bg-white px-3 py-2.5 text-sm";
const panel = "rounded-2xl border border-ink-200 bg-white p-5 shadow-sm space-y-4";
const label = "mb-1 block text-xs font-semibold text-ink-600";

export default function EmergencyManagement() {
  const role = useAuthStore(s => s.user?.role);
  const canTriage = ["admin","doctor","nurse"].includes(role || "");
  const canClose = ["admin","doctor"].includes(role || "");
  const qc = useQueryClient();
  const [selected,setSelected] = useState<number|null>(null);
  const [assignedDoctorId,setAssignedDoctorId] = useState("");
  const [error,setError] = useState("");
  const [form,setForm] = useState({encounter_id:"",triage_system:"Protocolo local",acuity:"3",chief_complaint:"",triage_notes:""});
  const [retriage,setRetriage] = useState({triage_system:"Protocolo local",acuity:"3",triage_notes:""});
  const [event,setEvent] = useState({event_type:"treatment",description:""});
  const [disposition,setDisposition] = useState({disposition:"home",disposition_notes:""});
  const visits = useQuery({queryKey:["emergency-visits"],queryFn:()=>api.get<Visit[]>("/emergency/visits").then(r=>r.data)});
  const encounters = useQuery({queryKey:["emergency-encounters"],queryFn:()=>api.get<Encounter[]>("/encounters",{params:{limit:100}}).then(r=>r.data)});
  const refresh=()=>{qc.invalidateQueries({queryKey:["emergency-visits"]});qc.invalidateQueries({queryKey:["emergency-encounters"]});};
  const fail=(e:any)=>setError(String(e?.response?.data?.detail||"No se pudo completar la operación."));
  const create=useMutation({mutationFn:()=>api.post("/emergency/visits",{...form,encounter_id:Number(form.encounter_id),acuity:Number(form.acuity)}),onSuccess:()=>{refresh();setForm({...form,encounter_id:"",chief_complaint:"",triage_notes:""});setError("");},onError:fail});
  const reassess=useMutation({mutationFn:()=>api.post("/emergency/visits/"+selected+"/retriage",{...retriage,acuity:Number(retriage.acuity)}),onSuccess:()=>{refresh();setError("");},onError:fail});
  const start=useMutation({mutationFn:()=>api.post("/emergency/visits/"+selected+"/start",assignedDoctorId?{assigned_doctor_id:Number(assignedDoctorId)}:{}),onSuccess:()=>{refresh();setError("");},onError:fail});
  const addEvent=useMutation({mutationFn:()=>api.post("/emergency/visits/"+selected+"/events",event),onSuccess:()=>{refresh();setEvent({...event,description:""});setError("");},onError:fail});
  const close=useMutation({mutationFn:()=>api.post("/emergency/visits/"+selected+"/disposition",disposition),onSuccess:()=>{refresh();setSelected(null);setError("");},onError:fail});
  const rows=visits.data||[];
  const current=rows.find(x=>x.id===selected);
  const openEncounters=(encounters.data||[]).filter(x=>x.encounter_type==="emergency"&&["draft","in_progress"].includes(x.status)&&!rows.some(v=>v.encounter_id===x.id));
  const busy=visits.isLoading||encounters.isLoading;
  if(busy)return <div className="flex min-h-[40vh] items-center justify-center"><Spinner/></div>;
  return <div className="page-shell max-w-7xl space-y-6 animate-fade-in">
    <header className="flex items-center gap-3"><div className="rounded-xl bg-brand-50 p-3 text-brand-700"><Activity className="h-6 w-6"/></div><div><h1 className="text-2xl font-bold text-ink-900">Urgencias y triaje</h1><p className="text-sm text-ink-500">Cola priorizada, reevaluación, atención y resolución del episodio.</p></div></header>
    {error&&<div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}
    <section className="grid gap-4 sm:grid-cols-3">
      <div className={panel}><span className="text-sm text-ink-500">En espera</span><strong className="text-3xl">{rows.filter(x=>x.status==="waiting").length}</strong></div>
      <div className={panel}><span className="text-sm text-ink-500">En atención</span><strong className="text-3xl">{rows.filter(x=>x.status==="in_treatment").length}</strong></div>
      <div className={panel}><span className="text-sm text-ink-500">En observación</span><strong className="text-3xl">{rows.filter(x=>x.status==="observation").length}</strong></div>
    </section>
    {canTriage&&<section className={panel}><h2 className="font-semibold">Registrar llegada y triaje inicial</h2><p className="text-xs text-ink-500">Selecciona un encuentro abierto de tipo urgencias. La escala y sus niveles deben corresponder al protocolo aprobado por la clínica.</p>
      <div className="grid gap-3 md:grid-cols-2">
        <label><span className={label}>Encuentro de urgencias</span><select className={field} value={form.encounter_id} onChange={e=>setForm({...form,encounter_id:e.target.value})}><option value="">Seleccionar encuentro</option>{openEncounters.map(x=><option key={x.id} value={x.id}>Encuentro #{x.id} · Paciente #{x.patient_id}</option>)}</select></label>
        <label><span className={label}>Protocolo / escala local</span><input className={field} value={form.triage_system} onChange={e=>setForm({...form,triage_system:e.target.value})}/></label>
        <label><span className={label}>Nivel de prioridad (1 más alto – 5 más bajo)</span><select className={field} value={form.acuity} onChange={e=>setForm({...form,acuity:e.target.value})}>{[1,2,3,4,5].map(n=><option key={n} value={n}>{n}</option>)}</select></label>
        <label><span className={label}>Motivo principal</span><input className={field} value={form.chief_complaint} onChange={e=>setForm({...form,chief_complaint:e.target.value})}/></label>
        <label className="md:col-span-2"><span className={label}>Notas de triaje</span><textarea className={field} rows={2} value={form.triage_notes} onChange={e=>setForm({...form,triage_notes:e.target.value})}/></label>
      </div><button disabled={create.isPending||!form.encounter_id||form.chief_complaint.trim().length<3} onClick={()=>create.mutate()} className="rounded-xl bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50">Registrar en cola</button>
    </section>}
    <section className={panel}><div className="flex items-center justify-between"><h2 className="font-semibold">Cola de urgencias</h2><button onClick={refresh} className="flex items-center gap-2 text-sm text-brand-700"><RefreshCw className="h-4 w-4"/>Actualizar</button></div>
      {rows.length===0?<p className="text-sm text-ink-500">No hay episodios de urgencias registrados.</p>:<div className="space-y-2">{rows.map(v=><button key={v.id} onClick={()=>{setSelected(v.id);setRetriage({triage_system:v.triage_system,acuity:String(v.acuity),triage_notes:v.triage_notes||""});}} className={"w-full rounded-xl border p-3 text-left transition "+(selected===v.id?"border-brand-500 bg-brand-50":"border-ink-200 hover:bg-ink-50")}><div className="flex flex-wrap items-center justify-between gap-2"><div className="font-semibold">Paciente #{v.patient_id} · Encuentro #{v.encounter_id}</div><div className="flex items-center gap-2 text-xs"><span className="rounded-full bg-amber-100 px-2 py-1 text-amber-800">Prioridad {v.acuity}</span><span className="rounded-full bg-ink-100 px-2 py-1">{v.status}</span></div></div><p className="mt-1 text-sm text-ink-600">{v.chief_complaint}</p><p className="mt-1 flex items-center gap-1 text-xs text-ink-400"><Clock3 className="h-3 w-3"/>{new Date(v.arrival_at).toLocaleString()}</p></button>)}</div>}
    </section>
    {current&&<section className={panel}><h2 className="font-semibold">Episodio #{current.id}</h2>
      {canTriage&&current.status!=="resolved"&&<div className="space-y-3 rounded-xl bg-ink-50 p-4"><h3 className="text-sm font-semibold">Reevaluar triaje</h3><div className="grid gap-3 md:grid-cols-3"><label><span className={label}>Escala</span><input className={field} value={retriage.triage_system} onChange={e=>setRetriage({...retriage,triage_system:e.target.value})}/></label><label><span className={label}>Prioridad</span><select className={field} value={retriage.acuity} onChange={e=>setRetriage({...retriage,acuity:e.target.value})}>{[1,2,3,4,5].map(n=><option key={n}>{n}</option>)}</select></label><label><span className={label}>Notas</span><input className={field} value={retriage.triage_notes} onChange={e=>setRetriage({...retriage,triage_notes:e.target.value})}/></label></div><button onClick={()=>reassess.mutate()} disabled={reassess.isPending} className="rounded-lg border border-ink-300 px-3 py-2 text-sm">Guardar reevaluación</button></div>}
      {canTriage&&current.status==="waiting"&&<div className="flex flex-wrap items-center gap-2">{role!=="doctor"&&<input className={field+" max-w-48"} type="number" min="1" value={assignedDoctorId} onChange={e=>setAssignedDoctorId(e.target.value)} placeholder="ID del médico tratante"/>}<button onClick={()=>start.mutate()} disabled={start.isPending||(role!=="doctor"&&!assignedDoctorId)} className="rounded-lg bg-brand-600 px-3 py-2 text-sm font-semibold text-white"><Stethoscope className="mr-2 inline h-4 w-4"/>Iniciar atención</button></div>}
      {canTriage&&["in_treatment","observation"].includes(current.status)&&<div className="space-y-2"><h3 className="font-semibold text-sm">Registrar evolución / observación / entrega</h3><div className="flex flex-wrap gap-2"><select className={field+" max-w-48"} value={event.event_type} onChange={e=>setEvent({...event,event_type:e.target.value})}><option value="treatment">Tratamiento</option><option value="observation">Observación</option><option value="handoff">Entrega / traslado</option></select><input className={field+" min-w-0 flex-1"} value={event.description} onChange={e=>setEvent({...event,description:e.target.value})} placeholder="Descripción clínica"/><button onClick={()=>addEvent.mutate()} disabled={addEvent.isPending||event.description.trim().length<2} className="rounded-lg border border-ink-300 px-3 py-2 text-sm">Añadir</button></div></div>}
      {canClose&&current.status!=="resolved"&&<div className="space-y-2 rounded-xl border border-ink-200 p-4"><h3 className="font-semibold text-sm">Resolución / destino</h3><div className="grid gap-3 md:grid-cols-2"><select className={field} value={disposition.disposition} onChange={e=>setDisposition({...disposition,disposition:e.target.value})}><option value="home">Alta a domicilio</option><option value="admitted">Ingreso hospitalario (crear ingreso primero)</option><option value="surgery">Cirugía (crear caso quirúrgico primero)</option><option value="transferred">Traslado a otro centro</option><option value="left_without_being_seen">Se retiró sin ser atendido</option></select><input className={field} value={disposition.disposition_notes} onChange={e=>setDisposition({...disposition,disposition_notes:e.target.value})} placeholder="Resumen y motivo del destino"/></div><button onClick={()=>close.mutate()} disabled={close.isPending||disposition.disposition_notes.trim().length<3} className="rounded-lg bg-ink-900 px-3 py-2 text-sm font-semibold text-white">Cerrar episodio</button></div>}
      <div><h3 className="mb-2 font-semibold text-sm">Cronología</h3><ol className="space-y-2">{current.events.map(e=><li key={e.id} className="border-l-2 border-brand-300 pl-3"><div className="text-xs text-ink-400">{e.event_type} · {new Date(e.occurred_at).toLocaleString()}</div><p className="text-sm">{e.description}</p></li>)}</ol></div>
      {current.status==="resolved"&&<p className="rounded-lg bg-ink-50 p-3 text-sm">Destino: {current.disposition}. Episodio cerrado.</p>}
    </section>}
    <p className="flex items-start gap-2 text-xs text-ink-500"><AlertCircle className="h-4 w-4 shrink-0"/>Clinix no calcula diagnósticos ni sustituye el protocolo local de triaje, los signos vitales ni el criterio del personal sanitario.</p>
  </div>;
}
