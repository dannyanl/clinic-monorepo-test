import { useEffect, useState } from "react";
import {
  createRecordTransfer, decideRecordTransfer, getImportedRecords, getMyRecordTransfers,
  getTransferCandidates, getTransferInbox, type ImportedRecord, type TransferCandidate, type TransferRequest,
} from "../../services/patientRecordTransfers";

export default function PatientRecordTransfers() {
  const [destination, setDestination] = useState("");
  const [reason, setReason] = useState("");
  const [consent, setConsent] = useState(false);
  const [mine, setMine] = useState<TransferRequest[]>([]);
  const [inbox, setInbox] = useState<TransferRequest[]>([]);
  const [imports, setImports] = useState<ImportedRecord[]>([]);
  const [selected, setSelected] = useState<number | null>(null);
  const [candidates, setCandidates] = useState<TransferCandidate[]>([]);
  const [chosen, setChosen] = useState<string[]>([]);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function refresh() {
    const results = await Promise.allSettled([getMyRecordTransfers(), getTransferInbox(), getImportedRecords()]);
    if (results[0].status === "fulfilled") setMine(results[0].value);
    if (results[1].status === "fulfilled") setInbox(results[1].value);
    if (results[2].status === "fulfilled") setImports(results[2].value);
  }
  useEffect(() => { void refresh(); }, []);

  async function submit(e: React.FormEvent) {
    e.preventDefault(); setError(""); setBusy(true);
    try {
      await createRecordTransfer({ destination_tenant_id: Number(destination), reason: reason || undefined,
        consent_confirmed: consent, idempotency_key: crypto.randomUUID() });
      setDestination(""); setReason(""); setConsent(false); await refresh();
    } catch (err: any) { setError(err?.response?.data?.detail || "No se pudo enviar la solicitud."); }
    finally { setBusy(false); }
  }
  async function openRequest(id: number) {
    setSelected(id); setChosen([]); setError(""); setBusy(true);
    try { setCandidates(await getTransferCandidates(id)); }
    catch (err: any) { setError(err?.response?.data?.detail || "No se pudieron cargar los registros."); }
    finally { setBusy(false); }
  }
  async function decide(decision: "approve" | "reject" | "clarification") {
    if (selected === null) return;
    setBusy(true); setError("");
    try {
      await decideRecordTransfer(selected, { decision,
        selections: candidates.filter(c => chosen.includes(c.resource_type + ":" + c.record_id)).map(c => ({ resource_type: c.resource_type, record_id: c.record_id })),
        message: decision === "clarification" ? message : undefined });
      setSelected(null); setCandidates([]); setChosen([]); setMessage(""); await refresh();
    } catch (err: any) { setError(err?.response?.data?.detail || "No se pudo procesar la decisión."); }
    finally { setBusy(false); }
  }
  const toggle = (key: string) => setChosen(old => old.includes(key) ? old.filter(x => x !== key) : [...old, key]);

  return <div className="mx-auto max-w-5xl space-y-8 p-4">
    <header><h1 className="text-2xl font-semibold">Transferencia de expediente</h1>
      <p className="mt-2 text-sm text-muted-foreground">El paciente inicia la solicitud. La administración de la red de origen decide qué registros concretos se copian. Vincular una clínica no transfiere el expediente.</p></header>
    {error && <div role="alert" className="rounded border border-red-300 p-3 text-sm text-red-700">{error}</div>}
    <section className="rounded-lg border p-4 space-y-3">
      <h2 className="text-lg font-medium">Solicitar transferencia</h2>
      <form onSubmit={submit} className="space-y-3">
        <label className="block text-sm">ID de la clínica de destino
          <input className="mt-1 w-full rounded border p-2" type="number" min="1" required value={destination} onChange={e => setDestination(e.target.value)} />
        </label>
        <label className="block text-sm">Motivo (opcional)
          <textarea className="mt-1 w-full rounded border p-2" maxLength={1000} value={reason} onChange={e => setReason(e.target.value)} />
        </label>
        <label className="flex gap-2 text-sm items-start"><input type="checkbox" checked={consent} onChange={e => setConsent(e.target.checked)} />
          Confirmo que solicito esta transferencia y autorizo que la administración de origen revise la solicitud. Entiendo que solo se copiarán los registros que esa administración apruebe.</label>
        <button disabled={busy || !consent || !destination} className="rounded bg-primary px-4 py-2 text-white disabled:opacity-50">Enviar solicitud</button>
      </form>
    </section>
    <section className="space-y-3"><h2 className="text-lg font-medium">Mis solicitudes</h2>
      {mine.length === 0 ? <p className="text-sm text-muted-foreground">No hay solicitudes registradas.</p> : mine.map(r =>
        <div key={r.id} className="rounded border p-3 text-sm"><div className="font-medium">Solicitud #{r.id} · {r.status}</div>
          <div>Origen: {r.source_tenant_id} · Destino: {r.destination_tenant_id}</div><div>Caduca: {new Date(r.expires_at).toLocaleString()}</div>
          {r.clarification_message && <p>{r.clarification_message}</p>}</div>)}
    </section>
    <section className="space-y-3"><h2 className="text-lg font-medium">Bandeja de administración de origen</h2>
      {inbox.length === 0 ? <p className="text-sm text-muted-foreground">No hay solicitudes pendientes o no tienes un ámbito de administración de red.</p> : inbox.map(r =>
        <div key={r.id} className="flex items-center justify-between gap-3 rounded border p-3 text-sm">
          <div><div className="font-medium">Solicitud #{r.id} · {r.status}</div><div>Paciente #{r.patient_id} · destino #{r.destination_tenant_id}</div></div>
          <button className="rounded border px-3 py-2" disabled={busy} onClick={() => void openRequest(r.id)}>Revisar registros</button>
        </div>)}
    </section>
    {selected !== null && <section className="rounded-lg border p-4 space-y-3">
      <h2 className="text-lg font-medium">Selección autorizada · Solicitud #{selected}</h2>
      <p className="text-sm text-muted-foreground">Marca únicamente los elementos que autorizas copiar. Los archivos binarios no se transfieren en esta versión.</p>
      {candidates.map(c => { const key = c.resource_type + ":" + c.record_id; return <label key={key} className="flex gap-2 border-b py-2 text-sm">
        <input type="checkbox" checked={chosen.includes(key)} onChange={() => toggle(key)} />
        <span><strong>{c.resource_type}</strong> #{c.record_id} — {c.summary} {c.recorded_at ? "· " + c.recorded_at : ""}</span>
      </label>; })}
      <textarea className="w-full rounded border p-2" placeholder="Mensaje de aclaración (si procede)" value={message} onChange={e => setMessage(e.target.value)} />
      <div className="flex flex-wrap gap-2">
        <button disabled={busy || chosen.length === 0} onClick={() => void decide("approve")} className="rounded bg-primary px-3 py-2 text-white disabled:opacity-50">Aprobar seleccionados y copiar</button>
        <button disabled={busy} onClick={() => void decide("reject")} className="rounded border px-3 py-2">Rechazar solicitud</button>
        <button disabled={busy || !message.trim()} onClick={() => void decide("clarification")} className="rounded border px-3 py-2">Solicitar aclaración</button>
        <button disabled={busy} onClick={() => setSelected(null)} className="rounded border px-3 py-2">Cerrar</button>
      </div>
    </section>}
    <section className="space-y-3"><h2 className="text-lg font-medium">Copias recibidas en esta clínica</h2>
      {imports.length === 0 ? <p className="text-sm text-muted-foreground">No hay registros importados para la clínica activa.</p> : imports.map(r =>
        <details key={r.id} className="rounded border p-3 text-sm"><summary className="cursor-pointer font-medium">{r.source_resource_type} · origen #{r.source_tenant_id} · registro #{r.source_record_id}</summary>
          <p className="mt-2 break-all text-xs">SHA-256: {r.checksum_sha256}</p><pre className="mt-2 max-h-64 overflow-auto whitespace-pre-wrap">{JSON.stringify(r.payload, null, 2)}</pre>
          <p className="mt-2 text-xs text-muted-foreground">Aprobado por usuario #{String(r.provenance.approved_by_user_id)} · {r.imported_at}</p></details>)}
    </section>
  </div>;
}
