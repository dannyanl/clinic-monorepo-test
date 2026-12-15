import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { LifeBuoy, Send } from "lucide-react";
import { createSupportTicket, listMySupportTickets } from "../../services/superadminConsole";

const statusLabel: Record<string, string> = {
  open: "Abierto", in_progress: "En progreso", waiting_user: "Esperando respuesta",
  resolved: "Resuelto", closed: "Cerrado",
};

export default function SupportPage() {
  const qc = useQueryClient();
  const [subject, setSubject] = useState("");
  const [description, setDescription] = useState("");
  const [category, setCategory] = useState("general");
  const [error, setError] = useState("");
  const tickets = useQuery({ queryKey: ["my-support-tickets"], queryFn: listMySupportTickets });
  const create = useMutation({
    mutationFn: () => createSupportTicket({ subject, description, category }),
    onSuccess: () => {
      setSubject(""); setDescription(""); setCategory("general"); setError("");
      qc.invalidateQueries({ queryKey: ["my-support-tickets"] });
    },
    onError: (e: any) => setError(e?.response?.data?.detail || "No se pudo enviar la solicitud."),
  });

  return <div className="p-6 md:p-10 max-w-5xl mx-auto space-y-6">
    <header className="flex items-center gap-3"><div className="w-11 h-11 rounded-xl bg-brand-100 text-brand-700 grid place-items-center"><LifeBuoy className="w-6 h-6"/></div><div><h1 className="text-2xl font-extrabold">Ayuda y soporte</h1><p className="text-sm text-ink-500">Envía una solicitud al equipo de Clinix y consulta su seguimiento.</p></div></header>
    <section className="card space-y-4">
      <h2 className="font-bold">Nueva solicitud</h2>
      <div className="rounded-lg bg-amber-50 text-amber-900 p-3 text-xs">No incluyas nombres, documentos, diagnósticos, archivos ni ningún dato identificable de pacientes. El soporte técnico no necesita información clínica.</div>
      <div><label className="label">Asunto</label><input className="input" maxLength={180} value={subject} onChange={e=>setSubject(e.target.value)} placeholder="Describe brevemente el problema"/></div>
      <div><label className="label">Categoría</label><select className="select" value={category} onChange={e=>setCategory(e.target.value)}><option value="general">General</option><option value="billing">Facturación</option><option value="technical">Problema técnico</option><option value="security">Seguridad</option><option value="account">Cuenta y acceso</option></select></div>
      <div><label className="label">Descripción</label><textarea className="input min-h-32" maxLength={5000} value={description} onChange={e=>setDescription(e.target.value)} placeholder="Explica qué sucede y los pasos para reproducirlo."/></div>
      {error && <p className="text-sm text-rose-600">{error}</p>}
      <div className="flex justify-end"><button className="btn-primary" disabled={create.isPending || subject.trim().length<5 || description.trim().length<10} onClick={()=>create.mutate()}><Send className="w-4 h-4"/> {create.isPending ? "Enviando…" : "Enviar solicitud"}</button></div>
    </section>
    <section className="space-y-3"><h2 className="font-bold">Mis solicitudes</h2>
      {tickets.isLoading ? <p className="text-sm text-ink-500">Cargando solicitudes…</p> : tickets.isError ? <p className="text-sm text-rose-600">No se pudieron cargar tus solicitudes.</p> : tickets.data?.length ? tickets.data.map(ticket=><article key={ticket.id} className="card space-y-2">
        <div className="flex flex-wrap justify-between gap-2"><div><h3 className="font-bold">{ticket.subject}</h3><p className="text-xs text-ink-500">#{ticket.id} · {ticket.category} · {ticket.created_at ? new Date(ticket.created_at).toLocaleDateString() : "—"}</p></div><span className="badge badge-gray">{statusLabel[ticket.status] || ticket.status}</span></div>
        {ticket.messages?.map((message,index)=><div key={index} className="rounded-lg bg-ink-50 p-3 text-sm"><p className="text-xs text-ink-500 mb-1">{message.author_role === "superadmin" ? "Equipo de soporte" : "Tú"} · {new Date(message.created_at).toLocaleString()}</p>{message.message}</div>)}
      </article>) : <p className="text-sm text-ink-500">Todavía no has enviado solicitudes.</p>}
    </section>
  </div>;
}
