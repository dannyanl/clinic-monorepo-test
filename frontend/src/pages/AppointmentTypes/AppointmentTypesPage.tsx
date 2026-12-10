import { useState, useEffect } from "react";
  import api from "../../services/api";
  import formatApiDetail from "../../utils/formatApiDetail";

  interface AType {
    id: number; name: string; duration_minutes: number;
    color: string; requires_confirmation: boolean;
  }

  const COLORS = ["#3B82F6","#10B981","#F59E0B","#EF4444","#8B5CF6","#06B6D4","#EC4899","#6B7280"];

  export default function AppointmentTypesPage() {
    const [types, setTypes] = useState<AType[]>([]);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [showForm, setShowForm] = useState(false);
    const [editId, setEditId] = useState<number|null>(null);
    const [form, setForm] = useState({ name:"", duration_minutes:30, color:"#3B82F6", requires_confirmation:true });

    const fetchTypes = async () => {
      setLoading(true);
      try {
        const res = await api.get("/appointments/types");
        setTypes(res.data);
      } catch(err:any) { setError("Failed to load appointment types"); }
      setLoading(false);
    };

    useEffect(()=>{ fetchTypes(); },[]);

    const handleSave = async (e: React.FormEvent) => {
      e.preventDefault(); setError("");
      try {
        if(editId) {
          await api.patch(`/appointments/types/${editId}`, form);
        } else {
          await api.post("/appointments/types", form);
        }
        setShowForm(false); setEditId(null);
        setForm({ name:"", duration_minutes:30, color:"#3B82F6", requires_confirmation:true });
        await fetchTypes();
      } catch(err:any) { setError(formatApiDetail(err?.response?.data?.detail) || "Save failed"); }
    };

    const handleEdit = (t: AType) => {
      setEditId(t.id);
      setForm({ name:t.name, duration_minutes:t.duration_minutes, color:t.color, requires_confirmation:t.requires_confirmation });
      setShowForm(true);
    };

    const handleDelete = async (id:number) => {
      if(!confirm("Deactivate this appointment type?")) return;
      try { await api.delete(`/appointments/types/${id}`); await fetchTypes(); }
      catch(err:any) { setError(formatApiDetail(err?.response?.data?.detail) || "Delete failed"); }
    };

    const fmtDuration = (m:number) => m >= 60 ? `${Math.floor(m/60)}h ${m%60>0?m%60+"min":""}` : `${m} min`;

    return (
      <div className="max-w-3xl mx-auto py-8 px-4">
        <div className="flex items-center justify-between mb-6">
          <div>
            <h1 className="text-2xl font-bold text-gray-900">Appointment Types</h1>
            <p className="text-gray-500 text-sm mt-1">Define visit types with custom durations (consultation, surgery, follow-up...)</p>
          </div>
          <button onClick={()=>{ setShowForm(!showForm); setEditId(null); setForm({ name:"", duration_minutes:30, color:"#3B82F6", requires_confirmation:true }); }}
            className="bg-brand-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-brand-700">
            {showForm && !editId ? "✕ Cancel" : "+ New Type"}
          </button>
        </div>

        {error && <div className="mb-4 p-3 bg-red-50 border border-red-200 rounded-lg text-red-700 text-sm">{error}</div>}

        {showForm && (
          <div className="bg-white rounded-xl border border-gray-200 p-6 mb-6">
            <h2 className="text-lg font-semibold mb-4">{editId ? "Edit Appointment Type" : "New Appointment Type"}</h2>
            <form onSubmit={handleSave} className="space-y-4">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Name *</label>
                  <input required value={form.name}
                    onChange={(e)=>setForm({...form,name:e.target.value})}
                    className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                    placeholder="Initial Consultation" />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Duration (minutes) *</label>
                  <input type="number" min={5} max={480} step={5} required value={form.duration_minutes}
                    onChange={(e)=>setForm({...form,duration_minutes:parseInt(e.target.value)||30})}
                    className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm" />
                  <p className="text-xs text-gray-400 mt-1">{fmtDuration(form.duration_minutes)}</p>
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-2">Color</label>
                  <div className="flex gap-2 flex-wrap">
                    {COLORS.map(c=>(
                      <button key={c} type="button" onClick={()=>setForm({...form,color:c})}
                        className={`w-8 h-8 rounded-full border-2 transition-all ${form.color===c?"border-gray-800 scale-110":"border-transparent"}`}
                        style={{backgroundColor:c}} />
                    ))}
                  </div>
                </div>
                <div className="flex items-center gap-2 mt-6">
                  <input type="checkbox" id="req_conf" checked={form.requires_confirmation}
                    onChange={(e)=>setForm({...form,requires_confirmation:e.target.checked})}
                    className="accent-brand-600" />
                  <label htmlFor="req_conf" className="text-sm text-gray-700">Requires confirmation</label>
                </div>
              </div>
              <div className="flex gap-3">
                <button type="submit"
                  className="bg-brand-600 text-white px-6 py-2 rounded-lg text-sm font-medium hover:bg-brand-700">
                  {editId ? "Save Changes" : "Create Type"}
                </button>
                {editId && (
                  <button type="button" onClick={()=>{ setShowForm(false); setEditId(null); }}
                    className="border border-gray-300 text-gray-700 px-6 py-2 rounded-lg text-sm font-medium hover:bg-gray-50">
                    Cancel
                  </button>
                )}
              </div>
            </form>
          </div>
        )}

        {loading ? (
          <div className="text-center py-12 text-gray-400">Loading...</div>
        ) : types.length === 0 ? (
          <div className="text-center py-12 bg-white rounded-xl border border-gray-200">
            <p className="text-4xl mb-3">📋</p>
            <p className="text-gray-500 font-medium">No appointment types yet</p>
            <p className="text-gray-400 text-sm mt-1">Create types like "Initial Consultation (30 min)" or "Surgery (3 hours)"</p>
          </div>
        ) : (
          <div className="bg-white rounded-xl border border-gray-200 divide-y divide-gray-100">
            {types.map((t) => (
              <div key={t.id} className="flex items-center justify-between p-4 hover:bg-gray-50">
                <div className="flex items-center gap-3">
                  <div className="w-4 h-4 rounded-full flex-shrink-0" style={{backgroundColor:t.color}} />
                  <div>
                    <p className="font-medium text-gray-900 text-sm">{t.name}</p>
                    <p className="text-xs text-gray-500">
                      ⏱ {fmtDuration(t.duration_minutes)}
                      {t.requires_confirmation && " · Requires confirmation"}
                    </p>
                  </div>
                </div>
                <div className="flex gap-2">
                  <button onClick={()=>handleEdit(t)}
                    className="text-xs text-brand-600 hover:text-brand-700 px-2 py-1 border border-brand-200 rounded-md">Edit</button>
                  <button onClick={()=>handleDelete(t.id)}
                    className="text-xs text-red-500 hover:text-red-600 px-2 py-1 border border-red-200 rounded-md">Delete</button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    );
  }
  