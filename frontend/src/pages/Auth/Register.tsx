import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Mail, Lock, User, Phone, Calendar, CreditCard, Stethoscope,
  Building2, ArrowRight, Check, ChevronLeft, ChevronRight, AlertCircle,
  Heart, ShieldCheck, MapPin, Loader2, Navigation,
} from "lucide-react";
import { useAuth } from "../../hooks/useAuth";
import { getAllClinics, getNearbyClinics, type ClinicLocation } from "../../services/clinics";

type Path = "patient" | "clinic";
type Step = 1 | 2 | 3;

const BLOOD_TYPES = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"];

export default function Register() {
  const { registerPatient, registerAdmin } = useAuth();
  const [path, setPath] = useState<Path | null>(null);
  const [step, setStep] = useState<Step>(1);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // ── Patient form state ──────────────────────────────────────────────────────
  const [p, setP] = useState({
    full_name: "", email: "", password: "", confirm: "",
    phone: "", dni: "", identity_country_code: "", birth_date: "",
    blood_type: "", allergies: "",
    emergency_contact: "", emergency_phone: "",
    health_insurance: "",
    selected_clinic: "" as string | number,
  });

  // Clinic selector
  const [clinics, setClinics] = useState<ClinicLocation[]>([]);
  const [clinicsLoading, setClinicsLoading] = useState(false);
  const [geoSearching, setGeoSearching] = useState(false);
  const [geoError, setGeoError] = useState<string | null>(null);

  // ── Admin form state ───────────────────────────────────────────────────────
  const [c, setC] = useState({
    full_name: "", email: "", password: "", confirm: "",
    phone: "", clinic_name: "", clinic_address: "",
    clinic_city: "", clinic_country: "", clinic_phone: "",
    clinic_lat: "", clinic_lng: "",
    timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC",
    default_currency: "USD", default_lang: "es",
  });
  const [adminStep, setAdminStep] = useState<1 | 2>(1);
  const [registrationSent, setRegistrationSent] = useState(false);

  // Load all clinics when patient path is chosen
  useEffect(() => {
    if (path === "patient") {
      setClinicsLoading(true);
      getAllClinics()
        .then(setClinics)
        .catch(() => {})
        .finally(() => setClinicsLoading(false));
    }
  }, [path]);

  async function searchNearby() {
    if (!navigator.geolocation) {
      setGeoError("Tu navegador no soporta geolocalización.");
      return;
    }
    setGeoSearching(true);
    setGeoError(null);
    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        try {
          const nearby = await getNearbyClinics(pos.coords.latitude, pos.coords.longitude);
          if (nearby.length > 0) {
            setClinics(nearby);
          } else {
            setGeoError("No se encontraron clínicas en tu zona. Mostrando todas.");
            const all = await getAllClinics();
            setClinics(all);
          }
        } catch {
          setGeoError("No se pudo buscar clínicas cercanas.");
        } finally {
          setGeoSearching(false);
        }
      },
      () => {
        setGeoError("No se pudo obtener tu ubicación. Verificá los permisos del navegador.");
        setGeoSearching(false);
      }
    );
  }

  const pwMismatchP = p.password !== p.confirm && p.confirm.length > 0;
  const pwMismatchC = c.password !== c.confirm && c.confirm.length > 0;

  async function submitPatient() {
    setError(null);
    setLoading(true);
    try {
      await registerPatient({
        full_name: p.full_name,
        email: p.email,
        password: p.password,
        phone: p.phone || undefined,
        dni: p.dni || undefined,
        identity_country_code: p.identity_country_code || undefined,
        birth_date: p.birth_date || undefined,
        tenant_id: p.selected_clinic ? Number(p.selected_clinic) : undefined,
      });
    } catch (err: any) {
      setError(err?.response?.data?.detail ?? "No se pudo crear la cuenta. Verificá los datos.");
      setStep(1);
    } finally {
      setLoading(false);
    }
  }

  async function submitAdmin() {
    setError(null);
    setLoading(true);
    try {
      await registerAdmin({
        full_name: c.full_name,
        email: c.email,
        password: c.password,
        phone: c.phone || undefined,
        clinic_name: c.clinic_name,
        clinic_address: c.clinic_address || undefined,
        clinic_city: c.clinic_city || undefined,
        clinic_country: c.clinic_country || undefined,
        clinic_phone: c.clinic_phone || undefined,
        clinic_lat: c.clinic_lat ? Number(c.clinic_lat) : undefined,
        clinic_lng: c.clinic_lng ? Number(c.clinic_lng) : undefined,
        timezone: c.timezone,
        default_currency: c.default_currency,
        default_lang: c.default_lang,
      });
      setRegistrationSent(true);
    } catch (err: any) {
      setError(err?.response?.data?.detail ?? "No se pudo crear la cuenta. Verificá los datos.");
    } finally {
      setLoading(false);
    }
  }

  function getAdminClinicCoords() {
    if (!navigator.geolocation) return;
    navigator.geolocation.getCurrentPosition((pos) => {
      setC(prev => ({
        ...prev,
        clinic_lat: String(pos.coords.latitude),
        clinic_lng: String(pos.coords.longitude),
      }));
    });
  }

  // ── Path selector ──────────────────────────────────────────────────────────
  if (!path) {
    return (
      <div className="min-h-screen bg-gradient-to-br from-brand-50 via-white to-accent-50 flex items-center justify-center p-4">
        <div className="w-full max-w-2xl animate-fade-in">
          <div className="text-center mb-10">
            <Link to="/" className="inline-flex items-center gap-2 mb-8">
              <div className="w-12 h-12 rounded-2xl bg-brand-gradient grid place-items-center shadow-lg">
                <svg viewBox="0 0 24 24" className="w-6 h-6 text-white" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round">
                  <path d="M12 5v14M5 12h14" />
                </svg>
              </div>
              <span className="font-display text-3xl font-extrabold">Clinix</span>
            </Link>
            <h1 className="text-3xl font-extrabold tracking-tight">¿Cómo querés usar Clinix?</h1>
            <p className="text-ink-500 mt-2">Elegí tu perfil para personalizar la experiencia</p>
          </div>

          <div className="grid md:grid-cols-2 gap-5">
            <button
              onClick={() => { setPath("patient"); setStep(1); }}
              className="group card text-left border-2 border-transparent hover:border-brand-400 hover:shadow-lg transition-all cursor-pointer"
            >
              <div className="w-14 h-14 rounded-2xl bg-brand-gradient grid place-items-center shadow-md mb-4">
                <Heart className="w-7 h-7 text-white" />
              </div>
              <h2 className="text-xl font-extrabold mb-2">Soy paciente</h2>
              <p className="text-sm text-ink-500 leading-relaxed">
                Quiero sacar turnos, ver mi historia clínica, recibir recordatorios y manejar mis datos de salud.
              </p>
              <ul className="mt-4 space-y-1.5 text-sm text-ink-600">
                {["Reserva de turnos online 24/7", "Historia clínica digital", "Resultados y recetas", "Carga de documentos médicos"].map(f => (
                  <li key={f} className="flex items-center gap-2">
                    <Check className="w-3.5 h-3.5 text-brand-600 flex-shrink-0" /> {f}
                  </li>
                ))}
              </ul>
              <div className="mt-5 flex items-center gap-2 text-brand-600 font-bold text-sm group-hover:gap-3 transition-all">
                Registrarme como paciente <ArrowRight className="w-4 h-4" />
              </div>
            </button>

            <button
              onClick={() => { setPath("clinic"); setAdminStep(1); }}
              className="group card text-left border-2 border-transparent hover:border-accent-400 hover:shadow-lg transition-all cursor-pointer"
            >
              <div className="w-14 h-14 rounded-2xl bg-accent-gradient grid place-items-center shadow-md mb-4">
                <Building2 className="w-7 h-7 text-white" />
              </div>
              <h2 className="text-xl font-extrabold mb-2">Soy clínica / médico</h2>
              <p className="text-sm text-ink-500 leading-relaxed">
                Quiero gestionar mi clínica, doctores, agenda, pagos, historia clínica y mucho más.
              </p>
              <ul className="mt-4 space-y-1.5 text-sm text-ink-600">
                {["Gestión de agenda y doctores", "Historia clínica electrónica", "Cobros y reportes", "Roles personalizados para el equipo"].map(f => (
                  <li key={f} className="flex items-center gap-2">
                    <Check className="w-3.5 h-3.5 text-accent-600 flex-shrink-0" /> {f}
                  </li>
                ))}
              </ul>
              <div className="mt-5 flex items-center gap-2 text-accent-600 font-bold text-sm group-hover:gap-3 transition-all">
                Crear mi clínica <ArrowRight className="w-4 h-4" />
              </div>
            </button>
          </div>

          <p className="text-center text-sm text-ink-500 mt-6">
            ¿Ya tenés cuenta? <Link to="/login" className="text-brand-600 font-semibold hover:underline">Iniciar sesión</Link>
          </p>
        </div>
      </div>
    );
  }

  // ── Patient multi-step form ────────────────────────────────────────────────
  if (path === "patient") {
    const canNext1 = p.full_name.trim().length > 1 && p.email.includes("@") && p.password.length >= 8 && p.password === p.confirm;

    return (
      <div className="min-h-screen grid lg:grid-cols-2 bg-ink-50">
        <div className="flex items-center justify-center px-4 py-12">
          <div className="w-full max-w-md">
            <button onClick={() => setPath(null)} className="flex items-center gap-1.5 text-sm text-ink-500 hover:text-ink-800 mb-6">
              <ChevronLeft className="w-4 h-4" /> Volver
            </button>

            <div className="flex items-center gap-2 mb-6">
              <div className="w-9 h-9 rounded-xl bg-brand-gradient grid place-items-center shadow">
                <Heart className="w-4 h-4 text-white" />
              </div>
              <div>
                <div className="font-extrabold">Registro de paciente</div>
                <div className="text-xs text-ink-500">Paso {step} de 3</div>
              </div>
              <div className="ml-auto flex gap-1.5">
                {[1,2,3].map(s => (
                  <div key={s} className={`h-1.5 rounded-full transition-all ${s <= step ? "bg-brand-500 w-8" : "bg-ink-200 w-4"}`} />
                ))}
              </div>
            </div>

            {step === 1 && (
              <div className="space-y-4 animate-fade-in">
                <h2 className="text-2xl font-extrabold">Datos de acceso</h2>
                <p className="text-sm text-ink-500">Con estos datos podrás iniciar sesión.</p>
                <div>
                  <label className="label">Nombre completo *</label>
                  <div className="relative"><User className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-ink-400" />
                    <input className="input pl-10" required value={p.full_name} onChange={e => setP({...p, full_name: e.target.value})} placeholder="María González" />
                  </div>
                </div>
                <div>
                  <label className="label">Email *</label>
                  <div className="relative"><Mail className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-ink-400" />
                    <input className="input pl-10" type="email" required value={p.email} onChange={e => setP({...p, email: e.target.value})} placeholder="maria@email.com" />
                  </div>
                </div>
                <div>
                  <label className="label">Teléfono</label>
                  <div className="relative"><Phone className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-ink-400" />
                    <input className="input pl-10" value={p.phone} onChange={e => setP({...p, phone: e.target.value})} placeholder="+54 11 5555-1234" />
                  </div>
                </div>
                <div>
                  <label className="label">Contraseña *</label>
                  <div className="relative"><Lock className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-ink-400" />
                    <input className="input pl-10" type="password" required minLength={8} value={p.password} onChange={e => setP({...p, password: e.target.value})} placeholder="Mínimo 12 caracteres" />
                  </div>
                  {p.password && p.password.length < 8 && <p className="text-xs text-amber-600 mt-1">Mínimo 8 caracteres</p>}
                </div>
                <div>
                  <label className="label">Confirmar contraseña *</label>
                  <div className="relative"><Lock className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-ink-400" />
                    <input className="input pl-10" type="password" required value={p.confirm} onChange={e => setP({...p, confirm: e.target.value})} placeholder="Repetir contraseña" />
                  </div>
                  {pwMismatchP && <p className="text-xs text-rose-600 mt-1">Las contraseñas no coinciden</p>}
                </div>
                {error && <div className="flex items-start gap-2 text-sm text-rose-700 bg-rose-50 border border-rose-200 rounded-lg px-3 py-2.5"><AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />{error}</div>}
                <button className="btn-gradient w-full" disabled={!canNext1} onClick={() => setStep(2)}>
                  Continuar <ChevronRight className="w-4 h-4" />
                </button>
              </div>
            )}

            {step === 2 && (
              <div className="space-y-4 animate-fade-in">
                <h2 className="text-2xl font-extrabold">Elegí tu clínica</h2>
                <p className="text-sm text-ink-500">Podés elegir una clínica ahora o hacerlo después.</p>

                <div className="flex gap-2">
                  <button
                    type="button"
                    className="btn-secondary btn-sm flex items-center gap-1.5 flex-1"
                    onClick={searchNearby}
                    disabled={geoSearching}
                  >
                    {geoSearching
                      ? <><Loader2 className="w-3.5 h-3.5 animate-spin" /> Buscando…</>
                      : <><Navigation className="w-3.5 h-3.5" /> Clínicas cerca mío</>
                    }
                  </button>
                  <button
                    type="button"
                    className="btn-secondary btn-sm flex-1"
                    onClick={() => {
                      setClinicsLoading(true);
                      getAllClinics().then(setClinics).finally(() => setClinicsLoading(false));
                    }}
                  >
                    Ver todas
                  </button>
                </div>

                {geoError && <p className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">{geoError}</p>}

                {clinicsLoading ? (
                  <div className="flex items-center gap-2 text-ink-500 text-sm"><Loader2 className="w-4 h-4 animate-spin" /> Cargando clínicas…</div>
                ) : (
                  <div>
                    <label className="label flex items-center gap-1"><MapPin className="w-3.5 h-3.5" /> Seleccioná tu clínica</label>
                    <select className="select" value={p.selected_clinic} onChange={e => setP({...p, selected_clinic: e.target.value})}>
                      <option value="">— Elegir clínica (opcional) —</option>
                      {clinics.map(cl => (
                        <option key={cl.id} value={cl.id}>
                          {cl.name}{cl.city ? ` — ${cl.city}` : ""}
                          {cl.distance_km != null ? ` (${cl.distance_km} km)` : ""}
                        </option>
                      ))}
                    </select>
                    {clinics.length === 0 && <p className="text-xs text-ink-400 mt-1">No hay clínicas disponibles.</p>}
                  </div>
                )}

                {p.selected_clinic && (
                  <div className="bg-brand-50 border border-brand-200 rounded-xl px-4 py-3 text-sm">
                    {(() => {
                      const cl = clinics.find(c => c.id === Number(p.selected_clinic));
                      if (!cl) return null;
                      return (
                        <div>
                          <div className="font-bold text-brand-800">{cl.name}</div>
                          {cl.address_line && <div className="text-brand-700">{cl.address_line}</div>}
                          {cl.city && <div className="text-brand-600">{cl.city}{cl.country ? `, ${cl.country}` : ""}</div>}
                          {cl.phone && <div className="text-brand-600">{cl.phone}</div>}
                        </div>
                      );
                    })()}
                  </div>
                )}

                <div className="flex gap-2">
                  <button className="btn-secondary flex-1" onClick={() => setStep(1)}><ChevronLeft className="w-4 h-4" /> Atrás</button>
                  <button className="btn-primary flex-1" onClick={() => setStep(3)}>Continuar <ChevronRight className="w-4 h-4" /></button>
                </div>
              </div>
            )}

            {step === 3 && (
              <div className="space-y-4 animate-fade-in">
                <h2 className="text-2xl font-extrabold">Datos personales</h2>
                <p className="text-sm text-ink-500">Opcional. Ayuda a los médicos a atenderte mejor.</p>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="label flex items-center gap-1"><CreditCard className="w-3.5 h-3.5" /> DNI</label>
                    <input className="input" value={p.dni} onChange={e => setP({...p, dni: e.target.value})} placeholder="12.345.678" />
                  </div>
                  <div>
                    <label className="label">País emisor del documento (ISO-2)</label>
                    <input className="input" maxLength={2} value={p.identity_country_code} onChange={e => setP({...p, identity_country_code: e.target.value.toUpperCase()})} placeholder="CU" />
                  </div>
                  <div>
                    <label className="label flex items-center gap-1"><Calendar className="w-3.5 h-3.5" /> Nacimiento</label>
                    <input className="input" type="date" value={p.birth_date} onChange={e => setP({...p, birth_date: e.target.value})} />
                  </div>
                  <div>
                    <label className="label">Grupo sanguíneo</label>
                    <select className="select" value={p.blood_type} onChange={e => setP({...p, blood_type: e.target.value})}>
                      <option value="">No sé</option>
                      {BLOOD_TYPES.map(b => <option key={b} value={b}>{b}</option>)}
                    </select>
                  </div>
                  <div>
                    <label className="label">Obra social</label>
                    <input className="input" value={p.health_insurance} onChange={e => setP({...p, health_insurance: e.target.value})} placeholder="OSDE, Swiss…" />
                  </div>
                </div>
                <div>
                  <label className="label">Alergias conocidas</label>
                  <input className="input" value={p.allergies} onChange={e => setP({...p, allergies: e.target.value})} placeholder="Penicilina, látex…" />
                </div>
                <div>
                  <label className="label">Contacto de emergencia</label>
                  <input className="input" value={p.emergency_contact} onChange={e => setP({...p, emergency_contact: e.target.value})} placeholder="Juan González (padre)" />
                </div>
                <div>
                  <label className="label">Teléfono de emergencia</label>
                  <input className="input" value={p.emergency_phone} onChange={e => setP({...p, emergency_phone: e.target.value})} placeholder="+54 11 5555-9876" />
                </div>
                <div className="bg-ink-50 rounded-xl p-4 text-sm text-ink-600 border border-ink-200">
                  <div className="font-semibold mb-2 text-ink-800">Resumen:</div>
                  <div className="space-y-1">
                    <div>👤 {p.full_name}</div>
                    <div>📧 {p.email}</div>
                    {p.phone && <div>📞 {p.phone}</div>}
                    {p.selected_clinic && <div>🏥 {clinics.find(c => c.id === Number(p.selected_clinic))?.name}</div>}
                    {p.blood_type && <div>🩸 {p.blood_type}</div>}
                  </div>
                </div>
                {error && <div className="flex items-start gap-2 text-sm text-rose-700 bg-rose-50 border border-rose-200 rounded-lg px-3 py-2.5"><AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />{error}</div>}
                <p className="text-xs text-ink-400">
                  Al registrarte aceptás los <Link to="/legal/terms" className="text-brand-600">Términos</Link> y la{" "}
                  <Link to="/legal/privacy" className="text-brand-600">Política de Privacidad</Link>.
                </p>
                <div className="flex gap-2">
                  <button className="btn-secondary flex-1" onClick={() => setStep(2)}><ChevronLeft className="w-4 h-4" /> Atrás</button>
                  <button className="btn-gradient flex-1" onClick={submitPatient} disabled={loading}>
                    {loading ? <><Loader2 className="w-4 h-4 animate-spin" /> Creando…</> : <><span>Crear mi cuenta</span><ArrowRight className="w-4 h-4" /></>}
                  </button>
                </div>
              </div>
            )}

            <p className="mt-6 text-sm text-ink-500 text-center">
              ¿Ya tenés cuenta? <Link to="/login" className="text-brand-600 font-semibold">Iniciar sesión</Link>
            </p>
          </div>
        </div>

        <div className="relative hidden lg:block bg-brand-gradient overflow-hidden">
          <div className="absolute inset-0 bg-grid opacity-20" />
          <div className="relative h-full flex flex-col justify-center px-12 text-white">
            <Heart className="w-12 h-12 mb-6 text-white/60" />
            <h2 className="text-3xl font-display font-extrabold leading-tight mb-4">Tu salud, siempre a mano.</h2>
            <p className="text-white/80 max-w-sm leading-relaxed">
              Gestioná tus turnos, accedé a tu historia clínica y subí tus documentos médicos desde cualquier dispositivo.
            </p>
            <div className="mt-8 space-y-3">
              {["Buscá clínicas cercanas", "Turnos online en segundos", "Historia clínica digital", "Documentos médicos seguros"].map(f => (
                <div key={f} className="flex items-center gap-2 text-white/80 text-sm">
                  <Check className="w-4 h-4 text-white/60 flex-shrink-0" /> {f}
                </div>
              ))}
            </div>
            <div className="mt-10 flex items-center gap-2 text-xs text-white/50">
              <ShieldCheck className="w-4 h-4" /> Datos cifrados · HIPAA compatible · ISO 27001
            </div>
          </div>
        </div>
      </div>
    );
  }

  // ── Admin/clinic form (2-step) ─────────────────────────────────────────────
  const canAdminStep1 = c.full_name.trim().length > 1 && c.email.includes("@") && c.password.length >= 12 && c.password === c.confirm;
  const canAdminSubmit = canAdminStep1 && c.clinic_name.trim().length > 1;

  if (registrationSent) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-ink-50 p-4">
        <div className="card max-w-lg w-full text-center p-8 space-y-4">
          <div className="mx-auto w-16 h-16 rounded-full bg-emerald-100 grid place-items-center">
            <Mail className="w-8 h-8 text-emerald-600" />
          </div>
          <h1 className="text-2xl font-extrabold">Revisá tu correo</h1>
          <p className="text-sm text-ink-600">
            Recibimos la solicitud para crear <strong>{c.clinic_name}</strong>. Enviamos un enlace a
            <strong> {c.email}</strong>. La clínica y su cuenta de administración se activarán únicamente después de verificar ese correo.
          </p>
          <p className="text-xs text-ink-500">El enlace vence en 24 horas. Si no aparece, revisá spam o solicitá otro desde la pantalla de verificación.</p>
          <Link to="/verify-email" className="btn-secondary inline-flex mx-auto">Reenviar verificación</Link>
          <Link to="/login" className="btn-gradient inline-flex mx-auto">Volver al inicio de sesión</Link>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen grid lg:grid-cols-2 bg-ink-50">
      <div className="flex items-center justify-center px-4 py-12">
        <div className="w-full max-w-md">
          <button onClick={() => setPath(null)} className="flex items-center gap-1.5 text-sm text-ink-500 hover:text-ink-800 mb-6">
            <ChevronLeft className="w-4 h-4" /> Volver
          </button>

          <div className="flex items-center gap-2 mb-8">
            <div className="w-9 h-9 rounded-xl bg-accent-gradient grid place-items-center shadow">
              <Building2 className="w-4 h-4 text-white" />
            </div>
            <div>
              <div className="font-extrabold">Registro de clínica</div>
              <div className="text-xs text-ink-500">Paso {adminStep} de 2</div>
            </div>
            <div className="ml-auto flex gap-1.5">
              {[1,2].map(s => (
                <div key={s} className={`h-1.5 rounded-full transition-all ${s <= adminStep ? "bg-accent-500 w-8" : "bg-ink-200 w-4"}`} />
              ))}
            </div>
          </div>

          {adminStep === 1 && (
            <div className="space-y-4 animate-fade-in">
              <h2 className="text-2xl font-extrabold">Datos de acceso</h2>
              <p className="text-sm text-ink-500">Creá tu cuenta de administrador.</p>
              <div>
                <label className="label">Tu nombre completo *</label>
                <div className="relative"><User className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-ink-400" />
                  <input className="input pl-10" required value={c.full_name} onChange={e => setC({...c, full_name: e.target.value})} placeholder="Dr. Carlos Rodríguez" />
                </div>
              </div>
              <div>
                <label className="label">Email *</label>
                <div className="relative"><Mail className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-ink-400" />
                  <input className="input pl-10" type="email" required value={c.email} onChange={e => setC({...c, email: e.target.value})} placeholder="admin@clinica.com" />
                </div>
              </div>
              <div>
                <label className="label">Teléfono</label>
                <div className="relative"><Phone className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-ink-400" />
                  <input className="input pl-10" value={c.phone} onChange={e => setC({...c, phone: e.target.value})} placeholder="+54 11 5555-0000" />
                </div>
              </div>
              <div>
                <label className="label">Contraseña *</label>
                <div className="relative"><Lock className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-ink-400" />
                  <input className="input pl-10" type="password" required minLength={12} value={c.password} onChange={e => setC({...c, password: e.target.value})} placeholder="Mínimo 8 caracteres" />
                </div>
              </div>
              <div>
                <label className="label">Confirmar contraseña *</label>
                <div className="relative"><Lock className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-ink-400" />
                  <input className="input pl-10" type="password" required value={c.confirm} onChange={e => setC({...c, confirm: e.target.value})} placeholder="Repetir contraseña" />
                </div>
                {pwMismatchC && <p className="text-xs text-rose-600 mt-1">Las contraseñas no coinciden</p>}
              </div>
              {error && <div className="flex items-start gap-2 text-sm text-rose-700 bg-rose-50 border border-rose-200 rounded-lg px-3 py-2.5"><AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />{error}</div>}
              <button className="btn-gradient w-full" disabled={!canAdminStep1} onClick={() => setAdminStep(2)}>
                Continuar <ChevronRight className="w-4 h-4" />
              </button>
            </div>
          )}

          {adminStep === 2 && (
            <div className="space-y-4 animate-fade-in">
              <h2 className="text-2xl font-extrabold">Datos de tu clínica</h2>
              <p className="text-sm text-ink-500">Esta información aparece en el sistema y ayuda a los pacientes a encontrarte.</p>
              <div>
                <label className="label"><Stethoscope className="w-3.5 h-3.5 inline mr-1" /> Nombre de la clínica *</label>
                <input className="input" required value={c.clinic_name} onChange={e => setC({...c, clinic_name: e.target.value})} placeholder="Clínica San Martín" />
              </div>
              <div>
                <label className="label">Dirección</label>
                <input className="input" value={c.clinic_address} onChange={e => setC({...c, clinic_address: e.target.value})} placeholder="Av. Corrientes 1234, Piso 3" />
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="label">Ciudad</label>
                  <input className="input" value={c.clinic_city} onChange={e => setC({...c, clinic_city: e.target.value})} placeholder="Buenos Aires" />
                </div>
                <div>
                  <label className="label">País</label>
                  <input className="input" value={c.clinic_country} onChange={e => setC({...c, clinic_country: e.target.value})} placeholder="Argentina" />
                </div>
              </div>
              <div>
                <label className="label">Teléfono de la clínica</label>
                <input className="input" value={c.clinic_phone} onChange={e => setC({...c, clinic_phone: e.target.value})} placeholder="+54 11 4444-5555" />
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="label">Zona horaria *</label>
                  <input className="input" required value={c.timezone} onChange={e => setC({...c, timezone: e.target.value})} placeholder="America/New_York" />
                </div>
                <div>
                  <label className="label">Moneda *</label>
                  <select className="select" value={c.default_currency} onChange={e => setC({...c, default_currency: e.target.value})}>
                    {["USD","EUR","GBP","CAD","AUD","ARS","MXN","BRL","CLP","COP","PEN","UYU"].map(code => <option key={code} value={code}>{code}</option>)}
                  </select>
                </div>
                <div>
                  <label className="label">Idioma *</label>
                  <select className="select" value={c.default_lang} onChange={e => setC({...c, default_lang: e.target.value})}>
                    {[["es","Español"],["en","English"],["pt","Português"],["fr","Français"],["de","Deutsch"],["it","Italiano"]].map(([code,label]) => <option key={code} value={code}>{label}</option>)}
                  </select>
                </div>
              </div>
              <div>
                <label className="label flex items-center gap-1"><MapPin className="w-3.5 h-3.5" /> Geolocalización (para búsqueda de pacientes)</label>
                <div className="flex gap-2">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 flex-1">
                    <input className="input" type="number" step="any" value={c.clinic_lat} onChange={e => setC({...c, clinic_lat: e.target.value})} placeholder="Latitud" />
                    <input className="input" type="number" step="any" value={c.clinic_lng} onChange={e => setC({...c, clinic_lng: e.target.value})} placeholder="Longitud" />
                  </div>
                  <button type="button" className="btn-secondary btn-sm px-3" onClick={getAdminClinicCoords} title="Usar mi ubicación actual">
                    <Navigation className="w-4 h-4" />
                  </button>
                </div>
                <p className="text-xs text-ink-400 mt-1">O usá el botón para usar tu ubicación actual.</p>
              </div>
              {error && <div className="flex items-start gap-2 text-sm text-rose-700 bg-rose-50 border border-rose-200 rounded-lg px-3 py-2.5"><AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />{error}</div>}
              <p className="text-xs text-ink-400">
                Al continuar aceptás los <Link to="/legal/terms" className="text-brand-600">Términos</Link> y la{" "}
                <Link to="/legal/privacy" className="text-brand-600">Política de Privacidad</Link>.
              </p>
              <div className="flex gap-2">
                <button className="btn-secondary flex-1" onClick={() => setAdminStep(1)}><ChevronLeft className="w-4 h-4" /> Atrás</button>
                <button className="btn-gradient flex-1" disabled={loading || !canAdminSubmit} onClick={submitAdmin}>
                  {loading ? <><Loader2 className="w-4 h-4 animate-spin" /> Creando…</> : <><span>Crear mi clínica</span><ArrowRight className="w-4 h-4" /></>}
                </button>
              </div>
            </div>
          )}

          <p className="mt-6 text-sm text-ink-500 text-center">
            ¿Ya tenés cuenta? <Link to="/login" className="text-brand-600 font-semibold">Iniciar sesión</Link>
          </p>
        </div>
      </div>

      <div className="relative hidden lg:block bg-accent-gradient overflow-hidden">
        <div className="absolute inset-0 bg-grid opacity-20" />
        <div className="relative h-full flex flex-col justify-center px-12 text-white">
          <Building2 className="w-12 h-12 mb-6 text-white/60" />
          <h2 className="text-3xl font-display font-extrabold leading-tight mb-4">Todo tu equipo médico, en una sola plataforma.</h2>
          <p className="text-white/80 max-w-sm leading-relaxed">
            Gestión de doctores, pacientes, turnos, cobros, historia clínica y reportes — todo integrado y en tiempo real.
          </p>
          <ul className="mt-8 space-y-3 text-white/90">
            {["Agenda multi-doctor y multi-sede", "Roles personalizados para el equipo", "Historia clínica electrónica", "Cobros e informes financieros", "Pacientes te encuentran por geolocalización"].map(f => (
              <li key={f} className="flex items-center gap-2 text-sm">
                <Check className="w-4 h-4 text-white/60 flex-shrink-0" /> {f}
              </li>
            ))}
          </ul>
          <div className="mt-10 flex items-center gap-2 text-xs text-white/50">
            <ShieldCheck className="w-4 h-4" /> Datos cifrados · HIPAA compatible · ISO 27001
          </div>
        </div>
      </div>
    </div>
  );
}
