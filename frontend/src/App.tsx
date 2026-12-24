import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import ClinicOnboardingGate from "./components/layout/ClinicOnboardingGate";

import AppLayout from "./components/layout/AppLayout";
import RequireAuth from "./components/layout/RequireAuth";
import RequirePermission from "./components/layout/RequirePermission";
import { Spinner } from "./components/ui/Spinner";

const Landing = lazy(() => import("./pages/Public/Landing"));
const LegalPage = lazy(() => import("./pages/Public/LegalPage"));
const TermsAndConditions = lazy(() => import("./pages/Public/TermsAndConditions"));
const PrivacyPolicy = lazy(() => import("./pages/Public/PrivacyPolicy"));
const SurveyForm = lazy(() => import("./pages/Public/SurveyForm"));
const VerifyPrescription = lazy(() => import("./pages/Public/VerifyPrescription"));
const VerifyCertificate = lazy(() => import("./pages/Public/VerifyCertificate"));

const Login = lazy(() => import("./pages/Auth/Login"));
const Register = lazy(() => import("./pages/Auth/Register"));
const ForgotPassword = lazy(() => import("./pages/ForgotPassword"));
const ResetPassword = lazy(() => import("./pages/ResetPassword"));
const VerifyEmail = lazy(() => import("./pages/VerifyEmail"));

const Dashboard = lazy(() => import("./pages/Dashboard/Dashboard"));
const PatientHealth = lazy(() => import("./pages/Patients/PatientHealth"));
const PatientDocuments = lazy(() => import("./pages/Documents/PatientDocuments"));
const ClinicOnboardingPage = lazy(() => import("./pages/Clinic/Onboarding"));
const BillingPage = lazy(() => import("./pages/Clinic/Billing"));
const AppointmentBooking = lazy(() => import("./pages/Appointments/AppointmentBooking"));
const MyAppointments = lazy(() => import("./pages/Appointments/MyAppointments"));
const DoctorsList = lazy(() => import("./pages/Doctors/DoctorsList"));
const DoctorProfile = lazy(() => import("./pages/Doctors/DoctorProfile"));
const MySchedulePage = lazy(() => import("./pages/Doctors/MySchedulePage"));
const PatientsList = lazy(() => import("./pages/Patients/PatientsList"));
const PatientDetail = lazy(() => import("./pages/Patients/PatientDetail"));
const PatientRecordTransfers = lazy(() => import("./pages/Patients/PatientRecordTransfers"));
const MedicalRecords = lazy(() => import("./pages/MedicalRecords"));
const ClinicalEncounters = lazy(() => import("./pages/ClinicalEncounters"));
const SurgicalCases = lazy(() => import("./pages/SurgicalCases"));
const InpatientManagement = lazy(() => import("./pages/InpatientManagement"));
const EmergencyManagement = lazy(() => import("./pages/EmergencyManagement"));
const LaboratoryManagement = lazy(() => import("./pages/LaboratoryManagement"));
const ImagingManagement = lazy(() => import("./pages/ImagingManagement"));
const PathologyManagement = lazy(() => import("./pages/PathologyManagement"));
const AIAssistant = lazy(() => import("./pages/AIAssistant"));
const Payments = lazy(() => import("./pages/Payments"));
const ClinicInvoices = lazy(() => import("./pages/Clinic/ClinicInvoices"));
const Reports = lazy(() => import("./pages/Reports/Reports"));
const AdminPanel = lazy(() => import("./pages/Admin/AdminPanel"));
const PHILogsViewer = lazy(() => import("./pages/Admin/PHILogsViewer"));
const SuperAdminPanel = lazy(() => import("./pages/SuperAdmin/SuperAdminPanel"));
const RolesPage = lazy(() => import("./pages/Roles/RolesPage"));
const Calendar = lazy(() => import("./pages/Calendar"));
const WaitingRoom = lazy(() => import("./pages/WaitingRoom"));
const SearchPage = lazy(() => import("./pages/Search"));
const Inventory = lazy(() => import("./pages/Inventory"));
const PharmacyCatalog = lazy(() => import("./pages/PharmacyCatalog"));
const PharmacyInventory = lazy(() => import("./pages/PharmacyInventory"));
const PharmacyPrescriptions = lazy(() => import("./pages/PharmacyPrescriptions"));
const PharmacyAdministration = lazy(() => import("./pages/PharmacyAdministration"));
const PharmacyPOS = lazy(() => import("./pages/PharmacyPOS"));
const PharmacyInsights = lazy(() => import("./pages/PharmacyInsights"));
const Insurance = lazy(() => import("./pages/Insurance"));
const Profile = lazy(() => import("./pages/Profile"));
const ConsentsPage = lazy(() => import("./pages/Consents/ConsentsPage"));
const SupportPage = lazy(() => import("./pages/Support/SupportPage"));

const TwoFactorSetup = lazy(() => import("./pages/Account/TwoFactorSetup"));
const PolicyAcceptance = lazy(() => import("./pages/Account/PolicyAcceptance"));
const DataExportRequest = lazy(() => import("./pages/Account/DataExportRequest"));

const NotFound = lazy(() => import("./pages/NotFound"));

function PageLoader() {
  return (
    <div className="flex items-center justify-center min-h-[50vh]">
      <Spinner />
    </div>
  );
}

export default function App() {
  return (
    <Suspense fallback={<PageLoader />}>
      <Routes>
        {/* Public */}
        <Route path="/" element={<Landing />} />
        <Route path="/terms" element={<TermsAndConditions />} />
        <Route path="/privacy" element={<PrivacyPolicy />} />
        <Route path="/legal/:kind" element={<LegalPage />} />
        <Route path="/survey/:token" element={<SurveyForm />} />
        <Route path="/verify-prescription" element={<VerifyPrescription />} />
        <Route path="/verify-certificate" element={<VerifyCertificate />} />
        <Route path="/verify-certificate/:serial" element={<VerifyCertificate />} />

        {/* Auth */}
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/reset-password" element={<ResetPassword />} />
        <Route path="/verify-email" element={<VerifyEmail />} />

        {/* Protected — any authenticated user */}
        <Route element={<RequireAuth />}>
          <Route element={<ClinicOnboardingGate />}>
          <Route element={<AppLayout />}>
            <Route path="/app" element={<Navigate to="/dashboard" replace />} />
            <Route path="/dashboard" element={<Dashboard />} />
            <Route path="/support" element={<SupportPage />} />
            <Route path="/my-health" element={<PatientHealth />} />
            <Route path="/my-documents" element={<PatientDocuments />} />
            <Route element={<RequirePermission resource="patients" allow={["patient"]} />}>
              <Route path="/my-record-transfers" element={<PatientRecordTransfers />} />
            </Route>
            <Route path="/network/record-transfers" element={<PatientRecordTransfers />} />
            <Route path="/onboarding" element={<ClinicOnboardingPage />} />

            {/* Turnos */}
            <Route element={<RequirePermission resource="appointments" allow={["admin", "doctor", "receptionist", "patient"]} />}>
              <Route path="/appointments" element={<MyAppointments />} />
            </Route>
            <Route element={<RequirePermission resource="appointments" action="write" allow={["admin", "doctor", "receptionist", "patient"]} />}>
              <Route path="/appointments/new" element={<AppointmentBooking />} />
            </Route>

            {/* Calendario */}
            <Route element={<RequirePermission resource="appointments" allow={["admin", "doctor", "receptionist"]} />}>
              <Route path="/calendar" element={<Calendar />} />
            </Route>

            {/* Sala de espera */}
            <Route element={<RequirePermission resource="appointments" allow={["admin", "doctor", "receptionist"]} />}>
              <Route path="/waiting-room" element={<WaitingRoom />} />
            </Route>

            {/* Doctores */}
            <Route element={<RequirePermission resource="doctors" allow={["admin", "doctor", "receptionist", "patient"]} />}>
              <Route path="/doctors" element={<DoctorsList />} />
              <Route path="/doctors/:id" element={<DoctorProfile />} />
            </Route>

            {/* Mi agenda (doctores) */}
            <Route element={<RequirePermission resource="doctors" allow={["doctor"]} />}>
              <Route path="/my-schedule" element={<MySchedulePage />} />
            </Route>

            {/* Pacientes */}
            <Route element={<RequirePermission resource="patients" allow={["admin", "doctor", "receptionist"]} />}>
              <Route path="/patients" element={<PatientsList />} />
              <Route path="/patients/:id" element={<PatientDetail />} />
            </Route>

            {/* Clínica */}
            <Route element={<RequirePermission resource="medical_records" allow={["admin", "doctor", "patient"]} />}>
              <Route path="/medical-records" element={<MedicalRecords />} />
            </Route>
            <Route element={<RequirePermission resource="medical_records" allow={["admin", "doctor", "receptionist"]} />}>
              <Route path="/encounters" element={<ClinicalEncounters />} />
            </Route>
            <Route element={<RequirePermission resource="medical_records" allow={["admin", "doctor", "nurse"]} />}>
              <Route path="/surgery" element={<SurgicalCases />} />
            </Route>
            <Route element={<RequirePermission resource="medical_records" allow={["admin", "doctor", "receptionist", "nurse"]} />}>
              <Route path="/inpatient" element={<InpatientManagement />} />
            </Route>
            <Route element={<RequirePermission resource="medical_records" allow={["admin", "doctor", "receptionist", "nurse"]} />}>
              <Route path="/emergency" element={<EmergencyManagement />} />
            </Route>
            <Route element={<RequirePermission resource="laboratory" allow={["admin", "doctor", "nurse"]} />}>
              <Route path="/laboratory" element={<LaboratoryManagement />} />
            </Route>
            <Route element={<RequirePermission resource="imaging" allow={["admin", "doctor", "receptionist", "nurse"]} />}>
              <Route path="/imaging" element={<ImagingManagement />} />
            </Route>
            <Route element={<RequirePermission resource="pathology" allow={["admin", "doctor", "nurse"]} />}>
              <Route path="/pathology" element={<PathologyManagement />} />
            </Route>
            <Route element={<RequirePermission resource="medical_records" allow={["admin", "doctor", "nurse", "receptionist"]} />}>
              <Route path="/ai-assistant" element={<AIAssistant />} />
            </Route>
            <Route element={<RequirePermission resource="payments" allow={["admin", "receptionist"]} />}>
              <Route path="/payments" element={<Payments />} />
              <Route path="/clinic-invoices" element={<ClinicInvoices />} />
            </Route>
            <Route element={<RequirePermission resource="insurance" allow={["admin", "receptionist", "patient"]} />}>
              <Route path="/insurance" element={<Insurance />} />
            </Route>
            <Route element={<RequirePermission resource="inventory" allow={["admin", "receptionist", "doctor", "pharmacist"]} />}>
              <Route path="/inventory" element={<Inventory />} />
            </Route>
            <Route element={<RequirePermission resource="pharmacy_catalog" allow={["admin", "pharmacist", "doctor"]} />}>
              <Route path="/pharmacy" element={<PharmacyCatalog />} />
            </Route>
            <Route element={<RequirePermission resource="pharmacy_inventory" allow={["admin", "pharmacist"]} />}>
              <Route path="/pharmacy/inventory" element={<PharmacyInventory />} />
            </Route>
            <Route element={<RequirePermission resource="pharmacy_prescriptions" allow={["admin", "doctor", "nurse", "pharmacist"]} />}>
              <Route path="/pharmacy/prescriptions" element={<PharmacyPrescriptions />} />
              <Route path="/pharmacy/administrations" element={<PharmacyAdministration />} />
            </Route>
            <Route element={<RequirePermission resource="pharmacy_pos" allow={["admin", "pharmacist"]} />}>
              <Route path="/pharmacy/pos" element={<PharmacyPOS />} />
              <Route path="/pharmacy/insights" element={<PharmacyInsights />} />
            </Route>

            {/* Consentimientos */}
            <Route element={<RequirePermission resource="patients" allow={["admin", "doctor", "patient"]} />}>
              <Route path="/consents" element={<ConsentsPage />} />
            </Route>

            {/* Búsqueda */}
            <Route element={<RequirePermission resource="patients" allow={["admin", "doctor", "receptionist"]} />}>
              <Route path="/search" element={<SearchPage />} />
            </Route>

            {/* Mi cuenta (cualquier usuario autenticado) */}
            <Route path="/profile" element={<Profile />} />
            <Route path="/account/2fa" element={<TwoFactorSetup />} />
            <Route path="/account/policies" element={<PolicyAcceptance />} />
            <Route path="/account/data" element={<DataExportRequest />} />

            {/* Roles — sólo admin de tenant */}
            <Route element={<RequirePermission resource="admin" allow={["admin"]} />}>
              <Route path="/roles" element={<RolesPage />} />
            </Route>

            {/* Reportes — admin y recepcionista */}
            <Route element={<RequirePermission resource="reports" allow={["admin", "receptionist"]} />}>
              <Route path="/reports" element={<Reports />} />
            </Route>

            {/* Admin de tenant — sólo admin del tenant */}
            <Route element={<RequirePermission resource="admin" allow={["admin"]} />}>
              <Route path="/admin" element={<AdminPanel />} />
              <Route path="/billing" element={<BillingPage />} />
              <Route path="/admin/phi-logs" element={<PHILogsViewer />} />
            </Route>

            {/* Super Admin — sólo superadmin (controla toda la plataforma) */}
            <Route element={<RequirePermission resource="admin" allow={["superadmin"]} />}>
              <Route path="/superadmin" element={<SuperAdminPanel />} />
            </Route>
          </Route>
          </Route>
        </Route>

        <Route path="*" element={<NotFound />} />
      </Routes>
    </Suspense>
  );
}
