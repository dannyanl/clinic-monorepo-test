import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, Building2, ClipboardList, CreditCard, Plus, Search, ShieldCheck, Users } from "lucide-react";
import {
  createAdminPlan, getOperationsOverview, getPlatformSettings, listAdminPlans, listGlobalAudit, listGlobalUsers,
  listSupportTickets, updateAdminPlan, updateGlobalUserStatus, updatePlatformSettings, updateSupportTicket,
  type AdminPlan, type PlatformSettings,
} from "../../services/superadminConsole";
import NetworkAdminGrants from "./NetworkAdminGrants";

type Tab = "plans" | "users" | "audit" | "operations" | "support" | "settings" | "network-admins";
const money = (cents: number | null, currency = "USD") => cents == null ? "No configurado" :
  new Intl.NumberFormat(undefined, { style: "currency", currency, maximumFractionDigits: 2 }).format(cents / 100);
const emptyPlan = {
  code: "", name: "", description: "", currency: "USD", monthly_price: "", yearly_price: "",
  max_staff: "", max_doctors: "", max_patients: "", max_appointments_month: "", features: "",
};
const nullableNumber = (value: string) => value.trim() === "" ? null : Math.max(1, Number(value));
const cents = (value: string) => value.trim() === "" ? null : Math.round(Number(value) * 100);

export default function SuperAdminConsole() {
  const [tab, setTab] = useState<Tab>("plans");
  const [search, setSearch] = useState("");
  const [userStatus, setUserStatus] = useState("");
  const [offset, setOffset] = useState(0);
  const [auditAction, setAuditAction] = useState("");
  const [auditEntity, setAuditEntity] = useState("");
  const [editing, setEditing] = useState<AdminPlan | null>(null);
  const [planForm, setPlanForm] = useState(emptyPlan);
  const [showPlanForm, setShowPlanForm] = useState(false);
  const [error, setError] = useState("");
  const [ticketStatus, setTicketStatus] = useState("");
  const [ticketReplies, setTicketReplies] = useState<Record<number, string>>({});
  const [settingForm, setSettingForm] = useState<PlatformSettings | null>(null);
  const qc = useQueryClient();

  const plans = useQuery({ queryKey: ["sa-console-plans"], queryFn: listAdminPlans, enabled: tab === "plans" });
  const users = useQuery({
    queryKey: ["sa-console-users", search, userStatus, offset],
    queryFn: () => listGlobalUsers({ q: search || undefined, status: userStatus || undefined, limit: 25, offset }),
    enabled: tab === "users",
  });
  const audit = useQuery({
    queryKey: ["sa-console-audit", auditAction, auditEntity, offset],
    queryFn: () => listGlobalAudit({ action: auditAction || undefined, entity: auditEntity || undefined, limit: 25, offset }),
    enabled: tab === "audit",
  });
  const operations = useQuery({ queryKey: ["sa-console-operations"], queryFn: getOperationsOverview, enabled: tab === "operations" });
  const support = useQuery({
    queryKey: ["sa-console-support", ticketStatus, offset],
    queryFn: () => listSupportTickets({ status: ticketStatus || undefined, limit: 25, offset }),
    enabled: tab === "support",
  });
  const settings = useQuery({ queryKey: ["sa-console-settings"], queryFn: getPlatformSettings, enabled: tab === "settings" });
  useEffect(() => { if (settings.data) setSettingForm(settings.data); }, [settings.data]);

  const savePlan = useMutation({
    mutationFn: () => {
      const payload = {
        name: planForm.name.trim(), description: planForm.description.trim() || null,
        currency: planForm.currency.toUpperCase(), monthly_price_cents: cents(planForm.monthly_price),
        yearly_price_cents: cents(planForm.yearly_price), max_staff: nullableNumber(planForm.max_staff),
        max_doctors: nullableNumber(planForm.max_doctors), max_patients: nullableNumber(planForm.max_patients),
        max_appointments_month: nullableNumber(planForm.max_appointments_month),
        features: planForm.features.split(",").map(x => x.trim()).filter(Boolean),
      };
      return editing ? updateAdminPlan(editing.id, payload) : createAdminPlan({
        ...payload, code: planForm.code.trim().toLowerCase(), is_active: true, sort_order: (plans.data?.length ?? 0) + 1,
      });
    },
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["sa-console-plans"] }); setShowPlanForm(false); setEditing(null); setPlanForm(emptyPlan); setError(""); },
    onError: (e: any) => setError(e?.response?.data?.detail || "No se pudo guardar el plan."),
  });
  const togglePlan = useMutation({
    mutationFn: (plan: AdminPlan) => updateAdminPlan(plan.id, { is_active: !plan.is_active }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["sa-console-plans"] }),
    onError: (e: any) => setError(e?.response?.data?.detail || "No se pudo actualizar el plan."),
  });
  const changeUser = useMutation({
    mutationFn: ({ id, is_active, is_blocked }: { id: number; is_active: boolean; is_blocked: boolean }) =>
      updateGlobalUserStatus(id, { is_active, is_blocked }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["sa-console-users"] }); qc.invalidateQueries({ queryKey: ["sa-console-operations"] }); },
    onError: (e: any) => setError(e?.response?.data?.detail || "No se pudo actualizar el usuario."),
  });

  const updateTicket = useMutation({
    mutationFn: ({ id, data }: { id: number; data: { status?: string; priority?: string; message?: string } }) =>
      updateSupportTicket(id, data),
    onSuccess: (_result, variables) => {
      qc.invalidateQueries({ queryKey: ["sa-console-support"] });
      if (variables.data.message) setTicketReplies(current => ({ ...current, [variables.id]: "" }));
      setError("");
    },
    onError: (e: any) => setError(e?.response?.data?.detail || "No se pudo actualizar el ticket."),
  });
  const saveSettings = useMutation({
    mutationFn: () => updatePlatformSettings(settingForm || {}),
    onSuccess: (data) => { setSettingForm(data); qc.invalidateQueries({ queryKey: ["sa-console-settings"] }); setError(""); },
    onError: (e: any) => setError(e?.response?.data?.detail || "No se pudo guardar la configuración."),
  });

  const tabs = [
    ["plans", "Planes", CreditCard], ["users", "Usuarios globales", Users],
    ["audit", "Auditoría", ClipboardList], ["support", "Soporte", ClipboardList],
    ["operations", "Operaciones", Activity], ["settings", "Configuración", ShieldCheck], ["network-admins", "Permisos de red", ShieldCheck],
  ] as const;

  function startCreate() { setEditing(null); setPlanForm(emptyPlan); setError(""); setShowPlanForm(true); }
  function startEdit(plan: AdminPlan) {
    setEditing(plan);
    setPlanForm({
      code: plan.code, name: plan.name, description: plan.description || "", currency: plan.currency,
      monthly_price: plan.monthly_price_cents == null ? "" : String(plan.monthly_price_cents / 100),
      yearly_price: plan.yearly_price_cents == null ? "" : String(plan.yearly_price_cents / 100),
      max_staff: plan.max_staff == null ? "" : String(plan.max_staff),
      max_doctors: plan.max_doctors == null ? "" : String(plan.max_doctors),
      max_patients: plan.max_patients == null ? "" : String(plan.max_patients),
      max_appointments_month: plan.max_appointments_month == null ? "" : String(plan.max_appointments_month),
      features: (plan.features || []).join(", "),
    });
    setError(""); setShowPlanForm(true);
  }

  const totalPages = useMemo(() => Math.max(1, Math.ceil((tab === "users" ? users.data?.total ?? 0 : audit.data?.total ?? 0) / 25)), [tab, users.data?.total, audit.data?.total]);

  return <section className="card space-y-5">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div><h2 className="text-xl font-extrabold">Centro de control global</h2><p className="text-sm text-ink-500">Administración SaaS, cuentas y trazabilidad. No muestra historias clínicas ni contenido médico.</p></div>
      <div role="tablist" aria-label="Secciones del centro de control" className="flex flex-wrap gap-2">
        {tabs.map(([key, label, Icon], index) => <button key={key} type="button" role="tab"
          id={`sa-console-tab-${key}`} aria-label={label} aria-selected={tab === key}
          aria-controls={tab === key ? `sa-console-panel-${key}` : undefined}
          tabIndex={tab === key ? 0 : -1}
          onKeyDown={(event) => {
            let nextIndex = index;
            if (event.key === "ArrowRight") nextIndex = (index + 1) % tabs.length;
            else if (event.key === "ArrowLeft") nextIndex = (index - 1 + tabs.length) % tabs.length;
            else if (event.key === "Home") nextIndex = 0;
            else if (event.key === "End") nextIndex = tabs.length - 1;
            else return;
            event.preventDefault();
            const nextKey = tabs[nextIndex][0];
            setTab(nextKey);
            document.getElementById(`sa-console-tab-${nextKey}`)?.focus();
          }}
          onClick={() => { setTab(key); setOffset(0); setError(""); }}
          className={`btn-sm rounded-lg px-3 py-2 flex items-center gap-1.5 ${tab === key ? "bg-brand-600 text-white" : "btn-secondary"}`}>
          <Icon className="w-4 h-4" />{label}
        </button>)}
      </div>
    </div>

    <div id={`sa-console-panel-${tab}`} role="tabpanel" aria-labelledby={`sa-console-tab-${tab}`} tabIndex={0} className="outline-none">
    {tab === "plans" && <div className="space-y-4">
      <div className="flex justify-between items-center gap-3"><div><h3 className="font-bold">Catálogo de planes</h3><p className="text-xs text-ink-500">Precios en unidades monetarias; se almacenan en centavos.</p></div><button className="btn-primary btn-sm" onClick={startCreate}><Plus className="w-4 h-4" /> Nuevo plan</button></div>
      {plans.isLoading ? <p>Cargando planes…</p> : plans.isError ? <p className="text-rose-600">No se pudo cargar el catálogo.</p> : <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-3">
        {plans.data?.map(plan => <article key={plan.id} className="rounded-xl border border-ink-200 p-4 space-y-3">
          <div className="flex justify-between gap-2"><div><h4 className="font-extrabold">{plan.name}</h4><p className="text-xs text-ink-500 font-mono">{plan.code}</p></div><span className={`badge ${plan.is_active ? "badge-green" : "badge-gray"}`}>{plan.is_active ? "Activo" : "Inactivo"}</span></div>
          <p className="text-sm text-ink-600 min-h-10">{plan.description || "Sin descripción"}</p>
          <div className="grid grid-cols-2 gap-2 text-sm"><div><span className="text-ink-500 text-xs block">Mensual</span><b>{money(plan.monthly_price_cents, plan.currency)}</b></div><div><span className="text-ink-500 text-xs block">Anual</span><b>{money(plan.yearly_price_cents, plan.currency)}</b></div></div>
          <div className="text-xs text-ink-500">Personal: {plan.max_staff ?? "Ilimitado"} · Médicos: {plan.max_doctors ?? "Ilimitado"}<br/>Pacientes: {plan.max_patients ?? "Ilimitado"} · Citas/mes: {plan.max_appointments_month ?? "Ilimitado"}</div>
          <div className="flex gap-2"><button className="btn-secondary btn-sm flex-1" onClick={() => startEdit(plan)}>Editar</button><button className="btn-secondary btn-sm flex-1" disabled={togglePlan.isPending} onClick={() => togglePlan.mutate(plan)}>{plan.is_active ? "Desactivar" : "Activar"}</button></div>
        </article>)}
        {!plans.data?.length && <p className="text-sm text-ink-500">No hay planes registrados.</p>}
      </div>}
      {showPlanForm && <div className="rounded-xl border border-brand-200 p-4 space-y-3">
        <h4 className="font-bold">{editing ? "Editar plan" : "Crear plan"}</h4>
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
          <Field label="Código" value={planForm.code} disabled={!!editing} onChange={v=>setPlanForm({...planForm,code:v})}/>
          <Field label="Nombre" value={planForm.name} onChange={v=>setPlanForm({...planForm,name:v})}/>
          <Field label="Moneda ISO" value={planForm.currency} onChange={v=>setPlanForm({...planForm,currency:v})}/>
          <Field label="Precio mensual" value={planForm.monthly_price} type="number" onChange={v=>setPlanForm({...planForm,monthly_price:v})}/>
          <Field label="Precio anual" value={planForm.yearly_price} type="number" onChange={v=>setPlanForm({...planForm,yearly_price:v})}/>
          <Field label="Máximo personal" value={planForm.max_staff} type="number" onChange={v=>setPlanForm({...planForm,max_staff:v})}/>
          <Field label="Máximo médicos" value={planForm.max_doctors} type="number" onChange={v=>setPlanForm({...planForm,max_doctors:v})}/>
          <Field label="Máximo pacientes" value={planForm.max_patients} type="number" onChange={v=>setPlanForm({...planForm,max_patients:v})}/>
          <Field label="Citas por mes" value={planForm.max_appointments_month} type="number" onChange={v=>setPlanForm({...planForm,max_appointments_month:v})}/>
          <div className="sm:col-span-2 lg:col-span-3"><label className="label">Descripción</label><input className="input" value={planForm.description} onChange={e=>setPlanForm({...planForm,description:e.target.value})}/></div>
          <div className="sm:col-span-2 lg:col-span-3"><label className="label">Funcionalidades (separadas por coma)</label><input className="input" value={planForm.features} onChange={e=>setPlanForm({...planForm,features:e.target.value})}/></div>
        </div>
        {error && <p className="text-sm text-rose-600">{error}</p>}
        <div className="flex flex-col-reverse sm:flex-row justify-end gap-2"><button className="btn-secondary w-full sm:w-auto" onClick={()=>setShowPlanForm(false)}>Cancelar</button><button className="btn-primary w-full sm:w-auto" disabled={savePlan.isPending || !planForm.name.trim() || (!editing && !planForm.code.trim())} onClick={()=>savePlan.mutate()}>{savePlan.isPending ? "Guardando…" : "Guardar plan"}</button></div>
      </div>}
    </div>}

    {tab === "users" && <div className="space-y-3">
      <div className="flex flex-col sm:flex-row flex-wrap gap-2"><div className="relative flex-1 min-w-0 sm:min-w-48"><Search className="absolute left-3 top-2.5 w-4 h-4 text-ink-400"/><input className="input pl-9" placeholder="Buscar por nombre o correo" value={search} onChange={e=>{setSearch(e.target.value);setOffset(0)}}/></div><select className="select w-full sm:w-40" value={userStatus} onChange={e=>{setUserStatus(e.target.value);setOffset(0)}}><option value="">Todos los estados</option><option value="active">Activos</option><option value="blocked">Bloqueados</option><option value="inactive">Inactivos</option><option value="deleted">Eliminados</option></select></div>
      {users.isLoading ? <p>Cargando usuarios…</p> : users.isError ? <p className="text-rose-600">No se pudieron cargar las cuentas.</p> : <><div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="text-left text-ink-500"><th className="p-2">Cuenta</th><th className="p-2">Clínica</th><th className="p-2">Rol</th><th className="p-2">Estado</th><th className="p-2">Seguridad</th><th className="p-2">Acción</th></tr></thead><tbody>{users.data?.items.map(user=><tr key={user.id} className="border-t border-ink-100"><td className="p-2"><b>{user.full_name}</b><div className="text-xs text-ink-500">{user.email}</div></td><td className="p-2">{user.tenant_name || "—"}</td><td className="p-2 capitalize">{user.role}</td><td className="p-2">{user.deleted_at ? "Eliminado" : user.is_blocked ? "Bloqueado" : user.is_active ? "Activo" : "Inactivo"}</td><td className="p-2 text-xs">{user.email_verified ? "Correo verificado" : "Sin verificar"}<br/>{user.two_factor_enabled ? "2FA activo" : "Sin 2FA"}</td><td className="p-2">{user.deleted_at ? "—" : <button className="btn-secondary btn-sm" disabled={changeUser.isPending} onClick={()=>changeUser.mutate(user.is_blocked ? {id:user.id,is_active:true,is_blocked:false} : {id:user.id,is_active:false,is_blocked:true})}>{user.is_blocked ? "Desbloquear" : "Bloquear"}</button>}</td></tr>)}</tbody></table></div><Pager offset={offset} total={users.data?.total ?? 0} totalPages={totalPages} onChange={setOffset}/></>}
      {error && <p className="text-sm text-rose-600">{error}</p>}
    </div>}

    {tab === "audit" && <div className="space-y-3">
      <div className="flex flex-wrap gap-2"><input className="input flex-1 min-w-40" placeholder="Filtrar acción" value={auditAction} onChange={e=>{setAuditAction(e.target.value);setOffset(0)}}/><select className="select w-44" value={auditEntity} onChange={e=>{setAuditEntity(e.target.value);setOffset(0)}}><option value="">Todas las entidades</option><option value="tenant">Clínicas</option><option value="user">Usuarios</option></select></div>
      {audit.isLoading ? <p>Cargando auditoría…</p> : audit.isError ? <p className="text-rose-600">No se pudo cargar la auditoría.</p> : <><div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="text-left text-ink-500"><th className="p-2">Fecha</th><th className="p-2">Actor ID</th><th className="p-2">Acción</th><th className="p-2">Entidad</th><th className="p-2">ID</th><th className="p-2">IP</th></tr></thead><tbody>{audit.data?.items.map(event=><tr key={event.id} className="border-t border-ink-100"><td className="p-2 whitespace-nowrap">{event.created_at ? new Date(event.created_at).toLocaleString() : "—"}</td><td className="p-2">{event.actor_id ?? "Sistema"}</td><td className="p-2 font-medium">{event.action}</td><td className="p-2">{event.entity || "—"}</td><td className="p-2">{event.entity_id ?? "—"}</td><td className="p-2">{event.ip || "—"}</td></tr>)}</tbody></table></div><Pager offset={offset} total={audit.data?.total ?? 0} totalPages={totalPages} onChange={setOffset}/></>}
    </div>}

    {tab === "support" && <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3"><div><h3 className="font-bold">Centro de soporte</h3><p className="text-xs text-ink-500">Solicitudes de ayuda de las clínicas. No solicites ni compartas datos identificables de pacientes.</p></div><select className="select w-44" value={ticketStatus} onChange={e=>{setTicketStatus(e.target.value);setOffset(0)}}><option value="">Todos los estados</option><option value="open">Abiertos</option><option value="in_progress">En progreso</option><option value="waiting_user">Esperando usuario</option><option value="resolved">Resueltos</option><option value="closed">Cerrados</option></select></div>
      {support.isLoading ? <p>Cargando tickets…</p> : support.isError ? <p className="text-rose-600">No se pudieron cargar los tickets.</p> : <div className="space-y-3">
        {support.data?.items.map(ticket=><article key={ticket.id} className="rounded-xl border border-ink-200 p-4 space-y-3">
          <div className="flex flex-wrap justify-between gap-2"><div><h4 className="font-bold">{ticket.subject}</h4><p className="text-xs text-ink-500">{ticket.tenant_name || "Sin clínica"} · {ticket.created_by_email || "Cuenta eliminada"} · {ticket.category}</p></div><span className="badge badge-gray">#{ticket.id}</span></div>
          <p className="text-sm whitespace-pre-wrap">{ticket.description}</p>
          <div className="grid sm:grid-cols-2 gap-2"><label className="text-xs text-ink-500">Estado<select className="select mt-1" value={ticket.status} onChange={e=>updateTicket.mutate({id:ticket.id,data:{status:e.target.value}})}><option value="open">Abierto</option><option value="in_progress">En progreso</option><option value="waiting_user">Esperando usuario</option><option value="resolved">Resuelto</option><option value="closed">Cerrado</option></select></label><label className="text-xs text-ink-500">Prioridad<select className="select mt-1" value={ticket.priority} onChange={e=>updateTicket.mutate({id:ticket.id,data:{priority:e.target.value}})}><option value="low">Baja</option><option value="normal">Normal</option><option value="high">Alta</option><option value="urgent">Urgente</option></select></label></div>
          {!!ticket.messages?.length && <div className="rounded-lg bg-ink-50 p-3 space-y-2">{ticket.messages.map((message,index)=><div key={index} className="text-sm"><div className="text-xs text-ink-500">{message.author_role} · {new Date(message.created_at).toLocaleString()}</div>{message.message}</div>)}</div>}
          <div className="flex flex-col sm:flex-row gap-2"><input className="input flex-1" placeholder="Escribir respuesta al solicitante…" value={ticketReplies[ticket.id] || ""} onChange={e=>setTicketReplies(current=>({...current,[ticket.id]:e.target.value}))}/><button className="btn-primary btn-sm" disabled={updateTicket.isPending || !(ticketReplies[ticket.id] || "").trim()} onClick={()=>updateTicket.mutate({id:ticket.id,data:{message:ticketReplies[ticket.id]}})}>Enviar respuesta</button></div>
        </article>)}
        {!support.data?.items.length && <p className="text-sm text-ink-500">No hay solicitudes para este filtro.</p>}
        <Pager offset={offset} total={support.data?.total ?? 0} totalPages={Math.max(1,Math.ceil((support.data?.total ?? 0)/25))} onChange={setOffset}/>
      </div>}
      {error && <p className="text-sm text-rose-600">{error}</p>}
    </div>}

    {tab === "network-admins" && <NetworkAdminGrants />}

    {tab === "settings" && <div className="space-y-4">
      <div><h3 className="font-bold">Configuración global</h3><p className="text-xs text-ink-500">Preferencias centralizadas de la plataforma. El modo de mantenimiento y los avisos quedan almacenados para su aplicación en los flujos correspondientes.</p></div>
      {settings.isLoading ? <p>Cargando configuración…</p> : settings.isError ? <p className="text-rose-600">No se pudo cargar la configuración.</p> : settingForm && <div className="max-w-3xl space-y-4">
        <ToggleSetting label="Modo mantenimiento" description="Guarda el estado de mantenimiento; no bloquea automáticamente el tráfico de la plataforma." checked={settingForm.maintenance_mode} onChange={v=>setSettingForm({...settingForm,maintenance_mode:v})}/>
        <ToggleSetting label="Registro público habilitado" description="Controla los formularios públicos de registro de pacientes y clínicas." checked={settingForm.public_registration_enabled} onChange={v=>setSettingForm({...settingForm,public_registration_enabled:v})}/>
        <ToggleSetting label="Aviso global habilitado" description="Guarda el aviso global; su publicación automática en las pantallas públicas queda pendiente de integración." checked={settingForm.announcement_enabled} onChange={v=>setSettingForm({...settingForm,announcement_enabled:v})}/>
        <div><label className="label">Mensaje del aviso</label><textarea className="input min-h-24" maxLength={500} value={settingForm.announcement_message} onChange={e=>setSettingForm({...settingForm,announcement_message:e.target.value})}/></div>
        <div><label className="label">Idioma predeterminado</label><select className="select max-w-xs" value={settingForm.default_language} onChange={e=>setSettingForm({...settingForm,default_language:e.target.value as PlatformSettings["default_language"]})}><option value="en">English</option><option value="es">Español</option><option value="pt">Português</option><option value="fr">Français</option></select></div>
        <div className="flex justify-end"><button className="btn-primary" disabled={saveSettings.isPending} onClick={()=>saveSettings.mutate()}>{saveSettings.isPending ? "Guardando…" : "Guardar configuración"}</button></div>
      </div>}
      {error && <p className="text-sm text-rose-600">{error}</p>}
    </div>}

    {tab === "operations" && <div className="space-y-4">
      <div className="flex items-center gap-2"><ShieldCheck className="w-5 h-5 text-brand-600"/><div><h3 className="font-bold">Estado operativo</h3><p className="text-xs text-ink-500">Indicadores derivados de la base de datos; no sustituyen una monitorización externa.</p></div><button className="btn-secondary btn-sm ml-auto" onClick={()=>operations.refetch()}>Actualizar</button></div>
      {operations.isLoading ? <p>Cargando estado…</p> : operations.isError ? <p className="text-rose-600">No se pudo consultar el estado operativo.</p> : operations.data && <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
        <OperationCard icon={Building2} label="Clínicas totales" value={operations.data.clinics_total}/>
        <OperationCard icon={Building2} label="Clínicas activas" value={operations.data.clinics_active}/>
        <OperationCard icon={Building2} label="Clínicas suspendidas" value={operations.data.clinics_suspended}/>
        <OperationCard icon={Building2} label="Bajas pendientes" value={operations.data.clinics_pending_deletion}/>
        <OperationCard icon={Users} label="Usuarios con bloqueo temporal" value={operations.data.users_locked}/>
        <OperationCard icon={ClipboardList} label="Eventos de auditoría · 24 h" value={operations.data.audit_events_24h}/>
        <OperationCard icon={CreditCard} label="Suscripciones con pago pendiente" value={operations.data.subscriptions_past_due}/>
      </div>}
    </div>}
    </div>
  </section>;
}

function ToggleSetting({label,description,checked,onChange}:{label:string;description:string;checked:boolean;onChange:(value:boolean)=>void}) { return <label className="flex items-start gap-3 rounded-xl border border-ink-100 p-4 cursor-pointer"><input type="checkbox" className="mt-1" checked={checked} onChange={e=>onChange(e.target.checked)}/><span><b className="text-sm">{label}</b><span className="block text-xs text-ink-500">{description}</span></span></label>; }
function Field({label,value,onChange,type="text",disabled=false}:{label:string;value:string;onChange:(v:string)=>void;type?:string;disabled?:boolean}) {
  return <div><label className="label">{label}</label><input className="input" type={type} min={type==="number" ? "0" : undefined} step={type==="number" ? "any" : undefined} disabled={disabled} value={value} onChange={e=>onChange(e.target.value)}/></div>;
}
function Pager({offset,total,totalPages,onChange}:{offset:number;total:number;totalPages:number;onChange:(v:number)=>void}) {
  return <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 text-xs text-ink-500"><span>{total} registros · página {Math.floor(offset/25)+1} de {totalPages}</span><div className="flex gap-2"><button className="btn-secondary btn-sm" disabled={offset===0} onClick={()=>onChange(Math.max(0,offset-25))}>Anterior</button><button className="btn-secondary btn-sm" disabled={offset+25>=total} onClick={()=>onChange(offset+25)}>Siguiente</button></div></div>;
}
function OperationCard({icon:Icon,label,value}:{icon:React.FC<any>;label:string;value:number}) {
  return <div className="rounded-xl border border-ink-100 p-4"><Icon className="w-4 h-4 text-brand-600 mb-2"/><div className="text-2xl font-extrabold">{value}</div><div className="text-xs text-ink-500">{label}</div></div>;
}
