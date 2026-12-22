import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, Microscope } from "lucide-react";
import api from "../services/api";
import { Spinner } from "../components/ui/Spinner";
import { useI18n } from "../i18n";
import { useAuthStore } from "../store/authStore";

type Specimen = { id:number; barcode:string; site:string; container_label:string|null; fixative:string|null; condition:string };
type Report = { id:number; microscopic_description:string; diagnosis:string; status:string; signed_at:string|null; amendment_reason:string|null };
type Case = { id:number; accession_number:string; case_type:string; status:string; priority:string; patient_id:number; encounter_id:number; specimens:Specimen[]; reports:Report[] };
const field="w-full rounded-xl border border-ink-200 bg-white px-3 py-2.5 text-sm";
const panel="rounded-2xl border border-ink-200 bg-white p-5 shadow-sm space-y-3";

export default function PathologyManagement(){
 const {t}=useI18n(); const role=useAuthStore(s=>s.user?.role); const canWrite=["admin","doctor","nurse"].includes(role||""); const canReport=["admin","doctor"].includes(role||"");
 const qc=useQueryClient(); const [error,setError]=useState(""); const [form,setForm]=useState({encounter_id:"",accession_number:"",case_type:"biopsy",priority:"routine",site:"",barcode:"",fixative:"Formalin",clinical_history:""});
 const cases=useQuery({queryKey:["pathology-cases"],queryFn:()=>api.get<Case[]>("/pathology").then(r=>r.data)});
 const encounters=useQuery({queryKey:["pathology-encounters"],queryFn:()=>api.get<any[]>("/encounters",{params:{limit:100}}).then(r=>r.data),enabled:canWrite});
 const refresh=()=>qc.invalidateQueries({queryKey:["pathology-cases"]});
 const fail=(e:any)=>setError(String(e?.response?.data?.detail||t("pathology.error")));
 const create=useMutation({mutationFn:()=>api.post("/pathology",{encounter_id:Number(form.encounter_id),accession_number:form.accession_number,case_type:form.case_type,priority:form.priority,clinical_history:form.clinical_history,specimens:[{barcode:form.barcode,site:form.site,fixative:form.fixative}]}),onSuccess:()=>{refresh();setError("");},onError:fail});
 const advance=useMutation({mutationFn:({id,status}:{id:number;status:string})=>api.post("/pathology/"+id+"/transition",{status}),onSuccess:refresh,onError:fail});
 const [drafts,setDrafts]=useState<Record<number,{microscopic_description:string;diagnosis:string}>>({});
 const [amendments,setAmendments]=useState<Record<number,{microscopic_description:string;diagnosis:string;amendment_reason:string}>>({});
 const report=useMutation({mutationFn:({id,data}:{id:number;data:any})=>api.post("/pathology/"+id+"/reports",data),onSuccess:refresh,onError:fail});
 const finalize=useMutation({mutationFn:({id,rid}:{id:number;rid:number})=>api.post("/pathology/"+id+"/reports/"+rid+"/finalize",{}),onSuccess:refresh,onError:fail});
 const amend=useMutation({mutationFn:({id,rid,data}:{id:number;rid:number;data:any})=>api.post("/pathology/"+id+"/reports/"+rid+"/amendments",data),onSuccess:refresh,onError:fail});
 const rows=cases.data||[]; const active=(encounters.data||[]).filter((x:any)=>["draft","in_progress"].includes(x.status));
 if(cases.isLoading)return <div className="flex min-h-[40vh] items-center justify-center"><Spinner/></div>;
 const next:Record<string,string>={received:"grossing",grossing:"processing",processing:"slides_ready",slides_ready:"diagnosis_pending"};
 return <div className="page-shell max-w-7xl space-y-6 animate-fade-in">
  <header className="flex items-center gap-3"><div className="rounded-xl bg-brand-50 p-3 text-brand-700"><Microscope className="h-6 w-6"/></div><div><h1 className="text-2xl font-bold text-ink-900">{t("pathology.title")}</h1><p className="text-sm text-ink-500">{t("pathology.subtitle")}</p></div></header>
  {error&&<div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}
  {canWrite&&<section className={panel}><h2 className="font-semibold">{t("pathology.new_case")}</h2><div className="grid gap-3 md:grid-cols-3">
   <label className="text-xs font-semibold">{t("pathology.encounter")}<select className={field} value={form.encounter_id} onChange={e=>setForm({...form,encounter_id:e.target.value})}><option value="">{t("pathology.select_encounter")}</option>{active.map((x:any)=><option key={x.id} value={x.id}>#{x.id} · {x.patient_name||("Patient "+x.patient_id)}</option>)}</select></label>
   <label className="text-xs font-semibold">{t("pathology.accession")}<input className={field} value={form.accession_number} onChange={e=>setForm({...form,accession_number:e.target.value})}/></label>
   <label className="text-xs font-semibold">{t("pathology.type")}<select className={field} value={form.case_type} onChange={e=>setForm({...form,case_type:e.target.value})}><option value="biopsy">Biopsy</option><option value="cytology">Cytology</option><option value="histology">Histology</option><option value="surgical_pathology">Surgical pathology</option><option value="other">Other</option></select></label>
   <label className="text-xs font-semibold">{t("pathology.site")}<input className={field} value={form.site} onChange={e=>setForm({...form,site:e.target.value})}/></label>
   <label className="text-xs font-semibold">{t("pathology.barcode")}<input className={field} value={form.barcode} onChange={e=>setForm({...form,barcode:e.target.value})}/></label>
   <label className="text-xs font-semibold">{t("pathology.fixative")}<input className={field} value={form.fixative} onChange={e=>setForm({...form,fixative:e.target.value})}/></label>
  </div><textarea className={field} placeholder={t("pathology.history")} value={form.clinical_history} onChange={e=>setForm({...form,clinical_history:e.target.value})}/><button className="btn-primary" disabled={create.isPending||!form.encounter_id||!form.accession_number.trim()||!form.site.trim()||!form.barcode.trim()} onClick={()=>create.mutate()}>{t("pathology.create")}</button></section>}
  <section className="space-y-3"><div className="flex items-center justify-between"><h2 className="text-lg font-semibold">{t("pathology.queue")}</h2><button className="btn-ghost btn-sm" onClick={refresh}><Activity className="mr-1 inline h-4 w-4"/>{t("common.refresh")}</button></div>
  {rows.length===0&&<div className={panel}>{t("pathology.empty")}</div>}
  {rows.map(x=><article key={x.id} className={panel}><div className="flex flex-wrap justify-between gap-2"><div><strong>{x.accession_number}</strong><p className="text-sm text-ink-500">{x.case_type} · Patient #{x.patient_id} · Encounter #{x.encounter_id}</p></div><span className="rounded-full bg-ink-100 px-3 py-1 text-xs">{t(("pathology.status."+x.status) as any)}</span></div>
   <div className="text-sm">{x.specimens.map(s=><div key={s.id}>{s.barcode} · {s.site} · {s.fixative||"—"}</div>)}</div>
   {canWrite&&next[x.status]&&<button className="btn-secondary" onClick={()=>advance.mutate({id:x.id,status:next[x.status]})}>{t("pathology.advance")}: {t(("pathology.status."+next[x.status]) as any)}</button>}
   {canReport&&x.status==="diagnosis_pending"&&<div className="space-y-2"><textarea className={field} placeholder={t("pathology.microscopy")} value={drafts[x.id]?.microscopic_description||""} onChange={e=>setDrafts({...drafts,[x.id]:{microscopic_description:e.target.value,diagnosis:drafts[x.id]?.diagnosis||""}})}/><textarea className={field} placeholder={t("pathology.diagnosis")} value={drafts[x.id]?.diagnosis||""} onChange={e=>setDrafts({...drafts,[x.id]:{microscopic_description:drafts[x.id]?.microscopic_description||"",diagnosis:e.target.value}})}/><button className="btn-primary" disabled={!drafts[x.id]?.microscopic_description.trim()||!drafts[x.id]?.diagnosis.trim()} onClick={()=>report.mutate({id:x.id,data:drafts[x.id]})}>{t("pathology.save_report")}</button></div>}
   {x.reports.map(r=><div key={r.id} className="border-t border-ink-100 pt-2 text-sm"><strong>{t("pathology.diagnosis")}:</strong> {r.diagnosis}<span className="ml-2 text-xs text-ink-500">{r.status}</span>{canReport&&r.status==="draft"&&<button className="btn-secondary ml-2" onClick={()=>finalize.mutate({id:x.id,rid:r.id})}>{t("pathology.sign")}</button>}{canReport&&r.status==="final"&&<div className="mt-2 space-y-2"><textarea className={field} placeholder={t("pathology.amendment_microscopy")} value={amendments[r.id]?.microscopic_description||""} onChange={e=>setAmendments({...amendments,[r.id]:{microscopic_description:e.target.value,diagnosis:amendments[r.id]?.diagnosis||"",amendment_reason:amendments[r.id]?.amendment_reason||""}})}/><textarea className={field} placeholder={t("pathology.amendment_diagnosis")} value={amendments[r.id]?.diagnosis||""} onChange={e=>setAmendments({...amendments,[r.id]:{microscopic_description:amendments[r.id]?.microscopic_description||"",diagnosis:e.target.value,amendment_reason:amendments[r.id]?.amendment_reason||""}})}/><input className={field} placeholder={t("pathology.amendment_reason")} value={amendments[r.id]?.amendment_reason||""} onChange={e=>setAmendments({...amendments,[r.id]:{microscopic_description:amendments[r.id]?.microscopic_description||"",diagnosis:amendments[r.id]?.diagnosis||"",amendment_reason:e.target.value}})}/><button className="btn-secondary" disabled={!amendments[r.id]?.microscopic_description.trim()||!amendments[r.id]?.diagnosis.trim()||!amendments[r.id]?.amendment_reason.trim()} onClick={()=>amend.mutate({id:x.id,rid:r.id,data:amendments[r.id]})}>{t("pathology.save_amendment")}</button></div>}</div>)}
  </article>)}</section>
 </div>;
}
