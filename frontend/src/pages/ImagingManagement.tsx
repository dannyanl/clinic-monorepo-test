import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, CalendarClock, ImagePlus, ScanLine } from "lucide-react";
import api from "../services/api";
import { Spinner } from "../components/ui/Spinner";
import { useI18n } from "../i18n";
import { useAuthStore } from "../store/authStore";

type Modality={id:number;code:string;name:string;description:string|null};
type Report={id:number;findings:string;impression:string;recommendations:string|null;status:string;signed_at:string|null;amendment_reason:string|null};
type Study={id:number;encounter_id:number;patient_id:number;study_name:string;body_site:string;laterality:string|null;priority:string;status:string;scheduled_at:string|null;room:string|null;performed_at:string|null;modality:Modality;reports:Report[];attachments:{id:number;filename:string;size_bytes:number}[]};
const field="w-full rounded-xl border border-ink-200 bg-white px-3 py-2.5 text-sm";
const panel="rounded-2xl border border-ink-200 bg-white p-5 shadow-sm space-y-4";
const label="mb-1 block text-xs font-semibold text-ink-600";

export default function ImagingManagement(){
 const {t}=useI18n(); const role=useAuthStore(s=>s.user?.role); const canRequest=["admin","doctor"].includes(role||""); const canOperate=["admin","doctor","nurse"].includes(role||"");
 const canManage=role==="admin"; const canSchedule=["admin","receptionist","nurse"].includes(role||""); const canReport=["admin","doctor"].includes(role||"");
 const qc=useQueryClient(); const [error,setError]=useState("");
 const [modality,setModality]=useState({code:"",name:"",description:""});
 const [study,setStudy]=useState({encounter_id:"",modality_id:"",study_name:"",body_site:"",laterality:"not_applicable",priority:"routine",instructions:"",estimated_duration_minutes:"30"});
 const [schedules,setSchedules]=useState<Record<number,{scheduled_at:string;room:string}>>({});
 const [reports,setReports]=useState<Record<number,{findings:string;impression:string;recommendations:string}>>({});
 const modalities=useQuery({queryKey:["imaging-modalities"],queryFn:()=>api.get<Modality[]>("/imaging/modalities").then(r=>r.data)});
 const studies=useQuery({queryKey:["imaging-studies"],queryFn:()=>api.get<Study[]>("/imaging").then(r=>r.data)});
 const encounters=useQuery({queryKey:["imaging-encounters"],queryFn:()=>api.get<any[]>("/encounters",{params:{limit:100}}).then(r=>r.data),enabled:canRequest});
 const refresh=()=>{qc.invalidateQueries({queryKey:["imaging-modalities"]});qc.invalidateQueries({queryKey:["imaging-studies"]});};
 const fail=(e:any)=>setError(String(e?.response?.data?.detail||t("imaging.error")));
 const addModality=useMutation({mutationFn:()=>api.post("/imaging/modalities",modality),onSuccess:()=>{refresh();setModality({code:"",name:"",description:""});setError("");},onError:fail});
 const addStudy=useMutation({mutationFn:()=>api.post("/imaging",{...study,encounter_id:Number(study.encounter_id),modality_id:Number(study.modality_id),estimated_duration_minutes:Number(study.estimated_duration_minutes)}),onSuccess:()=>{refresh();setStudy({...study,encounter_id:"",modality_id:"",study_name:"",body_site:""});setError("");},onError:fail});
 const schedule=useMutation({mutationFn:({id,data}:{id:number;data:any})=>api.post("/imaging/"+id+"/schedule",data),onSuccess:()=>{refresh();setError("");},onError:fail});
 const perform=useMutation({mutationFn:(id:number)=>api.post("/imaging/"+id+"/perform",{}),onSuccess:()=>{refresh();setError("");},onError:fail});
 const draftReport=useMutation({mutationFn:({id,data}:{id:number;data:any})=>api.post("/imaging/"+id+"/reports",data),onSuccess:()=>{refresh();setReports({});setError("");},onError:fail});
 const finalize=useMutation({mutationFn:({studyId,reportId}:{studyId:number;reportId:number})=>api.post("/imaging/"+studyId+"/reports/"+reportId+"/finalize",{}),onSuccess:()=>{refresh();setError("");},onError:fail});
 const upload=useMutation({mutationFn:({id,file}:{id:number;file:File})=>{const body=new FormData();body.append("file",file);return api.post("/imaging/"+id+"/attachments",body);},onSuccess:()=>{refresh();setError("");},onError:fail});
 const download=async(id:number,name:string)=>{try{const r=await api.get("/imaging/attachments/"+id+"/download",{responseType:"blob"});const url=URL.createObjectURL(r.data);const a=document.createElement("a");a.href=url;a.download=name;a.click();URL.revokeObjectURL(url);}catch(e:any){fail(e);}};
 const rows=studies.data||[]; const active=(encounters.data||[]).filter((x:any)=>["draft","in_progress"].includes(x.status));
 const busy=modalities.isLoading||studies.isLoading||encounters.isLoading;
 if(busy)return <div className="flex min-h-[40vh] items-center justify-center"><Spinner/></div>;
 return <div className="page-shell max-w-7xl space-y-6 animate-fade-in">
  <header className="flex items-center gap-3"><div className="rounded-xl bg-brand-50 p-3 text-brand-700"><ScanLine className="h-6 w-6"/></div><div><h1 className="text-2xl font-bold text-ink-900">{t("imaging.title")}</h1><p className="text-sm text-ink-500">{t("imaging.subtitle")}</p></div></header>
  {error&&<div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}
  {canManage&&<section className={panel}><h2 className="font-semibold">{t("imaging.modalities")}</h2><div className="grid gap-3 md:grid-cols-3">
   <label><span className={label}>{t("imaging.code")}</span><input className={field} value={modality.code} onChange={e=>setModality({...modality,code:e.target.value})}/></label>
   <label><span className={label}>{t("imaging.modality_name")}</span><input className={field} value={modality.name} onChange={e=>setModality({...modality,name:e.target.value})}/></label>
   <label><span className={label}>{t("imaging.description")}</span><input className={field} value={modality.description} onChange={e=>setModality({...modality,description:e.target.value})}/></label>
  </div><button className="btn-primary" disabled={addModality.isPending||!modality.code.trim()||!modality.name.trim()} onClick={()=>addModality.mutate()}>{t("imaging.add_modality")}</button></section>}
  {canRequest&&<section className={panel}><h2 className="font-semibold">{t("imaging.request_study")}</h2><div className="grid gap-3 md:grid-cols-3">
   <label><span className={label}>{t("imaging.encounter")}</span><select className={field} value={study.encounter_id} onChange={e=>setStudy({...study,encounter_id:e.target.value})}><option value="">{t("imaging.select_encounter")}</option>{active.map((x:any)=><option key={x.id} value={x.id}>#{x.id} · {x.patient_name||("Patient "+x.patient_id)}</option>)}</select></label>
   <label><span className={label}>{t("imaging.modality")}</span><select className={field} value={study.modality_id} onChange={e=>setStudy({...study,modality_id:e.target.value})}><option value="">{t("imaging.select_modality")}</option>{(modalities.data||[]).map(x=><option key={x.id} value={x.id}>{x.name}</option>)}</select></label>
   <label><span className={label}>{t("imaging.study_name")}</span><input className={field} value={study.study_name} onChange={e=>setStudy({...study,study_name:e.target.value})}/></label>
   <label><span className={label}>{t("imaging.body_site")}</span><input className={field} value={study.body_site} onChange={e=>setStudy({...study,body_site:e.target.value})}/></label>
   <label><span className={label}>{t("imaging.laterality")}</span><select className={field} value={study.laterality} onChange={e=>setStudy({...study,laterality:e.target.value})}><option value="not_applicable">{t("imaging.na")}</option><option value="left">{t("imaging.left")}</option><option value="right">{t("imaging.right")}</option><option value="bilateral">{t("imaging.bilateral")}</option></select></label>
   <label><span className={label}>{t("imaging.priority")}</span><select className={field} value={study.priority} onChange={e=>setStudy({...study,priority:e.target.value})}><option value="routine">{t("imaging.routine")}</option><option value="urgent">{t("imaging.urgent")}</option><option value="stat">{t("imaging.stat")}</option></select></label>
  </div><button className="btn-primary" disabled={addStudy.isPending||!study.encounter_id||!study.modality_id||!study.study_name.trim()||!study.body_site.trim()} onClick={()=>addStudy.mutate()}>{t("imaging.create_request")}</button></section>}
  <section className="space-y-3"><div className="flex items-center justify-between"><h2 className="text-lg font-semibold">{t("imaging.study_queue")}</h2><button className="btn-ghost btn-sm" onClick={refresh}><Activity className="mr-1 h-4 w-4"/>{t("imaging.refresh")}</button></div>
   {rows.length===0&&<div className={panel}>{t("imaging.empty")}</div>}
   {rows.map(x=><article key={x.id} className={panel}>
    <div className="flex flex-wrap items-start justify-between gap-3"><div><div className="font-semibold text-ink-900">{x.study_name}</div><div className="text-sm text-ink-500">{x.modality?.name} · {x.body_site} · {t("imaging.patient_id")} {x.patient_id} · {t("imaging.encounter_id")} {x.encounter_id}</div></div><span className="rounded-full bg-ink-100 px-3 py-1 text-xs font-semibold">{t(("imaging.status."+x.status) as any)}</span></div>
    <div className="text-sm text-ink-600">{t("imaging.priority")}: {x.priority} {x.scheduled_at&&"· "+new Date(x.scheduled_at).toLocaleString()} {x.room&&"· "+x.room}</div>
    {x.status==="requested"&&canSchedule&&<div className="grid gap-2 md:grid-cols-[1fr_1fr_auto]"><input aria-label={t("imaging.schedule_at")} className={field} type="datetime-local" value={schedules[x.id]?.scheduled_at||""} onChange={e=>setSchedules({...schedules,[x.id]:{scheduled_at:e.target.value,room:schedules[x.id]?.room||""}})}/><input aria-label={t("imaging.room")} className={field} placeholder={t("imaging.room")} value={schedules[x.id]?.room||""} onChange={e=>setSchedules({...schedules,[x.id]:{scheduled_at:schedules[x.id]?.scheduled_at||"",room:e.target.value}})}/><button className="btn-secondary" disabled={!schedules[x.id]?.scheduled_at||!schedules[x.id]?.room} onClick={()=>schedule.mutate({id:x.id,data:{scheduled_at:new Date(schedules[x.id].scheduled_at).toISOString(),room:schedules[x.id].room}})}><CalendarClock className="mr-1 h-4 w-4"/>{t("imaging.schedule")}</button></div>}
    {["requested","scheduled","in_progress"].includes(x.status)&&canOperate&&<button className="btn-secondary" onClick={()=>perform.mutate(x.id)}><Activity className="mr-1 h-4 w-4"/>{t("imaging.mark_performed")}</button>}
    {canOperate&&<label className="block"><span className={label}>{t("imaging.attach_files")}</span><input type="file" accept="application/pdf,image/jpeg,image/png,image/webp" onChange={e=>{const file=e.target.files?.[0];if(file)upload.mutate({id:x.id,file});e.currentTarget.value="";}}/></label>}
    {x.attachments.map(a=><button key={a.id} className="text-sm text-brand-700 underline" onClick={()=>download(a.id,a.filename)}><ImagePlus className="mr-1 inline h-4 w-4"/>{a.filename}</button>)}
    {canReport&&x.status==="performed"&&<div className="space-y-2 border-t border-ink-100 pt-3"><h3 className="font-semibold">{t("imaging.new_report")}</h3><textarea className={field} placeholder={t("imaging.findings")} value={reports[x.id]?.findings||""} onChange={e=>setReports({...reports,[x.id]:{findings:e.target.value,impression:reports[x.id]?.impression||"",recommendations:reports[x.id]?.recommendations||""}})}/><textarea className={field} placeholder={t("imaging.impression")} value={reports[x.id]?.impression||""} onChange={e=>setReports({...reports,[x.id]:{findings:reports[x.id]?.findings||"",impression:e.target.value,recommendations:reports[x.id]?.recommendations||""}})}/><textarea className={field} placeholder={t("imaging.recommendations")} value={reports[x.id]?.recommendations||""} onChange={e=>setReports({...reports,[x.id]:{findings:reports[x.id]?.findings||"",impression:reports[x.id]?.impression||"",recommendations:e.target.value}})}/><button className="btn-primary" disabled={!reports[x.id]?.findings?.trim()||!reports[x.id]?.impression?.trim()} onClick={()=>draftReport.mutate({id:x.id,data:reports[x.id]})}>{t("imaging.save_draft")}</button></div>}
    {x.reports.map(r=><div key={r.id} className="rounded-xl bg-ink-50 p-3 text-sm space-y-1"><div className="font-semibold">{t("imaging.report")} #{r.id} · {t(("imaging.report_status."+r.status) as any)}</div><p><strong>{t("imaging.findings")}:</strong> {r.findings}</p><p><strong>{t("imaging.impression")}:</strong> {r.impression}</p>{r.recommendations&&<p><strong>{t("imaging.recommendations")}:</strong> {r.recommendations}</p>}{r.status==="draft"&&canReport&&<button className="btn-secondary" onClick={()=>finalize.mutate({studyId:x.id,reportId:r.id})}>{t("imaging.finalize_report")}</button>}</div>)}
   </article>)}
  </section>
 </div>;
}
