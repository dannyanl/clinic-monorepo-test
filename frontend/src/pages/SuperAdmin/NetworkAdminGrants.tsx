import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ShieldCheck, RefreshCw, UserPlus, Ban, Search, ChevronLeft, ChevronRight } from "lucide-react";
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
interface GrantPage { items: Grant[]; offset: number; limit: number; total: number; has_more: boolean; }
interface AdminCandidate { id: number; email: string; full_name: string; role: string; }

export default function NetworkAdminGrants() {
  const qc = useQueryClient();
  const [scope, setScope] = useState<Scope>("network");
  const [scopeId, setScopeId] = useState("");
  const [userSearch, setUserSearch] = useState("");
  const [selectedUser, setSelectedUser] = useState<AdminCandidate | null>(null);
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState("");

  const grants = useQuery({
    queryKey: ["network-admin-grants", offset],
    queryFn: () => api.get<GrantPage>("/patient-record-transfers/admin/grants", { params: { offset, limit: 25 } }).then(r => r.data),
  });
  const networks = useQuery({
    queryKey: ["grant-networks"],
    queryFn: () => api.get<NetworkOption[]>("/clinics/networks").then(r => r.data),
  });
  const clinics = useQuery({
    queryKey: ["grant-clinics"],
    queryFn: () => api.get<ClinicOption[]>("/clinics/all-clinics").then(r => r.data),
  });
  const candidates = useQuery({
    queryKey: ["grant-admin-candidates", userSearch],
    enabled: userSearch.trim().length >= 2,
    queryFn: () => api.get<AdminCandidate[]>("/patient-record-transfers/admin/users", { params: { search: userSearch.trim(), limit: 20 } }).then(r => r.data),
  });

  const create = useMutation({
    mutationFn: () => {
      if (!selectedUser || !scopeId) throw new Error("Selecciona un administrador y un ámbito.");
      return api.post<Grant>("/patient-record-transfers/admin/grants", {
        user_id: selectedUser.id,
        ...(scope === "network" ? { network_id: Number(scopeId) } : { tenant_id: Number(scopeId) }),
      }).then(r => r.data);
    },
    onSuccess: () => {
      setSelectedUser(null); setUserSearch(""); setScopeId(""); setError(""); setOffset(0);
      qc.invalidateQueries({ queryKey: ["network-admin-grants"] });
    },
    onError: (e: any) => setError(e?.response?.data?.detail || e.message || "No se pudo crear el permiso."),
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
            <option value="network">Red completa</option><option value="tenant">Una clínica</option>
          </select>
        </label>
        <label className="text-sm">{scope === "network" ? "Red" : "Clínica"}
          <select className="select mt-1" value={scopeId} onChange={e => setScopeId(e.target.value)} required>
            <option value="">Selecciona un ámbito</option>
            {activeOptions.map(option => <option key={option.id} value={option.id}>{option.name} · #{option.id}</option>)}
          </select>
        </label>
        <div className="text-sm relative">
          <label htmlFor="grant-admin-search">Administrador</label>
          <div className="relative mt-1">
            <Search className="absolute left-2 top-2.5 w-4 h-4 text-ink-400"/>
            <input id="grant-admin-search" className="input pl-8 w-full" value={selectedUser ? `${selectedUser.full_name} · ${selectedUser.email}` : userSearch}
              onChange={e => {setSelectedUser(null);setUserSearch(e.target.value);}} placeholder="Buscar por nombre o correo"/>
          </div>
          {!selectedUser && userSearch.trim().length >= 2 && <div className="mt-1 max-h-48 overflow-y-auto rounded border border-ink-200 bg-white shadow">
            {candidates.isLoading ? <p className="p-2 text-xs">Buscando…</p> : candidates.data?.length ? candidates.data.map(candidate =>
              <button type="button" key={candidate.id} className="block w-full text-left p-2 hover:bg-ink-50 text-sm"
                onClick={() => {setSelectedUser(candidate);setUserSearch("");}}>
                <span className="block font-medium">{candidate.full_name || candidate.email}</span>
                <span className="block text-xs text-ink-500">{candidate.email} · #{candidate.id} · {candidate.role}</span>
              </button>) : <p className="p-2 text-xs text-ink-500">No se encontraron administradores elegibles.</p>}
          </div>}
          {selectedUser && <button type="button" className="text-xs text-brand-700 mt-1" onClick={() => {setSelectedUser(null);setUserSearch("");}}>Cambiar administrador</button>}
        </div>
      </div>
      <p className="text-xs text-ink-500">Solo se muestran cuentas activas, no bloqueadas y con rol Administrador o Superadministrador.</p>
      {error && <p className="text-sm text-rose-600" role="alert">{error}</p>}
      <button className="btn-primary btn-sm" disabled={create.isPending || !selectedUser || !scopeId}
        onClick={() => create.mutate()}><UserPlus className="w-4 h-4"/>{create.isPending ? "Guardando…" : "Conceder permiso"}</button>
    </section>

    <section className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <div><h4 className="font-semibold">Permisos registrados</h4><p className="text-xs text-ink-500">{grants.data?.total ?? 0} registros</p></div>
        <button className="btn-secondary btn-sm" onClick={() => grants.refetch()}><RefreshCw className="w-3.5 h-3.5"/>Actualizar</button>
      </div>
      {grants.isLoading ? <p className="text-sm text-ink-500">Cargando permisos…</p> : grants.isError ? <p className="text-sm text-rose-600">No se pudieron cargar los permisos.</p> : !grants.data?.items.length ?
        <p className="text-sm text-ink-500">No hay permisos en esta página.</p> :
        <div className="space-y-2">{grants.data.items.map(grant => <article key={grant.id} className="rounded-lg border border-ink-200 p-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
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
      <div className="flex items-center justify-between">
        <button className="btn-secondary btn-sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 25))}><ChevronLeft className="w-4 h-4"/>Anterior</button>
        <span className="text-xs text-ink-500">{grants.data ? `${grants.data.total === 0 ? 0 : offset + 1}–${Math.min(offset + (grants.data.items.length || 0), grants.data.total)} de ${grants.data.total}` : "—"}</span>
        <button className="btn-secondary btn-sm" disabled={!grants.data?.has_more} onClick={() => setOffset(offset + 25)}>Siguiente<ChevronRight className="w-4 h-4"/></button>
      </div>
    </section>
  </div>;
}
