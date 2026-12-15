import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Pencil, Archive, Stethoscope } from "lucide-react";
import Modal from "../../../components/ui/Modal";
import ConfirmDialog from "../../../components/ui/ConfirmDialog";
import { Spinner } from "../../../components/ui/Spinner";
import {
  archiveClinicService, createClinicService, listClinicServices, updateClinicService,
  type ClinicService,
} from "../../../services/admin";

type FormState = { name: string; description: string; category: string; duration_minutes: number; price: number; currency: string };
const empty: FormState = { name: "", description: "", category: "general", duration_minutes: 30, price: 0, currency: "USD" };

export default function ClinicServicesTab() {
  const qc = useQueryClient();
  const { data = [], isLoading, isError } = useQuery({ queryKey: ["clinic-services"], queryFn: () => listClinicServices(true) });
  const [target, setTarget] = useState<false | "create" | ClinicService>(false);
  const [archiveTarget, setArchiveTarget] = useState<ClinicService | null>(null);
  const [form, setForm] = useState<FormState>(empty);
  const [error, setError] = useState("");
  const save = useMutation({
    mutationFn: () => target === "create"
      ? createClinicService({ ...form, price: form.price.toFixed(2) })
      : updateClinicService((target as ClinicService).id, { ...form, price: form.price.toFixed(2) }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["clinic-services"] }); setTarget(false); setError(""); },
    onError: (e: any) => setError(e?.response?.data?.detail || "No se pudo guardar el servicio."),
  });
  const archive = useMutation({
    mutationFn: () => archiveClinicService(archiveTarget!.id),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["clinic-services"] }); setArchiveTarget(null); },
    onError: (e: any) => setError(e?.response?.data?.detail || "No se pudo archivar el servicio."),
  });
  function create() { setForm(empty); setError(""); setTarget("create"); }
  function edit(item: ClinicService) {
    setForm({ name: item.name, description: item.description || "", category: item.category,
      duration_minutes: item.duration_minutes, price: Number(item.price), currency: item.currency });
    setError(""); setTarget(item);
  }
  const active = data.filter(item => item.is_active);
  return <>
    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
      <div><h2 className="text-xl font-bold">Servicios y tarifas</h2><p className="text-sm text-ink-500">{active.length} servicios activos · {data.length} en catálogo</p></div>
      <button className="btn-gradient" onClick={create}><Plus className="w-4 h-4"/> Nuevo servicio</button>
    </div>
    {isLoading ? <Spinner/> : isError ? <p className="text-sm text-rose-600">No se pudo cargar el catálogo.</p> : <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-4">
      {data.map(item=><article key={item.id} className="card space-y-3">
        <div className="flex items-start justify-between gap-2"><div className="flex items-center gap-2"><Stethoscope className="w-5 h-5 text-brand-600"/><div><h3 className="font-bold">{item.name}</h3><p className="text-xs text-ink-500">{item.category}</p></div></div><span className={`badge ${item.is_active ? "badge-green" : "badge-gray"}`}>{item.is_active ? "Activo" : "Archivado"}</span></div>
        {item.description && <p className="text-sm text-ink-500">{item.description}</p>}
        <div className="flex justify-between text-sm"><span className="text-ink-500">Duración</span><b>{item.duration_minutes} min</b></div>
        <div className="flex justify-between text-sm"><span className="text-ink-500">Tarifa</span><b>{new Intl.NumberFormat(undefined,{style:"currency",currency:item.currency}).format(Number(item.price))}</b></div>
        <div className="flex justify-end gap-2 border-t border-ink-100 pt-2"><button className="btn-secondary btn-sm" onClick={()=>edit(item)}><Pencil className="w-3.5 h-3.5"/> Editar</button>{item.is_active && <button className="btn-ghost btn-sm text-rose-600" onClick={()=>setArchiveTarget(item)}><Archive className="w-3.5 h-3.5"/> Archivar</button>}</div>
      </article>)}
      {!data.length && <div className="card text-sm text-ink-500">Aún no hay servicios en el catálogo.</div>}
    </div>}
    <Modal open={!!target} onClose={()=>setTarget(false)} title={target === "create" ? "Nuevo servicio" : "Editar servicio"} size="lg">
      <div className="space-y-4">
        <div><label className="label">Nombre</label><input className="input" maxLength={160} value={form.name} onChange={e=>setForm({...form,name:e.target.value})}/></div>
        <div><label className="label">Descripción</label><textarea className="input min-h-20" maxLength={3000} value={form.description} onChange={e=>setForm({...form,description:e.target.value})}/></div>
        <div className="grid sm:grid-cols-2 gap-3">
          <div><label className="label">Categoría</label><input className="input" maxLength={80} value={form.category} onChange={e=>setForm({...form,category:e.target.value})}/></div>
          <div><label className="label">Duración (minutos)</label><input className="input" type="number" min={5} max={1440} value={form.duration_minutes} onChange={e=>setForm({...form,duration_minutes:Number(e.target.value)})}/></div>
          <div><label className="label">Precio</label><input className="input" type="number" min={0} step="0.01" value={form.price} onChange={e=>setForm({...form,price:Number(e.target.value)})}/></div>
          <div><label className="label">Moneda</label><input className="input" minLength={3} maxLength={8} value={form.currency} onChange={e=>setForm({...form,currency:e.target.value.toUpperCase()})}/></div>
        </div>
        {error && <p className="text-sm text-rose-600">{error}</p>}
        <div className="flex justify-end gap-2"><button className="btn-secondary" onClick={()=>setTarget(false)}>Cancelar</button><button className="btn-primary" disabled={save.isPending || form.name.trim().length<2 || form.category.trim().length<2 || form.duration_minutes<5 || form.duration_minutes>1440 || form.price<0 || form.currency.trim().length<3} onClick={()=>save.mutate()}>{save.isPending ? "Guardando…" : "Guardar servicio"}</button></div>
      </div>
    </Modal>
    <ConfirmDialog open={!!archiveTarget} danger title="Archivar servicio" message={`¿Archivar "${archiveTarget?.name}"? No se eliminará el historial.`} onConfirm={()=>archive.mutate()} onClose={()=>setArchiveTarget(null)}/>
  </>;
}
