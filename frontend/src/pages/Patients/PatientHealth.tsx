import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Activity, CalendarDays, FileText, FolderOpen, UserRound } from "lucide-react";
import { getMyPatient } from "../../services/patients";
import { listAppointments } from "../../services/appointments";
import { listRecordsForPatient } from "../../services/ehr";
import { listPatientDocuments } from "../../services/patientDocuments";
import { Spinner } from "../../components/ui/Spinner";

export default function PatientHealth() {
  const patient = useQuery({ queryKey: ["patient", "me"], queryFn: getMyPatient, staleTime: 30_000 });
  const appointments = useQuery({ queryKey: ["appointments", "patient"], queryFn: () => listAppointments({ page: 1, page_size: 100 }), staleTime: 30_000 });
  const records = useQuery({ queryKey: ["patient-health-records", patient.data?.id], queryFn: () => listRecordsForPatient(patient.data!.id), enabled: !!patient.data?.id, staleTime: 30_000 });
  const documents = useQuery({ queryKey: ["patient-documents", patient.data?.id], queryFn: () => listPatientDocuments(patient.data!.id), enabled: !!patient.data?.id, staleTime: 30_000 });

  if (patient.isLoading) return <div className="p-8 flex justify-center"><Spinner /></div>;
  if (patient.isError || !patient.data) return <div className="p-8"><div className="card text-rose-600">No se pudo cargar tu información clínica.</div></div>;

  const next = (appointments.data ?? []).filter(a => new Date(a.starts_at) >= new Date() && !["cancelled", "no_show"].includes(a.status)).sort((a,b) => a.starts_at.localeCompare(b.starts_at)).slice(0,3);
  const latest = records.data ?? [];
  const links = [
    {to:"/appointments",label:"Mis citas",description:"Consultar y gestionar tus turnos",icon:CalendarDays},
    {to:"/medical-records",label:"Mi historial clínico",description:"Consultar las consultas registradas",icon:Activity},
    {to:"/my-documents",label:"Mis documentos",description:"Subir y descargar documentos médicos",icon:FolderOpen},
    {to:"/consents",label:"Consentimientos",description:"Revisar y gestionar consentimientos",icon:FileText},
    {to:"/profile",label:"Mi perfil",description:"Actualizar tus datos de contacto",icon:UserRound},
  ];

  return <div className="max-w-5xl mx-auto p-4 md:p-8 space-y-6">
    <header><p className="text-sm text-ink-500">Portal del paciente</p><h1 className="text-3xl font-extrabold">Mi salud</h1><p className="text-ink-500 mt-1">Hola, {patient.data.full_name}. Aquí puedes consultar tu información clínica y tus servicios.</p></header>
    <section className="grid sm:grid-cols-3 gap-3">
      <div className="card"><p className="text-xs text-ink-500">Próximas citas</p><p className="text-3xl font-extrabold">{appointments.isLoading ? "—" : next.length}</p></div>
      <div className="card"><p className="text-xs text-ink-500">Consultas registradas</p><p className="text-3xl font-extrabold">{records.isLoading ? "—" : latest.length}</p></div>
      <div className="card"><p className="text-xs text-ink-500">Documentos médicos</p><p className="text-3xl font-extrabold">{documents.isLoading ? "—" : documents.data?.length ?? 0}</p></div>
    </section>
    <section className="card space-y-3">
      <div className="flex items-center justify-between gap-2"><h2 className="font-bold text-lg">Próximas citas</h2><Link className="text-sm text-brand-600" to="/appointments">Ver todas</Link></div>
      {appointments.isLoading ? <Spinner /> : next.length ? next.map(a => <div key={a.id} className="border-t border-ink-100 pt-3 flex justify-between gap-3"><div><p className="font-semibold">{a.doctor_name ?? "Profesional médico"}</p><p className="text-sm text-ink-500">{new Date(a.starts_at).toLocaleString()} · {a.appointment_type}</p></div><span className="text-xs rounded-full bg-brand-50 text-brand-700 px-2 py-1 h-fit">{a.status}</span></div>) : <p className="text-sm text-ink-500">No tienes citas próximas.</p>}
    </section>
    <section className="grid sm:grid-cols-2 gap-3">
      {links.map(item => <Link key={item.to} to={item.to} className="card hover:shadow-md transition flex gap-3 items-start"><item.icon className="w-5 h-5 text-brand-600 mt-1" /><div><p className="font-bold">{item.label}</p><p className="text-sm text-ink-500">{item.description}</p></div></Link>)}
    </section>
    <p className="text-xs text-ink-400">La información clínica es privada y solo está disponible mediante tu sesión autenticada y los permisos de tu clínica.</p>
  </div>;
}
