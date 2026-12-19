import { useEffect, useState } from "react";
import api from "../../services/api";
import {
  createDataRequest,
  listMyDataRequests,
  type DataRequest,
  type DataRequestKind,
} from "../../services/compliance";
import { Download, FileDown, RefreshCw, ShieldCheck } from "lucide-react";

const STATUS_LABEL: Record<string, string> = {
  pending: "Pendiente",
  in_review: "En revisión",
  approved: "Aprobada",
  completed: "Completada",
  rejected: "Rechazada",
  retained: "Acceso revocado; datos conservados",
};

export default function DataExportRequest() {
  const [requests, setRequests] = useState<DataRequest[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [fullName, setFullName] = useState("");
  const [phone, setPhone] = useState("");
  const [dni, setDni] = useState("");

  async function loadRequests() {
    try {
      setRequests(await listMyDataRequests());
    } catch {
      setError("No se pudieron cargar tus solicitudes.");
    }
  }

  useEffect(() => { void loadRequests(); }, []);

  async function instantExport() {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const response = await api.get("/compliance/me/data-export.json");
      const blob = new Blob([JSON.stringify(response.data, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "mis-datos-clinix.json";
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
      setMessage("La exportación se generó correctamente.");
    } catch (e: any) {
      setError(e?.response?.data?.detail ?? "No se pudo generar la exportación.");
    } finally {
      setBusy(false);
    }
  }

  async function downloadApproved(requestId: number) {
    setBusy(true);
    setError(null);
    try {
      const response = await api.get("/compliance/me/data-export.json", { params: { request_id: requestId } });
      const blob = new Blob([JSON.stringify(response.data, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `mis-datos-clinix-${requestId}.json`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
      await loadRequests();
      setMessage(`La solicitud #${requestId} se descargó y quedó completada.`);
    } catch (e: any) {
      setError(e?.response?.data?.detail ?? "No se pudo descargar la exportación aprobada.");
    } finally {
      setBusy(false);
    }
  }

  async function submit(kind: DataRequestKind, requested_changes?: Record<string, unknown>) {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const result = await createDataRequest({ kind, requested_changes });
      setMessage(`Solicitud #${result.id} registrada. Estado: ${STATUS_LABEL[result.status] ?? result.status}.`);
      await loadRequests();
      if (kind === "rectification") {
        setFullName("");
        setPhone("");
        setDni("");
      }
    } catch (e: any) {
      setError(e?.response?.data?.detail ?? "No se pudo registrar la solicitud.");
    } finally {
      setBusy(false);
    }
  }

  function submitRectification() {
    const changes: Record<string, unknown> = {};
    if (fullName.trim()) changes.full_name = fullName.trim();
    if (phone.trim()) changes.phone = phone.trim();
    if (dni.trim()) changes.dni = dni.trim();
    if (!Object.keys(changes).length) {
      setError("Introduce al menos un dato que quieras corregir.");
      return;
    }
    void submit("rectification", changes);
  }

  return (
    <div className="p-4 md:p-8 max-w-4xl mx-auto space-y-5">
      <header>
        <h1 className="text-2xl font-extrabold">Privacidad y mis datos</h1>
        <p className="text-sm text-ink-500">
          Consulta, exporta o solicita la corrección o supresión de tus datos. La clínica revisará cada solicitud según las normas aplicables y sus obligaciones de conservación.
        </p>
      </header>

      <section className="card">
        <div className="flex flex-col sm:flex-row sm:items-center gap-4">
          <Download className="w-7 h-7 text-brand-600 shrink-0" />
          <div className="flex-1">
            <h2 className="font-bold">Exportar mis datos</h2>
            <p className="text-sm text-ink-600">
              Descarga tu perfil, citas, historia clínica, documentos, consentimientos, pagos y solicitudes de privacidad.
            </p>
          </div>
          <button className="btn-primary" onClick={instantExport} disabled={busy}>
            {busy ? "Procesando…" : "Descargar JSON"}
          </button>
        </div>
      </section>

      <section className="card space-y-3">
        <div className="flex items-center gap-2">
          <ShieldCheck className="w-5 h-5 text-brand-600" />
          <h2 className="font-bold">Solicitar corrección de datos</h2>
        </div>
        <p className="text-sm text-ink-500">
          Puedes solicitar cambios en tus datos de identidad y contacto. Las correcciones de diagnósticos o notas clínicas requieren un procedimiento clínico separado y no se modifican desde aquí.
        </p>
        <div className="grid sm:grid-cols-2 gap-3">
          <label className="text-sm">Nombre completo
            <input className="input mt-1" value={fullName} onChange={(e) => setFullName(e.target.value)} maxLength={255} />
          </label>
          <label className="text-sm">Teléfono
            <input className="input mt-1" value={phone} onChange={(e) => setPhone(e.target.value)} maxLength={40} />
          </label>
          <label className="text-sm">Documento de identidad
            <input className="input mt-1" value={dni} onChange={(e) => setDni(e.target.value)} maxLength={40} />
          </label>
        </div>
        <button className="btn-secondary" onClick={submitRectification} disabled={busy}>
          Solicitar corrección
        </button>
      </section>

      <section className="card space-y-3">
        <div className="flex items-center gap-3">
          <FileDown className="w-6 h-6 text-accent-600" />
          <div>
            <h2 className="font-bold">Solicitudes formales</h2>
            <p className="text-sm text-ink-500">La solicitud queda registrada para revisión por el administrador de la clínica.</p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <button className="btn-secondary" onClick={() => void submit("export")} disabled={busy}>Solicitar exportación revisada</button>
          <button className="btn-danger" onClick={() => {
            if (window.confirm("Si se aprueba, se desactivará tu acceso. Los registros clínicos, consentimientos, facturas y auditorías podrán conservarse cuando exista una obligación aplicable. ¿Deseas continuar?")) {
              void submit("delete");
            }
          }} disabled={busy}>Solicitar supresión / cierre</button>
        </div>
        <p className="text-xs text-ink-500">
          La aprobación de una solicitud de supresión revoca el acceso y oculta el perfil de los flujos ordinarios; no elimina automáticamente historias clínicas, consentimientos firmados, facturación ni auditorías.
        </p>
      </section>

      <section className="card space-y-3">
        <div className="flex items-center justify-between gap-3">
          <h2 className="font-bold">Historial de solicitudes</h2>
          <button className="btn-secondary btn-sm flex items-center gap-2" onClick={() => void loadRequests()} disabled={busy}>
            <RefreshCw className="w-3.5 h-3.5" /> Actualizar
          </button>
        </div>
        {requests.length === 0 ? (
          <p className="text-sm text-ink-500">Todavía no tienes solicitudes registradas.</p>
        ) : requests.map((item) => (
          <div key={item.id} className="border-t border-ink-100 pt-3 flex flex-wrap items-center justify-between gap-2 text-sm">
            <div>
              <p className="font-semibold">#{item.id} · {item.kind === "delete" ? "Supresión / cierre" : item.kind === "rectification" ? "Corrección" : "Exportación"}</p>
              <p className="text-xs text-ink-500">{new Date(item.created_at).toLocaleString()}</p>
              {item.decision_notes && <p className="text-xs text-ink-500 mt-1">{item.decision_notes}</p>}
            </div>
            <div className="flex items-center gap-2">
              <span className="badge-blue">{STATUS_LABEL[item.status] ?? item.status}</span>
              {item.kind === "export" && item.status === "approved" && (
                <button className="btn-primary btn-sm" onClick={() => void downloadApproved(item.id)} disabled={busy}>
                  Descargar
                </button>
              )}
            </div>
          </div>
        ))}
      </section>

      {error && <div role="alert" className="rounded-lg bg-rose-50 text-rose-700 px-3 py-2 text-sm">{error}</div>}
      {message && <div role="status" className="rounded-lg bg-emerald-50 text-emerald-800 px-3 py-2 text-sm">{message}</div>}
    </div>
  );
}
