import { useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import { useAuth } from "../../hooks/useAuth";
import {
  createRecordTransfer, decideRecordTransfer, getImportedRecords, getMyRecordTransfers,
  getTransferCandidates, getTransferInbox, getMyClinics, getClinicalImportedRecords,
  approveTransferredAttachment, getTransferredAttachments, getPendingTransferredAttachments, downloadTransferredAttachment,
  type ImportedRecord, type PatientClinic, type TransferCandidate, type TransferRequest, type TransferredAttachment, type PendingTransferredAttachment,
} from "../../services/patientRecordTransfers";

export default function PatientRecordTransfers() {
  const { user } = useAuth();
  const location = useLocation();
  const isPatient = user?.role === "patient";
  const isPatientRoute = location.pathname.startsWith("/my-record-transfers");
  const [destination, setDestination] = useState("");
  const [clinics, setClinics] = useState<PatientClinic[]>([]);
  const [reason, setReason] = useState("");
  const [consent, setConsent] = useState(false);
  const [mine, setMine] = useState<TransferRequest[]>([]);
  const [inbox, setInbox] = useState<TransferRequest[]>([]);
  const [canReviewOrigin, setCanReviewOrigin] = useState(false);
  const [imports, setImports] = useState<ImportedRecord[]>([]);
  const [clinicalImports, setClinicalImports] = useState<ImportedRecord[]>([]);
  const [transferredAttachments, setTransferredAttachments] = useState<TransferredAttachment[]>([]);
  const [pendingAttachments, setPendingAttachments] = useState<PendingTransferredAttachment[]>([]);
  const [candidateOffset, setCandidateOffset] = useState(0);
  const [candidateTotal, setCandidateTotal] = useState(0);
  const [candidateHasMore, setCandidateHasMore] = useState(false);
  const [selected, setSelected] = useState<number | null>(null);
  const selectedRequest = inbox.find((r) => r.id === selected);
  const [candidates, setCandidates] = useState<TransferCandidate[]>([]);
  const [chosen, setChosen] = useState<string[]>([]);
  const [reviewed, setReviewed] = useState<string[]>([]);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function refresh() {
    setError("");
    if (isPatient) {
      const results = await Promise.allSettled([getMyRecordTransfers(), getImportedRecords(), getMyClinics(), getTransferredAttachments()]);
      if (results[0].status === "fulfilled") setMine(results[0].value);
      if (results[1].status === "fulfilled") setImports(results[1].value);
      if (results[2].status === "fulfilled") setClinics(results[2].value);
      if (results[3].status === "fulfilled") setTransferredAttachments(results[3].value);
      const failed = results.find((r) => r.status === "rejected") as PromiseRejectedResult | undefined;
      if (failed) setError(failed.reason?.response?.data?.detail || "No se pudo cargar la información de transferencias.");
      return;
    }
    const attachmentRequest = user?.role === "admin" || user?.role === "doctor" ? getTransferredAttachments() : Promise.resolve([] as TransferredAttachment[]);
    const results = await Promise.allSettled([getTransferInbox(), getClinicalImportedRecords(), attachmentRequest, getPendingTransferredAttachments()]);
    if (results[0].status === "fulfilled") {
      setInbox(results[0].value);
      setCanReviewOrigin(true);
    } else {
      setInbox([]);
      setCanReviewOrigin(false);
      const err = results[0].reason;
      if (err?.response?.status !== 403) {
        setError(err?.response?.data?.detail || "No se pudo cargar la bandeja de transferencias.");
      }
    }
    if (results[1].status === "fulfilled") setClinicalImports(results[1].value);
    else {
      setClinicalImports([]);
      const err = results[1].reason;
      if (err?.response?.status !== 403) {
        setError(err?.response?.data?.detail || "No se pudieron cargar los expedientes autorizados.");
      }
    }
    if (results[2].status === "fulfilled") setTransferredAttachments(results[2].value);
    else setTransferredAttachments([]);
    if (results[3].status === "fulfilled") setPendingAttachments(results[3].value);
    else setPendingAttachments([]);
  }

  useEffect(() => { void refresh(); }, [isPatient]);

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
    setSelected(id); setChosen([]); setReviewed([]); setCandidates([]); setCandidateOffset(0); setCandidateTotal(0); setCandidateHasMore(false); setError(""); setBusy(true);
    try {
      const page = await getTransferCandidates(id, 0);
      setCandidates(page.items); setCandidateOffset(page.items.length);
      setCandidateTotal(page.total); setCandidateHasMore(page.has_more);
    }
    catch (err: any) { setSelected(null); setError(err?.response?.data?.detail || "No se pudieron cargar los registros."); }
    finally { setBusy(false); }
  }

  async function decide(decision: "approve" | "reject" | "clarification") {
    if (selected === null) return;
    setBusy(true); setError("");
    try {
      await decideRecordTransfer(selected, {
        decision,
        selections: decision === "approve"
          ? candidates.filter(c => chosen.includes(c.resource_type + ":" + c.record_id))
              .map(c => ({ resource_type: c.resource_type, record_id: c.record_id,
                preview_checksum: c.preview_checksum }))
          : [],
        message: decision === "clarification" ? message : undefined,
      });
      let failedAttachmentCount = 0;
      if (decision === "approve") {
        const approvedDocuments = candidates.filter(c => c.resource_type === "patient_document" && chosen.includes(c.resource_type + ":" + c.record_id));
        const attachmentResults = await Promise.allSettled(approvedDocuments.map(c => approveTransferredAttachment(selected, Number(c.record_id))));
        failedAttachmentCount = attachmentResults.filter(result => result.status === "rejected").length;
      }
      setSelected(null); setCandidates([]); setChosen([]); setReviewed([]); setCandidateOffset(0); setCandidateTotal(0); setCandidateHasMore(false); setMessage("");
      await refresh();
      if (failedAttachmentCount > 0) setError("Los metadatos clínicos se aprobaron, pero falló la copia de " + failedAttachmentCount + " archivo(s). Quedaron en la bandeja de adjuntos pendientes.");
    } catch (err: any) { setError(err?.response?.data?.detail || "No se pudo procesar la decisión."); }
    finally { setBusy(false); }
  }

  async function loadMoreCandidates() {
    if (selected === null || busy || !candidateHasMore) return;
    setBusy(true); setError("");
    try {
      const page = await getTransferCandidates(selected, candidateOffset);
      setCandidates(old => [...old, ...page.items]);
      setCandidateOffset(candidateOffset + page.items.length);
      setCandidateTotal(page.total); setCandidateHasMore(page.has_more);
    } catch (err: any) {
      setError(err?.response?.data?.detail || "No se pudieron cargar más registros.");
    } finally { setBusy(false); }
  }

  const toggle = (key: string) => setChosen(old => old.includes(key) ? old.filter(x => x !== key) : [...old, key]);

  async function retryAttachmentCopy(item: PendingTransferredAttachment) {
    if (busy) return;
    setBusy(true); setError("");
    try {
      await approveTransferredAttachment(item.request_id, item.document_id);
      await refresh();
    } catch (err: any) {
      setError(err?.response?.data?.detail || "No se pudo reintentar la copia del adjunto.");
    } finally { setBusy(false); }
  }

  async function downloadAttachment(id: number, fileName: string) {
    try { await downloadTransferredAttachment(id, fileName); }
    catch (err: any) { setError(err?.response?.data?.detail || "No se pudo descargar el archivo médico."); }
  }

  if (!user) return null;
  if (isPatientRoute && !isPatient) return <div className="p-6 text-sm" role="alert">Esta sección está reservada a la cuenta del paciente.</div>;
  if (!isPatientRoute && isPatient) return <div className="p-6 text-sm">Accede a la transferencia de tu expediente desde <a className="underline" href="/my-record-transfers">Mi expediente</a>.</div>;

  return <div className="mx-auto max-w-5xl space-y-8 p-4">
    <header>
      <h1 className="text-2xl font-semibold">{isPatient ? "Transferencia de mi expediente" : "Solicitudes de transferencia entre redes"}</h1>
      <p className="mt-2 text-sm text-muted-foreground">
        {isPatient
          ? "Tú inicias la solicitud. La administración de la red de origen decide qué registros concretos se copian. Vincular una clínica no transfiere el expediente."
          : "Solo la administración autorizada de la red de origen puede revisar y decidir qué registros se copian. La red receptora no obtiene acceso al expediente original."}
      </p>
    </header>
    {error && <div role="alert" className="rounded border border-red-300 p-3 text-sm text-red-700">{error}</div>}

    {isPatient ? <>
      <section className="rounded-lg border p-4 space-y-3">
        <h2 className="text-lg font-medium">Solicitar transferencia</h2>
        <form onSubmit={submit} className="space-y-3">
          <label className="block text-sm">Clínica de destino
            <select className="mt-1 w-full rounded border p-2" required value={destination} onChange={e => setDestination(e.target.value)}>
              <option value="">Selecciona una clínica vinculada</option>
              {clinics.filter(c => {
                const source = clinics.find(item => item.is_active);
                if (!source) return false;
                if (source.network_id !== null) return c.network_id !== source.network_id;
                return c.tenant_id !== source.tenant_id;
              }).map(c => <option key={c.tenant_id} value={c.tenant_id}>{c.tenant_name}</option>)}
            </select>
            <span className="mt-1 block text-xs text-muted-foreground">Solo aparecen clínicas vinculadas que pertenecen a otra red. Si la clínica todavía no aparece, primero debes vincularte a ella desde tu perfil.</span>
          </label>
          <label className="block text-sm">Motivo (opcional)
            <textarea className="mt-1 w-full rounded border p-2" maxLength={1000} value={reason} onChange={e => setReason(e.target.value)} />
          </label>
          <label className="flex gap-2 text-sm items-start"><input type="checkbox" checked={consent} onChange={e => setConsent(e.target.checked)} />
            Confirmo que solicito esta transferencia y autorizo que la administración de origen revise la solicitud. Entiendo que solo se copiarán los registros y archivos médicos que esa administración seleccione y apruebe expresamente.</label>
          <button disabled={busy || !consent || !destination} className="rounded bg-primary px-4 py-2 text-white disabled:opacity-50">Enviar solicitud</button>
        </form>
      </section>
      <section className="space-y-3"><h2 className="text-lg font-medium">Mis solicitudes</h2>
        {mine.length === 0 ? <p className="text-sm text-muted-foreground">No hay solicitudes registradas.</p> : mine.map(r =>
          <div key={r.id} className="rounded border p-3 text-sm"><div className="font-medium">Solicitud #{r.id} · {r.status}</div>
            <div>Origen: {r.source_tenant_id} · Destino: {r.destination_tenant_id}</div><div>Caduca: {new Date(r.expires_at).toLocaleString()}</div>
            {r.clarification_message && <p>{r.clarification_message}</p>}</div>)}
      </section>
      <section className="space-y-3"><h2 className="text-lg font-medium">Copias recibidas en esta clínica</h2>
        {imports.length === 0 ? <p className="text-sm text-muted-foreground">No hay registros importados para la clínica activa.</p> : imports.map(r =>
          <details key={r.id} className="rounded border p-3 text-sm"><summary className="cursor-pointer font-medium">{r.source_resource_type} · origen #{r.source_tenant_id} · registro #{r.source_record_id}</summary>
            <p className="mt-2 break-all text-xs">SHA-256: {r.checksum_sha256}</p><pre className="mt-2 max-h-64 overflow-auto whitespace-pre-wrap">{JSON.stringify(r.payload, null, 2)}</pre>
            <p className="mt-2 text-xs text-muted-foreground">Aprobado por usuario #{String(r.provenance.approved_by_user_id)} · {r.imported_at}</p>{transferredAttachments.filter(a => a.transferred_record_id === r.id).map(a => <div key={a.id} className="mt-2 flex items-center justify-between gap-2 border-t pt-2"><span>{a.file_name} · {Math.ceil(a.file_size / 1024)} KB</span><button type="button" className="rounded border px-2 py-1" onClick={() => void downloadAttachment(a.id, a.file_name)}>Descargar adjunto</button></div>)}</details>)}
      </section>
    </> : <>
      {pendingAttachments.length > 0 && <section className="rounded-lg border border-amber-300 p-4 space-y-3"><h2 className="font-medium">Adjuntos aprobados pendientes de copiar</h2><p className="text-sm text-muted-foreground">La aprobación clínica ya quedó registrada. Estos archivos aún no tienen copia privada en la clínica de destino; los reintentos son idempotentes.</p>{pendingAttachments.map(item => <div key={item.request_id + ":" + item.document_id} className="flex flex-wrap items-center justify-between gap-2 border-t pt-2 text-sm"><span>{item.file_name} · solicitud #{item.request_id} · destino #{item.destination_tenant_id}</span><button type="button" disabled={busy} onClick={() => void retryAttachmentCopy(item)} className="rounded border px-3 py-2">Reintentar copia</button></div>)}</section>}
      {canReviewOrigin && <section className="space-y-3"><h2 className="text-lg font-medium">Bandeja administrativa de la red de origen</h2>
        {inbox.length === 0 ? <p className="text-sm text-muted-foreground">No hay solicitudes pendientes dentro de tus ámbitos autorizados.</p> : inbox.map(r =>
          <div key={r.id} className="flex items-center justify-between gap-3 rounded border p-3 text-sm">
            <div><div className="font-medium">Solicitud #{r.id} · {r.status}</div><div>Paciente #{r.patient_id} · destino #{r.destination_tenant_id}</div><div>Caduca: {new Date(r.expires_at).toLocaleString()}</div></div>
            <button className="rounded border px-3 py-2" disabled={busy} onClick={() => void openRequest(r.id)}>Revisar registros</button>
          </div>)}
      </section>}
      <section className="space-y-3"><h2 className="text-lg font-medium">Expedientes recibidos para atención clínica</h2>
        {clinicalImports.length === 0 ? <p className="text-sm text-muted-foreground">No hay registros importados en la clínica activa.</p> : clinicalImports.map(r =>
          <details key={r.id} className="rounded border p-3 text-sm"><summary className="cursor-pointer font-medium">Paciente #{r.patient_id} · {r.source_resource_type} · red de origen #{r.source_tenant_id}</summary>
            <p className="mt-2 text-xs text-muted-foreground">Registro de origen #{r.source_record_id} · importado {new Date(r.imported_at).toLocaleString()}</p>
            <pre className="mt-2 max-h-64 overflow-auto whitespace-pre-wrap break-words">{JSON.stringify(r.payload, null, 2)}</pre>
            <p className="mt-2 break-all text-xs text-muted-foreground">SHA-256: {r.checksum_sha256}</p>
            <p className="mt-1 text-xs text-muted-foreground">Procedencia: aprobación registrada de la red de origen. Consulta limitada a esta clínica.</p>{transferredAttachments.filter(a => a.transferred_record_id === r.id).map(a => <div key={a.id} className="mt-2 flex items-center justify-between gap-2 border-t pt-2"><span>{a.file_name} · {Math.ceil(a.file_size / 1024)} KB</span><button type="button" className="rounded border px-2 py-1" onClick={() => void downloadAttachment(a.id, a.file_name)}>Descargar adjunto</button></div>)}</details>)}
      </section>
      {selected !== null && <section className="rounded-lg border p-4 space-y-3">
        <h2 className="text-lg font-medium">Selección autorizada · Solicitud #{selected}</h2>
        <p className="text-sm text-muted-foreground">Abre e inspecciona el contenido de cada registro antes de marcarlo. La selección queda habilitada después de abrir su vista previa y la aprobación se rechazará si el registro cambia después de esta revisión. Los archivos adjuntos solo se copian cuando su documento se selecciona y aprueba explícitamente; se almacenan como una copia privada en la clínica de destino y se verifican mediante SHA-256.</p>
        <p className="text-xs text-muted-foreground">Mostrando {candidates.length} de {candidateTotal} registros disponibles.</p>
        {candidates.length === 0 ? <p className="text-sm">No hay registros disponibles para seleccionar.</p> : candidates.map(c => {
          const key = c.resource_type + ":" + c.record_id;
          return <label key={key} className="flex gap-2 border-b py-2 text-sm">
            <input type="checkbox" checked={chosen.includes(key)} disabled={!reviewed.includes(key)}
              onChange={() => toggle(key)} aria-label={`Autorizar copia de ${c.resource_type} ${c.record_id}`} />
            <span className="min-w-0 flex-1">
              <strong>{c.resource_type}</strong> #{c.record_id} — {c.summary} {c.recorded_at ? "· " + c.recorded_at : ""}
              <details className="mt-2 rounded border p-2" onToggle={(event) => {
                if (event.currentTarget.open) setReviewed(old => old.includes(key) ? old : [...old, key]);
              }}>
                <summary className="cursor-pointer font-medium">Inspeccionar contenido clínico que se copiará</summary>
                <pre className="mt-2 max-h-72 overflow-auto whitespace-pre-wrap break-words text-xs">{JSON.stringify(c.preview, null, 2)}</pre>
                <p className="mt-2 break-all text-xs text-muted-foreground">Huella de revisión: {c.preview_checksum}</p>
                <p className="mt-1 text-xs text-muted-foreground">Al abrir esta vista queda habilitada la selección de este registro.</p>
              </details>
            </span>
          </label>;
        })}
        {candidateHasMore && <button type="button" disabled={busy} onClick={() => void loadMoreCandidates()} className="rounded border px-3 py-2">Cargar siguientes 100 registros</button>}
        <textarea className="w-full rounded border p-2" maxLength={1000} placeholder="Mensaje de aclaración (si procede)" value={message} onChange={e => setMessage(e.target.value)} />
        <div className="flex flex-wrap gap-2">
          <button disabled={busy || chosen.length === 0} onClick={() => void decide("approve")} className="rounded bg-primary px-3 py-2 text-white disabled:opacity-50">Aprobar seleccionados y copiar</button>
          {selectedRequest?.status !== "approved_partially" && <>
            <button disabled={busy} onClick={() => void decide("reject")} className="rounded border px-3 py-2">Rechazar solicitud</button>
            <button disabled={busy || !message.trim()} onClick={() => void decide("clarification")} className="rounded border px-3 py-2">Solicitar aclaración</button>
          </>}
          <button disabled={busy} onClick={() => setSelected(null)} className="rounded border px-3 py-2">Cerrar</button>
        </div>
      </section>}
    </>}
  </div>;
}
