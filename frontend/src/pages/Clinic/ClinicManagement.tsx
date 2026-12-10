import { useState, useEffect } from "react";
  import api from "../../services/api";
  import formatApiDetail from "../../utils/formatApiDetail";

  interface Network {
    id: number;
    name: string;
    description?: string;
    logo_url?: string;
    owner_user_id?: number;
    clinic_count: number;
  }

  export default function ClinicManagement() {
    const [activeTab, setActiveTab] = useState<"clinic" | "network" | "staff">("clinic");

    // Clinic form
    const [clinicForm, setClinicForm] = useState({
      name: "", slug: "", address: "", city: "", country: "",
      latitude: "", longitude: "", timezone: "UTC",
      default_currency: "USD", default_lang: "en",
      contact_email: "", network_id: "",
    });
    const [clinicLoading, setClinicLoading] = useState(false);
    const [clinicError, setClinicError] = useState("");
    const [clinicSuccess, setClinicSuccess] = useState("");

    // Network form
    const [networks, setNetworks] = useState<Network[]>([]);
    const [networkForm, setNetworkForm] = useState({ name: "", description: "" });
    const [networkLoading, setNetworkLoading] = useState(false);
    const [networkError, setNetworkError] = useState("");

    useEffect(() => {
      fetchNetworks();
    }, []);

    const fetchNetworks = async () => {
      try {
        const res = await api.get("/tenants/networks");
        setNetworks(res.data);
      } catch { /* ignore if no networks */ }
    };

    const detectLocation = () => {
      if (!navigator.geolocation) return;
      navigator.geolocation.getCurrentPosition((pos) => {
        setClinicForm((f) => ({
          ...f,
          latitude: String(pos.coords.latitude),
          longitude: String(pos.coords.longitude),
        }));
      });
    };

    const handleCreateClinic = async (e: React.FormEvent) => {
      e.preventDefault();
      setClinicError("");
      setClinicSuccess("");
      setClinicLoading(true);
      try {
        const payload: any = {
          name: clinicForm.name,
          slug: clinicForm.slug,
          address: clinicForm.address || undefined,
          city: clinicForm.city || undefined,
          country: clinicForm.country || undefined,
          timezone: clinicForm.timezone,
          default_currency: clinicForm.default_currency,
          default_lang: clinicForm.default_lang,
          contact_email: clinicForm.contact_email || undefined,
          network_id: clinicForm.network_id ? Number(clinicForm.network_id) : undefined,
        };
        if (clinicForm.latitude) payload.latitude = parseFloat(clinicForm.latitude);
        if (clinicForm.longitude) payload.longitude = parseFloat(clinicForm.longitude);
        await api.post("/tenants", payload);
        setClinicSuccess("Clinic created successfully!");
        setClinicForm({ name:"", slug:"", address:"", city:"", country:"", latitude:"", longitude:"", timezone:"UTC", default_currency:"USD", default_lang:"en", contact_email:"", network_id:"" });
      } catch (err: any) {
        setClinicError(formatApiDetail(err?.response?.data?.detail) || "Failed to create clinic");
      }
      setClinicLoading(false);
    };

    const handleCreateNetwork = async (e: React.FormEvent) => {
      e.preventDefault();
      setNetworkError("");
      setNetworkLoading(true);
      try {
        await api.post("/tenants/networks", networkForm);
        setNetworkForm({ name: "", description: "" });
        await fetchNetworks();
      } catch (err: any) {
        setNetworkError(formatApiDetail(err?.response?.data?.detail) || "Failed to create network");
      }
      setNetworkLoading(false);
    };

    return (
      <div className="max-w-4xl mx-auto py-8 px-4">
        <div className="mb-6">
          <h1 className="text-2xl font-bold text-gray-900">Clinic Management</h1>
          <p className="text-gray-500 text-sm mt-1">Create and manage your clinic(s) and clinic networks</p>
        </div>

        {/* Tabs */}
        <div className="flex gap-1 border-b border-gray-200 mb-6">
          {[
            { key: "clinic", label: "🏥 Create Clinic" },
            { key: "network", label: "🔗 Networks" },
          ].map(({ key, label }) => (
            <button
              key={key}
              onClick={() => setActiveTab(key as any)}
              className={`px-4 py-2 text-sm font-medium border-b-2 transition-colors ${
                activeTab === key
                  ? "border-brand-600 text-brand-600"
                  : "border-transparent text-gray-500 hover:text-gray-700"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {/* Create Clinic */}
        {activeTab === "clinic" && (
          <div className="bg-white rounded-xl border border-gray-200 p-6">
            <h2 className="text-lg font-semibold mb-4">Create a New Clinic</h2>
            {clinicSuccess && <div className="mb-4 p-3 bg-green-50 border border-green-200 rounded-lg text-green-700 text-sm">{clinicSuccess}</div>}
            {clinicError && <div className="mb-4 p-3 bg-red-50 border border-red-200 rounded-lg text-red-700 text-sm">{clinicError}</div>}
            <form onSubmit={handleCreateClinic} className="space-y-4">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Clinic name *</label>
                  <input required value={clinicForm.name}
                    onChange={(e) => setClinicForm({ ...clinicForm, name: e.target.value })}
                    className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                    placeholder="My Health Clinic" />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Slug (URL identifier) *</label>
                  <input required value={clinicForm.slug}
                    onChange={(e) => setClinicForm({ ...clinicForm, slug: e.target.value.toLowerCase().replace(/[^a-z0-9-]/g, "-") })}
                    className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                    placeholder="my-health-clinic" />
                </div>
                <div className="md:col-span-2">
                  <label className="block text-sm font-medium text-gray-700 mb-1">Address</label>
                  <input value={clinicForm.address}
                    onChange={(e) => setClinicForm({ ...clinicForm, address: e.target.value })}
                    className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                    placeholder="123 Main St" />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">City</label>
                  <input value={clinicForm.city}
                    onChange={(e) => setClinicForm({ ...clinicForm, city: e.target.value })}
                    className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm" />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Country</label>
                  <input value={clinicForm.country}
                    onChange={(e) => setClinicForm({ ...clinicForm, country: e.target.value })}
                    className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                    placeholder="US, AR, MX..." />
                </div>
                <div>
                  <div className="flex justify-between mb-1">
                    <label className="text-sm font-medium text-gray-700">Latitude</label>
                    <button type="button" onClick={detectLocation} className="text-xs text-brand-600 hover:text-brand-700">
                      📍 Detect my location
                    </button>
                  </div>
                  <input value={clinicForm.latitude}
                    onChange={(e) => setClinicForm({ ...clinicForm, latitude: e.target.value })}
                    className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                    placeholder="-34.603684" />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Longitude</label>
                  <input value={clinicForm.longitude}
                    onChange={(e) => setClinicForm({ ...clinicForm, longitude: e.target.value })}
                    className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                    placeholder="-58.381559" />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Timezone</label>
                  <select value={clinicForm.timezone}
                    onChange={(e) => setClinicForm({ ...clinicForm, timezone: e.target.value })}
                    className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm">
                    {["UTC","America/Argentina/Buenos_Aires","America/New_York","America/Mexico_City","America/Sao_Paulo","Europe/Madrid","America/Bogota"].map(tz=>(
                      <option key={tz} value={tz}>{tz}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Currency</label>
                  <select value={clinicForm.default_currency}
                    onChange={(e) => setClinicForm({ ...clinicForm, default_currency: e.target.value })}
                    className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm">
                    {["USD","EUR","ARS","MXN","BRL","CLP","COP","GBP"].map(c=>(
                      <option key={c} value={c}>{c}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Default language</label>
                  <select value={clinicForm.default_lang}
                    onChange={(e) => setClinicForm({ ...clinicForm, default_lang: e.target.value })}
                    className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm">
                    <option value="es">Español</option>
                    <option value="en">English</option>
                    <option value="pt">Português</option>
                    <option value="fr">Français</option>
                  </select>
                </div>
                {networks.length > 0 && (
                  <div className="md:col-span-2">
                    <label className="block text-sm font-medium text-gray-700 mb-1">Assign to network (optional)</label>
                    <select value={clinicForm.network_id}
                      onChange={(e) => setClinicForm({ ...clinicForm, network_id: e.target.value })}
                      className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm">
                      <option value="">— No network —</option>
                      {networks.map((n) => (
                        <option key={n.id} value={n.id}>{n.name} ({n.clinic_count} clinic{n.clinic_count !== 1 ? "s" : ""})</option>
                      ))}
                    </select>
                  </div>
                )}
              </div>
              <button type="submit" disabled={clinicLoading}
                className="bg-brand-600 text-white px-6 py-2 rounded-lg text-sm font-medium hover:bg-brand-700 disabled:opacity-50">
                {clinicLoading ? "Creating..." : "Create Clinic"}
              </button>
            </form>
          </div>
        )}

        {/* Networks */}
        {activeTab === "network" && (
          <div className="space-y-6">
            <div className="bg-white rounded-xl border border-gray-200 p-6">
              <h2 className="text-lg font-semibold mb-4">Create Clinic Network</h2>
              <p className="text-sm text-gray-500 mb-4">
                Group multiple clinics under one network for centralized management.
              </p>
              {networkError && <div className="mb-4 p-3 bg-red-50 border border-red-200 rounded-lg text-red-700 text-sm">{networkError}</div>}
              <form onSubmit={handleCreateNetwork} className="space-y-3">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Network name *</label>
                  <input required value={networkForm.name}
                    onChange={(e) => setNetworkForm({ ...networkForm, name: e.target.value })}
                    className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                    placeholder="MediGroup International" />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Description</label>
                  <input value={networkForm.description}
                    onChange={(e) => setNetworkForm({ ...networkForm, description: e.target.value })}
                    className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                    placeholder="Network of clinics across..." />
                </div>
                <button type="submit" disabled={networkLoading}
                  className="bg-brand-600 text-white px-6 py-2 rounded-lg text-sm font-medium hover:bg-brand-700 disabled:opacity-50">
                  {networkLoading ? "Creating..." : "Create Network"}
                </button>
              </form>
            </div>

            {networks.length > 0 && (
              <div className="bg-white rounded-xl border border-gray-200 p-6">
                <h2 className="text-lg font-semibold mb-4">Your Networks</h2>
                <div className="space-y-3">
                  {networks.map((n) => (
                    <div key={n.id} className="flex items-center justify-between p-3 bg-gray-50 rounded-lg">
                      <div>
                        <p className="font-medium text-gray-900">{n.name}</p>
                        {n.description && <p className="text-sm text-gray-500">{n.description}</p>}
                      </div>
                      <span className="text-sm bg-brand-100 text-brand-700 px-3 py-1 rounded-full">
                        {n.clinic_count} clinic{n.clinic_count !== 1 ? "s" : ""}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    );
  }
  