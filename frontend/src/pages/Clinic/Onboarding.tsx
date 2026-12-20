import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, Loader2, Save } from "lucide-react";
import { completeClinicOnboarding, getClinicOnboarding, type ClinicOnboarding } from "../../services/tenants";
import { useAuthStore } from "../../store/authStore";

export default function ClinicOnboardingPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const user = useAuthStore((state) => state.user);
  const [form, setForm] = useState({
    name: "", timezone: "UTC", default_currency: "USD", default_lang: "en",
    address_line: "", city: "", country: "", phone: "",
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const onboarding = useQuery({
    queryKey: ["clinic-onboarding", user?.id],
    queryFn: getClinicOnboarding,
    enabled: user?.role === "admin",
    staleTime: 30_000,
    retry: 1,
  });

  useEffect(() => {
    if (user && user.role !== "admin") {
      navigate("/dashboard", { replace: true });
      return;
    }
    const data = onboarding.data as ClinicOnboarding | undefined;
    if (!data) return;
    setForm({
      name: data.name, timezone: data.timezone, default_currency: data.default_currency,
      default_lang: data.default_lang, address_line: data.address_line ?? "",
      city: data.city ?? "", country: data.country ?? "", phone: data.phone ?? "",
    });
    if (data.onboarding_completed) navigate("/dashboard", { replace: true });
  }, [user, navigate, onboarding.data]);

  useEffect(() => {
    if (onboarding.isError) setError("No se pudo cargar la configuración de la clínica.");
  }, [onboarding.isError]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    setError("");
    try {
      const updated = await completeClinicOnboarding(form);
      queryClient.setQueryData(["clinic-onboarding", user?.id], updated);
      navigate("/dashboard", { replace: true });
    } catch (err: any) {
      setError(err?.response?.data?.detail ?? "No se pudo guardar la configuración.");
    } finally {
      setSaving(false);
    }
  }

  if (user?.role === "admin" && onboarding.isLoading) return <div className="p-8 flex justify-center"><Loader2 className="animate-spin" /></div>;

  return (
    <div className="max-w-3xl mx-auto p-4 md:p-8">
      <div className="flex items-center gap-3 mb-6">
        <div className="w-12 h-12 rounded-xl bg-brand-100 text-brand-700 grid place-items-center"><Building2 /></div>
        <div>
          <h1 className="text-2xl font-extrabold">Configurá tu clínica</h1>
          <p className="text-sm text-ink-500">Completá estos datos para terminar el alta de tu organización.</p>
        </div>
      </div>
      <form onSubmit={submit} className="card p-5 md:p-7 space-y-4">
        <div>
          <label className="label">Nombre de la clínica *</label>
          <input className="input" required minLength={2} maxLength={160} value={form.name} onChange={e => setForm({...form, name:e.target.value})} />
        </div>
        <div>
          <label className="label">Zona horaria *</label>
          <input className="input" required value={form.timezone} onChange={e => setForm({...form, timezone:e.target.value})} placeholder="America/New_York" />
        </div>
        <div className="grid sm:grid-cols-2 gap-4">
          <div>
            <label className="label">Moneda *</label>
            <select className="select" value={form.default_currency} onChange={e => setForm({...form,default_currency:e.target.value})}>
              {["USD","EUR","GBP","CAD","AUD","ARS","MXN","BRL","CLP","COP","PEN","UYU"].map(code => <option key={code}>{code}</option>)}
            </select>
          </div>
          <div>
            <label className="label">Idioma *</label>
            <select className="select" value={form.default_lang} onChange={e => setForm({...form,default_lang:e.target.value})}>
              {[["es","Español"],["en","English"],["pt","Português"],["fr","Français"]].map(([code,label]) => <option key={code} value={code}>{label}</option>)}
            </select>
          </div>
        </div>
        <div><label className="label">Dirección</label><input className="input" value={form.address_line} onChange={e => setForm({...form,address_line:e.target.value})} /></div>
        <div className="grid sm:grid-cols-2 gap-4">
          <div><label className="label">Ciudad</label><input className="input" value={form.city} onChange={e => setForm({...form,city:e.target.value})} /></div>
          <div><label className="label">País</label><input className="input" value={form.country} onChange={e => setForm({...form,country:e.target.value})} /></div>
        </div>
        <div><label className="label">Teléfono</label><input className="input" value={form.phone} onChange={e => setForm({...form,phone:e.target.value})} /></div>
        {error && <div className="text-sm text-rose-700 space-y-2"><p>{error}</p>{onboarding.isError && <button type="button" className="btn-secondary" onClick={() => onboarding.refetch()}>Reintentar carga</button>}</div>}
        <button className="btn-gradient w-full" type="submit" disabled={saving || onboarding.isLoading || onboarding.isError}>
          {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />}
          Finalizar configuración
        </button>
      </form>
    </div>
  );
}
