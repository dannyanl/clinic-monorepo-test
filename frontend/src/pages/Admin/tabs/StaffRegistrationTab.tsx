import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Users, UserCheck, Stethoscope, Check } from "lucide-react";
import Modal from "../../../components/ui/Modal";
import { Spinner } from "../../../components/ui/Spinner";
import { registerStaff } from "../../../services/auth";
import { listClinicRoles } from "../../../services/clinicRoles";
import { api } from "../../../services/api";
import type { User } from "../../../types";

const ROLES = [
  { value: "doctor", label: "Médico / Doctor", icon: Stethoscope },
  { value: "receptionist", label: "Recepcionista", icon: Users },
  { value: "nurse", label: "Enfermero/a", icon: UserCheck },
  { value: "pharmacist", label: "Farmacéutico/a", icon: Check },
  { value: "admin", label: "Administrador", icon: Users },
];

const ROLE_BADGE: Record<string, string> = {
  doctor: "badge badge-blue",
  receptionist: "badge badge-green",
  nurse: "badge badge-amber",
  pharmacist: "badge badge-violet",
  admin: "badge badge-rose",
};

export default function StaffRegistrationTab() {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [success, setSuccess] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [form, setForm] = useState({
    full_name: "", email: "", phone: "",
    password: "", confirm: "",
    role: "receptionist", clinic_role_id: "",
  });

  const { data: clinicRoles = [] } = useQuery({
    queryKey: ["clinic-roles"],
    queryFn: listClinicRoles,
  });

  const { data: users = [], isLoading } = useQuery<User[]>({
    queryKey: ["staff-users"],
    queryFn: async () => {
      const { data } = await api.get<User[]>("/users");
      return (data as any[]).filter((u: any) => u.role !== "patient" && u.role !== "superadmin");
    },
  });

  const register = useMutation({
    mutationFn: () => registerStaff({
      email: form.email,
      password: form.password,
      full_name: form.full_name,
      phone: form.phone || undefined,
      role: form.role,
      clinic_role_id: form.clinic_role_id ? Number(form.clinic_role_id) : undefined,
    }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["staff-users"] });
      setOpen(false);
      setSuccess(`${form.full_name} fue registrado/a exitosamente.`);
      setForm({ full_name: "", email: "", phone: "", password: "", confirm: "", role: "receptionist", clinic_role_id: "" });
      setTimeout(() => setSuccess(null), 4000);
    },
    onError: (e: any) => setErr(e?.response?.data?.detail ?? "No se pudo registrar el colaborador"),
  });

  const pwMismatch = form.password !== form.confirm && form.confirm.length > 0;
  const canSubmit = form.full_name && form.email && form.password.length >= 8 && form.password === form.confirm;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold">Equipo médico</h2>
          <p className="text-sm text-ink-500">Registrá y gestioná los miembros de tu clínica.</p>
        </div>
        <button className="btn-gradient" onClick={() => { setErr(null); setOpen(true); }}>
          <Plus className="w-4 h-4" /> Agregar colaborador
        </button>
      </div>

      {success && (
        <div className="flex items-center gap-2 bg-emerald-50 border border-emerald-200 rounded-xl px-4 py-3 text-sm text-emerald-800">
          <Check className="w-4 h-4 text-emerald-600" /> {success}
        </div>
      )}

      {isLoading ? <Spinner /> : users.length === 0 ? (
        <div className="card text-center py-12 text-ink-400">
          <Users className="w-10 h-10 mx-auto mb-3 text-ink-300" />
          <div className="font-semibold mb-1">Sin colaboradores registrados</div>
          <p className="text-sm">Agregá doctores, recepcionistas y más.</p>
        </div>
      ) : (
        <div className="card p-0 overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-ink-50 text-ink-600 text-xs uppercase">
              <tr>
                <th className="text-left px-4 py-3">Nombre</th>
                <th className="text-left px-4 py-3">Email</th>
                <th className="text-left px-4 py-3">Rol base</th>
                <th className="text-left px-4 py-3">Rol clínica</th>
                <th className="text-left px-4 py-3">Estado</th>
              </tr>
            </thead>
            <tbody>
              {users.map((u: any) => (
                <tr key={u.id} className="border-t border-ink-100 hover:bg-ink-50/50">
                  <td className="px-4 py-3 font-semibold">{u.full_name}</td>
                  <td className="px-4 py-3 text-ink-500">{u.email}</td>
                  <td className="px-4 py-3">
                    <span className={ROLE_BADGE[u.role] ?? "badge"}>
                      {ROLES.find(r => r.value === u.role)?.label ?? u.role}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-ink-400 text-xs">
                    {u.clinic_role_id
                      ? (clinicRoles.find(r => r.id === u.clinic_role_id)?.name ?? `#${u.clinic_role_id}`)
                      : "—"}
                  </td>
                  <td className="px-4 py-3">
                    <span className={`badge ${u.is_active ? "badge-green" : "badge-rose"}`}>
                      {u.is_active ? "Activo" : "Inactivo"}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Modal open={open} onClose={() => setOpen(false)} title="Registrar colaborador" size="md">
        <div className="space-y-4">
          <div className="grid sm:grid-cols-2 gap-4">
            <div className="sm:col-span-2">
              <label className="label">Nombre completo *</label>
              <input className="input" value={form.full_name} onChange={e => setForm({...form, full_name: e.target.value})} placeholder="Dra. Ana López" />
            </div>
            <div>
              <label className="label">Email *</label>
              <input className="input" type="email" value={form.email} onChange={e => setForm({...form, email: e.target.value})} placeholder="ana@clinica.com" />
            </div>
            <div>
              <label className="label">Teléfono</label>
              <input className="input" value={form.phone} onChange={e => setForm({...form, phone: e.target.value})} placeholder="+54 11 5555-1234" />
            </div>
            <div>
              <label className="label">Rol base *</label>
              <select className="select" value={form.role} onChange={e => setForm({...form, role: e.target.value})}>
                {ROLES.map(r => <option key={r.value} value={r.value}>{r.label}</option>)}
              </select>
            </div>
            <div>
              <label className="label">Rol personalizado</label>
              <select className="select" value={form.clinic_role_id} onChange={e => setForm({...form, clinic_role_id: e.target.value})}>
                <option value="">— Sin rol personalizado —</option>
                {clinicRoles.map(r => <option key={r.id} value={r.id}>{r.name}</option>)}
              </select>
            </div>
            <div>
              <label className="label">Contraseña temporal *</label>
              <input className="input" type="password" minLength={8} value={form.password} onChange={e => setForm({...form, password: e.target.value})} placeholder="Mínimo 8 caracteres" />
            </div>
            <div>
              <label className="label">Confirmar contraseña *</label>
              <input className="input" type="password" value={form.confirm} onChange={e => setForm({...form, confirm: e.target.value})} placeholder="Repetir" />
              {pwMismatch && <p className="text-xs text-rose-600 mt-1">No coinciden</p>}
            </div>
          </div>
          <p className="text-xs text-ink-400">El colaborador recibirá un email para verificar su cuenta y cambiar la contraseña.</p>
          {err && <div className="text-sm text-rose-600">{err}</div>}
          <div className="flex gap-2 justify-end">
            <button className="btn-secondary" onClick={() => setOpen(false)}>Cancelar</button>
            <button className="btn-primary" disabled={!canSubmit || register.isPending} onClick={() => register.mutate()}>
              {register.isPending ? "Registrando…" : "Registrar colaborador"}
            </button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
