import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Package, Plus, TrendingDown, TrendingUp, AlertTriangle, Filter } from "lucide-react";

import { Spinner } from "../components/ui/Spinner";
import Modal from "../components/ui/Modal";
import { listInventory, createItem, addMovement, type InventoryItem } from "../services/inventory";
import { useAuthStore } from "../store/authStore";
import { useI18n } from "../i18n";

const MEDICATION_TYPES = [
  { value: "", label: "Todos" },
  { value: "supply", label: "Suministro" },
  { value: "otc", label: "OTC (sin receta)" },
  { value: "prescription", label: "Requiere receta (Rx)" },
];

const MOVEMENT_TYPES = [
  { value: "manual", label: "Ajuste manual" },
  { value: "purchase", label: "Compra / ingreso" },
  { value: "prescription_dispensed", label: "Dispensado por receta" },
  { value: "adjustment", label: "Corrección de stock" },
  { value: "expiry", label: "Vencimiento" },
  { value: "return", label: "Devolución" },
];

const MED_TYPE_BADGE: Record<string, string> = {
  supply: "badge badge-blue",
  otc: "badge badge-green",
  prescription: "badge badge-amber",
};

const MED_TYPE_LABEL: Record<string, string> = {
  supply: "Suministro",
  otc: "OTC",
  prescription: "Rx",
};

export default function Inventory() {
  const { t } = useI18n();
  const role = useAuthStore((s) => s.user?.role);
  const canCreate = role === "admin" || role === "pharmacist";
  const qc = useQueryClient();

  const [lowOnly, setLowOnly] = useState(false);
  const [medTypeFilter, setMedTypeFilter] = useState("");
  const [createOpen, setCreateOpen] = useState(false);
  const [movItem, setMovItem] = useState<InventoryItem | null>(null);
  const [form, setForm] = useState({
    sku: "", name: "", unit: "unit", stock: "0",
    min_stock: "0", cost: "0", medication_type: "supply",
  });
  const [mov, setMov] = useState({ delta: "", reason: "", movement_type: "manual", prescription_id: "" });
  const [err, setErr] = useState<string | null>(null);

  const { data: items = [], isLoading } = useQuery({
    queryKey: ["inventory", lowOnly, medTypeFilter],
    queryFn: () => listInventory(lowOnly, medTypeFilter || undefined),
    refetchInterval: 60_000,
  });

  const create = useMutation({
    mutationFn: () => createItem({
      sku: form.sku, name: form.name, unit: form.unit,
      stock: Number(form.stock), min_stock: Number(form.min_stock),
      cost: Number(form.cost), medication_type: form.medication_type,
    }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["inventory"] });
      setCreateOpen(false);
      setForm({ sku: "", name: "", unit: "unit", stock: "0", min_stock: "0", cost: "0", medication_type: "supply" });
    },
    onError: (e: any) => setErr(e?.response?.data?.detail ?? t("common.error")),
  });

  const move = useMutation({
    mutationFn: () => addMovement(
      movItem!.id,
      Number(mov.delta),
      mov.reason || undefined,
      mov.movement_type,
      mov.prescription_id ? Number(mov.prescription_id) : undefined,
    ),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["inventory"] });
      setMovItem(null);
      setMov({ delta: "", reason: "", movement_type: "manual", prescription_id: "" });
    },
    onError: (e: any) => setErr(e?.response?.data?.detail ?? t("common.error")),
  });

  const lowCount = items.filter((i) => i.low).length;
  const rxItems = items.filter(i => i.medication_type === "prescription").length;
  const otcItems = items.filter(i => i.medication_type === "otc").length;

  return (
    <div className="page-shell animate-fade-in space-y-6">
      <header className="flex flex-col md:flex-row md:items-end md:justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold">{t("inventory.title")}</h1>
          <div className="flex flex-wrap gap-3 mt-1">
            <span className="text-sm text-ink-500">{items.length} {t("inventory.items")}</span>
            {lowCount > 0 && <span className="text-sm text-amber-600 font-semibold">{lowCount} {t("inventory.lowStock")}</span>}
            {rxItems > 0 && <span className="text-sm text-violet-600 font-semibold">{rxItems} con receta</span>}
            {otcItems > 0 && <span className="text-sm text-emerald-600 font-semibold">{otcItems} OTC</span>}
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <button onClick={() => setLowOnly(!lowOnly)}
            className={`btn-secondary btn-sm flex items-center gap-1.5 ${lowOnly ? "border-amber-400 text-amber-700 bg-amber-50" : ""}`}>
            <AlertTriangle className="w-3.5 h-3.5" /> {lowOnly ? t("inventory.showAll") : t("inventory.showLow")}
          </button>
          {canCreate && (
            <button className="btn-gradient" onClick={() => { setErr(null); setCreateOpen(true); }}>
              <Plus className="w-4 h-4" /> {t("inventory.newItem")}
            </button>
          )}
        </div>
      </header>

      {/* Medication type filter */}
      <div className="flex items-center gap-2 flex-wrap">
        <Filter className="w-4 h-4 text-ink-400" />
        <span className="text-sm text-ink-500 font-medium">Filtrar por tipo:</span>
        {MEDICATION_TYPES.map(mt => (
          <button
            key={mt.value}
            onClick={() => setMedTypeFilter(mt.value)}
            className={`px-3 py-1 rounded-full text-xs font-semibold transition ${
              medTypeFilter === mt.value
                ? "bg-brand-600 text-white"
                : "bg-ink-100 text-ink-600 hover:bg-ink-200"
            }`}
          >
            {mt.label}
          </button>
        ))}
      </div>

      {isLoading ? <Spinner /> : (
        <div className="card p-0 overflow-hidden">
          <div className="table-scroll" role="region" aria-label="Tabla de inventario" tabIndex={0}>
          <table className="w-full min-w-[54rem] text-sm">
            <thead className="bg-ink-50 text-ink-600 text-xs uppercase">
              <tr>
                <th className="text-left px-4 py-3">{t("inventory.sku")}</th>
                <th className="text-left px-4 py-3">{t("inventory.name")}</th>
                <th className="text-left px-4 py-3">Tipo</th>
                <th className="text-left px-4 py-3">{t("inventory.unit")}</th>
                <th className="text-right px-4 py-3">{t("inventory.stock")}</th>
                <th className="text-right px-4 py-3">{t("inventory.min")}</th>
                <th className="text-right px-4 py-3">{t("inventory.cost")}</th>
                <th className="text-left px-4 py-3">{t("inventory.status")}</th>
                <th className="px-4 py-3" />
              </tr>
            </thead>
            <tbody>
              {items.map((item) => (
                <tr key={item.id} className={`border-t border-ink-100 hover:bg-ink-50/50 ${item.low ? "bg-amber-50/40" : ""}`}>
                  <td className="px-4 py-3 font-mono text-xs text-ink-500">{item.sku}</td>
                  <td className="px-4 py-3 font-semibold">{item.name}</td>
                  <td className="px-4 py-3">
                    <span className={MED_TYPE_BADGE[item.medication_type] ?? "badge badge-blue"}>
                      {MED_TYPE_LABEL[item.medication_type] ?? item.medication_type}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-ink-500">{item.unit}</td>
                  <td className="px-4 py-3 text-right font-bold">{item.stock}</td>
                  <td className="px-4 py-3 text-right text-ink-500">{item.min_stock}</td>
                  <td className="px-4 py-3 text-right text-ink-600">$ {item.cost.toFixed(2)}</td>
                  <td className="px-4 py-3">
                    {item.low
                      ? <span className="badge badge-amber flex items-center gap-1 w-fit"><AlertTriangle className="w-3 h-3" /> {t("inventory.lowBadge")}</span>
                      : <span className="badge badge-green">{t("inventory.normal")}</span>}
                  </td>
                  <td className="px-4 py-3">
                    <button className="btn-secondary btn-sm" onClick={() => { setErr(null); setMov({ delta: "", reason: "", movement_type: "manual", prescription_id: "" }); setMovItem(item); }}>
                      {t("inventory.movement")}
                    </button>
                  </td>
                </tr>
              ))}
              {items.length === 0 && (
                <tr><td colSpan={9} className="p-8 text-center text-ink-400"><Package className="w-8 h-8 mx-auto mb-2 text-ink-300" />{t("inventory.noItems")}</td></tr>
              )}
            </tbody>
          </table>
          </div>
        </div>
      )}

      {/* Create item modal */}
      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title={t("inventory.createModal.title")} size="md">
        <div className="grid sm:grid-cols-2 gap-4">
          <div><label className="label">{t("inventory.sku")} *</label><input className="input" value={form.sku} onChange={(e) => setForm({ ...form, sku: e.target.value })} placeholder="MED-001" /></div>
          <div><label className="label">{t("inventory.name")} *</label><input className="input" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></div>
          <div>
            <label className="label">Tipo de producto *</label>
            <select className="select" value={form.medication_type} onChange={e => setForm({...form, medication_type: e.target.value})}>
              <option value="supply">Suministro general</option>
              <option value="otc">OTC — venta libre</option>
              <option value="prescription">Rx — requiere receta médica</option>
            </select>
          </div>
          <div><label className="label">{t("inventory.unit")}</label><input className="input" value={form.unit} onChange={(e) => setForm({ ...form, unit: e.target.value })} placeholder={t("inventory.unitPh")} /></div>
          <div><label className="label">{t("inventory.initialStock")}</label><input className="input" type="number" min="0" value={form.stock} onChange={(e) => setForm({ ...form, stock: e.target.value })} /></div>
          <div><label className="label">{t("inventory.minStock")}</label><input className="input" type="number" min="0" value={form.min_stock} onChange={(e) => setForm({ ...form, min_stock: e.target.value })} /></div>
          <div><label className="label">{t("inventory.unitCost")}</label><input className="input" type="number" min="0" value={form.cost} onChange={(e) => setForm({ ...form, cost: e.target.value })} /></div>
          {err && <div className="sm:col-span-2 text-sm text-rose-600">{err}</div>}
          <div className="sm:col-span-2 flex gap-2 justify-end">
            <button className="btn-secondary" onClick={() => setCreateOpen(false)}>{t("common.cancel")}</button>
            <button className="btn-primary" disabled={!form.sku || !form.name || create.isPending} onClick={() => create.mutate()}>{t("inventory.creating")}</button>
          </div>
        </div>
      </Modal>

      {/* Movement modal */}
      <Modal open={!!movItem} onClose={() => setMovItem(null)} title={`${t("inventory.movement")}: ${movItem?.name}`} size="sm">
        <div className="space-y-4">
          <div className="flex items-center gap-3 bg-ink-50 rounded-xl px-4 py-3">
            <Package className="w-5 h-5 text-ink-400" />
            <div>
              <div className="font-semibold text-sm">{movItem?.name}</div>
              <div className="text-xs text-ink-500">
                Stock actual: <strong>{movItem?.stock}</strong> {movItem?.unit}
                {movItem?.medication_type && <span className="ml-2 text-ink-400">· {MED_TYPE_LABEL[movItem.medication_type]}</span>}
              </div>
            </div>
          </div>

          <div>
            <label className="label">Tipo de movimiento</label>
            <select className="select" value={mov.movement_type} onChange={e => setMov({...mov, movement_type: e.target.value})}>
              {MOVEMENT_TYPES.map(mt => <option key={mt.value} value={mt.value}>{mt.label}</option>)}
            </select>
          </div>

          {mov.movement_type === "prescription_dispensed" && (
            <div>
              <label className="label">ID de receta médica</label>
              <input className="input" type="number" value={mov.prescription_id}
                onChange={e => setMov({...mov, prescription_id: e.target.value})}
                placeholder="Número de receta" />
            </div>
          )}

          <div>
            <label className="label">{t("inventory.movModal.qty")}</label>
            <div className="flex gap-2 items-center">
              <button className="btn-secondary btn-sm px-3" onClick={() => setMov({ ...mov, delta: String(Number(mov.delta || 0) - 1) })}>
                <TrendingDown className="w-4 h-4 text-rose-500" />
              </button>
              <input className="input text-center font-bold" type="number" value={mov.delta} onChange={(e) => setMov({ ...mov, delta: e.target.value })} placeholder="0" />
              <button className="btn-secondary btn-sm px-3" onClick={() => setMov({ ...mov, delta: String(Number(mov.delta || 0) + 1) })}>
                <TrendingUp className="w-4 h-4 text-emerald-500" />
              </button>
            </div>
            {movItem && mov.delta && (
              <p className="text-xs text-ink-500 mt-1">
                Nuevo stock: <strong>{movItem.stock + Number(mov.delta)}</strong> {movItem.unit}
              </p>
            )}
          </div>

          <div>
            <label className="label">{t("inventory.movModal.reason")}</label>
            <input className="input" value={mov.reason} onChange={(e) => setMov({ ...mov, reason: e.target.value })} placeholder={t("inventory.movModal.reasonPh")} />
          </div>

          {err && <div className="text-sm text-rose-600">{err}</div>}
          <div className="flex gap-2 justify-end">
            <button className="btn-secondary" onClick={() => setMovItem(null)}>{t("common.cancel")}</button>
            <button className="btn-primary" disabled={!mov.delta || mov.delta === "0" || move.isPending} onClick={() => move.mutate()}>
              {t("inventory.movModal.register")}
            </button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
