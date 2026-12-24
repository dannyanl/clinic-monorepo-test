import { useEffect, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { User, Lock, Phone, Mail, CheckCircle, Building2, ArrowRightLeft } from "lucide-react";

import { updateMe, changePassword, getMe } from "../services/auth";
import { useAuthStore } from "../store/authStore";
import { getAllClinics } from "../services/clinics";
import {
  activatePatientClinic, getMyPatientClinics, linkPatientClinic,
} from "../services/patientClinics";

export default function Profile() {
  const user = useAuthStore((s) => s.user);
  const setUser = useAuthStore((s) => s.setUser);
  const setTokens = useAuthStore((s) => s.setTokens);
  const setActiveTenantSlug = useAuthStore((s) => s.setActiveTenantSlug);
  const [clinicToLink, setClinicToLink] = useState("");
  const [linkPassword, setLinkPassword] = useState("");
  const [clinicError, setClinicError] = useState<string | null>(null);
  const { data: patientClinics = [], isLoading: clinicsLoading, refetch: refetchClinics } = useQuery({
    queryKey: ["patient-clinics"],
    queryFn: getMyPatientClinics,
    enabled: user?.role === "patient",
  });
  const { data: allClinics = [] } = useQuery({
    queryKey: ["all-clinics"],
    queryFn: getAllClinics,
    enabled: user?.role === "patient",
  });
  useEffect(() => {
    const activeClinic = patientClinics.find((clinic) => clinic.is_active);
    if (activeClinic) setActiveTenantSlug(activeClinic.tenant_slug);
  }, [patientClinics, setActiveTenantSlug]);
  const availableClinics = allClinics.filter(
    (clinic) => !patientClinics.some((linked) => linked.tenant_id === clinic.id),
  );
  const linkClinic = useMutation({
    mutationFn: () => linkPatientClinic(Number(clinicToLink), linkPassword),
    onSuccess: async () => {
      setClinicError(null);
      setClinicToLink("");
      setLinkPassword("");
      await refetchClinics();
    },
    onError: (e: any) => setClinicError(e?.response?.data?.detail ?? "No se pudo vincular la clínica"),
  });
  const switchClinic = useMutation({
    mutationFn: (tenantId: number) => activatePatientClinic(tenantId),
    onSuccess: async (tokens) => {
      setTokens(tokens.access_token, tokens.refresh_token);
      setActiveTenantSlug(tokens.active_tenant_slug);
      const updatedUser = await getMe();
      setUser(updatedUser);
      window.location.reload();
    },
    onError: (e: any) => setClinicError(e?.response?.data?.detail ?? "No se pudo cambiar la clínica"),
  });

  const [profile, setProfile] = useState({ full_name: user?.full_name ?? "", phone: user?.phone ?? "" });
  const [pwd, setPwd] = useState({ current: "", next: "", confirm: "" });
  const [profileOk, setProfileOk] = useState(false);
  const [pwdOk, setPwdOk] = useState(false);
  const [profileErr, setProfileErr] = useState<string | null>(null);
  const [pwdErr, setPwdErr] = useState<string | null>(null);

  const saveProfile = useMutation({
    mutationFn: () => updateMe(user!.id, { full_name: profile.full_name, phone: profile.phone || undefined }),
    onSuccess: (u) => { setUser(u); setProfileOk(true); setProfileErr(null); setTimeout(() => setProfileOk(false), 3000); },
    onError: (e: any) => setProfileErr(e?.response?.data?.detail ?? "Error al guardar"),
  });

  const savePwd = useMutation({
    mutationFn: () => changePassword({ current_password: pwd.current, new_password: pwd.next }),
    onSuccess: () => { setPwdOk(true); setPwdErr(null); setPwd({ current: "", next: "", confirm: "" }); setTimeout(() => setPwdOk(false), 3000); },
    onError: (e: any) => setPwdErr(e?.response?.data?.detail ?? "Contraseña actual incorrecta"),
  });

  const pwdValid = pwd.next.length >= 8 && pwd.next === pwd.confirm && !!pwd.current;

  return (
    <div className="page-shell max-w-3xl animate-fade-in space-y-6">
      <header>
        <h1 className="text-3xl font-extrabold">Mi perfil</h1>
        <p className="text-sm text-ink-500">Gestioná tu información personal y contraseña</p>
      </header>

      {/* Avatar + info */}
      <div className="card flex items-center gap-4">
        <div className="w-16 h-16 rounded-2xl bg-brand-gradient grid place-items-center text-white font-extrabold text-2xl shadow-lg flex-shrink-0">
          {(user?.full_name ?? user?.email ?? "U").slice(0, 1).toUpperCase()}
        </div>
        <div>
          <div className="font-extrabold text-lg">{user?.full_name}</div>
          <div className="text-sm text-ink-500 flex items-center gap-1.5"><Mail className="w-3.5 h-3.5" /> {user?.email}</div>
          <div className="mt-1">
            <span className={`badge ${
              user?.clinic_role_name ? "badge-brand" :
              user?.role === "admin" ? "badge-violet" :
              user?.role === "doctor" ? "badge-blue" :
              user?.role === "receptionist" ? "badge-green" : "badge-slate"
            }`}>
              {user?.clinic_role_name ||
                (({ admin: "Administrador", doctor: "Doctor", receptionist: "Recepcionista", patient: "Paciente" } as any)[user?.role ?? ""] ?? user?.role)}
            </span>
          </div>
        </div>
      </div>

      {/* Profile form */}
      <div className="card space-y-5">
        <h2 className="text-lg font-bold flex items-center gap-2"><User className="w-5 h-5 text-brand-600" /> Información personal</h2>
        <div className="grid sm:grid-cols-2 gap-4">
          <div>
            <label className="label">Nombre completo</label>
            <input className="input" value={profile.full_name} onChange={(e) => setProfile({ ...profile, full_name: e.target.value })} />
          </div>
          <div>
            <label className="label flex items-center gap-1"><Phone className="w-3.5 h-3.5" /> Teléfono</label>
            <input className="input" value={profile.phone} onChange={(e) => setProfile({ ...profile, phone: e.target.value })} placeholder="+54 11 5555-1234" />
          </div>
          <div className="sm:col-span-2">
            <label className="label flex items-center gap-1"><Mail className="w-3.5 h-3.5" /> Email</label>
            <input className="input bg-ink-50 text-ink-400 cursor-not-allowed" value={user?.email ?? ""} disabled />
            <p className="text-xs text-ink-400 mt-1">El email no se puede modificar.</p>
          </div>
        </div>
        {profileErr && <div className="text-sm text-rose-600 bg-rose-50 rounded-lg px-3 py-2">{profileErr}</div>}
        {profileOk && (
          <div className="flex items-center gap-2 text-sm text-emerald-700 bg-emerald-50 rounded-lg px-3 py-2">
            <CheckCircle className="w-4 h-4" /> Perfil actualizado correctamente.
          </div>
        )}
        <div className="flex justify-end">
          <button className="btn-primary" disabled={saveProfile.isPending || !profile.full_name} onClick={() => saveProfile.mutate()}>
            {saveProfile.isPending ? "Guardando…" : "Guardar cambios"}
          </button>
        </div>
      </div>

      {user?.role === "patient" && (
        <section className="card space-y-5">
          <div>
            <h2 className="text-lg font-bold flex items-center gap-2">
              <Building2 className="w-5 h-5 text-brand-600" /> Mis clínicas
            </h2>
            <p className="text-sm text-ink-500 mt-1">
              Una sola cuenta para tus clínicas. Las sedes de una misma red aparecen automáticamente.
              Al vincular otra red, compartes solamente tus datos básicos; tu historial clínico no se transfiere.
            </p>
          </div>

          <div className="space-y-3">
            {clinicsLoading ? (
              <p className="text-sm text-ink-500">Cargando clínicas…</p>
            ) : patientClinics.length === 0 ? (
              <p className="text-sm text-ink-500">Todavía no tienes clínicas vinculadas.</p>
            ) : patientClinics.map((clinic) => (
              <div key={clinic.tenant_id} className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-xl border border-ink-200 p-3">
                <div className="min-w-0">
                  <div className="font-semibold truncate">{clinic.tenant_name}</div>
                  <div className="text-xs text-ink-500">
                    {clinic.source === "network" ? "Sede de tu red" :
                      clinic.source === "home" ? "Clínica de registro" : "Vinculada por ti"}
                    {clinic.is_primary ? " · Principal" : ""}
                  </div>
                </div>
                {clinic.is_active ? (
                  <span className="badge badge-green shrink-0">Clínica activa</span>
                ) : (
                  <button
                    className="btn-secondary btn-sm shrink-0"
                    disabled={switchClinic.isPending}
                    onClick={() => { setClinicError(null); switchClinic.mutate(clinic.tenant_id); }}
                  >
                    <ArrowRightLeft className="w-4 h-4" /> Cambiar a esta clínica
                  </button>
                )}
              </div>
            ))}
          </div>

          <div className="border-t border-ink-200 pt-4 space-y-3">
            <h3 className="font-semibold">Vincular otra clínica o red</h3>
            <p className="text-xs text-ink-500">
              Confirma tu contraseña para autorizar que la clínica vea tu identidad y datos básicos.
            </p>
            <div className="grid sm:grid-cols-2 gap-3">
              <select className="input" value={clinicToLink} onChange={(e) => setClinicToLink(e.target.value)}>
                <option value="">Seleccionar clínica…</option>
                {availableClinics.map((clinic) => (
                  <option key={clinic.id} value={clinic.id}>
                    {clinic.name}{clinic.city ? ` · ${clinic.city}` : ""}
                  </option>
                ))}
              </select>
              <input
                className="input"
                type="password"
                value={linkPassword}
                onChange={(e) => setLinkPassword(e.target.value)}
                placeholder="Confirma tu contraseña"
                autoComplete="current-password"
              />
            </div>
            {clinicError && <div className="text-sm text-rose-600 bg-rose-50 rounded-lg px-3 py-2">{clinicError}</div>}
            <div className="flex justify-end">
              <button
                className="btn-primary"
                disabled={!clinicToLink || !linkPassword || linkClinic.isPending}
                onClick={() => linkClinic.mutate()}
              >
                {linkClinic.isPending ? "Vinculando…" : "Autorizar y vincular clínica"}
              </button>
            </div>
          </div>
        </section>
      )}

      {/* Password form */}
      <div className="card space-y-5">
        <h2 className="text-lg font-bold flex items-center gap-2"><Lock className="w-5 h-5 text-accent-600" /> Cambiar contraseña</h2>
        <div className="grid sm:grid-cols-2 gap-4">
          <div className="sm:col-span-2">
            <label className="label">Contraseña actual</label>
            <input className="input" type="password" value={pwd.current} onChange={(e) => setPwd({ ...pwd, current: e.target.value })} placeholder="Tu contraseña actual" />
          </div>
          <div>
            <label className="label">Nueva contraseña</label>
            <input className="input" type="password" value={pwd.next} onChange={(e) => setPwd({ ...pwd, next: e.target.value })} placeholder="Mínimo 8 caracteres" />
            {pwd.next && pwd.next.length < 8 && <p className="text-xs text-amber-600 mt-1">Mínimo 8 caracteres</p>}
          </div>
          <div>
            <label className="label">Confirmar nueva contraseña</label>
            <input className="input" type="password" value={pwd.confirm} onChange={(e) => setPwd({ ...pwd, confirm: e.target.value })} placeholder="Repetir contraseña" />
            {pwd.confirm && pwd.next !== pwd.confirm && <p className="text-xs text-rose-600 mt-1">Las contraseñas no coinciden</p>}
          </div>
        </div>
        {pwdErr && <div className="text-sm text-rose-600 bg-rose-50 rounded-lg px-3 py-2">{pwdErr}</div>}
        {pwdOk && (
          <div className="flex items-center gap-2 text-sm text-emerald-700 bg-emerald-50 rounded-lg px-3 py-2">
            <CheckCircle className="w-4 h-4" /> Contraseña actualizada correctamente.
          </div>
        )}
        <div className="flex justify-end">
          <button className="btn-primary" disabled={savePwd.isPending || !pwdValid} onClick={() => savePwd.mutate()}>
            {savePwd.isPending ? "Actualizando…" : "Actualizar contraseña"}
          </button>
        </div>
      </div>
    </div>
  );
}
