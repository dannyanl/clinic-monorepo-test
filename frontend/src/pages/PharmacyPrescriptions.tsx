import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Spinner } from "../components/ui/Spinner";
import { useAuth } from "../hooks/useAuth";
import { listPharmacyProducts, listPharmacyWarehouses, listPharmacyPrescriptions, createPharmacyPrescription, reviewPharmacyPrescription, createPharmacyDispense, listPharmacyInteractionRules, listPharmacyDispenses, createPharmacyInteractionRule } from "../services/pharmacy";

export default function PharmacyPrescriptions() {
  const qc = useQueryClient();
  const { user } = useAuth();
  const canIssue = user?.role === "admin" || user?.role === "doctor";
  const canManageRules = user?.role === "admin";
  const canOperatePharmacy = user?.role === "admin" || user?.role === "pharmacist";
  const products = useQuery({ queryKey:["pharmacy-catalog"], queryFn:()=>listPharmacyProducts() });
  // Doctors may issue and read prescriptions, but warehouse, review-rule and dispense
  // data are pharmacist/admin workflows. Do not even request those endpoints for doctors.
  const warehouses = useQuery({ queryKey:["pharmacy-warehouses"], queryFn:listPharmacyWarehouses, enabled:canOperatePharmacy });
  const prescriptions = useQuery({ queryKey:["pharmacy-prescriptions"], queryFn:listPharmacyPrescriptions });
  const rules = useQuery({ queryKey:["pharmacy-interaction-rules"], queryFn:listPharmacyInteractionRules, enabled:canOperatePharmacy });
  const dispenses = useQuery({ queryKey:["pharmacy-dispenses"], queryFn:listPharmacyDispenses, enabled:canOperatePharmacy });
  const [form,setForm]=useState({prescription_number:"",patient_id:"",doctor_id:"",medical_record_id:"",product_id:"",dosage:"",route:"oral",frequency:"",duration_days:"",quantity_prescribed:"1",refills_allowed:"0",valid_until:"",instructions:""});
  const [warehouseId,setWarehouseId]=useState("");
  const [quantities,setQuantities]=useState<Record<string,string>>({});
  const [reviewNotes,setReviewNotes]=useState<Record<number,string>>({});
  const [reviewResults,setReviewResults]=useState<Record<number,any>>({});
  const [error,setError]=useState("");
  const [ruleForm,setRuleForm]=useState({ingredient_a:"",ingredient_b:"",severity:"moderate",clinical_note:"",source_reference:""});
  const refresh=()=>{qc.invalidateQueries({queryKey:["pharmacy-prescriptions"]});qc.invalidateQueries({queryKey:["pharmacy-batches"]});qc.invalidateQueries({queryKey:["pharmacy-expiry-alerts"]});qc.invalidateQueries({queryKey:["pharmacy-dispenses"]});};
  const mutation=useMutation({mutationFn:(fn:()=>Promise<any>)=>fn(),onSuccess:()=>{setError("");refresh();},onError:(e:any)=>setError(e?.response?.data?.detail??e?.message??"No se pudo completar la operación.")});
  const productMap=useMemo(()=>new Map((products.data??[]).map(p=>[p.id,p])),[products.data]);
  if(products.isLoading||prescriptions.isLoading||(canOperatePharmacy&&(warehouses.isLoading||rules.isLoading||dispenses.isLoading)))return <div className="page-shell"><Spinner/></div>;
  const create=()=>mutation.mutate(()=>createPharmacyPrescription({
    prescription_number:form.prescription_number,patient_id:Number(form.patient_id),
    ...(form.doctor_id?{doctor_id:Number(form.doctor_id)}:{}),
    ...(form.medical_record_id?{medical_record_id:Number(form.medical_record_id)}:{}) ,
    ...(form.valid_until?{valid_until:form.valid_until}:{}),
    items:[{product_id:Number(form.product_id),dosage:form.dosage,route:form.route||null,
      frequency:form.frequency,duration_days:form.duration_days?Number(form.duration_days):null,
      quantity_prescribed:form.quantity_prescribed,refills_allowed:Number(form.refills_allowed),
      instructions:form.instructions||null}]
  }).then(()=>setForm({...form,prescription_number:""})));
  const review=(rx:any,acknowledge=false)=>mutation.mutate(()=>reviewPharmacyPrescription(rx.id,{
    acknowledge_warnings:acknowledge,override_note:acknowledge?reviewNotes[rx.id]:""
  }).then(result=>setReviewResults(prev=>({...prev,[rx.id]:result}))));
  const dispense=(rx:any)=>mutation.mutate(()=>{
    const lines=rx.items.map((item:any)=>({prescription_item_id:item.id,quantity:quantities[rx.id+":"+item.id]??"0"}))
      .filter((line:any)=>Number(line.quantity)>0);
    if(!lines.length)throw new Error("Introduce una cantidad para dispensar.");
    return createPharmacyDispense({warehouse_id:Number(warehouseId),items:lines});
  });
  return <div className="page-shell space-y-6">
    <header><h1 className="text-3xl font-extrabold">Recetas y dispensación</h1>
      <p className="text-sm text-ink-500">Emisión médica, revisión farmacéutica, trazabilidad por lote y dispensación FEFO.</p></header>
    {error&&<p role="alert" className="rounded-xl bg-rose-50 text-rose-700 p-3">{error}</p>}
    {canIssue&&<section className="card p-4 space-y-3">
      <h2 className="font-bold text-lg">Emitir receta electrónica</h2>
      <p className="text-xs text-ink-500">El médico emisor debe pertenecer a la misma clínica del paciente. Los identificadores se obtienen desde sus fichas.</p>
      <form className="grid md:grid-cols-3 gap-2" onSubmit={e=>{e.preventDefault();create();}}>
        <input className="input" required placeholder="Número de receta" value={form.prescription_number} onChange={e=>setForm({...form,prescription_number:e.target.value})}/>
        <input className="input" required type="number" min="1" placeholder="ID del paciente" value={form.patient_id} onChange={e=>setForm({...form,patient_id:e.target.value})}/>
        <input className="input" type="number" min="1" placeholder="ID del médico (solo admin)" value={form.doctor_id} onChange={e=>setForm({...form,doctor_id:e.target.value})}/>
        <input className="input" type="number" min="1" placeholder="ID de consulta / historia clínica (opcional)" value={form.medical_record_id} onChange={e=>setForm({...form,medical_record_id:e.target.value})}/>
        <select className="select" required value={form.product_id} onChange={e=>setForm({...form,product_id:e.target.value})}><option value="">Medicamento</option>{(products.data??[]).filter(p=>p.product_kind==="medication"&&p.is_active).map(p=><option key={p.id} value={p.id}>{p.name} · {p.strength??p.sku}</option>)}</select>
        <input className="input" required placeholder="Dosis (ej. 1 tableta)" value={form.dosage} onChange={e=>setForm({...form,dosage:e.target.value})}/>
        <input className="input" required placeholder="Frecuencia (ej. cada 8 h)" value={form.frequency} onChange={e=>setForm({...form,frequency:e.target.value})}/>
        <input className="input" placeholder="Vía" value={form.route} onChange={e=>setForm({...form,route:e.target.value})}/>
        <input className="input" type="number" min="1" placeholder="Duración en días" value={form.duration_days} onChange={e=>setForm({...form,duration_days:e.target.value})}/>
        <input className="input" type="number" min="0.001" step="0.001" required placeholder="Cantidad" value={form.quantity_prescribed} onChange={e=>setForm({...form,quantity_prescribed:e.target.value})}/>
        <input className="input" type="number" min="0" max="12" placeholder="Reposiciones permitidas" value={form.refills_allowed} onChange={e=>setForm({...form,refills_allowed:e.target.value})}/>
        <input className="input" type="date" value={form.valid_until} onChange={e=>setForm({...form,valid_until:e.target.value})}/>
        <input className="input" placeholder="Instrucciones adicionales" value={form.instructions} onChange={e=>setForm({...form,instructions:e.target.value})}/>
        <button className="btn-primary md:col-span-3" disabled={mutation.isPending||!form.patient_id||!form.product_id}>Emitir receta</button>
      </form>
    </section>}
    <section className="card p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2"><h2 className="font-bold text-lg">Recetas registradas</h2>
        {canOperatePharmacy&&<select aria-label="Almacén para dispensar" className="select max-w-xs" value={warehouseId} onChange={e=>setWarehouseId(e.target.value)}><option value="">Almacén para dispensar</option>{(warehouses.data??[]).map(w=><option key={w.id} value={w.id}>{w.name}</option>)}</select>}
      </div>
      {(prescriptions.data??[]).length===0&&<p className="text-sm text-ink-500">No hay recetas registradas.</p>}
      {(prescriptions.data??[]).map(rx=>{const currentReview=reviewResults[rx.id]??rx.latest_review;return <article key={rx.id} className="border rounded-xl p-3 space-y-3">
        <div className="flex flex-wrap justify-between gap-2"><div><strong>{rx.prescription_number}</strong><p className="text-xs text-ink-500">Paciente #{rx.patient_id} · Médico #{rx.prescriber_id} · {rx.valid_until?"Válida hasta "+rx.valid_until:"Sin fecha de vencimiento"}</p></div><span className="text-xs font-semibold rounded-full bg-ink-100 px-3 py-1">{rx.status}</span></div>
        {rx.items.map(item=>{const product=productMap.get(item.product_id);const max=Number(item.quantity_prescribed)*(item.refills_allowed+1)-Number(item.quantity_dispensed);return <div key={item.id} className="grid md:grid-cols-[1fr_140px] gap-2 border-t pt-2">
          <div className="text-sm"><strong>{product?.name??("Producto #"+item.product_id)}</strong><p>{item.dosage} · {item.frequency} · {item.route??"Vía no indicada"}</p><p className="text-xs text-ink-500">Dispensado {item.quantity_dispensed} · Disponible {Math.max(0,max)}</p></div>
          <input className="input" type="number" min="0" max={Math.max(0,max)} step="0.001" value={quantities[rx.id+":"+item.id]??String(Math.max(0,max))} onChange={e=>setQuantities(prev=>({...prev,[rx.id+":"+item.id]:e.target.value}))} aria-label="Cantidad a dispensar"/>
        </div>;})}
        {canOperatePharmacy&&<div className="flex flex-wrap gap-2">
          <button className="btn-secondary" disabled={mutation.isPending||rx.status==="dispensed"} onClick={()=>review(rx)}>Revisar receta</button>
          <button className="btn-primary" disabled={mutation.isPending||!warehouseId||rx.status==="dispensed"||!["cleared","reviewed_with_warnings"].includes(currentReview?.status)} onClick={()=>dispense(rx)}>Dispensar FEFO</button>
        </div>}
        {currentReview&&<div className="rounded-lg bg-ink-50 p-3 text-sm">
          <strong>Resultado farmacéutico: {currentReview.status}</strong>
          {(currentReview.findings??[]).map((f:any,i:number)=><p key={i} className="mt-1">{f.severity}: {f.detail}</p>)}
          {currentReview.status==="needs_acknowledgement"&&<div className="mt-2 flex gap-2">
            <input className="input" placeholder="Justificación farmacéutica (obligatoria)" value={reviewNotes[rx.id]??""} onChange={e=>setReviewNotes(prev=>({...prev,[rx.id]:e.target.value}))}/>
            <button className="btn-primary" disabled={mutation.isPending} onClick={()=>review(rx,true)}>Confirmar advertencias</button>
          </div>}
        </div>}
      </article>;})}
    </section>
    {canOperatePharmacy&&<section className="card p-4 space-y-2">
      <h2 className="font-bold">Historial de dispensaciones</h2>
      {(dispenses.data??[]).length===0?<p className="text-sm text-ink-500">Todavía no hay dispensaciones.</p>:(dispenses.data??[]).map(d=><div key={d.id} className="border-t py-2 text-sm">
        <strong>{d.prescription_number}</strong> · Paciente #{d.patient_id} · {new Date(d.dispensed_at).toLocaleString()}
        {d.lines.map((line:any,i:number)=><p key={i} className="text-xs text-ink-500">{line.batch_number??("Lote #"+line.batch_id)} · {line.quantity} unidades</p>)}
      </div>)}
    </section>}
    {canOperatePharmacy&&<section className="card p-4 space-y-2">
      <h2 className="font-bold">Reglas de interacción configuradas</h2>
      <p className="text-xs text-ink-500">Solo se evalúan reglas clínicas documentadas y mantenidas por la clínica. Este módulo no sustituye una base farmacológica integral ni el juicio del profesional.</p>
      {(rules.data??[]).length===0?<p className="text-sm text-ink-500">No hay reglas locales configuradas.</p>:(rules.data??[]).map(rule=><p key={rule.id} className="text-sm border-t py-2">{rule.ingredient_a} + {rule.ingredient_b} · {rule.severity} · {rule.source_reference}</p>)}
      {canManageRules&&<form className="grid md:grid-cols-2 gap-2 border-t pt-3" onSubmit={e=>{e.preventDefault();mutation.mutate(()=>createPharmacyInteractionRule(ruleForm).then(()=>setRuleForm({ingredient_a:"",ingredient_b:"",severity:"moderate",clinical_note:"",source_reference:""})).then(()=>qc.invalidateQueries({queryKey:["pharmacy-interaction-rules"]})));}}>
        <input className="input" required minLength={2} placeholder="Principio activo A" value={ruleForm.ingredient_a} onChange={e=>setRuleForm({...ruleForm,ingredient_a:e.target.value})}/>
        <input className="input" required minLength={2} placeholder="Principio activo B" value={ruleForm.ingredient_b} onChange={e=>setRuleForm({...ruleForm,ingredient_b:e.target.value})}/>
        <select className="select" value={ruleForm.severity} onChange={e=>setRuleForm({...ruleForm,severity:e.target.value})}><option value="low">Baja</option><option value="moderate">Moderada</option><option value="high">Alta (bloquea)</option><option value="contraindicated">Contraindicada (bloquea)</option></select>
        <input className="input" required minLength={5} placeholder="Referencia de fuente" value={ruleForm.source_reference} onChange={e=>setRuleForm({...ruleForm,source_reference:e.target.value})}/>
        <textarea className="input md:col-span-2" required minLength={5} placeholder="Nota clínica revisada" value={ruleForm.clinical_note} onChange={e=>setRuleForm({...ruleForm,clinical_note:e.target.value})}/>
        <button className="btn-primary md:col-span-2" disabled={mutation.isPending}>Añadir regla documentada</button>
      </form>}
    </section>}
  </div>;
}
