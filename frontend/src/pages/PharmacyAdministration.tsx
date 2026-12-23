import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Spinner } from "../components/ui/Spinner";
import { useAuth } from "../hooks/useAuth";
import { createPharmacyAdministration, listPharmacyAdministrations } from "../services/pharmacy";

const empty = {
  prescription_item_id: "", dispense_line_id: "", quantity: "1", scheduled_for: "",
  status: "administered", dose: "", route: "", administration_site: "",
  administered_at: "", context_type: "inpatient_admission_id", context_id: "",
  witness_id: "", reason: "", notes: "",
};

export default function PharmacyAdministration() {
  const qc = useQueryClient();
  const { user } = useAuth();
  const canRecord = ["admin", "doctor", "nurse", "pharmacist"].includes(user?.role ?? "");
  const [form, setForm] = useState(empty);
  const [error, setError] = useState("");
  const records = useQuery({
    queryKey: ["pharmacy-administrations"],
    queryFn: () => listPharmacyAdministrations(),
    enabled: canRecord,
  });
  const mutation = useMutation({
    mutationFn: createPharmacyAdministration,
    onSuccess: () => {
      setError("");
      setForm(empty);
      qc.invalidateQueries({ queryKey: ["pharmacy-administrations"] });
    },
    onError: (e: any) => setError(e?.response?.data?.detail ?? e?.message ?? "No se pudo registrar la administración."),
  });
  if (!canRecord) return <div className="page-shell"><p role="alert">No tienes permisos para acceder al registro de administración de medicamentos.</p></div>;
  if (records.isLoading) return <div className="page-shell"><Spinner /></div>;

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    setError("");
    if (!form.scheduled_for || !form.context_id || !form.prescription_item_id || !form.dispense_line_id) {
      setError("Completa la receta, lote dispensado, fecha programada y contexto clínico.");
      return;
    }
    const data: any = {
      prescription_item_id: Number(form.prescription_item_id),
      dispense_line_id: Number(form.dispense_line_id),
      quantity: form.quantity,
      scheduled_for: new Date(form.scheduled_for).toISOString(),
      status: form.status,
      dose: form.dose,
      route: form.route || undefined,
      administration_site: form.administration_site || undefined,
      notes: form.notes || undefined,
      [form.context_type]: Number(form.context_id),
    };
    if (form.status === "administered") {
      if (!form.administered_at) {
        setError("Indica la fecha y hora real de administración.");
        return;
      }
      data.administered_at = new Date(form.administered_at).toISOString();
    } else {
      if (!form.reason.trim()) {
        setError("Debes documentar el motivo de la dosis no administrada.");
        return;
      }
      data.reason = form.reason;
    }
    if (form.witness_id) data.witness_id = Number(form.witness_id);
    data.client_request_id = "mar-" + Date.now() + "-" + Math.random().toString(36).slice(2, 10);
    mutation.mutate(data);
  };

  return <div className="page-shell space-y-6">
    <header>
      <h1 className="text-3xl font-extrabold">Administración de medicamentos (MAR/eMAR)</h1>
      <p className="text-sm text-ink-500">Registro trazable de dosis administradas, retenidas, rechazadas u omitidas en hospitalización, urgencias y cirugía.</p>
    </header>
    <div className="rounded-xl border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
      El sistema no calcula dosis ni sustituye la verificación clínica de paciente, medicamento, dosis, vía, horario y profesional responsable. Usa únicamente datos sintéticos en la demo.
    </div>
    {error && <p role="alert" className="rounded-xl bg-rose-50 text-rose-700 p-3">{error}</p>}
    <section className="card p-4 space-y-3">
      <h2 className="font-bold text-lg">Registrar evento de administración</h2>
      <form className="grid md:grid-cols-3 gap-2" onSubmit={submit}>
        <input className="input" type="number" min="1" required placeholder="ID línea de receta" value={form.prescription_item_id} onChange={e=>setForm({...form,prescription_item_id:e.target.value})}/>
        <input className="input" type="number" min="1" required placeholder="ID línea de dispensación/lote" value={form.dispense_line_id} onChange={e=>setForm({...form,dispense_line_id:e.target.value})}/>
        <input className="input" type="number" min="0.001" step="0.001" required placeholder="Cantidad administrada" value={form.quantity} onChange={e=>setForm({...form,quantity:e.target.value})}/>
        <input className="input" required placeholder="Dosis prescrita/administrada (texto)" value={form.dose} onChange={e=>setForm({...form,dose:e.target.value})}/>
        <input className="input" placeholder="Vía" value={form.route} onChange={e=>setForm({...form,route:e.target.value})}/>
        <input className="input" placeholder="Sitio de administración" value={form.administration_site} onChange={e=>setForm({...form,administration_site:e.target.value})}/>
        <label className="text-sm">Fecha/hora programada<input className="input mt-1" type="datetime-local" required value={form.scheduled_for} onChange={e=>setForm({...form,scheduled_for:e.target.value})}/></label>
        <label className="text-sm">Estado<select className="select mt-1" value={form.status} onChange={e=>setForm({...form,status:e.target.value,administered_at:e.target.value==="administered"?form.administered_at:""})}>
          <option value="administered">Administrada</option><option value="held">Retenida</option><option value="refused">Rechazada por paciente</option><option value="omitted">Omitida</option><option value="not_given">No administrada</option>
        </select></label>
        <label className="text-sm">Contexto clínico<select className="select mt-1" value={form.context_type} onChange={e=>setForm({...form,context_type:e.target.value,context_id:""})}>
          <option value="inpatient_admission_id">Hospitalización (ID ingreso)</option><option value="emergency_visit_id">Urgencias (ID visita)</option><option value="surgical_case_id">Cirugía (ID caso)</option>
        </select></label>
        <input className="input" type="number" min="1" required placeholder="ID del contexto" value={form.context_id} onChange={e=>setForm({...form,context_id:e.target.value})}/>
        {form.status==="administered" && <label className="text-sm">Fecha/hora real<input className="input mt-1" type="datetime-local" required value={form.administered_at} onChange={e=>setForm({...form,administered_at:e.target.value})}/></label>}
        {form.status!=="administered" && <input className="input" required placeholder="Motivo obligatorio" value={form.reason} onChange={e=>setForm({...form,reason:e.target.value})}/>}
        <input className="input" type="number" min="1" placeholder="ID testigo (obligatorio en controlados)" value={form.witness_id} onChange={e=>setForm({...form,witness_id:e.target.value})}/>
        <textarea className="input md:col-span-3" placeholder="Notas clínicas" value={form.notes} onChange={e=>setForm({...form,notes:e.target.value})}/>
        <button className="btn-primary md:col-span-3" disabled={mutation.isPending}>{mutation.isPending?"Guardando…":"Registrar en MAR"}</button>
      </form>
    </section>
    <section className="card p-4 space-y-3">
      <h2 className="font-bold text-lg">Registro cronológico</h2>
      {(records.data??[]).length===0 ? <p className="text-sm text-ink-500">Todavía no hay eventos de administración.</p> :
        <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="text-left border-b"><th className="p-2">Fecha programada</th><th className="p-2">Paciente</th><th className="p-2">Medicamento</th><th className="p-2">Dosis</th><th className="p-2">Estado</th><th className="p-2">Contexto</th></tr></thead><tbody>
          {(records.data??[]).map(row=><tr key={row.id} className="border-b"><td className="p-2">{new Date(row.scheduled_for).toLocaleString()}</td><td className="p-2">#{row.patient_id}</td><td className="p-2">{row.product_name??("Producto #"+row.product_id)}</td><td className="p-2">{row.dose} · {row.quantity} {row.route??""}</td><td className="p-2">{row.status}</td><td className="p-2">{row.inpatient_admission_id?"Hospitalización #"+row.inpatient_admission_id:row.emergency_visit_id?"Urgencias #"+row.emergency_visit_id:"Cirugía #"+row.surgical_case_id}</td></tr>)}
        </tbody></table></div>}
    </section>
  </div>;
}
