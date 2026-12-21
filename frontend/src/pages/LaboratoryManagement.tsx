import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, FlaskConical, RefreshCw } from "lucide-react";
import api from "../services/api";
import { Spinner } from "../components/ui/Spinner";
import { useI18n } from "../i18n";
import { useAuthStore } from "../store/authStore";

type Test = { id:number; code:string; name:string; specimen_type:string; unit:string|null; reference_range:string|null };
type Result = { id:number; value_text:string|null; numeric_value:number|null; unit:string|null; reference_range:string|null; abnormal_flag:string|null; critical_flag:boolean; status:string; amendment_reason:string|null; verified_by_id:number|null };
type LabEvent = {id:number;event_type:string;description:string;created_by_id:number|null};
type Order = { events:LabEvent[]; id:number; encounter_id:number; patient_id:number; requested_by_id:number|null; priority:string; status:string; test:Test; specimen:{id:number;barcode:string;status:string;collected_by_id:number|null;received_by_id:number|null;rejection_reason:string|null}|null; results:Result[] };
const input="w-full rounded-xl border border-ink-200 bg-white px-3 py-2.5 text-sm";
const panel="rounded-2xl border border-ink-200 bg-white p-5 shadow-sm space-y-4";
const label="mb-1 block text-xs font-semibold text-ink-600";

export default function LaboratoryManagement() {
  const {t}=useI18n();
  const role=useAuthStore(s=>s.user?.role);
  const canOrder=["admin","doctor"].includes(role||"");
  const canManageCatalog=role==="admin";
  const canVerify=["admin","doctor"].includes(role||"");
  const qc=useQueryClient();
  const [error,setError]=useState("");
  const [catalog,setCatalog]=useState({code:"",name:"",specimen_type:"Blood",unit:"",reference_range:""});
  const [order,setOrder]=useState({encounter_id:"",test_id:"",priority:"routine",instructions:""});
  const [barcode,setBarcode]=useState<Record<number,string>>({});
  const [rejectionReason,setRejectionReason]=useState<Record<number,string>>({});
  const [amendReason,setAmendReason]=useState<Record<number,string>>({});
  const [result,setResult]=useState<Record<number,{value_text:string;numeric_value:string;unit:string;reference_range:string;abnormal_flag:string;critical_flag:boolean;interpretation:string}>>({});
  const tests=useQuery({queryKey:["lab-catalog"],queryFn:()=>api.get<Test[]>("/laboratory/catalog").then(r=>r.data)});
  const orders=useQuery({queryKey:["lab-orders"],queryFn:()=>api.get<Order[]>("/laboratory/orders").then(r=>r.data)});
  const encounters=useQuery({queryKey:["lab-encounters"],queryFn:()=>api.get<any[]>("/encounters",{params:{limit:100}}).then(r=>r.data),enabled:canOrder});
  const refresh=()=>{qc.invalidateQueries({queryKey:["lab-orders"]});qc.invalidateQueries({queryKey:["lab-catalog"]});};
  const fail=(e:any)=>setError(String(e?.response?.data?.detail||t("lab.load_error")));
  const addTest=useMutation({mutationFn:()=>api.post("/laboratory/catalog",catalog),onSuccess:()=>{refresh();setCatalog({code:"",name:"",specimen_type:"Blood",unit:"",reference_range:""});setError("");},onError:fail});
  const addOrder=useMutation({mutationFn:()=>api.post("/laboratory/orders",{...order,encounter_id:Number(order.encounter_id),test_id:Number(order.test_id)}),onSuccess:()=>{refresh();setOrder({...order,encounter_id:"",test_id:""});setError("");},onError:fail});
  const collect=useMutation({mutationFn:({id,barcode:code}:{id:number;barcode:string})=>api.post("/laboratory/orders/"+id+"/collect",{barcode:code}),onSuccess:()=>{refresh();setError("");},onError:fail});
  const receive=useMutation({mutationFn:(id:number)=>api.post("/laboratory/orders/"+id+"/receive",{}),onSuccess:()=>{refresh();setError("");},onError:fail});
  const reject=useMutation({mutationFn:({id,reason}:{id:number;reason:string})=>api.post("/laboratory/orders/"+id+"/receive",{rejected:true,rejection_reason:reason}),onSuccess:()=>{refresh();setError("");},onError:fail});
  const enter=useMutation({mutationFn:({id,data}:{id:number;data:any})=>api.post("/laboratory/orders/"+id+"/results",data),onSuccess:()=>{refresh();setError("");},onError:fail});
  const verify=useMutation({mutationFn:(id:number)=>api.post("/laboratory/orders/"+id+"/verify",{}),onSuccess:()=>{refresh();setError("");},onError:fail});
  const acknowledge=useMutation({mutationFn:(id:number)=>api.post("/laboratory/orders/"+id+"/critical-acknowledgement",{}),onSuccess:()=>{refresh();setError("");},onError:fail});
  const amend=useMutation({mutationFn:({id,data}:{id:number;data:any})=>api.post("/laboratory/orders/"+id+"/amendments",data),onSuccess:()=>{refresh();setAmendReason({});setError("");},onError:fail});
  const rows=orders.data||[];
  const openEncounters=(encounters.data||[]).filter((x:any)=>["draft","in_progress"].includes(x.status));
  const busy=tests.isLoading||orders.isLoading||encounters.isLoading;
  if(busy)return <div className="flex min-h-[40vh] items-center justify-center"><Spinner/></div>;
  return <div className="page-shell max-w-7xl space-y-6 animate-fade-in">
    <header className="flex items-center gap-3"><div className="rounded-xl bg-brand-50 p-3 text-brand-700"><FlaskConical className="h-6 w-6"/></div><div><h1 className="text-2xl font-bold text-ink-900">{t("lab.title")}</h1><p className="text-sm text-ink-500">{t("lab.subtitle")}</p></div></header>
    {error&&<div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}
    <section className={panel}><h2 className="font-semibold">{t("lab.catalog")}</h2><div className="grid gap-3 md:grid-cols-5">
      <label><span className={label}>{t("lab.code")}</span><input className={input} value={catalog.code} onChange={e=>setCatalog({...catalog,code:e.target.value})}/></label>
      <label><span className={label}>{t("lab.name")}</span><input className={input} value={catalog.name} onChange={e=>setCatalog({...catalog,name:e.target.value})}/></label>
      <label><span className={label}>{t("lab.specimen_type")}</span><input className={input} value={catalog.specimen_type} onChange={e=>setCatalog({...catalog,specimen_type:e.target.value})}/></label>
      <label><span className={label}>{t("lab.unit")}</span><input className={input} value={catalog.unit} onChange={e=>setCatalog({...catalog,unit:e.target.value})}/></label>
      <label><span className={label}>{t("lab.reference_range")}</span><input className={input} value={catalog.reference_range} onChange={e=>setCatalog({...catalog,reference_range:e.target.value})}/></label>
    </div>{canManageCatalog&&<button disabled={addTest.isPending||!catalog.code.trim()||!catalog.name.trim()} onClick={()=>addTest.mutate()} className="rounded-xl bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50">{t("lab.add_test")}</button>}
    <div className="flex flex-wrap gap-2">{(tests.data||[]).map(t=><span key={t.id} className="rounded-lg bg-ink-50 px-3 py-2 text-xs">{t.code} · {t.name} · {t.specimen_type}</span>)}</div></section>
    {canOrder&&<section className={panel}><h2 className="font-semibold">{t("lab.order")}</h2><div className="grid gap-3 md:grid-cols-4">
      <label><span className={label}>{t("lab.encounter")}</span><select className={input} value={order.encounter_id} onChange={e=>setOrder({...order,encounter_id:e.target.value})}><option value="">{t("lab.select")}</option>{openEncounters.map((x:any)=><option key={x.id} value={x.id}>#{x.id} · Paciente #{x.patient_id}</option>)}</select></label>
      <label><span className={label}>{t("lab.test")}</span><select className={input} value={order.test_id} onChange={e=>setOrder({...order,test_id:e.target.value})}><option value="">Seleccionar</option>{(tests.data||[]).map(t=><option key={t.id} value={t.id}>{t.code} · {t.name}</option>)}</select></label>
      <label><span className={label}>{t("lab.priority")}</span><select className={input} value={order.priority} onChange={e=>setOrder({...order,priority:e.target.value})}><option value="routine">{t("lab.routine")}</option><option value="urgent">{t("lab.urgent")}</option><option value="stat">{t("lab.stat")}</option></select></label>
      <label><span className={label}>{t("lab.instructions")}</span><input className={input} value={order.instructions} onChange={e=>setOrder({...order,instructions:e.target.value})}/></label>
    </div><button disabled={addOrder.isPending||!order.encounter_id||!order.test_id} onClick={()=>addOrder.mutate()} className="rounded-xl bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50">{t("lab.create_order")}</button></section>}
    <section className={panel}><div className="flex items-center justify-between"><h2 className="font-semibold">{t("lab.work_queue")}</h2><button onClick={refresh} className="flex items-center gap-2 text-sm text-brand-700"><RefreshCw className="h-4 w-4"/>Actualizar</button></div>
      {rows.length===0?<p className="text-sm text-ink-500">{t("lab.empty")}</p>:<div className="space-y-3">{rows.map(o=>{const latest=o.results[o.results.length-1];const draft=result[o.id]||{value_text:"",numeric_value:"",unit:o.test?.unit||"",reference_range:o.test?.reference_range||"",abnormal_flag:"",critical_flag:false,interpretation:""};return <article key={o.id} className="rounded-xl border border-ink-200 p-4 space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-2"><div><h3 className="font-semibold">{o.test?.name||"Prueba"} · {o.test?.code}</h3><p className="text-xs text-ink-500">{t("lab.order_id")} #{o.id} · {t("lab.patient")} #{o.patient_id} · {t("lab.encounter_id")} #{o.encounter_id} · {t("lab.priority")}: {o.priority}</p></div><span className="rounded-full bg-ink-100 px-3 py-1 text-xs">{o.status}</span></div>
        {!o.specimen&&!["completed","rejected","cancelled"].includes(o.status)&&<div className="flex flex-wrap gap-2"><input aria-label="Código de barras" className={input+" max-w-xs"} placeholder={t("lab.barcode")} value={barcode[o.id]||""} onChange={e=>setBarcode({...barcode,[o.id]:e.target.value})}/><button disabled={!barcode[o.id]?.trim()||collect.isPending} onClick={()=>collect.mutate({id:o.id,barcode:barcode[o.id]})} className="rounded-lg bg-brand-600 px-3 py-2 text-sm text-white">{t("lab.collect")}</button></div>}
        {o.specimen?.status==="collected"&&<div className="flex flex-wrap items-center gap-2"><span className="text-sm">Muestra {o.specimen.barcode} · {t("lab.specimen_taken")} · {t("lab.collected_by")}: {o.specimen.collected_by_id??"—"}</span><button onClick={()=>receive.mutate(o.id)} className="rounded-lg bg-brand-600 px-3 py-2 text-sm text-white">{t("lab.receive")}</button><input className={input+" max-w-xs"} placeholder={t("lab.rejection_reason")} value={rejectionReason[o.id]||""} onChange={e=>setRejectionReason({...rejectionReason,[o.id]:e.target.value})}/><button disabled={(rejectionReason[o.id]||"").trim().length<3||reject.isPending} onClick={()=>reject.mutate({id:o.id,reason:rejectionReason[o.id]})} className="rounded-lg border border-red-300 px-3 py-2 text-sm text-red-700 disabled:opacity-50">{t("lab.reject")}</button></div>}
        {o.specimen?.status==="received"&&["processing","result_pending","received"].includes(o.status)&&(!latest||latest.status!=="draft")&&<div className="grid gap-2 md:grid-cols-4">
          <label><span className={label}>{t("lab.text_result")}</span><input className={input} value={draft.value_text} onChange={e=>setResult({...result,[o.id]:{...draft,value_text:e.target.value}})}/></label>
          <label><span className={label}>{t("lab.numeric_result")}</span><input type="number" step="any" className={input} value={draft.numeric_value} onChange={e=>setResult({...result,[o.id]:{...draft,numeric_value:e.target.value}})}/></label>
          <label><span className={label}>Unidad</span><input className={input} value={draft.unit} onChange={e=>setResult({...result,[o.id]:{...draft,unit:e.target.value}})}/></label>
          <label><span className={label}>Rango de referencia</span><input className={input} value={draft.reference_range} onChange={e=>setResult({...result,[o.id]:{...draft,reference_range:e.target.value}})}/></label>
          <label><span className={label}>{t("lab.flag")}</span><select className={input} value={draft.abnormal_flag} onChange={e=>setResult({...result,[o.id]:{...draft,abnormal_flag:e.target.value}})}><option value="">{t("lab.no_flag")}</option><option value="low">{t("lab.low")}</option><option value="high">{t("lab.high")}</option><option value="abnormal">{t("lab.abnormal")}</option></select></label>
          <label className="flex items-center gap-2 pt-5 text-sm"><input type="checkbox" checked={draft.critical_flag} onChange={e=>setResult({...result,[o.id]:{...draft,critical_flag:e.target.checked}})}/> {t("lab.critical")}</label>
          <label className="md:col-span-2"><span className={label}>{t("lab.interpretation")}</span><input className={input} value={draft.interpretation} onChange={e=>setResult({...result,[o.id]:{...draft,interpretation:e.target.value}})}/></label>
          <div className="md:col-span-4"><button disabled={enter.isPending||(!draft.value_text.trim()&&draft.numeric_value==="")} onClick={()=>enter.mutate({id:o.id,data:{...draft,numeric_value:draft.numeric_value===""?null:Number(draft.numeric_value),abnormal_flag:draft.abnormal_flag||null}})} className="rounded-lg bg-brand-600 px-3 py-2 text-sm text-white disabled:opacity-50">{t("lab.save_result")}</button></div>
        </div>}
        {latest&&<div className="space-y-2 rounded-lg bg-ink-50 p-3"><div className="flex flex-wrap items-center gap-2"><strong className="text-sm">{t("lab.result")}:</strong><span>{latest.value_text||latest.numeric_value} {latest.unit}</span><span className="text-xs text-ink-500">{latest.reference_range&&t("lab.reference")+": "+latest.reference_range}</span>{latest.critical_flag&&<span className="inline-flex items-center gap-1 rounded-full bg-red-100 px-2 py-1 text-xs font-semibold text-red-700"><AlertTriangle className="h-3 w-3"/>CRÍTICO</span>}</div><p className="text-xs text-ink-500">{t("lab.order_status")}: {latest.status}{latest.amendment_reason?" · Enmienda: "+latest.amendment_reason:""}</p>
          {latest.status==="draft"&&canVerify&&<button onClick={()=>verify.mutate(o.id)} className="rounded-lg bg-emerald-700 px-3 py-2 text-sm text-white">{t("lab.verify")}</button>}{latest.status==="verified"&&latest.critical_flag&&canVerify&&!o.events?.some(e=>e.event_type==="critical_result_acknowledged"&&e.description.includes("#"+latest.id))&&<button onClick={()=>acknowledge.mutate(o.id)} className="rounded-lg border border-red-300 px-3 py-2 text-sm text-red-700">{t("lab.acknowledge_critical")}</button>}
        </div>}
        {latest&&latest.status==="verified"&&o.status==="completed"&&canVerify&&<div className="grid gap-2 rounded-lg border border-ink-200 p-3 md:grid-cols-3">
          <label><span className={label}>{t("lab.text_result")}</span><input className={input} value={draft.value_text} onChange={e=>setResult({...result,[o.id]:{...draft,value_text:e.target.value}})}/></label>
          <label><span className={label}>{t("lab.numeric_result")}</span><input type="number" step="any" className={input} value={draft.numeric_value} onChange={e=>setResult({...result,[o.id]:{...draft,numeric_value:e.target.value}})}/></label>
          <label><span className={label}>{t("lab.amendment_reason")}</span><input className={input} value={amendReason[o.id]||""} onChange={e=>setAmendReason({...amendReason,[o.id]:e.target.value})}/></label>
          <div className="md:col-span-3"><button disabled={(amendReason[o.id]||"").trim().length<5||amend.isPending||(!draft.value_text.trim()&&draft.numeric_value==="")} onClick={()=>amend.mutate({id:o.id,data:{...draft,numeric_value:draft.numeric_value===""?null:Number(draft.numeric_value),abnormal_flag:draft.abnormal_flag||null,amendment_reason:amendReason[o.id]}})} className="rounded-lg border border-amber-300 px-3 py-2 text-sm text-amber-800">{t("lab.amend")}</button></div>
        </div>}
        {o.specimen?.status==="received"&&<p className="text-xs text-ink-500">{t("lab.received_by")}: {o.specimen.received_by_id??"—"}</p>}
        {o.specimen?.rejection_reason&&<p className="text-sm text-red-700">{t("lab.rejected_sample")}: {o.specimen.rejection_reason}</p>}
        {o.events.length>0&&<div className="border-t border-ink-100 pt-2"><p className="mb-1 text-xs font-semibold text-ink-600">{t("lab.timeline")}</p>{o.events.map(ev=><p key={ev.id} className="text-xs text-ink-500">{ev.event_type} · {ev.description} · #{ev.created_by_id??"—"}</p>)}</div>}
      </article>})}</div>}
    </section>
    <p className="text-xs text-ink-500">{t("lab.critical_notice")}</p>
  </div>;
}
