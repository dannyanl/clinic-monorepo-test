import { useEffect, useState, FormEvent } from "react";
import { useNavigate, useParams, Link } from "react-router-dom";
import { CheckCircle, XCircle, AlertTriangle, HelpCircle, Loader2, Stethoscope, Building2, Clock, Search } from "lucide-react";
import { verifyCertificate, CertificateVerifyResult } from "../../services/verifyCertificate";

const STATUS_CONFIG: Record<string, { icon: any; color: string; bg: string; border: string; title: string; subtitle: string }> = {
  valid: {
    icon: CheckCircle,
    color: "text-emerald-600",
    bg: "bg-emerald-50",
    border: "border-emerald-200",
    title: "Certificado auténtico y vigente",
    subtitle: "Este certificado fue emitido por un profesional habilitado y no ha expirado.",
  },
  expired: {
    icon: AlertTriangle,
    color: "text-amber-600",
    bg: "bg-amber-50",
    border: "border-amber-200",
    title: "Certificado auténtico pero vencido",
    subtitle: "El período de validez de este certificado ya finalizó.",
  },
  revoked: {
    icon: XCircle,
    color: "text-rose-600",
    bg: "bg-rose-50",
    border: "border-rose-200",
    title: "Certificado revocado",
    subtitle: "Este certificado fue anulado por la clínica emisora y no tiene validez.",
  },
  not_found: {
    icon: HelpCircle,
    color: "text-ink-500",
    bg: "bg-ink-50",
    border: "border-ink-200",
    title: "Número de serie no encontrado",
    subtitle: "No existe ningún certificado con ese número de serie. Verificá que esté bien escrito.",
  },
};

export default function VerifyCertificate() {
  const { serial: serialParam } = useParams();
  const navigate = useNavigate();
  const [serial, setSerial] = useState(serialParam ?? "");
  const [result, setResult] = useState<CertificateVerifyResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState("");

  const runVerify = async (value: string) => {
    const trimmed = value.trim();
    if (!trimmed) return;
    setLoading(true);
    setErr("");
    setResult(null);
    try {
      const data = await verifyCertificate(trimmed);
      setResult(data);
    } catch (e: any) {
      setErr(e?.response?.data?.detail || "No se pudo verificar el certificado. Intentá nuevamente.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (serialParam) runVerify(serialParam);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [serialParam]);

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!serial.trim()) return;
    navigate(`/verify-certificate/${encodeURIComponent(serial.trim().toUpperCase())}`);
  };

  const cfg = result ? STATUS_CONFIG[result.status] ?? STATUS_CONFIG.not_found : null;
  const Icon = cfg?.icon;

  return (
    <div className="min-h-screen bg-ink-50 flex items-center justify-center p-4">
      <div className="w-full max-w-xl animate-fade-in">
        <div className="text-center mb-6">
          <Link to="/" className="flex items-center justify-center gap-2 mb-2">
            <div className="w-10 h-10 rounded-xl bg-brand-gradient grid place-items-center shadow-md">
              <svg viewBox="0 0 24 24" className="w-5 h-5 text-white" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round">
                <path d="M12 5v14M5 12h14" />
              </svg>
            </div>
            <span className="font-display text-2xl font-extrabold">Clinix</span>
          </Link>
          <p className="text-sm text-ink-500">Verificador público de certificados médicos</p>
        </div>

        <form onSubmit={onSubmit} className="card flex gap-2 mb-6">
          <input
            className="input flex-1"
            placeholder="Número de serie, ej: CERT-A1B2C3D4"
            value={serial}
            onChange={(e) => setSerial(e.target.value.toUpperCase())}
            autoFocus
          />
          <button type="submit" className="btn-primary flex items-center gap-2 whitespace-nowrap" disabled={loading}>
            {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Search className="w-4 h-4" />}
            Verificar
          </button>
        </form>

        {err && (
          <div className="card text-center py-8 space-y-3">
            <XCircle className="w-10 h-10 text-rose-500 mx-auto" />
            <p className="text-sm text-ink-600">{err}</p>
          </div>
        )}

        {result && cfg && (
          <div className="card space-y-6">
            <div className={`flex items-center gap-3 p-4 ${cfg.bg} border ${cfg.border} rounded-xl`}>
              <div className={`w-10 h-10 rounded-full ${cfg.bg} grid place-items-center flex-shrink-0`}>
                <Icon className={`w-6 h-6 ${cfg.color}`} />
              </div>
              <div>
                <div className={`font-extrabold text-lg ${cfg.color}`}>{cfg.title}</div>
                <div className="text-sm text-ink-500">{cfg.subtitle}</div>
              </div>
            </div>

            <div className="text-center text-xs uppercase tracking-wider text-ink-400 font-bold">
              Serie verificada: <span className="text-ink-700 font-mono">{result.serial_number}</span>
            </div>

            {result.found && (
              <div className="grid sm:grid-cols-2 gap-4">
                {result.tenant_name && (
                  <div className="bg-ink-50 rounded-xl p-4 space-y-1">
                    <div className="flex items-center gap-2 text-xs font-bold text-ink-500 uppercase tracking-wider mb-2">
                      <Building2 className="w-3.5 h-3.5" /> Institución emisora
                    </div>
                    <div className="font-bold text-ink-800">{result.tenant_name}</div>
                  </div>
                )}
                {result.doctor_name && (
                  <div className="bg-ink-50 rounded-xl p-4 space-y-1">
                    <div className="flex items-center gap-2 text-xs font-bold text-ink-500 uppercase tracking-wider mb-2">
                      <Stethoscope className="w-3.5 h-3.5" /> Profesional
                    </div>
                    <div className="font-bold text-ink-800">Dr/a. {result.doctor_name}</div>
                  </div>
                )}
                {result.certificate_type_label && (
                  <div className="bg-ink-50 rounded-xl p-4 space-y-1 sm:col-span-2">
                    <div className="text-xs font-bold text-ink-500 uppercase tracking-wider mb-2">Tipo de certificado</div>
                    <div className="font-bold text-ink-800">{result.certificate_type_label}</div>
                  </div>
                )}
              </div>
            )}

            {result.found && (result.issued_at || result.expires_at) && (
              <div className="flex flex-col gap-1 text-sm text-ink-500">
                {result.issued_at && (
                  <div className="flex items-center gap-2">
                    <Clock className="w-4 h-4 text-ink-400" />
                    Emitido: {new Date(result.issued_at).toLocaleDateString("es-AR")}
                  </div>
                )}
                {result.expires_at && (
                  <div className="flex items-center gap-2">
                    <Clock className="w-4 h-4 text-ink-400" />
                    Vence: {new Date(result.expires_at).toLocaleDateString("es-AR")}
                  </div>
                )}
              </div>
            )}

            <p className="text-xs text-ink-400 text-center border-t border-ink-100 pt-4">
              Por privacidad del paciente, este verificador nunca muestra nombre, DNI ni contenido médico.
              Solo confirma autenticidad y vigencia.
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
