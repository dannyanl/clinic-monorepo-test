import { useEffect, useRef, useState } from "react";
import { NavLink, Outlet, Link, useLocation, useNavigate } from "react-router-dom";
import {
  CalendarDays, LayoutDashboard, Stethoscope, Users, BarChart3, ShieldCheck, HeartPulse, FolderOpen,
  LogOut, FileText, CreditCard, KeyRound, Menu, FileLock2, Download, FileSearch,
  Package, Shield, Clock, Search, Calendar, User, ChevronDown, BedDouble,
  Globe, FileCheck, CalendarClock, HelpCircle, Syringe, FlaskConical, ScanLine, Microscope, BrainCircuit,
} from "lucide-react";

import { useAuth } from "../../hooks/useAuth";
import { useI18n } from "../../i18n";
import LangSwitcher from "../ui/LangSwitcher";
import type { Role } from "../../types";
import { canAccess } from "../../utils/permissions";

export default function AppLayout() {
  const { user, signOut } = useAuth();
  const { t } = useI18n();
  const role = (user?.role ?? "patient") as Role;
  const navigate = useNavigate();
  const location = useLocation();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [accountOpen, setAccountOpen] = useState(false);
  const [searchQ, setSearchQ] = useState("");
  const sidebarRef = useRef<HTMLElement>(null);
  const mobileMenuTriggerRef = useRef<HTMLButtonElement>(null);

  const close = () => setMobileOpen(false);

  useEffect(() => {
    if (!mobileOpen) return;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const focusableSelector = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled])';
    const focusFirst = window.requestAnimationFrame(() => {
      sidebarRef.current?.querySelector<HTMLElement>(focusableSelector)?.focus();
    });
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        close();
        return;
      }
      if (event.key !== "Tab" || !sidebarRef.current) return;
      const focusable = sidebarRef.current.querySelectorAll<HTMLElement>(focusableSelector);
      if (focusable.length === 0) {
        event.preventDefault();
        sidebarRef.current.focus();
        return;
      }
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && (document.activeElement === first || !sidebarRef.current.contains(document.activeElement))) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && (document.activeElement === last || !sidebarRef.current.contains(document.activeElement))) {
        event.preventDefault();
        first.focus();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => {
      window.cancelAnimationFrame(focusFirst);
      document.body.style.overflow = previousOverflow;
      window.removeEventListener("keydown", handleKeyDown);
      mobileMenuTriggerRef.current?.focus();
    };
  }, [mobileOpen]);

  function handleSearch(e: React.FormEvent) {
    e.preventDefault();
    if (searchQ.trim().length >= 2) {
      navigate(`/search?q=${encodeURIComponent(searchQ.trim())}`);
      setSearchQ("");
    }
  }

  type NavItemDef = { to: string; labelKey: string; icon: React.FC<any>; roles: readonly Role[]; resource?: string };

  const MAIN_NAV: NavItemDef[] = [
    { to: "/dashboard",       labelKey: "nav.dashboard",      icon: LayoutDashboard,  roles: ["superadmin","admin","doctor","receptionist","patient"] },
    { to: "/support",         labelKey: "nav.support",      icon: HelpCircle,        roles: ["superadmin","admin","doctor","receptionist","patient","nurse","pharmacist"] },
    { to: "/my-health",       labelKey: "nav.my_health",              icon: HeartPulse,        roles: ["patient"] },
    { to: "/my-documents",    labelKey: "nav.my_documents",        icon: FolderOpen,        roles: ["patient"] },
    { to: "/my-record-transfers", labelKey: "nav.record_transfers", icon: Globe, roles: ["patient"] },
    { to: "/appointments",    labelKey: "nav.appointments",   icon: CalendarDays,     roles: ["admin","doctor","receptionist","patient"], resource: "appointments" },
    { to: "/calendar",        labelKey: "nav.calendar",       icon: Calendar,         roles: ["admin","doctor","receptionist"], resource: "appointments" },
    { to: "/waiting-room",    labelKey: "nav.waiting_room",   icon: Clock,            roles: ["admin","doctor","receptionist"], resource: "appointments" },
    { to: "/my-schedule",     labelKey: "nav.my_schedule",    icon: CalendarClock,    roles: ["doctor"], resource: "doctors" },
    { to: "/doctors",         labelKey: "nav.doctors",        icon: Stethoscope,      roles: ["admin","doctor","receptionist","patient"], resource: "doctors" },
    { to: "/patients",        labelKey: "nav.patients",       icon: Users,            roles: ["admin","doctor","receptionist"], resource: "patients" },
    { to: "/medical-records", labelKey: "nav.records",        icon: FileText,         roles: ["admin","doctor","patient"], resource: "medical_records" },
    { to: "/encounters",      labelKey: "nav.encounters",     icon: FileText,         roles: ["admin","doctor","receptionist"], resource: "medical_records" },
    { to: "/surgery",         labelKey: "nav.surgery",        icon: Syringe,          roles: ["admin","doctor","nurse"], resource: "medical_records" },
    { to: "/inpatient",       labelKey: "nav.inpatient",      icon: BedDouble,        roles: ["admin","doctor","receptionist","nurse"], resource: "medical_records" },
    { to: "/emergency",       labelKey: "nav.emergency",       icon: HeartPulse,        roles: ["admin","doctor","receptionist","nurse"], resource: "medical_records" },
    { to: "/laboratory", labelKey: "nav.laboratory", icon: FlaskConical, roles: ["admin","doctor","nurse"], resource: "laboratory" },
    { to: "/imaging", labelKey: "nav.imaging", icon: ScanLine, roles: ["admin","doctor","receptionist","nurse"], resource: "imaging" },
    { to: "/pathology", labelKey: "nav.pathology", icon: Microscope, roles: ["admin","doctor","nurse"], resource: "pathology" },
    { to: "/ai-assistant", labelKey: "nav.ai_assistant", icon: BrainCircuit, roles: ["admin","doctor","nurse","receptionist"], resource: "medical_records" },
    { to: "/consents",        labelKey: "nav.consents",       icon: FileCheck,        roles: ["admin","doctor","patient"], resource: "patients" },
  ];

  const CLINICAL_NAV: NavItemDef[] = [
    { to: "/payments",        labelKey: "nav.payments",       icon: CreditCard,       roles: ["admin","receptionist"], resource: "payments" },
    { to: "/clinic-invoices",  labelKey: "nav.clinic_invoices", icon: FileText,          roles: ["admin","receptionist"], resource: "payments" },
    { to: "/insurance",       labelKey: "nav.insurance",      icon: Shield,           roles: ["admin","receptionist","patient"], resource: "insurance" },
    { to: "/inventory",       labelKey: "nav.inventory",      icon: Package,          roles: ["admin","receptionist","doctor","pharmacist"], resource: "inventory" },
    { to: "/pharmacy",        labelKey: "nav.pharmacy",       icon: Package,          roles: ["admin","pharmacist","doctor"], resource: "pharmacy_catalog" },
    { to: "/pharmacy/inventory", labelKey: "nav.pharmacy_inventory", icon: Package, roles: ["admin","pharmacist"], resource: "pharmacy_inventory" },
    { to: "/pharmacy/prescriptions", labelKey: "nav.pharmacy_prescriptions", icon: FileText, roles: ["admin","doctor","pharmacist"], resource: "pharmacy_prescriptions" },
    { to: "/pharmacy/insights", labelKey: "nav.reports", icon: BarChart3, roles: ["admin","pharmacist"], resource: "pharmacy_pos" },
    { to: "/reports",         labelKey: "nav.reports",        icon: BarChart3,        roles: ["admin","receptionist"], resource: "reports" },
  ];

  const ADMIN_NAV: NavItemDef[] = [
    { to: "/network/record-transfers", labelKey: "nav.record_transfers", icon: Globe, roles: ["superadmin","admin","doctor","receptionist","nurse","pharmacist"] },
    { to: "/admin",           labelKey: "nav.admin",          icon: ShieldCheck,      roles: ["admin"], resource: "admin" },
    { to: "/billing",         labelKey: "nav.billing",        icon: CreditCard,       roles: ["admin"], resource: "admin" },
    { to: "/admin/phi-logs",  labelKey: "nav.phi_audit",      icon: FileSearch,       roles: ["admin"], resource: "admin" },
    { to: "/roles",           labelKey: "nav.roles",          icon: HelpCircle,       roles: ["admin"], resource: "admin" },
  ];

  const SUPERADMIN_NAV: NavItemDef[] = [
    { to: "/superadmin",      labelKey: "nav.superadmin",     icon: Globe,            roles: ["superadmin"], resource: "admin" },
    { to: "/network/record-transfers", labelKey: "nav.record_transfers", icon: Globe, roles: ["superadmin"] },
  ] as const as NavItemDef[];

  const ACCOUNT_NAV = [
    { to: "/profile",             labelKey: "nav.profile",   icon: User },
    { to: "/account/2fa",         labelKey: "nav.2fa",       icon: KeyRound },
    { to: "/account/policies",    labelKey: "nav.policies",  icon: FileLock2 },
    { to: "/account/data",        labelKey: "nav.my_data",   icon: Download },
  ] as const;

  const activeNavigation = [...MAIN_NAV, ...CLINICAL_NAV, ...ADMIN_NAV, ...SUPERADMIN_NAV, ...ACCOUNT_NAV]
    .sort((a, b) => b.to.length - a.to.length)
    .find((item) => location.pathname === item.to || location.pathname.startsWith(item.to + "/"));
  const activePageLabel = activeNavigation ? t(activeNavigation.labelKey as any) : "Clinix";

  const ROLE_LABEL: Record<Role, string> = {
    superadmin: t("role.superadmin"),
    admin: t("role.admin"),
    doctor: t("role.doctor"),
    receptionist: t("role.receptionist"),
    patient: t("role.patient"),
    nurse: t("role.nurse"),
    pharmacist: t("role.pharmacist"),
  };

  const ROLE_BADGE: Record<Role, string> = {
    superadmin: "bg-amber-100 text-amber-800",
    admin: "bg-accent-100 text-accent-700",
    doctor: "bg-brand-100 text-brand-700",
    receptionist: "bg-emerald-100 text-emerald-700",
    patient: "bg-rose-100 text-rose-700",
    nurse: "bg-sky-100 text-sky-700",
    pharmacist: "bg-violet-100 text-violet-700",
  };

  const allowed = (i: NavItemDef) =>
    (i.roles as readonly Role[]).includes(role) &&
    (!i.resource || canAccess(user ?? null, i.resource, "read"));

  const filteredMain = MAIN_NAV.filter(allowed);
  const filteredClinical = CLINICAL_NAV.filter(allowed);
  const filteredAdmin = role === "superadmin"
    ? SUPERADMIN_NAV.filter(allowed)
    : ADMIN_NAV.filter(allowed);

  function NavItem({ to, labelKey, icon: Icon, onClick }: { to: string; labelKey: string; icon: React.FC<any>; onClick?: () => void }) {
    return (
      <NavLink to={to} onClick={onClick}
        className={({ isActive }) =>
          `flex items-center gap-2.5 px-3 py-2 rounded-xl text-sm font-medium transition-all ${
            isActive ? "bg-brand-50 text-brand-700 shadow-sm" : "text-ink-600 hover:bg-ink-100 hover:text-ink-900"
          }`
        }>
        <Icon className="w-4 h-4 flex-shrink-0" />
        <span className="truncate">{t(labelKey as any)}</span>
      </NavLink>
    );
  }

  const mainSectionLabel = role === "patient"
    ? t("nav.section.main.patient")
    : role === "doctor"
    ? t("nav.section.main.doctor")
    : t("nav.section.main.other");

  const Sidebar = (
    <aside ref={sidebarRef} id="app-sidebar" role={mobileOpen ? "dialog" : undefined} aria-modal={mobileOpen ? true : undefined} aria-label={t("a11y.primary_navigation")} tabIndex={-1} className={`
      fixed lg:static inset-y-0 left-0 z-40 w-64 bg-white border-r border-ink-200
      flex flex-col transform transition-transform lg:translate-x-0
      ${mobileOpen ? "translate-x-0" : "-translate-x-full"}
    `}>
      {/* Logo */}
      <div className="px-4 py-4 border-b border-ink-200 flex-shrink-0">
        <Link to="/" className="flex items-center gap-2.5" onClick={close}>
          <div className="w-9 h-9 rounded-xl bg-brand-gradient grid place-items-center shadow-md flex-shrink-0">
            <svg viewBox="0 0 24 24" className="w-5 h-5 text-white" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round">
              <path d="M12 5v14M5 12h14" />
            </svg>
          </div>
          <div>
            <div className="font-display text-lg font-extrabold leading-tight tracking-tight">Clinix</div>
            <div className="text-[10px] text-ink-500 uppercase tracking-wider">Health Suite</div>
          </div>
        </Link>
      </div>

      {/* Search */}
      <div className="px-3 pt-3 flex-shrink-0">
        <form onSubmit={handleSearch} role="search">
          <div className="flex items-center gap-2 bg-ink-100 rounded-xl px-3 py-2">
            <Search className="w-3.5 h-3.5 text-ink-400 flex-shrink-0" />
            <input aria-label={t("common.search_placeholder")} className="bg-transparent flex-1 text-sm outline-none placeholder:text-ink-400"
              placeholder={t("common.search_placeholder")}
              value={searchQ} onChange={(e) => setSearchQ(e.target.value)} />
          </div>
        </form>
      </div>

      {/* Nav */}
      <nav aria-label={t("a11y.app_sections")} className="flex-1 overflow-y-auto p-3 space-y-4">
        <div>
          <div className="text-[10px] font-bold uppercase text-ink-400 px-3 pb-1.5 tracking-wider">
            {mainSectionLabel}
          </div>
          <div className="space-y-0.5">
            {filteredMain.map((i) => <NavItem key={i.to} {...i} onClick={close} />)}
          </div>
        </div>

        {filteredClinical.length > 0 && (
          <div>
            <div className="text-[10px] font-bold uppercase text-ink-400 px-3 pb-1.5 tracking-wider">
              {t("nav.section.operations")}
            </div>
            <div className="space-y-0.5">
              {filteredClinical.map((i) => <NavItem key={i.to} {...i} onClick={close} />)}
            </div>
          </div>
        )}

        {filteredAdmin.length > 0 && (
          <div>
            <div className="text-[10px] font-bold uppercase text-ink-400 px-3 pb-1.5 tracking-wider">
              {role === "superadmin" ? t("nav.section.platform") : t("nav.section.system")}
            </div>
            <div className="space-y-0.5">
              {filteredAdmin.map((i) => <NavItem key={i.to} {...i} onClick={close} />)}
            </div>
          </div>
        )}
      </nav>

      {/* User panel */}
      <div className="p-3 border-t border-ink-200 flex-shrink-0">
        <button aria-expanded={accountOpen} aria-controls="account-menu" onClick={() => setAccountOpen(!accountOpen)}
          className="w-full flex items-center gap-3 p-2 rounded-xl hover:bg-ink-50 transition">
          <div className={`w-9 h-9 rounded-full grid place-items-center text-white font-bold text-sm flex-shrink-0
            ${role === "superadmin" ? "bg-gradient-to-br from-amber-500 to-orange-600" :
              role === "admin" ? "bg-accent-gradient" :
              role === "doctor" ? "bg-brand-gradient" :
              role === "receptionist" ? "bg-gradient-to-br from-emerald-500 to-emerald-700" :
              "bg-gradient-to-br from-rose-500 to-rose-700"}`}>
            {(user?.full_name ?? user?.email ?? "U").slice(0, 1).toUpperCase()}
          </div>
          <div className="min-w-0 flex-1 text-left">
            <div className="text-sm font-semibold truncate">{user?.full_name ?? user?.email}</div>
            <div className={`text-xs px-1.5 py-0.5 rounded-md inline-block mt-0.5 font-medium ${
              user?.clinic_role_name ? "bg-accent-100 text-accent-700" : ROLE_BADGE[role]
            }`}>
              {user?.clinic_role_name || ROLE_LABEL[role]}
            </div>
          </div>
          <ChevronDown className={`w-4 h-4 text-ink-400 transition-transform ${accountOpen ? "rotate-180" : ""}`} />
        </button>

        {accountOpen && (
          <div id="account-menu" className="mt-2 space-y-0.5">
            {ACCOUNT_NAV.map(({ to, labelKey, icon: Icon }) => (
              <NavLink key={to} to={to} onClick={close}
                className={({ isActive }) =>
                  `flex items-center gap-2.5 px-3 py-2 rounded-xl text-sm font-medium transition ${
                    isActive ? "bg-accent-50 text-accent-700" : "text-ink-600 hover:bg-ink-100 hover:text-ink-900"
                  }`}>
                <Icon className="w-3.5 h-3.5" /> {t(labelKey as any)}
              </NavLink>
            ))}
            <button onClick={() => { signOut(); close(); }}
              className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-sm font-medium text-rose-600 hover:bg-rose-50 transition">
              <LogOut className="w-3.5 h-3.5" /> {t("auth.logout")}
            </button>
          </div>
        )}

        {/* Language switcher */}
        <div className="mt-2 px-1">
          <LangSwitcher />
        </div>
      </div>
    </aside>
  );

  return (
    <div className="min-h-screen flex bg-ink-50">
      <a href="#main-content" className="skip-link">{t("a11y.skip_to_content")}</a>
      {Sidebar}
      {mobileOpen && <button type="button" aria-label={t("a11y.close_navigation")} className="fixed inset-0 z-30 bg-ink-900/30 lg:hidden" onClick={close} />}
      <main className="flex-1 min-w-0 flex flex-col">
        <header className="sticky top-0 z-20 bg-white/90 backdrop-blur-sm border-b border-ink-200 lg:hidden">
          <div className="flex items-center justify-between px-4 py-3">
            <button ref={mobileMenuTriggerRef} type="button" aria-label={t("a11y.open_navigation")} aria-expanded={mobileOpen} aria-controls="app-sidebar" className="btn-ghost btn-sm" onClick={() => setMobileOpen(true)}>
              <Menu className="w-5 h-5" />
            </button>
            <span className="font-display font-bold text-sm truncate max-w-[48vw]" aria-current="page">{activePageLabel}</span>
            <div className="flex gap-1">
              {canAccess(user ?? null, "patients", "read") && (
                <Link to="/search" aria-label={t("nav.search")} className="btn-ghost btn-sm"><Search className="w-4 h-4" /></Link>
              )}
              <button type="button" aria-label={t("auth.logout")} className="btn-ghost btn-sm" onClick={signOut}><LogOut className="w-4 h-4" /></button>
            </div>
          </div>
        </header>
        <div className="hidden lg:flex workspace-topbar items-center justify-between gap-4 px-8 py-3 bg-white/80 border-b border-ink-200/80">
          <div className="flex items-center gap-2 min-w-0 text-sm">
            <span className="text-ink-400">Clinix</span>
            <span className="text-ink-300" aria-hidden="true">/</span>
            <span className="font-semibold text-ink-800 truncate" aria-current="page">{activePageLabel}</span>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <span className={`inline-flex items-center rounded-full px-2.5 py-1 text-xs font-semibold ${ROLE_BADGE[role]}`}>
              {ROLE_LABEL[role]}
            </span>
          </div>
        </div>
        <div id="main-content" tabIndex={-1} className="flex-1 overflow-y-auto outline-none">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
