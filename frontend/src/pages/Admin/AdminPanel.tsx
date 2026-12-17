import { useState } from "react";
import {
  LayoutGrid, Stethoscope, MapPin, Users, ClipboardList,
  Star, MessageSquare, Bell, Trash2, Shield, FileCheck, UserPlus, Network,
} from "lucide-react";

import SpecialtiesTab from "./tabs/SpecialtiesTab";
import LocationsTab from "./tabs/LocationsTab";
import UsersTab from "./tabs/UsersTab";
import ActivityTab from "./tabs/ActivityTab";
import BrandingTab from "./tabs/BrandingTab";
import NpsTab from "./tabs/NpsTab";
import TemplatesTab from "./tabs/TemplatesTab";
import RemindersTab from "./tabs/RemindersTab";
import TrashTab from "./tabs/TrashTab";
import GdprTab from "./tabs/GdprTab";
import ConsentTemplatesTab from "./tabs/ConsentTemplatesTab";
import ClinicRolesTab from "./tabs/ClinicRolesTab";
import StaffTab from "./tabs/StaffTab";
import ClinicNetworkTab from "./tabs/ClinicNetworkTab";
import ClinicServicesTab from "./tabs/ClinicServicesTab";
import ClinicOperationsTab from "./tabs/ClinicOperationsTab";
import ClinicSchedulesTab from "./tabs/ClinicSchedulesTab";
import { useI18n } from "../../i18n";

export default function AdminPanel() {
  const { t } = useI18n();
  const [tab, setTab] = useState("staff");

  const TABS = [
    { id: "staff",        label: "Equipo",                   icon: UserPlus },
    { id: "specialties",  label: t("admin.tab.specialties"), icon: Stethoscope },
    { id: "locations",    label: t("admin.tab.locations"),   icon: MapPin },
    { id: "services",     label: "Servicios y tarifas",         icon: Stethoscope },
    { id: "schedules",    label: "Horarios",                     icon: ClipboardList },
    { id: "operations",   label: "Productividad",               icon: ClipboardList },
    { id: "clinic-roles", label: "Roles",                    icon: Shield },
    { id: "network",      label: "Red de clínicas",          icon: Network },
    { id: "users",        label: t("admin.tab.users"),       icon: Users },
    { id: "consents",     label: t("consents.title"),        icon: FileCheck },
    { id: "templates",    label: "Templates",                icon: MessageSquare },
    { id: "reminders",    label: t("admin.tab.reminders"),   icon: Bell },
    { id: "nps",          label: t("admin.tab.nps"),         icon: Star },
    { id: "gdpr",         label: t("admin.tab.gdpr"),        icon: Shield },
    { id: "trash",        label: "Trash",                    icon: Trash2 },
    { id: "activity",     label: "Activity",                 icon: ClipboardList },
    { id: "settings",     label: t("admin.tab.branding"),    icon: LayoutGrid },
  ];

  return (
    <div className="p-6 md:p-10 max-w-7xl mx-auto animate-fade-in">
      <header className="mb-6">
        <div className="flex items-center gap-3 mb-1">
          <LayoutGrid className="w-6 h-6 text-brand-600" />
          <h1 className="text-3xl font-extrabold">{t("admin.title")}</h1>
        </div>
        <p className="text-sm text-ink-500">{t("admin.title")}</p>
      </header>

      <div className="mb-6 overflow-x-auto pb-1">
        <div role="tablist" aria-label={t("admin.title")} className="flex gap-1 bg-ink-100 p-1 rounded-2xl w-fit min-w-full md:min-w-0 flex-nowrap">
          {TABS.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              role="tab"
              id={`admin-tab-${id}`}
              aria-label={label}
              aria-selected={tab === id}
              aria-controls={tab === id ? `admin-panel-${id}` : undefined}
              tabIndex={tab === id ? 0 : -1}
              onKeyDown={(event) => {
                const currentIndex = TABS.findIndex((item) => item.id === id);
                let nextIndex = currentIndex;
                if (event.key === "ArrowRight") nextIndex = (currentIndex + 1) % TABS.length;
                else if (event.key === "ArrowLeft") nextIndex = (currentIndex - 1 + TABS.length) % TABS.length;
                else if (event.key === "Home") nextIndex = 0;
                else if (event.key === "End") nextIndex = TABS.length - 1;
                else return;
                event.preventDefault();
                const next = TABS[nextIndex];
                setTab(next.id);
                document.getElementById(`admin-tab-${next.id}`)?.focus();
              }}
              onClick={() => setTab(id)}
              className={`flex items-center gap-2 px-3 py-2 rounded-xl text-sm font-semibold transition whitespace-nowrap flex-shrink-0 ${
                tab === id
                  ? "bg-white shadow-sm text-brand-700"
                  : "text-ink-600 hover:text-ink-900"
              }`}
            >
              <Icon className="w-4 h-4" />
              <span className="hidden sm:inline">{label}</span>
            </button>
          ))}
        </div>
      </div>

      <div id={`admin-panel-${tab}`} role="tabpanel" aria-labelledby={`admin-tab-${tab}`} tabIndex={0} className="animate-fade-in outline-none">
        {tab === "staff"        && <StaffTab />}
        {tab === "specialties"  && <SpecialtiesTab />}
        {tab === "locations"    && <LocationsTab />}
        {tab === "services"     && <ClinicServicesTab />}
        {tab === "schedules"    && <ClinicSchedulesTab />}
        {tab === "operations"   && <ClinicOperationsTab />}
        {tab === "clinic-roles" && <ClinicRolesTab />}
        {tab === "network"      && <ClinicNetworkTab />}
        {tab === "users"        && <UsersTab />}
        {tab === "consents"     && <ConsentTemplatesTab />}
        {tab === "templates"    && <TemplatesTab />}
        {tab === "reminders"    && <RemindersTab />}
        {tab === "nps"          && <NpsTab />}
        {tab === "gdpr"         && <GdprTab />}
        {tab === "trash"        && <TrashTab />}
        {tab === "activity"     && <ActivityTab />}
        {tab === "settings"     && <BrandingTab />}
      </div>
    </div>
  );
}
