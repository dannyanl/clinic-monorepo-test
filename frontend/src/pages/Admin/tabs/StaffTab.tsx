import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Plus, Users, Stethoscope, UserCheck, Search, ToggleLeft, ToggleRight,
  Trash2, Pencil, ChevronDown, ChevronUp, Check,
} from "lucide-react";
import Modal from "../../../components/ui/Modal";
import { Spinner } from "../../../components/ui/Spinner";
import {
  listStaff, createStaff, updateStaff, toggleStaff, removeStaff,
  type StaffMember, type StaffCreatePayload,
} from "../../../services/staff";
import { listClinicRoles } from "../../../services/clinicRoles";
import { listSpecialties } from "../../../services/specialties";
import { listLocations } from "../../../services/admin";

const ROLES = [
  { value: "doctor",       label: "Médico / Doctor",   icon: Stethoscope, color: "badge-blue" },
  { value: "receptionist", label: "Recepcionista",      icon: Users,       color: "badge-green" },
  { value: "nurse",        label: "Enfermero/a",        icon: UserCheck,   color: "badge-amber" },
  { value: "pharmacist",   label: "Farmacéutico/a",     icon: UserCheck,   color: "badge-violet" },
  { value: "admin",        label: "Administrador",      icon: Users,       color: "badge-rose" },
];

const roleBadge = (r: string) => ROLES.find((x) => x.value === r)?.color ?? "badge";
const roleLabel = (r: string) => ROLES.find((x) => x.value === r)?.label ?? r;

function roleSelectValue(role: string, clinicRoleId?: number): string {
  if (clinicRoleId) return `custom:${clinicRoleId}`;
  return `base:${role || ""}`;
}

function decodeRoleSelect(value: string, currentRole: string): { role: string; clinic_role_id?: number } {
  if (!value) return { role: "", clinic_role_id: undefined };
  if (value.startsWith("custom:")) {
    return { role: currentRole, clinic_role_id: Number(value.slice("custom:".length)) };
  }
  return { role: value.slice("base:".length), clinic_role_id: undefined };
}

export default function StaffTab() {
  const qc = useQueryClient();
  const [createOpen, setCreateOpen] = useState(false);
  const [editTarget, setEditTarget] = useState<StaffMember | null>(null);
  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState("");
  const [showInactive, setShowInactive] = useState(false);
  const [expanded, setExpanded] = useState<number | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [form, setForm] = useState<StaffCreatePayload & { confirm: string; role: string }>({
    full_name: "", email: "", phone: "", password: "", confirm: "",
    role: "", clinic_role_id: undefined, specialty_id: undefined, license_number: "",
    bio: "", consultation_fee: 0, location_id: undefined,
  });

  const { data: staff = [], isLoading } = useQuery({
    queryKey: ["staff", roleFilter, showInactive],
    queryFn: () => listStaff({ role: roleFilter || undefined, include_inactive: showInactive }),
  });
  const { data: clinicRoles = [] } = useQuery({ queryKey: ["clinic-roles"], queryFn: listClinicRoles });
  const { data: specialties = [] } = useQuery({ queryKey: ["specialties"], queryFn: listSpecialties });
  const { data: locations = [] } = useQuery({ queryKey: ["locations"], queryFn: listLocations });

  const filtered = staff.filter((u) =>
    !search || u.full_name.toLowerCase().includes(search.toLowerCase()) ||
    u.email.toLowerCase().includes(search.toLowerCase())
  );

  const create = useMutation({
    mutationFn: () => createStaff({
      ...form,
      role: form.role || undefined,
      phone: form.phone || undefined,
      specialty_id: form.role === "doctor" ? form.specialty_id : undefined,
      license_number: form.role === "doctor" ? form.license_number : undefined,
      location_id: form.role === "doctor" ? form.location_id : undefined,
    }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["staff"] });
      setCreateOpen(false);
      resetForm();
    },
    onError: (e: any) => setErr(e?.response?.data?.detail ?? "No se pudo crear el colaborador"),
  });

  const update = useMutation({
    mutationFn: () => updateStaff(editTarget!.id, {
      full_name: form.full_name,
      phone: form.phone || undefined,
      role: form.role || undefined,
      clinic_role_id: form.clinic_role_id,
      location_id: form.role === "doctor" ? form.location_id : undefined,
    }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["staff"] });
      setEditTarget(null);
    },
    onError: (e: any) => setErr(e?.response?.data?.detail ?? "Error al actualizar"),
  });

  const toggle = useMutation({
    mutationFn: toggleStaff,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["staff"] }),
  });

  const remove = useMutation({
    mutationFn: removeStaff,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["staff"] }),
  });

  function resetForm() {
    setForm({ full_name:"", email:"", phone:"", password:"", confirm:"",
      role:"", clinic_role_id:undefined, specialty_id:undefined, license_number:"", bio:"", consultation_fee:0, location_id:undefined });
    setErr(null);
  }

  function openEdit(u: StaffMember) {
    setEditTarget(u);
    setForm((f) => ({ ...f, full_name: u.full_name, email: u.email, phone: u.phone ?? "", role: u.role, clinic_role_id: u.clinic_role_id ?? undefined, location_id: u.location_id ?? undefined }));
    setErr(null);
  }

  const pwMismatch = form.password !== form.confirm && form.confirm.length > 0;
  const roleSelected = !!form.role || !!form.clinic_role_id;
  const canCreate = form.full_name && form.email && roleSelected && form.password.length >= 8 &&
    form.password === form.confirm &&
    (form.role !== "doctor" || (form.specialty_id && form.license_number));

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold">Equipo de la clínica</h2>
          <p className="text-sm text-ink-500">
            Gestioná médicos, recepcionistas y personal de tu clínica.
          </p>
        </div>
        <button className="btn-gradient" onClick={() => { resetForm(); setCreateOpen(true); }}>
          <Plus className="w-4 h-4" /> Agregar colaborador
        </button>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap gap-3">
        <div className="relative flex-1 min-w-[180px]">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-ink-400" />
          <input className="input pl-9" placeholder="Buscar por nombre o email…"
            value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
        <select className="select w-44" value={roleFilter} onChange={(e) => setRoleFilter(e.target.value)}>
          <option value="">Todos los roles</option>
          {ROLES.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
        </select>
        <label className="flex items-center gap-2 text-sm text-ink-600 cursor-pointer">
          <input type="checkbox" className="rounded" checked={showInactive}
            onChange={(e) => setShowInactive(e.target.checked)} />
          Incluir inactivos
        </label>
      </div>

      {/* List */}
      {isLoading ? <Spinner /> : filtered.length === 0 ? (
        <div className="card text-center py-12 text-ink-400">
          <Users className="w-10 h-10 mx-auto mb-3 text-ink-300" />
          <div className="font-semibold mb-1">Sin colaboradores encontrados</div>
          <p className="text-sm">Agregá médicos, recepcionistas y más con el botón de arriba.</p>
        </div>
      ) : (
        <div className="card p-0 overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-ink-50 text-ink-600 text-xs uppercase">
              <tr>
                <th className="text-left px-4 py-3">Nombre</th>
                <th className="text-left px-4 py-3 hidden md:table-cell">Email</th>
                <th className="text-left px-4 py-3">Rol</th>
                <th className="text-left px-4 py-3 hidden sm:table-cell">Estado</th>
                <th className="text-right px-4 py-3">Acciones</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((u) => (
                <>
                  <tr key={u.id} className="border-t border-ink-100 hover:bg-ink-50/50 transition">
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2">
                        <button
                          onClick={() => setExpanded(expanded === u.id ? null : u.id)}
                          className="text-ink-400 hover:text-brand-600"
                        >
                          {expanded === u.id
                            ? <ChevronUp className="w-4 h-4" />
                            : <ChevronDown className="w-4 h-4" />}
                        </button>
                        <div>
                          <div className="font-semibold">{u.full_name}</div>
                          {u.specialty && <div className="text-xs text-ink-400">{u.specialty}</div>}{u.location_name && <div className="text-xs text-ink-400">{u.location_name}</div>}
                        </div>
                      </div>
                    </td>
                    <td className="px-4 py-3 text-ink-500 hidden md:table-cell">{u.email}</td>
                    <td className="px-4 py-3">
                      <span className={`badge ${u.clinic_role_id ? "badge-brand" : roleBadge(u.role)}`}>
                        {u.clinic_role_id
                          ? (clinicRoles.find((r) => r.id === u.clinic_role_id)?.name ?? `#${u.clinic_role_id}`)
                          : roleLabel(u.role)}
                      </span>
                    </td>
                    <td className="px-4 py-3 hidden sm:table-cell">
                      <span className={`badge ${u.is_active ? "badge-green" : "badge-rose"}`}>
                        {u.is_active ? "Activo" : "Inactivo"}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-1 justify-end">
                        <button
                          className="btn-ghost btn-sm p-1.5 text-ink-500 hover:text-brand-600"
                          title="Editar"
                          onClick={() => openEdit(u)}
                        >
                          <Pencil className="w-3.5 h-3.5" />
                        </button>
                        <button
                          className="btn-ghost btn-sm p-1.5"
                          title={u.is_active ? "Desactivar" : "Activar"}
                          onClick={() => toggle.mutate(u.id)}
                        >
                          {u.is_active
                            ? <ToggleRight className="w-4 h-4 text-emerald-600" />
                            : <ToggleLeft className="w-4 h-4 text-ink-400" />}
                        </button>
                        <button
                          className="btn-ghost btn-sm p-1.5 text-rose-500"
                          title="Eliminar"
                          onClick={() => {
                            if (confirm(`¿Eliminar a ${u.full_name}?`)) remove.mutate(u.id);
                          }}
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                  {expanded === u.id && (
                    <tr key={`${u.id}-exp`} className="bg-ink-50/60 border-t border-ink-100">
                      <td colSpan={5} className="px-8 py-3 text-sm text-ink-600">
                        <div className="grid sm:grid-cols-3 gap-2">
                          <div><span className="font-semibold">Email:</span> {u.email}</div>
                          <div><span className="font-semibold">Teléfono:</span> {u.phone ?? "—"}</div>
                          <div><span className="font-semibold">Ingresó:</span> {new Date(u.created_at).toLocaleDateString()}</div>
                          {u.specialty && <div><span className="font-semibold">Especialidad:</span> {u.specialty}</div>}{u.location_name && <div><span className="font-semibold">Sede:</span> {u.location_name}</div>}
                          {u.clinic_role_id && (
                            <div><span className="font-semibold">Rol personalizado:</span> {clinicRoles.find((r) => r.id === u.clinic_role_id)?.name ?? `#${u.clinic_role_id}`}</div>
                          )}
                        </div>
                      </td>
                    </tr>
                  )}
                </>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Create modal */}
      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title="Agregar colaborador" size="lg">
        <div className="space-y-4">
          <div className="grid sm:grid-cols-2 gap-4">
            <div className="sm:col-span-2">
              <label className="label">Nombre completo *</label>
              <input className="input" value={form.full_name}
                onChange={(e) => setForm({ ...form, full_name: e.target.value })}
                placeholder="Dra. Ana López" />
            </div>
            <div>
              <label className="label">Email *</label>
              <input className="input" type="email" value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
                placeholder="ana@clinica.com" />
            </div>
            <div>
              <label className="label">Teléfono</label>
              <input className="input" value={form.phone}
                onChange={(e) => setForm({ ...form, phone: e.target.value })}
                placeholder="+54 11 5555-1234" />
            </div>
            <div className="sm:col-span-2">
              <label className="label">Rol *</label>
              <select className="select" value={roleSelectValue(form.role, form.clinic_role_id)}
                onChange={(e) => {
                  const { role, clinic_role_id } = decodeRoleSelect(e.target.value, form.role);
                  setForm({ ...form, role, clinic_role_id });
                }}>
                <option value="">— Seleccionar rol —</option>
                <optgroup label="Roles del sistema">
                  {ROLES.map((r) => <option key={r.value} value={`base:${r.value}`}>{r.label}</option>)}
                </optgroup>
                <optgroup label="Roles personalizados">
                  {clinicRoles.filter((r) => !r.role_key).map((r) => <option key={r.id} value={`custom:${r.id}`}>{r.name}</option>)}
                </optgroup>
              </select>
              <p className="text-xs text-ink-400 mt-1">
                Elegí un rol del sistema o un rol personalizado que hayas creado.
              </p>
            </div>

            {/* Doctor-specific fields */}
            {form.role === "doctor" && (
              <>
                <div>
                  <label className="label">Especialidad *</label>
                  <select className="select" value={form.specialty_id ?? ""}
                    onChange={(e) => setForm({ ...form, specialty_id: e.target.value ? Number(e.target.value) : undefined })}>
                    <option value="">— Seleccionar —</option>
                    {(specialties as any[]).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                  </select>
                </div>
                <div>
                  <label className="label">N° de matrícula *</label>
                  <input className="input" value={form.license_number}
                    onChange={(e) => setForm({ ...form, license_number: e.target.value })}
                    placeholder="MN 12345" />
                </div>
                <div>
                  <label className="label">Sede principal</label>
                  <select className="select" value={form.location_id ?? ""}
                    onChange={(e) => setForm({ ...form, location_id: e.target.value ? Number(e.target.value) : undefined })}>
                    <option value="">Sin sede asignada</option>
                    {locations.map((location) => <option key={location.id} value={location.id}>{location.name}</option>)}
                  </select>
                </div>
                <div>
                  <label className="label">Honorario (USD)</label>
                  <input className="input" type="number" min={0} value={form.consultation_fee}
                    onChange={(e) => setForm({ ...form, consultation_fee: Number(e.target.value) })} />
                </div>
                <div className="sm:col-span-2">
                  <label className="label">Biografía / Presentación</label>
                  <textarea className="input" rows={2} value={form.bio}
                    onChange={(e) => setForm({ ...form, bio: e.target.value })}
                    placeholder="Especialista en…" />
                </div>
              </>
            )}

            <div>
              <label className="label">Contraseña temporal *</label>
              <input className="input" type="password" minLength={8}
                value={form.password}
                onChange={(e) => setForm({ ...form, password: e.target.value })} />
            </div>
            <div>
              <label className="label">Confirmar contraseña *</label>
              <input className="input" type="password"
                value={form.confirm}
                onChange={(e) => setForm({ ...form, confirm: e.target.value })} />
              {pwMismatch && <p className="text-xs text-rose-600 mt-1">Las contraseñas no coinciden</p>}
            </div>
          </div>
          <p className="text-xs text-ink-400 bg-ink-50 rounded-lg px-3 py-2">
            La cuenta se crea activa y pre-verificada. El colaborador puede cambiar su contraseña desde el perfil.
          </p>
          {err && <div className="text-sm text-rose-600 bg-rose-50 rounded-lg px-3 py-2">{err}</div>}
          <div className="flex gap-2 justify-end">
            <button className="btn-secondary" onClick={() => setCreateOpen(false)}>Cancelar</button>
            <button className="btn-primary" disabled={!canCreate || create.isPending}
              onClick={() => create.mutate()}>
              {create.isPending ? <><Spinner /> Creando…</> : <><Check className="w-4 h-4" /> Crear colaborador</>}
            </button>
          </div>
        </div>
      </Modal>

      {/* Edit modal */}
      <Modal open={!!editTarget} onClose={() => setEditTarget(null)} title="Editar colaborador" size="md">
        <div className="space-y-4">
          <div className="grid sm:grid-cols-2 gap-4">
            <div className="sm:col-span-2">
              <label className="label">Nombre completo</label>
              <input className="input" value={form.full_name}
                onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
            </div>
            <div>
              <label className="label">Teléfono</label>
              <input className="input" value={form.phone}
                onChange={(e) => setForm({ ...form, phone: e.target.value })} />
            </div>
            <div>
              <label className="label">Rol</label>
              <select className="select" value={roleSelectValue(form.role, form.clinic_role_id)}
                onChange={(e) => {
                  const { role, clinic_role_id } = decodeRoleSelect(e.target.value, form.role);
                  setForm({ ...form, role, clinic_role_id });
                }}>
                <option value="">— Seleccionar rol —</option>
                <optgroup label="Roles del sistema">
                  {ROLES.map((r) => <option key={r.value} value={`base:${r.value}`}>{r.label}</option>)}
                </optgroup>
                <optgroup label="Roles personalizados">
                  {clinicRoles.filter((r) => !r.role_key).map((r) => <option key={r.id} value={`custom:${r.id}`}>{r.name}</option>)}
                </optgroup>
              </select>
            </div>
            {form.role === "doctor" && (
              <div>
                <label className="label">Sede principal</label>
                <select className="select" value={form.location_id ?? ""}
                  onChange={(e) => setForm({ ...form, location_id: e.target.value ? Number(e.target.value) : undefined })}>
                  <option value="">Sin sede asignada</option>
                  {locations.map((location) => <option key={location.id} value={location.id}>{location.name}</option>)}
                </select>
              </div>
            )}
          </div>
          {err && <div className="text-sm text-rose-600">{err}</div>}
          <div className="flex gap-2 justify-end">
            <button className="btn-secondary" onClick={() => setEditTarget(null)}>Cancelar</button>
            <button className="btn-primary" disabled={update.isPending}
              onClick={() => update.mutate()}>
              {update.isPending ? "Guardando…" : "Guardar cambios"}
            </button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
