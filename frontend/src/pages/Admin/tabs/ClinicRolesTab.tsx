import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Pencil, Trash2, Shield, Lock, RotateCcw } from "lucide-react";
import Modal from "../../../components/ui/Modal";
import { Spinner } from "../../../components/ui/Spinner";
import {
  listClinicRoles, createClinicRole, updateClinicRole, deleteClinicRole,
  RESOURCES, SYSTEM_BASE_ROLES, type ClinicRole, type Permission,
} from "../../../services/clinicRoles";

const EMPTY_PERMS = (): Permission[] =>
  RESOURCES.map(r => ({ resource: r.key, can_read: false, can_write: false, can_delete: false, can_export: false }));

export default function ClinicRolesTab() {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState<ClinicRole | null>(null);
  const [editingSystemKey, setEditingSystemKey] = useState<string | null>(null);
  const [form, setForm] = useState({ name: "", description: "" });
  const [perms, setPerms] = useState<Permission[]>(EMPTY_PERMS());
  const [err, setErr] = useState<string | null>(null);

  const { data: roles = [], isLoading } = useQuery({
    queryKey: ["clinic-roles"],
    queryFn: listClinicRoles,
  });

  const customRoles = roles.filter(r => !r.role_key);
  const systemRoles = SYSTEM_BASE_ROLES.map(system => ({
    system,
    override: roles.find(r => r.role_key === system.key),
  }));

  function setModalState(opts: { editing: ClinicRole | null; systemKey: string | null }) {
    setEditing(opts.editing);
    setEditingSystemKey(opts.systemKey);
  }

  function openCreate() {
    setModalState({ editing: null, systemKey: null });
    setForm({ name: "", description: "" });
    setPerms(EMPTY_PERMS());
    setErr(null);
    setOpen(true);
  }

  function openEdit(role: ClinicRole) {
    setModalState({ editing: role, systemKey: null });
    setForm({ name: role.name, description: role.description ?? "" });
    setPerms(permsFrom(role.permissions));
    setErr(null);
    setOpen(true);
  }

  function openSystemEdit(key: string, override: ClinicRole | undefined) {
    const label = SYSTEM_BASE_ROLES.find(s => s.key === key)?.label ?? key;
    setModalState({ editing: override ?? null, systemKey: key });
    setForm({ name: label, description: override?.description ?? "" });
    setPerms(permsFrom(override?.permissions ?? []));
    setErr(null);
    setOpen(true);
  }

  function permsFrom(list: Permission[]): Permission[] {
    return EMPTY_PERMS().map(ep => {
      const found = list.find(p => p.resource === ep.resource);
      return found ? { ...ep, ...found } : ep;
    });
  }

  function togglePerm(idx: number, key: keyof Permission) {
    setPerms(ps => ps.map((p, i) =>
      i === idx ? { ...p, [key]: !p[key as keyof Permission] } : p
    ));
  }

  const save = useMutation({
    mutationFn: () => {
      const payload = {
        name: form.name,
        description: form.description || undefined,
        role_key: editingSystemKey ?? undefined,
        permissions: perms.filter(p => p.can_read || p.can_write || p.can_delete || p.can_export),
      };
      return editing
        ? updateClinicRole(editing.id, payload)
        : createClinicRole(payload);
    },
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["clinic-roles"] }); setOpen(false); },
    onError: (e: any) => setErr(e?.response?.data?.detail ?? "Error al guardar"),
  });

  const del = useMutation({
    mutationFn: deleteClinicRole,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["clinic-roles"] }),
  });

  const permCaps = (p: Permission) =>
    [p.can_read && "R", p.can_write && "W", p.can_delete && "D", p.can_export && "E"]
      .filter(Boolean).join("/");

  function RoleCard({ name, desc, role }: { name: string; desc?: string; role: ClinicRole | undefined }) {
    return (
      <div className="card">
        <div className="flex items-start justify-between">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-brand-100 grid place-items-center">
              <Shield className="w-4 h-4 text-brand-600" />
            </div>
            <div>
              <div className="font-bold">{name}</div>
              {desc && <div className="text-sm text-ink-500">{desc}</div>}
              {!role && <div className="text-xs text-ink-400">Usa el acceso por defecto</div>}
            </div>
          </div>
          <div className="flex gap-2">
            <button className="btn-ghost btn-sm p-1.5" onClick={() => openSystemEdit(name, role)}>
              <Pencil className="w-4 h-4 text-ink-500" />
            </button>
            {role && (
              <button className="btn-ghost btn-sm p-1.5 text-rose-500" title="Restaurar acceso por defecto"
                onClick={() => del.mutate(role.id)}>
                <RotateCcw className="w-4 h-4" />
              </button>
            )}
          </div>
        </div>
        {role && role.permissions.length > 0 && (
          <div className="mt-3 pt-3 border-t border-ink-100">
            <div className="flex flex-wrap gap-2">
              {role.permissions.map(p => (
                <span key={p.resource} className="badge badge-blue text-xs">
                  {RESOURCES.find(r => r.key === p.resource)?.label ?? p.resource} ({permCaps(p)})
                </span>
              ))}
            </div>
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold">Roles y permisos</h2>
          <p className="text-sm text-ink-500">
            Todos los roles (sistema y personalizados) en un solo lugar. El rol Administrador es fijo.
          </p>
        </div>
        <button className="btn-gradient" onClick={openCreate}>
          <Plus className="w-4 h-4" /> Nuevo rol personalizado
        </button>
      </div>

      {isLoading ? <Spinner /> : (
        <div className="space-y-6">
          <section>
            <h3 className="text-sm font-bold uppercase tracking-wide text-ink-500 mb-2">Roles del sistema</h3>
            <div className="grid gap-4 md:grid-cols-2">
              {systemRoles.map(({ system, override }) => (
                <RoleCard key={system.key} name={system.label} desc={override?.description} role={override} />
              ))}
              <div className="card opacity-70">
                <div className="flex items-center gap-3">
                  <div className="w-9 h-9 rounded-xl bg-ink-100 grid place-items-center">
                    <Lock className="w-4 h-4 text-ink-500" />
                  </div>
                  <div>
                    <div className="font-bold">Administrador</div>
                    <div className="text-xs text-ink-500">Acceso completo · no editable</div>
                  </div>
                </div>
              </div>
            </div>
          </section>

          <section>
            <div className="flex items-center justify-between mb-2">
              <h3 className="text-sm font-bold uppercase tracking-wide text-ink-500">Roles personalizados</h3>
            </div>
            {customRoles.length === 0 ? (
              <div className="card text-center py-8 text-ink-400">
                <Shield className="w-10 h-10 mx-auto mb-3 text-ink-300" />
                <div className="font-semibold mb-1">Sin roles personalizados</div>
                <p className="text-sm">Creá roles a medida para tu equipo con permisos granulares.</p>
              </div>
            ) : (
              <div className="grid gap-4 md:grid-cols-2">
                {customRoles.map(role => (
                  <div key={role.id} className="card">
                    <div className="flex items-start justify-between">
                      <div className="flex items-center gap-3">
                        <div className="w-9 h-9 rounded-xl bg-brand-100 grid place-items-center">
                          <Shield className="w-4 h-4 text-brand-600" />
                        </div>
                        <div>
                          <div className="font-bold">{role.name}</div>
                          {role.description && <div className="text-sm text-ink-500">{role.description}</div>}
                        </div>
                      </div>
                      <div className="flex gap-2">
                        <button className="btn-ghost btn-sm p-1.5" onClick={() => openEdit(role)}>
                          <Pencil className="w-4 h-4 text-ink-500" />
                        </button>
                        <button className="btn-ghost btn-sm p-1.5 text-rose-500" onClick={() => del.mutate(role.id)}>
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </div>
                    </div>
                    {role.permissions.length > 0 && (
                      <div className="mt-3 pt-3 border-t border-ink-100">
                        <div className="flex flex-wrap gap-2">
                          {role.permissions.map(p => (
                            <span key={p.resource} className="badge badge-blue text-xs">
                              {RESOURCES.find(r => r.key === p.resource)?.label ?? p.resource} ({permCaps(p)})
                            </span>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      )}

      <Modal open={open} onClose={() => setOpen(false)}
        title={editingSystemKey
          ? "Personalizar rol del sistema"
          : (editing ? "Editar rol" : "Nuevo rol personalizado")} size="lg">
        <div className="space-y-5">
          <div className="grid sm:grid-cols-2 gap-4">
            {editingSystemKey ? (
              <div>
                <label className="label">Rol del sistema</label>
                <input className="input" value={form.name} disabled />
                <p className="text-xs text-ink-400 mt-1">El nombre queda fijo; podés ajustar los permisos.</p>
              </div>
            ) : (
              <div>
                <label className="label">Nombre del rol *</label>
                <input className="input" value={form.name} onChange={e => setForm({...form, name: e.target.value})} placeholder="Enfermero Senior" />
              </div>
            )}
            <div>
              <label className="label">Descripción</label>
              <input className="input" value={form.description} onChange={e => setForm({...form, description: e.target.value})} placeholder="Breve descripción" />
            </div>
          </div>

          <div>
            <label className="label mb-2">Permisos por módulo</label>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-ink-50 text-ink-600 text-xs uppercase">
                  <tr>
                    <th className="text-left px-3 py-2">Módulo</th>
                    <th className="text-center px-3 py-2">Leer</th>
                    <th className="text-center px-3 py-2">Escribir</th>
                    <th className="text-center px-3 py-2">Eliminar</th>
                    <th className="text-center px-3 py-2">Exportar</th>
                  </tr>
                </thead>
                <tbody>
                  {perms.map((p, i) => {
                    const label = RESOURCES.find(r => r.key === p.resource)?.label ?? p.resource;
                    return (
                      <tr key={p.resource} className="border-t border-ink-100">
                        <td className="px-3 py-2 font-medium">{label}</td>
                        {(["can_read", "can_write", "can_delete", "can_export"] as (keyof Permission)[]).map(key => (
                          <td key={key} className="text-center px-3 py-2">
                            <input
                              type="checkbox"
                              checked={!!p[key]}
                              onChange={() => togglePerm(i, key)}
                              className="w-4 h-4 rounded accent-brand-600"
                            />
                          </td>
                        ))}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <p className="text-xs text-ink-400 mt-2">
              Si desmarcás todos los permisos, el rol vuelve a su acceso por defecto.
            </p>
          </div>

          {err && <div className="text-sm text-rose-600">{err}</div>}
          <div className="flex gap-2 justify-end">
            <button className="btn-secondary" onClick={() => setOpen(false)}>Cancelar</button>
            <button className="btn-primary" disabled={!form.name || save.isPending} onClick={() => save.mutate()}>
              {save.isPending ? "Guardando…" : "Guardar rol"}
            </button>
          </div>
        </div>
      </Modal>
    </div>
  );
}