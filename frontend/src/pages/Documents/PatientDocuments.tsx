import { useState, useEffect, useRef } from "react";
  import api from "../../services/api";
  import formatApiDetail from "../../utils/formatApiDetail";
  import { useAuthStore } from "../../store/authStore";

  interface Doc {
    id: number; title: string; document_type: string;
    description?: string; filename: string; content_type: string;
    size_bytes?: number; origin_date?: string; uploaded_at: string;
    is_visible_to_doctors: boolean;
  }

  const DOC_TYPES = [
    { value:"lab_result", label:"🧪 Lab Result" },
    { value:"imaging", label:"🩻 Imaging (X-Ray/MRI)" },
    { value:"discharge_summary", label:"🏥 Discharge Summary" },
    { value:"previous_prescription", label:"💊 Previous Prescription" },
    { value:"vaccination", label:"💉 Vaccination" },
    { value:"other", label:"📄 Other" },
  ];

  export default function PatientDocuments({ patientId }: { patientId?: number }) {
    const user = useAuthStore((s) => s.user);
    const pid = patientId || (user as any)?.patient_id;

    const [docs, setDocs] = useState<Doc[]>([]);
    const [loading, setLoading] = useState(false);
    const [uploading, setUploading] = useState(false);
    const [error, setError] = useState("");
    const [showUpload, setShowUpload] = useState(false);

    const fileRef = useRef<HTMLInputElement>(null);
    const [uploadForm, setUploadForm] = useState({
      title:"", document_type:"lab_result", description:"",
      origin_date:"", is_visible_to_doctors: true,
    });
    const [selectedFile, setSelectedFile] = useState<File|null>(null);

    const fetchDocs = async () => {
      if(!pid) return;
      setLoading(true);
      try {
        const res = await api.get(`/medical-records/patient/${pid}/documents`);
        setDocs(res.data);
      } catch(err:any) {
        setError(formatApiDetail(err?.response?.data?.detail) || "Failed to load documents");
      }
      setLoading(false);
    };

    useEffect(()=>{ fetchDocs(); }, [pid]);

    const handleUpload = async (e: React.FormEvent) => {
      e.preventDefault();
      if(!selectedFile || !pid){ setError("Please select a file"); return; }
      setUploading(true); setError("");
      try {
        const fd = new FormData();
        fd.append("title", uploadForm.title);
        fd.append("document_type", uploadForm.document_type);
        if(uploadForm.description) fd.append("description", uploadForm.description);
        if(uploadForm.origin_date) fd.append("origin_date", uploadForm.origin_date);
        fd.append("is_visible_to_doctors", String(uploadForm.is_visible_to_doctors));
        fd.append("file", selectedFile);
        await api.post(`/medical-records/patient/${pid}/documents`, fd, {
          headers: { "Content-Type": "multipart/form-data" }
        });
        setShowUpload(false);
        setSelectedFile(null);
        setUploadForm({ title:"", document_type:"lab_result", description:"", origin_date:"", is_visible_to_doctors:true });
        if(fileRef.current) fileRef.current.value = "";
        await fetchDocs();
      } catch(err:any) {
        setError(formatApiDetail(err?.response?.data?.detail) || "Upload failed");
      }
      setUploading(false);
    };

    const handleDelete = async (docId:number) => {
      if(!confirm("Delete this document?")) return;
      try {
        await api.delete(`/medical-records/patient/${pid}/documents/${docId}`);
        setDocs(docs.filter(d=>d.id!==docId));
      } catch(err:any) {
        setError(formatApiDetail(err?.response?.data?.detail) || "Delete failed");
      }
    };

    const fmt = (n?:number)=> n ? (n<1024?n+" B":n<1048576?(n/1024).toFixed(1)+" KB":(n/1048576).toFixed(1)+" MB") : "";

    return (
      <div className="max-w-4xl mx-auto py-8 px-4">
        <div className="flex items-center justify-between mb-6">
          <div>
            <h1 className="text-2xl font-bold text-gray-900">My Medical Documents</h1>
            <p className="text-gray-500 text-sm mt-1">Upload previous medical history for your doctors to review</p>
          </div>
          <button onClick={()=>setShowUpload(!showUpload)}
            className="bg-brand-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-brand-700">
            {showUpload ? "✕ Cancel" : "+ Upload Document"}
          </button>
        </div>

        {error && <div className="mb-4 p-3 bg-red-50 border border-red-200 rounded-lg text-red-700 text-sm">{error}</div>}

        {showUpload && (
          <div className="bg-white rounded-xl border border-gray-200 p-6 mb-6">
            <h2 className="text-lg font-semibold mb-4">Upload Medical Document</h2>
            <form onSubmit={handleUpload} className="space-y-4">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Document title *</label>
                  <input required value={uploadForm.title}
                    onChange={(e)=>setUploadForm({...uploadForm,title:e.target.value})}
                    className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                    placeholder="Blood test results 2024" />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Document type</label>
                  <select value={uploadForm.document_type}
                    onChange={(e)=>setUploadForm({...uploadForm,document_type:e.target.value})}
                    className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm">
                    {DOC_TYPES.map(t=><option key={t.value} value={t.value}>{t.label}</option>)}
                  </select>
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Original date</label>
                  <input type="date" value={uploadForm.origin_date}
                    onChange={(e)=>setUploadForm({...uploadForm,origin_date:e.target.value})}
                    className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm" />
                </div>
                <div className="flex items-center gap-2 mt-5">
                  <input type="checkbox" id="visible_docs" checked={uploadForm.is_visible_to_doctors}
                    onChange={(e)=>setUploadForm({...uploadForm,is_visible_to_doctors:e.target.checked})}
                    className="accent-brand-600" />
                  <label htmlFor="visible_docs" className="text-sm text-gray-700">
                    Visible to my doctors
                  </label>
                </div>
                <div className="md:col-span-2">
                  <label className="block text-sm font-medium text-gray-700 mb-1">Description</label>
                  <input value={uploadForm.description}
                    onChange={(e)=>setUploadForm({...uploadForm,description:e.target.value})}
                    className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                    placeholder="Brief description of this document..." />
                </div>
                <div className="md:col-span-2">
                  <label className="block text-sm font-medium text-gray-700 mb-1">File * (PDF, JPG, PNG — max 20 MB)</label>
                  <input ref={fileRef} type="file"
                    accept=".pdf,.jpg,.jpeg,.png,.webp,.tiff,.doc,.docx"
                    onChange={(e)=>setSelectedFile(e.target.files?.[0]||null)}
                    className="w-full text-sm" required />
                </div>
              </div>
              <button type="submit" disabled={uploading}
                className="bg-brand-600 text-white px-6 py-2 rounded-lg text-sm font-medium hover:bg-brand-700 disabled:opacity-50">
                {uploading ? "Uploading..." : "Upload Document"}
              </button>
            </form>
          </div>
        )}

        {loading ? (
          <div className="text-center py-12 text-gray-400">Loading documents...</div>
        ) : docs.length === 0 ? (
          <div className="text-center py-12 bg-white rounded-xl border border-gray-200">
            <p className="text-4xl mb-3">📂</p>
            <p className="text-gray-500 font-medium">No documents yet</p>
            <p className="text-gray-400 text-sm mt-1">Upload your previous medical history for your doctors to review</p>
          </div>
        ) : (
          <div className="bg-white rounded-xl border border-gray-200 divide-y divide-gray-100">
            {docs.map((d) => (
              <div key={d.id} className="flex items-start justify-between p-4 hover:bg-gray-50">
                <div className="flex items-start gap-3">
                  <span className="text-2xl mt-0.5">
                    {DOC_TYPES.find(t=>t.value===d.document_type)?.label.split(" ")[0] || "📄"}
                  </span>
                  <div>
                    <p className="font-medium text-gray-900 text-sm">{d.title}</p>
                    <p className="text-xs text-gray-500">{d.filename} {fmt(d.size_bytes)}</p>
                    {d.description && <p className="text-xs text-gray-400 mt-0.5">{d.description}</p>}
                    <div className="flex items-center gap-2 mt-1">
                      <span className="text-xs bg-gray-100 text-gray-600 px-2 py-0.5 rounded-full">
                        {DOC_TYPES.find(t=>t.value===d.document_type)?.label.replace(/^.+ /,"") || d.document_type}
                      </span>
                      {d.is_visible_to_doctors && (
                        <span className="text-xs bg-green-100 text-green-700 px-2 py-0.5 rounded-full">
                          Visible to doctors
                        </span>
                      )}
                      {d.origin_date && (
                        <span className="text-xs text-gray-400">
                          {new Date(d.origin_date).toLocaleDateString()}
                        </span>
                      )}
                    </div>
                  </div>
                </div>
                <button onClick={()=>handleDelete(d.id)}
                  className="text-red-400 hover:text-red-600 text-sm p-1">
                  🗑
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    );
  }
  