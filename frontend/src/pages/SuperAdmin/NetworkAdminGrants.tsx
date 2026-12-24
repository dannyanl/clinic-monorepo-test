import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ShieldCheck, RefreshCw, UserPlus, Ban } from "lucide-react";
import { api } from "../../services/api";

type Scope = "network" | "tenant";
interface NetworkOption { id: number; name: string; tenant_count: number; }
interface ClinicOption { id: number; name: string; slug: string; status: string; }
interface Grant {
  id: number; user_id: number; user_email: string; user_name: string; user_role: string;
  network_id: number | null; network_name: string | null;
  tenant_id: number | null; tenant_name: string | null;
  is_active: boolean; created_at: string;
}

export default function NetworkAdminGrants() {
  const qc = useQueryClient();
  const [scope, setScope] = useState<Scope>("network");
  const [scopeId, setScopeId] = useState("");
  const [userId, setUserId] = useState("");
  const [error, setError] = useState("");

  const grants = useQuery({
    queryKey: ["network-admin-grants"],
    queryFn: () => api.get<Grant[]>("/patient-record-transfers/admin/grants").then(r => r.data),
  });
  const networks = useQuery({
    queryKey: ["grant-networks"],
    queryFn: () => api.get<NetworkOption[]>("/clinics/networks").then(r => r.data),
  });
  const clinics = useQuery({
    queryKey: ["grant-clinics"],
    queryFn: () => api.get<ClinicOption[]>("/clinics/all-clinics").then(r => r.data),
  });

  const create = useMutation({
    mutationFn: () => api.post<Grant>("/patient-record-transfers/admin/grants", {
      user_id: Number(userId),
      ...(scope === "network" ? { network_id: Number(scopeId) } : { tenant_id: Number(scopeId) }),
    }).then(r => r.data),
    onSuccess: () => {
      setUserId(""); setScopeId(""); setError("");
      qc.invalidateQueries({ queryKey: ["network-admin-grants"] });
    },
    onError: (e: any) => setError(e?.response?.data?.detail || "No se pudo crear el permiso."),
  });

  const revoke = useMutation({
    mutationFn: (id: number) => api.delete(`/patient-record-transfers/admin/grants/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["network-admin-grants"] }),
    onError: (e: any) => setError(e?.response?.data?.detail || "No se pudo revocar el permiso."),
  });

  const activeOptions = scope === "network" ? networks.data ?? [] : (clinics.data ?? []).filter(c => c.status === "active");
  return <div className="space-y-5">
    <header>
      <h3 className="font-bold flex items-center gap-2"><ShieldCheck className="w-5 h-5 text-brand-600"/>Administradores de redes y clínicas</h3>
      <p className="text-sm text-ink-500 mt-1">Asigna permisos explícitos para revisar solicitudes y autorizar transferencias desde un ámbito concreto. Un permiso de clínica no se extiende a otras sedes.</p>
    </header>

    <section className="rounded-xl border border-ink-200 p-4 space-y-3">
      <h4 className="font-semibold">Conceder permiso</h4>
      <div className="grid sm:grid-cols-3 gap-3">
        <label className="text-sm">Ámbito
          <select className="select mt-1" value={scope} onChange={e => {setScope(e.target.value as Scope);setScopeId("");}}>
            <option value="network">Red completa</option>
            <option value="tenant">Una clínica</option>
          </select>
        </label>
        <label className="text-sm">{scope === "network" ? "Red" : "Clínica"}
          <select className="select mt-1" value={scopeId} onChange={e => setScopeId(e.target.value)} required>
            <option value="">Selecciona un ámbito</option>
            {activeOptions.map(option => <option key={option.id} value={option.id}>{option.name} · #{option.id}</option>)}
          </select>
        </label>
        <label className="text-sm">ID del usuario administrador
          <input className="input mt-1" type="number" min="1" value={userId} onChange={e => setUserId(e.target.value)} placeholder="ID de usuario"/>
        </label>
      </div>
      <p className="text-xs text-ink-500">El usuario debe existir, estar activo y tener rol Administrador o Superadministrador. Consulta su ID en la pestaña Usuarios globales.</p>
      {error && <p className="text-sm text-rose-600" role="alert">{error}</p>}
      <button className="btn-primary btn-sm" disabled={create.isPending || !userId || Number(userId) <= 0 || !scopeId}
        onClick={() => create.mutate()}><UserPlus className="w-4 h-4"/>{create.isPending ? "Guardando…" : "Conceder permiso"}</button>
    </section>

    <section className="space-y-3">
      <div className="flex items-center justify-between gap-2"><h4 className="font-semibold">Permisos registrados</h4>
        <button className="btn-secondary btn-sm" onClick={() => grants.refetch()}><RefreshCw className="w-3.5 h-3.5"/>Actualizar</button></div>
      {grants.isLoading ? <p className="text-sm text-ink-500">Cargando permisos…</p> : grants.isError ? <p className="text-sm text-rose-600">No se pudieron cargar los permisos.</p> : (grants.data ?? []).length === 0 ?
        <p className="text-sm text-ink-500">No hay permisos de administración de redes configurados.</p> :
        <div className="space-y-2">{grants.data?.map(grant => <article key={grant.id} className="rounded-lg border border-ink-200 p-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="min-w-0">
            <div className="font-semibold text-sm">{grant.user_name} · {grant.user_email}</div>
            <div className="text-xs text-ink-500">Usuario #{grant.user_id} · {grant.user_role}</div>
            <div className="text-sm mt-1">{grant.network_id ? `Red: ${grant.network_name} (#${grant.network_id})` : `Clínica: ${grant.tenant_name} (#${grant.tenant_id})`}</div>
            <div className="text-xs text-ink-500">Creado: {new Date(grant.created_at).toLocaleString()}</div>
          </div>
          <div className="flex items-center gap-2">
            <span className={`badge ${grant.is_active ? "badge-green" : "badge-gray"}`}>{grant.is_active ? "Activo" : "Revocado"}</span>
            {grant.is_active && <button className="btn-danger btn-sm" disabled={revoke.isPending}
              onClick={() => window.confirm("¿Revocar este permiso de revisión?") && revoke.mutate(grant.id)}>
              <Ban className="w-3.5 h-3.5"/>Revocar
            </button>}
          </div>
        </article>)}</div>}
    </section>
  </div>;
}
