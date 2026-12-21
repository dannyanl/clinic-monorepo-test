import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, FileText, FolderOpen, UploadCloud } from "lucide-react";
import { getMyPatient } from "../../services/patients";
import { listAppointments } from "../../services/appointments";
import { downloadPatientDocument, listPatientDocuments, uploadPatientDocument } from "../../services/patientDocuments";
import { Spinner } from "../../components/ui/Spinner";

function formatSize(bytes?: number) {
  if (!bytes) return "Tamaño no disponible";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export default function PatientDocuments() {
  const queryClient = useQueryClient();
  const fileRef = useRef<HTMLInputElement>(null);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [documentDate, setDocumentDate] = useState("");
  const [appointmentId, setAppointmentId] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState("");

  const patient = useQuery({ queryKey: ["patient", "me"], queryFn: getMyPatient, staleTime: 30_000 });
  const appointments = useQuery({
    queryKey: ["patient-documents", "appointments"],
    queryFn: () => listAppointments({ page_size: 100 }),
    enabled: !!patient.data?.id,
  });
  const documents = useQuery({
    queryKey: ["patient-documents", patient.data?.id],
    queryFn: () => listPatientDocuments(patient.data!.id),
    enabled: !!patient.data?.id,
    staleTime: 30_000,
  });

  const upload = useMutation({
    mutationFn: () => {
      if (!patient.data || !file) throw new Error("Selecciona un archivo.");
      return uploadPatientDocument(patient.data.id, file, title, description, documentDate, appointmentId ? Number(appointmentId) : null);
    },
    onSuccess: async () => {
      setTitle(""); setDescription(""); setDocumentDate(""); setAppointmentId(""); setFile(null);
      if (fileRef.current) fileRef.current.value = "";
      await queryClient.invalidateQueries({ queryKey: ["patient-documents", patient.data?.id] });
    },
    onError: (e: any) => setError(e?.response?.data?.detail ?? e.message ?? "No se pudo subir el documento."),
  });

  const download = useMutation({
    mutationFn: async (doc: { id: number; file_name: string }) => {
      const blob = await downloadPatientDocument(doc.id);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url; anchor.download = doc.file_name; anchor.click();
      URL.revokeObjectURL(url);
    },
    onError: () => setError("No se pudo descargar el documento."),
  });

  if (patient.isLoading) return <div className="p-8 flex justify-center"><Spinner /></div>;
  if (patient.isError || !patient.data) return <div className="p-8"><div className="card text-sm text-rose-600">No se pudo cargar tu expediente de paciente.</div></div>;

  return (
    <div className="page-shell max-w-5xl space-y-6">
      <header>
        <h1 className="text-3xl font-extrabold">Mis documentos médicos</h1>
        <p className="text-sm text-ink-500 mt-1">Documentos de tu expediente; puedes vincularlos a una cita cuando corresponda.</p>
      </header>

      <section className="card space-y-4">
        <div className="flex items-center gap-2 font-bold"><UploadCloud className="w-5 h-5 text-brand-600" /> Añadir documento</div>
        <form className="grid md:grid-cols-2 gap-3" onSubmit={e => { e.preventDefault(); setError(""); upload.mutate(); }}>
          <label className="text-sm">Título *
            <input className="input mt-1" required maxLength={255} value={title} onChange={e => setTitle(e.target.value)} placeholder="Ej. Resultado de laboratorio" />
          </label>
          <label className="text-sm">Fecha del documento
            <input className="input mt-1" type="date" value={documentDate} onChange={e => setDocumentDate(e.target.value)} />
          </label>
          <label className="text-sm">Cita relacionada (opcional)
            <select className="select mt-1 w-full" value={appointmentId} onChange={e => setAppointmentId(e.target.value)}>
              <option value="">Solo expediente del paciente</option>
              {(appointments.data ?? []).map(item => <option key={item.id} value={item.id}>{new Date(item.starts_at).toLocaleString()} · Cita #{item.id}</option>)}
            </select>
            {appointments.isError && <span className="mt-1 block text-xs text-rose-600">No se pudieron cargar las citas relacionadas.</span>}
          </label>
          <label className="text-sm md:col-span-2">Descripción
            <textarea className="input mt-1" rows={2} maxLength={10000} value={description} onChange={e => setDescription(e.target.value)} />
          </label>
          <label className="text-sm md:col-span-2">Archivo (PDF, JPG, PNG, WEBP o DOCX)
            <input ref={fileRef} className="input mt-1" type="file" accept=".pdf,.jpg,.jpeg,.png,.webp,.docx" required onChange={e => setFile(e.target.files?.[0] ?? null)} />
          </label>
          <div className="md:col-span-2 flex items-center justify-between gap-3 flex-wrap">
            <p className="text-xs text-ink-500">El servidor valida el formato y limita el tamaño de subida.</p>
            <button className="btn-primary" type="submit" disabled={upload.isPending || !file || !title.trim()}>
              {upload.isPending ? "Subiendo…" : "Subir documento"}
            </button>
          </div>
        </form>
        {error && <p role="alert" className="text-sm text-rose-600">{error}</p>}
        {upload.isSuccess && <p className="text-sm text-emerald-700">Documento subido correctamente.</p>}
      </section>

      <section className="card p-0 overflow-hidden">
        <div className="p-4 border-b border-ink-100 flex items-center gap-2 font-bold"><FolderOpen className="w-5 h-5" /> Documentos disponibles</div>
        {documents.isLoading ? <div className="p-8 flex justify-center"><Spinner /></div> :
          documents.isError ? <p className="p-5 text-sm text-rose-600">No se pudieron cargar tus documentos.</p> :
          !documents.data?.length ? <div className="p-10 text-center text-ink-500"><FileText className="w-9 h-9 mx-auto mb-2 opacity-40" /><p>No tienes documentos cargados.</p></div> :
          <ul className="divide-y divide-ink-100">
            {documents.data.map(doc => <li key={doc.id} className="p-4 flex items-center gap-3">
              <FileText className="w-5 h-5 text-brand-600 flex-shrink-0" />
              <div className="min-w-0 flex-1">
                <p className="font-semibold truncate">{doc.title}</p>
                <p className="text-xs text-ink-500 truncate">{doc.file_name} · {formatSize(doc.file_size)} · {doc.document_date ? new Date(doc.document_date).toLocaleDateString() : new Date(doc.created_at).toLocaleDateString()}</p>
                {doc.description && <p className="text-xs text-ink-500 mt-1">{doc.description}</p>}
                {doc.appointment_id && <p className="text-xs text-brand-700 mt-1">Cita relacionada #{doc.appointment_id}</p>}
              </div>
              <button className="btn-secondary btn-sm" onClick={() => download.mutate({id: doc.id, file_name: doc.file_name})} disabled={download.isPending} aria-label={`Descargar ${doc.title}`}><Download className="w-4 h-4" /></button>
            </li>)}
          </ul>}
      </section>
    </div>
  );
}
