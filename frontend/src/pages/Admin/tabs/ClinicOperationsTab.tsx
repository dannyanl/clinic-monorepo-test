import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Activity, CalendarCheck, Users, MapPin } from "lucide-react";
import { getClinicOperations } from "../../../services/admin";
import { Spinner } from "../../../components/ui/Spinner";

function isoDate(date: Date) { return date.toISOString().slice(0, 10); }
const today = isoDate(new Date());
const monthStart = isoDate(new Date(new Date().getFullYear(), new Date().getMonth(), 1));

export default function ClinicOperationsTab() {
  const [from, setFrom] = useState(monthStart);
  const [to, setTo] = useState(today);
  const query = useQuery({
    queryKey: ["clinic-operations", from, to],
    queryFn: () => getClinicOperations(from, to),
    enabled: !!from && !!to && from <= to,
  });
  const data = query.data;
  const metrics = [
    { label: "Citas del período", value: data?.appointments.total ?? 0, icon: CalendarCheck },
    { label: "Completadas", value: data?.appointments.completed ?? 0, icon: Activity },
    { label: "Personal activo", value: data?.staff.active ?? 0, icon: Users },
    { label: "Sedes con actividad", value: data?.locations.filter(x=>x.appointments>0).length ?? 0, icon: MapPin },
  ];
  return <div className="space-y-5">
    <div className="flex flex-col sm:flex-row sm:items-end gap-3 justify-between">
      <div><h2 className="text-xl font-bold">Productividad de la clínica</h2><p className="text-sm text-ink-500">Indicadores operativos agregados, sin mostrar información de pacientes.</p></div>
      <div className="flex flex-wrap gap-2"><label className="text-xs text-ink-500">Desde<input className="input mt-1" type="date" value={from} max={to || today} onChange={e=>setFrom(e.target.value)}/></label><label className="text-xs text-ink-500">Hasta<input className="input mt-1" type="date" value={to} min={from} max={today} onChange={e=>setTo(e.target.value)}/></label></div>
    </div>
    {query.isLoading ? <Spinner/> : query.isError ? <p className="text-sm text-rose-600">No se pudieron cargar los indicadores.</p> : data && <>
      <div className="grid sm:grid-cols-2 xl:grid-cols-4 gap-3">{metrics.map(({label,value,icon:Icon})=><div key={label} className="card flex items-center gap-3"><div className="rounded-xl bg-brand-50 p-3 text-brand-700"><Icon className="w-5 h-5"/></div><div><p className="text-xs text-ink-500">{label}</p><p className="text-2xl font-extrabold tabular-nums">{value}</p></div></div>)}</div>
      <div className="grid sm:grid-cols-2 gap-3">
        <div className="card"><h3 className="font-bold mb-3">Estado de las citas</h3><div className="space-y-2">{[["Completadas",data.appointments.completed],["Confirmadas",data.appointments.confirmed],["Pendientes",data.appointments.pending],["En recepción",data.appointments.checked_in],["Canceladas",data.appointments.cancelled],["Ausencias",data.appointments.no_show]].map(([label,value])=><div key={label} className="flex justify-between text-sm"><span className="text-ink-500">{label}</span><b>{value}</b></div>)}</div></div>
        <div className="card"><h3 className="font-bold mb-3">Indicadores de calidad operativa</h3><div className="space-y-4"><div><div className="flex justify-between text-sm mb-1"><span>Finalización</span><b>{data.appointments.completion_rate}%</b></div><div className="h-2 rounded-full bg-ink-100 overflow-hidden"><div className="h-full bg-emerald-500" style={{width:`${data.appointments.completion_rate}%`}}/></div></div><div><div className="flex justify-between text-sm mb-1"><span>Ausencias (no-show)</span><b>{data.appointments.no_show_rate}%</b></div><div className="h-2 rounded-full bg-ink-100 overflow-hidden"><div className="h-full bg-amber-500" style={{width:`${data.appointments.no_show_rate}%`}}/></div></div><div className="flex justify-between text-sm border-t border-ink-100 pt-3"><span>Personal inactivo</span><b>{data.staff.inactive}</b></div><div className="flex justify-between text-sm"><span>Personal total</span><b>{data.staff.total}</b></div></div></div>
      </div>
      <div className="grid xl:grid-cols-2 gap-3">
        <div className="card p-0 overflow-hidden"><div className="p-4 font-bold">Actividad por profesional</div><div className="overflow-x-auto"><table className="w-full text-sm"><thead className="bg-ink-50"><tr><th className="text-left p-3">Profesional</th><th className="text-right p-3">Citas</th><th className="text-right p-3">Completadas</th><th className="text-right p-3">Ausencias</th></tr></thead><tbody>{data.doctors.map(row=><tr key={row.doctor_id} className="border-t border-ink-100"><td className="p-3 font-medium">{row.doctor_name}</td><td className="p-3 text-right">{row.appointments}</td><td className="p-3 text-right">{row.completed}</td><td className="p-3 text-right">{row.no_show}</td></tr>)}</tbody></table></div>{!data.doctors.length && <p className="p-4 text-sm text-ink-500">Sin actividad de profesionales en el período.</p>}</div>
        <div className="card p-0 overflow-hidden"><div className="p-4 font-bold">Actividad por sede</div><div className="overflow-x-auto"><table className="w-full text-sm"><thead className="bg-ink-50"><tr><th className="text-left p-3">Sede</th><th className="text-right p-3">Citas</th></tr></thead><tbody>{data.locations.map(row=><tr key={row.location_id} className="border-t border-ink-100"><td className="p-3 font-medium">{row.location_name}</td><td className="p-3 text-right">{row.appointments}</td></tr>)}</tbody></table></div>{!data.locations.length && <p className="p-4 text-sm text-ink-500">No hay sedes registradas.</p>}</div>
      </div>
      <p className="text-xs text-ink-400">Período consultado: {data.period.from} a {data.period.to}. Las métricas son operativas y no constituyen indicadores clínicos de calidad asistencial.</p>
    </>}
  </div>;
}
