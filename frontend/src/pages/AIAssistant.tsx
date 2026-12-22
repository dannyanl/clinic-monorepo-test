import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { BrainCircuit, ShieldAlert } from "lucide-react";
import api from "../services/api";
import { useI18n } from "../i18n";
import { Spinner } from "../components/ui/Spinner";

type Status = { enabled:boolean; provider_configured:boolean; clinical_phi_allowed:boolean; model:string|null; human_review_required:boolean; persists_prompts_or_outputs:boolean };
type Draft = { draft:string; task:string; requires_human_review:boolean; saved_to_record:boolean; provider_model:string|null };
const field="w-full rounded-xl border border-ink-200 bg-white px-3 py-2.5 text-sm";

export default function AIAssistant(){
 const {t}=useI18n();
 const [task,setTask]=useState<"administrative_summary"|"clinical_summary"|"workflow_suggestions">("administrative_summary");
 const [source,setSource]=useState(""); const [instructions,setInstructions]=useState(""); const [encounterId,setEncounterId]=useState(""); const [noPhiConfirmed,setNoPhiConfirmed]=useState(false);
 const [result,setResult]=useState<Draft|null>(null); const [error,setError]=useState("");
 const status=useQuery({queryKey:["ai-assistant-status"],queryFn:()=>api.get<Status>("/ai-assistant/status").then(r=>r.data)});
 const generate=useMutation({mutationFn:()=>api.post<Draft>("/ai-assistant/draft",{task,source_text:task==="clinical_summary"?null:source,instructions:instructions||null,encounter_id:task==="clinical_summary"?Number(encounterId):null,no_phi_confirmed:task!=="clinical_summary"&&noPhiConfirmed}).then(r=>r.data),onSuccess:data=>{setResult(data);setError("")},onError:(e:any)=>{setResult(null);setError(String(e?.response?.data?.detail||t("ai.error")))} });
 const config=status.data; const ready=!!config?.enabled&&!!config?.provider_configured&&(task!=="clinical_summary"||!!config?.clinical_phi_allowed);
 if(status.isLoading)return <div className="flex min-h-[40vh] items-center justify-center"><Spinner/></div>;
 return <div className="page-shell max-w-5xl space-y-6 animate-fade-in">
  <header className="flex items-center gap-3"><div className="rounded-xl bg-brand-50 p-3 text-brand-700"><BrainCircuit className="h-6 w-6"/></div><div><h1 className="text-2xl font-bold text-ink-900">{t("ai.title")}</h1><p className="text-sm text-ink-500">{t("ai.subtitle")}</p></div></header>
  <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900"><div className="flex items-center gap-2 font-semibold"><ShieldAlert className="h-4 w-4"/>{t("ai.safety_title")}</div><p className="mt-1">{t("ai.safety_text")}</p></div>
  {status.isError&&<div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">{t("ai.status_error")} <button type="button" className="ml-2 underline" onClick={()=>status.refetch()}>{t("ai.retry")}</button></div>}
  {config&&!config.enabled&&<div role="status" className="rounded-xl border border-ink-200 bg-ink-50 p-4 text-sm">{t("ai.disabled")}</div>}
  {config?.enabled&&!config.provider_configured&&<div role="status" className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm">{t("ai.provider_missing")}</div>}
  {task==="clinical_summary"&&config?.enabled&&!config.clinical_phi_allowed&&<div role="status" className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm">{t("ai.phi_not_approved")}</div>}
  {error&&<div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}
  <section className="rounded-2xl border border-ink-200 bg-white p-5 shadow-sm space-y-4">
   <label className="block text-sm font-semibold">{t("ai.task")}<select className={field+" mt-1"} value={task} onChange={e=>{setTask(e.target.value as any);setResult(null)}}><option value="administrative_summary">{t("ai.admin_task")}</option><option value="workflow_suggestions">{t("ai.workflow_task")}</option><option value="clinical_summary">{t("ai.clinical_task")}</option></select></label>
   {task==="clinical_summary"&&<label className="block text-sm font-semibold">{t("ai.encounter_id")}<input className={field+" mt-1"} type="number" min="1" value={encounterId} onChange={e=>setEncounterId(e.target.value)}/></label>}
   {task!=="clinical_summary"&&<label className="block text-sm font-semibold">{t("ai.source")}<textarea className={field+" mt-1 min-h-40"} maxLength={20000} value={source} onChange={e=>setSource(e.target.value)} placeholder={t("ai.source_placeholder")}/></label>}
   {task!=="clinical_summary"&&<label className="flex items-start gap-2 text-sm text-ink-700"><input type="checkbox" checked={noPhiConfirmed} onChange={e=>setNoPhiConfirmed(e.target.checked)} className="mt-1"/><span>{t("ai.confirm_no_phi")}</span></label>}
   <label className="block text-sm font-semibold">{t("ai.instructions")}<input className={field+" mt-1"} maxLength={2000} value={instructions} onChange={e=>setInstructions(e.target.value)} placeholder={t("ai.instructions_placeholder")}/></label>
   <button type="button" disabled={!ready||(task==="clinical_summary"?!encounterId:source.trim().length<20||!noPhiConfirmed)||generate.isPending} onClick={()=>generate.mutate()} className="rounded-xl bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-50">{generate.isPending?t("ai.generating"):t("ai.generate")}</button>
  </section>
  {result&&<section className="rounded-2xl border border-ink-200 bg-white p-5 shadow-sm space-y-3"><div className="flex items-center justify-between gap-3"><h2 className="font-semibold">{t("ai.draft_result")}</h2><span className="rounded-full bg-amber-100 px-3 py-1 text-xs font-semibold text-amber-800">{t("ai.review_required")}</span></div><pre className="whitespace-pre-wrap break-words font-sans text-sm leading-6 text-ink-800">{result.draft}</pre><p className="text-xs text-ink-500">{t("ai.not_saved")}</p></section>}
 </div>;
}
