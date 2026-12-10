import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Network, Plus, Building2, MapPin, X } from "lucide-react";
import Modal from "../../../components/ui/Modal";
import { Spinner } from "../../../components/ui/Spinner";
import { api } from "../../../services/api";

interface NetworkClinic {
  id: number;
  name: string;
  slug: string;
  city?: string;
  country?: string;
  address_line?: string;
  latitude?: number;
  longitude?: number;
  status: string;
  member_count?: number;
}

const listMyNetwork = (): Promise<NetworkClinic[]> =>
  api.get<NetworkClinic[]>("/clinics/my-network").then((r) => r.data);

const getAllClinicsForAdmin = (): Promise<NetworkClinic[]> =>
  api.get<NetworkClinic[]>("/clinics/all-clinics").then((r) => r.data);

const addToNetwork = (member_tenant_id: number) =>
  api.post("/clinics/network/add", { member_tenant_id }).then((r) => r.data);

const removeFromNetwork = (member_tenant_id: number) =>
  api.delete(`/clinics/network/${member_tenant_id}`).then((r) => r.data);

export default function ClinicNetworkTab() {
  const qc = useQueryClient();
  const [addOpen, setAddOpen] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const { data: network = [], isLoading } = useQuery({
    queryKey: ["my-network"],
    queryFn: listMyNetwork,
  });

  const { data: allClinics = [] } = useQuery({
    queryKey: ["all-clinics"],
    queryFn: getAllClinicsForAdmin,
    enabled: addOpen,
  });

  const add = useMutation({
    mutationFn: addToNetwork,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["my-network"] });
      setAddOpen(false);
    },
    onError: (e: any) => setErr(e?.response?.data?.detail ?? "No se pudo agregar la clínica"),
  });

  const remove = useMutation({
    mutationFn: removeFromNetwork,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["my-network"] }),
  });

  // Clinics not yet in the network
  const networkIds = new Set(network.map((c) => c.id));
  const available = allClinics.filter((c) => !networkIds.has(c.id));

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold flex items-center gap-2">
            <Network className="w-5 h-5 text-brand-600" /> Red de clínicas
          </h2>
          <p className="text-sm text-ink-500">
            Agrupá varias clínicas bajo tu administración. Los datos de pacientes y turnos permanecen
            independientes por clínica, pero podés gestionar el equipo desde un solo panel.
          </p>
        </div>
        <button className="btn-gradient" onClick={() => { setErr(null); setAddOpen(true); }}>
          <Plus className="w-4 h-4" /> Agregar clínica a la red
        </button>
      </div>

      {/* Info banner */}
      <div className="bg-brand-50 border border-brand-200 rounded-xl px-4 py-3 text-sm text-brand-800">
        <strong>Privacidad garantizada:</strong> Cada clínica mantiene sus datos de pacientes, turnos e
        historia clínica completamente separados. Solo podés ver estadísticas agregadas entre clínicas.
      </div>

      {isLoading ? <Spinner /> : network.length === 0 ? (
        <div className="card text-center py-12 text-ink-400">
          <Network className="w-10 h-10 mx-auto mb-3 text-ink-300" />
          <div className="font-semibold mb-1">Tu clínica no pertenece a ninguna red</div>
          <p className="text-sm">Agregá otras clínicas que administres para gestionarlas juntas.</p>
        </div>
      ) : (
        <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-4">
          {network.map((c) => (
            <div key={c.id} className="card border border-ink-200 hover:border-brand-300 transition">
              <div className="flex items-start justify-between mb-3">
                <div className="flex items-center gap-2">
                  <Building2 className="w-5 h-5 text-brand-600 flex-shrink-0" />
                  <div>
                    <div className="font-bold text-sm">{c.name}</div>
                    <div className="text-xs text-ink-400 font-mono">{c.slug}</div>
                  </div>
                </div>
                <button
                  className="btn-ghost p-1 text-rose-500"
                  onClick={() => {
                    if (confirm(`¿Quitar ${c.name} de la red?`)) remove.mutate(c.id);
                  }}
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
              {(c.city || c.country) && (
                <div className="flex items-center gap-1 text-xs text-ink-500 mb-2">
                  <MapPin className="w-3 h-3" />
                  {[c.city, c.country].filter(Boolean).join(", ")}
                </div>
              )}
              <div className="flex items-center gap-1 text-xs text-ink-500">
                <span className={`badge ${c.status === "active" ? "badge-green" : "badge-rose"}`}>
                  {c.status === "active" ? "Activa" : "Suspendida"}
                </span>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Add clinic modal */}
      <Modal open={addOpen} onClose={() => setAddOpen(false)} title="Agregar clínica a la red" size="md">
        <div className="space-y-4">
          <p className="text-sm text-ink-500">
            Seleccioná una clínica que ya esté registrada en la plataforma. Podés crear nuevas clínicas
            desde el panel de Superadmin.
          </p>
          {available.length === 0 ? (
            <div className="text-ink-400 text-sm py-4 text-center">
              No hay clínicas disponibles para agregar. Todas ya están en tu red o no existen otras clínicas.
            </div>
          ) : (
            <div className="space-y-2 max-h-72 overflow-y-auto">
              {available.map((c) => (
                <div key={c.id}
                  className="flex items-center justify-between px-4 py-3 bg-ink-50 rounded-xl border border-ink-200">
                  <div>
                    <div className="font-semibold text-sm">{c.name}</div>
                    <div className="text-xs text-ink-400">
                      {[c.city, c.country].filter(Boolean).join(", ") || c.slug}
                    </div>
                  </div>
                  <button
                    className="btn-primary btn-sm"
                    disabled={add.isPending}
                    onClick={() => add.mutate(c.id)}
                  >
                    <Plus className="w-3.5 h-3.5" /> Agregar
                  </button>
                </div>
              ))}
            </div>
          )}
          {err && <div className="text-sm text-rose-600">{err}</div>}
        </div>
      </Modal>
    </div>
  );
}
