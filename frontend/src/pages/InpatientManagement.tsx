import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BedDouble, Building2, LogIn, LogOut, MoveRight, Plus, Stethoscope } from "lucide-react";
import api from "../services/api";
import { useAuthStore } from "../store/authStore";
import { useI18n } from "../i18n";
import { Spinner } from "../components/ui/Spinner";

type Unit = { id:number; name:string; unit_type:string; description:string|null };
type Bed = { id:number; unit_id:number; unit_name:string; bed_label:string; bed_type:string; status:string; occupied:boolean; notes:string|null };
type Note = { id:number; note_type:string; shift:string|null; note:string; observations:string|null; pain_score:number|null; recorded_at:string; recorded_by_id:number|null };
type Transfer = { id:number; from_bed_id:number; to_bed_id:number; reason:string; transferred_at:string };
type Admission = { id:number; encounter_id:number; patient_id:number; attending_doctor_id:number; current_bed_id:number; unit_id:number|null; unit_name:string|null; bed_label:string|null; admission_reason:string; priority:string; status:string; admitted_at:string; discharge_summary:string|null; discharge_condition:string|null; discharge_instructions:string|null; discharged_at:string|null; nursing_notes:Note[]; transfers:Transfer[] };
type Encounter = { id:number; patient_id:number; encounter_type:string; status:string };
const input = "w-full rounded-xl border border-ink-200 bg-white px-3 py-2.5 text-sm";
const label = "mb-1 block text-xs font-semibold text-ink-600";
const panel = "rounded-2xl border border-ink-200 bg-white p-5 shadow-sm space-y-4";

export default function InpatientManagement() {
  const { t } = useI18n();
  const role = useAuthStore(s => s.user?.role);
  const isAdmin = role === "admin";
  const canAdmit = ["admin","doctor","nurse"].includes(role || "");
  const canNurse = canAdmit;
  const canDischarge = ["admin","doctor"].includes(role || "");
  const qc = useQueryClient();
  const [selected,setSelected] = useState<number|null>(null);
  const [error,setError] = useState("");
  const [unitForm,setUnitForm] = useState({name:"",unit_type:"general",description:""});
  const [bedForm,setBedForm] = useState({unit_id:"",bed_label:"",bed_type:"standard"});
  const [admissionForm,setAdmissionForm] = useState({encounter_id:"",bed_id:"",admission_reason:"",priority:"routine"});
  const [noteForm,setNoteForm] = useState({note_type:"progress",shift:"day",note:"",observations:"",pain_score:""});
  const [transferForm,setTransferForm] = useState({to_bed_id:"",reason:""});
  const [dischargeForm,setDischargeForm] = useState({discharge_summary:"",discharge_condition:"stable",discharge_instructions:""});
  const units = useQuery({queryKey:["inpatient-units"],queryFn:()=>api.get<Unit[]>("/inpatient/units").then(r=>r.data)});
  const beds = useQuery({queryKey:["inpatient-beds"],queryFn:()=>api.get<Bed[]>("/inpatient/beds").then(r=>r.data)});
  const admissions = useQuery({queryKey:["inpatient-admissions"],queryFn:()=>api.get<Admission[]>("/inpatient/admissions",{params:{limit:100}}).then(r=>r.data)});
  const encounters = useQuery({queryKey:["inpatient-encounters"],queryFn:()=>api.get<Encounter[]>("/encounters",{params:{limit:100}}).then(r=>r.data)});
  const refresh = () => {
    qc.invalidateQueries({queryKey:["inpatient-units"]});
    qc.invalidateQueries({queryKey:["inpatient-beds"]});
    qc.invalidateQueries({queryKey:["inpatient-admissions"]});
    qc.invalidateQueries({queryKey:["inpatient-encounters"]});
  };
  const handleError = (e:any) => setError(String(e?.response?.data?.detail || t("inpatient.error")));
  const createUnit = useMutation({mutationFn:()=>api.post("/inpatient/units",unitForm),onSuccess:()=>{refresh();setUnitForm({name:"",unit_type:"general",description:""});setError("");},onError:handleError});
  const createBed = useMutation({mutationFn:()=>api.post("/inpatient/units/"+bedForm.unit_id+"/beds",{bed_label:bedForm.bed_label,bed_type:bedForm.bed_type}),onSuccess:()=>{refresh();setBedForm({...bedForm,bed_label:""});setError("");},onError:handleError});
  const createAdmission = useMutation({mutationFn:()=>api.post<Admission>("/inpatient/admissions",{...admissionForm,encounter_id:Number(admissionForm.encounter_id),bed_id:Number(admissionForm.bed_id)}).then(r=>r.data),onSuccess:r=>{refresh();setSelected(r.id);setAdmissionForm({encounter_id:"",bed_id:"",admission_reason:"",priority:"routine"});setError("");},onError:handleError});
  const note = useMutation({mutationFn:()=>api.post("/inpatient/admissions/"+selected+"/nursing-notes",{...noteForm,pain_score:noteForm.pain_score===""?null:Number(noteForm.pain_score)}),onSuccess:()=>{refresh();setNoteForm({...noteForm,note:"",observations:"",pain_score:""});setError("");},onError:handleError});
  const transfer = useMutation({mutationFn:()=>api.post("/inpatient/admissions/"+selected+"/transfers",{...transferForm,to_bed_id:Number(transferForm.to_bed_id)}),onSuccess:()=>{refresh();setTransferForm({to_bed_id:"",reason:""});setError("");},onError:handleError});
  const discharge = useMutation({mutationFn:()=>api.post("/inpatient/admissions/"+selected+"/discharge",dischargeForm),onSuccess:()=>{refresh();setSelected(null);setDischargeForm({discharge_summary:"",discharge_condition:"stable",discharge_instructions:""});setError("");},onError:handleError});
  const changeBedStatus = useMutation({mutationFn:({id,status}:{id:number;status:string})=>api.patch("/inpatient/beds/"+id+"/status",{status}),onSuccess:refresh,onError:handleError});
  const allAdmissions = admissions.data||[];
  const activeAdmissions = allAdmissions.filter(x=>x.status==="admitted");
  const current = allAdmissions.find(x=>x.id===selected);
  const freeBeds = (beds.data||[]).filter(x=>x.status==="available"&&!x.occupied);
  const openEncounters = (encounters.data||[]).filter(x=>["inpatient","emergency"].includes(x.encounter_type)&&["draft","in_progress"].includes(x.status));
  const unitTypeLabels:Record<string,string> = {general:t("inpatient.general"),icu:t("inpatient.icu"),step_down:t("inpatient.step_down"),pediatric:t("inpatient.pediatric"),maternity:t("inpatient.maternity"),emergency:t("inpatient.emergency"),other:t("inpatient.other")};

  return <div className="page-shell max-w-7xl space-y-6 animate-fade-in">
    <header><div className="flex items-center gap-3"><div className="rounded-xl bg-brand-50 p-3 text-brand-700"><BedDouble className="h-6 w-6"/></div><div><h1 className="text-2xl font-display font-bold text-ink-900">{t("inpatient.title")}</h1><p className="mt-1 text-sm text-ink-500">{t("inpatient.subtitle")}</p></div></div></header>
    {error&&<p role="alert" className="rounded-lg bg-rose-50 p-3 text-sm text-rose-700">{error}</p>}
    <section className="grid gap-3 sm:grid-cols-3">
      <div className={panel}><p className="text-xs text-ink-500">{t("inpatient.active_admissions")}</p><p className="text-2xl font-bold">{activeAdmissions.length??"—"}</p></div>
      <div className={panel}><p className="text-xs text-ink-500">{t("inpatient.total_beds")}</p><p className="text-2xl font-bold">{beds.data?.length??"—"}</p></div>
      <div className={panel}><p className="text-xs text-ink-500">{t("inpatient.available_beds")}</p><p className="text-2xl font-bold">{freeBeds.length}</p></div>
    </section>
    {isAdmin&&<section className="grid gap-4 lg:grid-cols-2">
      <div className={panel}><h2 className="flex items-center gap-2 font-bold"><Building2 className="h-4 w-4"/>{t("inpatient.create_unit")}</h2><form className="space-y-3" onSubmit={e=>{e.preventDefault();createUnit.mutate();}}>
        <label><span className={label}>{t("inpatient.unit_name")}</span><input required minLength={2} className={input} value={unitForm.name} onChange={e=>setUnitForm({...unitForm,name:e.target.value})}/></label>
        <label><span className={label}>{t("inpatient.unit_type")}</span><select className={input} value={unitForm.unit_type} onChange={e=>setUnitForm({...unitForm,unit_type:e.target.value})}>{Object.entries(unitTypeLabels).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
        <label><span className={label}>{t("inpatient.description")}</span><input className={input} value={unitForm.description} onChange={e=>setUnitForm({...unitForm,description:e.target.value})}/></label>
        <button disabled={createUnit.isPending} className="rounded-xl bg-brand-600 px-4 py-2 text-sm font-semibold text-white">{t("inpatient.save_unit")}</button>
      </form></div>
      <div className={panel}><h2 className="flex items-center gap-2 font-bold"><Plus className="h-4 w-4"/>{t("inpatient.add_bed")}</h2><form className="space-y-3" onSubmit={e=>{e.preventDefault();createBed.mutate();}}>
        <label><span className={label}>{t("inpatient.unit")}</span><select required className={input} value={bedForm.unit_id} onChange={e=>setBedForm({...bedForm,unit_id:e.target.value})}><option value="">{t("inpatient.select_unit")}</option>{(units.data||[]).map(x=><option key={x.id} value={x.id}>{x.name}</option>)}</select></label>
        <label><span className={label}>{t("inpatient.bed_label")}</span><input required className={input} value={bedForm.bed_label} onChange={e=>setBedForm({...bedForm,bed_label:e.target.value})}/></label>
        <label><span className={label}>{t("inpatient.bed_type")}</span><select className={input} value={bedForm.bed_type} onChange={e=>setBedForm({...bedForm,bed_type:e.target.value})}><option value="standard">{t("inpatient.standard")}</option><option value="isolation">{t("inpatient.isolation")}</option><option value="icu">ICU</option><option value="pediatric">{t("inpatient.pediatric")}</option><option value="maternity">{t("inpatient.maternity")}</option><option value="other">{t("inpatient.other")}</option></select></label>
        <button disabled={createBed.isPending||!bedForm.unit_id} className="rounded-xl bg-brand-600 px-4 py-2 text-sm font-semibold text-white">{t("inpatient.save_bed")}</button>
      </form></div>
    </section>}
    <section className={panel}><h2 className="flex items-center gap-2 font-bold"><BedDouble className="h-4 w-4"/>{t("inpatient.bed_board")}</h2>{beds.isLoading?<Spinner/>:!beds.data?.length?<p className="text-sm text-ink-500">{t("inpatient.no_beds")}</p>:<div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">{beds.data.map(b=><article key={b.id} className="rounded-xl border border-ink-200 p-3"><div className="flex items-center justify-between gap-2"><strong>{b.unit_name} · {b.bed_label}</strong><span className={"rounded-full px-2 py-1 text-xs "+(b.occupied?"bg-amber-100 text-amber-800":b.status==="available"?"bg-emerald-100 text-emerald-800":"bg-ink-100 text-ink-600")}>{b.occupied?t("inpatient.occupied"):t(("inpatient."+b.status) as any)}</span></div><p className="mt-1 text-xs text-ink-500">{b.bed_type}</p>{isAdmin&&!b.occupied&&<select aria-label={t("inpatient.bed_status")} className={input+" mt-2"} value={b.status} onChange={e=>changeBedStatus.mutate({id:b.id,status:e.target.value})}><option value="available">{t("inpatient.available")}</option><option value="maintenance">{t("inpatient.maintenance")}</option><option value="blocked">{t("inpatient.blocked")}</option></select>}</article>)}</div>}</section>
    {canAdmit&&<section className={panel}><h2 className="flex items-center gap-2 font-bold"><LogIn className="h-4 w-4"/>{t("inpatient.new_admission")}</h2><form className="grid gap-3 md:grid-cols-2" onSubmit={e=>{e.preventDefault();createAdmission.mutate();}}>
      <label><span className={label}>{t("inpatient.encounter")}</span><select required className={input} value={admissionForm.encounter_id} onChange={e=>setAdmissionForm({...admissionForm,encounter_id:e.target.value})}><option value="">{t("inpatient.select_encounter")}</option>{openEncounters.map(x=><option key={x.id} value={x.id}>#{x.id} · {t("inpatient.patient")} #{x.patient_id} · {x.encounter_type}</option>)}</select></label>
      <label><span className={label}>{t("inpatient.available_bed")}</span><select required className={input} value={admissionForm.bed_id} onChange={e=>setAdmissionForm({...admissionForm,bed_id:e.target.value})}><option value="">{t("inpatient.select_bed")}</option>{freeBeds.map(x=><option key={x.id} value={x.id}>{x.unit_name} · {x.bed_label}</option>)}</select></label>
      <label><span className={label}>{t("inpatient.priority")}</span><select className={input} value={admissionForm.priority} onChange={e=>setAdmissionForm({...admissionForm,priority:e.target.value})}><option value="routine">{t("inpatient.routine")}</option><option value="urgent">{t("inpatient.urgent")}</option><option value="stat">{t("inpatient.stat")}</option></select></label>
      <label className="md:col-span-2"><span className={label}>{t("inpatient.admission_reason")}</span><textarea required minLength={3} className={input} rows={2} value={admissionForm.admission_reason} onChange={e=>setAdmissionForm({...admissionForm,admission_reason:e.target.value})}/></label>
      <div><button disabled={createAdmission.isPending||freeBeds.length===0} className="rounded-xl bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white">{t("inpatient.admit")}</button></div>
    </form></section>}
    <section className={panel}><h2 className="font-bold">{t("inpatient.admissions_history")}</h2>{admissions.isLoading?<Spinner/>:!allAdmissions.length?<p className="text-sm text-ink-500">{t("inpatient.no_admissions")}</p>:<div className="space-y-2">{allAdmissions.map(a=><button key={a.id} onClick={()=>setSelected(a.id)} className={"w-full rounded-xl border p-3 text-left "+(selected===a.id?"border-brand-500 bg-brand-50":"border-ink-200 hover:bg-ink-50")}><div className="flex flex-wrap items-center justify-between gap-2"><strong>{t("inpatient.patient")} #{a.patient_id} · {a.unit_name} / {a.bed_label}</strong><span className={"text-xs rounded-full px-2 py-1 "+(a.status==="admitted"?"bg-emerald-100 text-emerald-800":"bg-ink-100 text-ink-600")}>{a.status==="admitted"?a.priority:t("inpatient.discharged")}</span></div><p className="mt-1 text-xs text-ink-500">{t("inpatient.admission")} #{a.id} · {new Date(a.admitted_at).toLocaleString()} · {a.admission_reason}</p></button>)}</div>}</section>
    {current&&<section className={panel}><div className="flex flex-wrap items-center justify-between gap-2"><h2 className="flex items-center gap-2 font-bold"><Stethoscope className="h-4 w-4"/>{t("inpatient.stay_detail")} #{current.id}</h2><span className="text-sm">{current.unit_name} · {current.bed_label}</span></div>
      <p className="text-sm text-ink-600">{t("inpatient.patient")} #{current.patient_id} · {t("inpatient.encounter")} #{current.encounter_id} · {current.admission_reason}</p>
      {current.status==="discharged"&&<div className="rounded-xl border border-ink-200 bg-ink-50 p-4 space-y-2"><h3 className="font-semibold">{t("inpatient.discharge")} · {current.discharged_at?new Date(current.discharged_at).toLocaleString():""}</h3><p className="text-sm"><strong>{t("inpatient.discharge_summary")}:</strong> {current.discharge_summary}</p><p className="text-sm"><strong>{t("inpatient.discharge_condition")}:</strong> {current.discharge_condition}</p><p className="text-sm"><strong>{t("inpatient.discharge_instructions")}:</strong> {current.discharge_instructions}</p></div>}
      {canNurse&&current.status==="admitted"&&<div className="grid gap-4 lg:grid-cols-2 border-t pt-4">
        <div className="space-y-3"><h3 className="font-semibold">{t("inpatient.nursing_note")}</h3><form className="space-y-2" onSubmit={e=>{e.preventDefault();note.mutate();}}>
          <select className={input} value={noteForm.note_type} onChange={e=>setNoteForm({...noteForm,note_type:e.target.value})}><option value="admission">{t("inpatient.note_admission")}</option><option value="progress">{t("inpatient.note_progress")}</option><option value="medication">{t("inpatient.note_medication")}</option><option value="handover">{t("inpatient.note_handover")}</option><option value="incident">{t("inpatient.note_incident")}</option><option value="other">{t("inpatient.other")}</option></select>
          <select className={input} value={noteForm.shift} onChange={e=>setNoteForm({...noteForm,shift:e.target.value})}><option value="day">{t("inpatient.day_shift")}</option><option value="evening">{t("inpatient.evening_shift")}</option><option value="night">{t("inpatient.night_shift")}</option></select>
          <textarea required minLength={2} className={input} placeholder={t("inpatient.note_text")} value={noteForm.note} onChange={e=>setNoteForm({...noteForm,note:e.target.value})}/>
          <textarea className={input} placeholder={t("inpatient.observations")} value={noteForm.observations} onChange={e=>setNoteForm({...noteForm,observations:e.target.value})}/>
          <input type="number" min="0" max="10" className={input} placeholder={t("inpatient.pain_score")} value={noteForm.pain_score} onChange={e=>setNoteForm({...noteForm,pain_score:e.target.value})}/>
          <button className="rounded-lg bg-brand-600 px-3 py-2 text-sm text-white">{t("inpatient.save_note")}</button>
        </form></div>
        <div className="space-y-3"><h3 className="font-semibold">{t("inpatient.transfer_bed")}</h3><form className="space-y-2" onSubmit={e=>{e.preventDefault();transfer.mutate();}}>
          <select required className={input} value={transferForm.to_bed_id} onChange={e=>setTransferForm({...transferForm,to_bed_id:e.target.value})}><option value="">{t("inpatient.select_bed")}</option>{freeBeds.filter(b=>b.id!==current.current_bed_id).map(b=><option key={b.id} value={b.id}>{b.unit_name} · {b.bed_label}</option>)}</select>
          <textarea required minLength={3} className={input} placeholder={t("inpatient.transfer_reason")} value={transferForm.reason} onChange={e=>setTransferForm({...transferForm,reason:e.target.value})}/>
          <button disabled={!transferForm.to_bed_id} className="rounded-lg border px-3 py-2 text-sm"><MoveRight className="mr-1 inline h-4 w-4"/>{t("inpatient.transfer")}</button>
        </form></div>
      </div>}
      <div className="grid gap-4 lg:grid-cols-2 border-t pt-4">
        <div><h3 className="mb-2 font-semibold">{t("inpatient.nursing_timeline")}</h3>{current.nursing_notes.length===0?<p className="text-sm text-ink-500">{t("inpatient.no_notes")}</p>:<ol className="space-y-2">{current.nursing_notes.map(n=><li key={n.id} className="rounded-lg bg-ink-50 p-3"><p className="text-xs text-ink-500">{n.note_type} · {new Date(n.recorded_at).toLocaleString()} · {n.shift||""}</p><p className="mt-1 text-sm">{n.note}</p>{n.observations&&<p className="mt-1 text-xs text-ink-600">{n.observations}</p>}{n.pain_score!==null&&<p className="text-xs">{t("inpatient.pain_score")}: {n.pain_score}/10</p>}</li>)}</ol>}</div>
        <div><h3 className="mb-2 font-semibold">{t("inpatient.transfer_history")}</h3>{current.transfers.length===0?<p className="text-sm text-ink-500">{t("inpatient.no_transfers")}</p>:<ol className="space-y-2">{current.transfers.map(x=><li key={x.id} className="rounded-lg bg-ink-50 p-3 text-sm"><p className="text-xs text-ink-500">{new Date(x.transferred_at).toLocaleString()}</p><p>{t("inpatient.bed")} #{x.from_bed_id} → #{x.to_bed_id}</p><p className="text-xs">{x.reason}</p></li>)}</ol>}</div>
      </div>
      {canDischarge&&current.status==="admitted"&&<div className="border-t pt-4 space-y-3"><h3 className="flex items-center gap-2 font-semibold"><LogOut className="h-4 w-4"/>{t("inpatient.discharge")}</h3><form className="space-y-2" onSubmit={e=>{e.preventDefault();if(window.confirm(t("inpatient.confirm_discharge")))discharge.mutate();}}>
        <textarea required minLength={10} className={input} placeholder={t("inpatient.discharge_summary")} value={dischargeForm.discharge_summary} onChange={e=>setDischargeForm({...dischargeForm,discharge_summary:e.target.value})}/>
        <select className={input} value={dischargeForm.discharge_condition} onChange={e=>setDischargeForm({...dischargeForm,discharge_condition:e.target.value})}><option value="stable">{t("inpatient.stable")}</option><option value="improved">{t("inpatient.improved")}</option><option value="transferred">{t("inpatient.transferred")}</option><option value="other">{t("inpatient.other")}</option></select>
        <textarea required minLength={5} className={input} placeholder={t("inpatient.discharge_instructions")} value={dischargeForm.discharge_instructions} onChange={e=>setDischargeForm({...dischargeForm,discharge_instructions:e.target.value})}/>
        <button disabled={discharge.isPending} className="rounded-xl bg-rose-600 px-4 py-2 text-sm font-semibold text-white">{t("inpatient.confirm_discharge_button")}</button>
      </form></div>}
    </section>}
  </div>;
}
