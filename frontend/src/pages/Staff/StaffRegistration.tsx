import { useState } from "react";
  import api from "../../services/api";
  import formatApiDetail from "../../utils/formatApiDetail";

  const ROLES = [
    { value: "doctor", label: "👨‍⚕️ Doctor", desc: "Can manage patients and medical records" },
    { value: "receptionist", label: "📋 Receptionist", desc: "Manages appointments and waiting room" },
    { value: "admin", label: "🔧 Admin", desc: "Full clinic administrative access" },
  ];

  export default function StaffRegistration() {
    const [form, setForm] = useState({ email:"", full_name:"", phone:"", role:"receptionist", password:"" });
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [success, setSuccess] = useState<any>(null);

    const handleSubmit = async (e: React.FormEvent) => {
      e.preventDefault(); setError(""); setSuccess(null); setLoading(true);
      try {
        const res = await api.post("/tenants/staff", form);
        setSuccess(res.data);
        setForm({ email:"", full_name:"", phone:"", role:"receptionist", password:"" });
      } catch (err: any) {
        const detail = err?.response?.data?.detail;
        setError(formatApiDetail(detail) || "Failed to register staff member");
      }
      setLoading(false);
    };

    return (
      <div className="max-w-2xl mx-auto py-8 px-4">
        <h1 className="text-2xl font-bold text-gray-900 mb-2">Register Staff Member</h1>
        <p className="text-gray-500 text-sm mb-6">Add a new doctor, receptionist, or admin to your clinic</p>

        {success && (
          <div className="mb-6 p-4 bg-green-50 border border-green-200 rounded-lg">
            <p className="text-green-700 font-medium">✅ Staff member registered successfully</p>
            <p className="text-sm text-green-600 mt-1">
              <strong>{success.full_name}</strong> ({success.email}) — Role: {success.role}
            </p>
          </div>
        )}

        <div className="bg-white rounded-xl border border-gray-200 p-6">
          {/* Role selector */}
          <div className="mb-6">
            <label className="block text-sm font-medium text-gray-700 mb-2">Role</label>
            <div className="grid grid-cols-1 gap-2">
              {ROLES.map((r) => (
                <label key={r.value}
                  className={`flex items-start gap-3 p-3 rounded-lg border-2 cursor-pointer transition-all ${
                    form.role === r.value ? "border-brand-500 bg-brand-50" : "border-gray-200 hover:border-gray-300"
                  }`}>
                  <input type="radio" name="role" value={r.value} checked={form.role === r.value}
                    onChange={(e) => setForm({ ...form, role: e.target.value })}
                    className="mt-0.5 accent-brand-600" />
                  <div>
                    <p className="font-medium text-gray-900 text-sm">{r.label}</p>
                    <p className="text-xs text-gray-500">{r.desc}</p>
                  </div>
                </label>
              ))}
            </div>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Full name *</label>
                <input required value={form.full_name}
                  onChange={(e) => setForm({ ...form, full_name: e.target.value })}
                  className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                  placeholder="Dr. Jane Smith" />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Email *</label>
                <input type="email" required value={form.email}
                  onChange={(e) => setForm({ ...form, email: e.target.value })}
                  className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                  placeholder="jane@clinic.com" />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Phone</label>
                <input value={form.phone}
                  onChange={(e) => setForm({ ...form, phone: e.target.value })}
                  className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                  placeholder="+1 555 000 0000" />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Initial password *</label>
                <input type="password" required minLength={8} value={form.password}
                  onChange={(e) => setForm({ ...form, password: e.target.value })}
                  className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                  placeholder="Min. 8 characters" />
              </div>
            </div>
            <p className="text-xs text-gray-400">
              The staff member's account will be pre-verified. They can change their password after first login.
            </p>
            {error && <div className="p-3 bg-red-50 border border-red-200 rounded-lg text-red-700 text-sm">{error}</div>}
            <button type="submit" disabled={loading}
              className="bg-brand-600 text-white px-6 py-2 rounded-lg text-sm font-medium hover:bg-brand-700 disabled:opacity-50">
              {loading ? "Registering..." : "Register Staff Member"}
            </button>
          </form>
        </div>
      </div>
    );
  }
  