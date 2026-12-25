import { ArrowLeft, FileText, ShieldAlert } from "lucide-react";
import { Link } from "react-router-dom";
import MarketingNav from "../../components/marketing/MarketingNav";
import MarketingFooter from "../../components/marketing/MarketingFooter";

type LegalDocumentPendingProps = {
  title: string;
  description: string;
};

export default function LegalDocumentPending({ title, description }: LegalDocumentPendingProps) {
  return (
    <div className="min-h-screen flex flex-col bg-ink-50">
      <MarketingNav />
      <main className="flex-1 container-narrow px-4 py-16">
        <Link to="/" className="inline-flex items-center gap-2 text-sm text-ink-500 hover:text-brand-600">
          <ArrowLeft className="w-4 h-4" /> Back to home
        </Link>
        <div className="card mt-6 space-y-5 p-6 md:p-8">
          <div className="flex items-center gap-3">
            <div className="grid h-11 w-11 place-items-center rounded-xl bg-amber-100 text-amber-800">
              <FileText className="h-6 w-6" />
            </div>
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-amber-800">Pre-launch document</p>
              <h1 className="text-2xl font-extrabold text-ink-900">{title}</h1>
            </div>
          </div>
          <div role="status" className="flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-amber-950">
            <ShieldAlert className="mt-0.5 h-5 w-5 flex-shrink-0" />
            <div>
              <p className="font-semibold">This document has not been approved for publication.</p>
              <p className="mt-1 text-sm">{description}</p>
            </div>
          </div>
          <p className="text-sm leading-relaxed text-ink-600">
            The legal operator, applicable jurisdictions, contractual roles, data-processing terms,
            retention rules and official contact details must be confirmed before this document is
            published or relied upon. This notice is not a privacy policy or a contract.
          </p>
          <p className="text-sm leading-relaxed text-ink-600">
            Do not submit patient information or other sensitive personal data through this public
            website. Clinics must not onboard real patient data until the applicable agreements,
            privacy information and operational safeguards have been approved.
          </p>
        </div>
      </main>
      <MarketingFooter />
    </div>
  );
}
