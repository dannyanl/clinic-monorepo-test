export const getNavItems = (role: string) => {
    const base = [
      { to: "/dashboard", label: "Dashboard", roles: ["admin","doctor","receptionist","patient","superadmin"] },
      { to: "/appointments", label: "Appointments", roles: ["admin","doctor","receptionist","patient","superadmin"] },
      { to: "/calendar", label: "Calendar", roles: ["admin","doctor","receptionist"] },
      { to: "/patients", label: "Patients", roles: ["admin","doctor","receptionist"] },
      { to: "/doctors", label: "Doctors", roles: ["admin","receptionist","patient"] },
      { to: "/waiting-room", label: "Waiting Room", roles: ["admin","receptionist","doctor"] },
      { to: "/medical-records", label: "Medical Records", roles: ["admin","doctor","patient"] },
      { to: "/my-documents", label: "My Documents", roles: ["patient"] },
      { to: "/my-schedule", label: "My Schedule", roles: ["doctor"] },
      { to: "/inventory", label: "Inventory", roles: ["admin","receptionist","doctor"] },
      { to: "/pharmacy", label: "Pharmacy catalogue", roles: ["admin","doctor","pharmacist"] },
      { to: "/pharmacy/inventory", label: "Pharmacy inventory", roles: ["admin","pharmacist"] },
      { to: "/pharmacy/prescriptions", label: "Prescriptions and dispensing", roles: ["admin","doctor","pharmacist"] },
      { to: "/pharmacy/administrations", label: "Medication administration (MAR)", roles: ["admin","doctor","nurse","pharmacist"] },\n      { to: "/pharmacy/pos", label: "Pharmacy point of sale", roles: ["admin","pharmacist"] },
      { to: "/insurance", label: "Insurance", roles: ["admin","receptionist","patient"] },
      { to: "/payments", label: "Payments", roles: ["admin","receptionist","patient"] },
      { to: "/reports", label: "Reports", roles: ["admin","receptionist"] },
      { to: "/search", label: "Search", roles: ["admin","doctor","receptionist"] },
      { to: "/consents", label: "Consents", roles: ["admin","patient"] },
      { to: "/clinic-management", label: "Clinic Management", roles: ["admin","superadmin"] },
      { to: "/appointment-types", label: "Appointment Types", roles: ["admin","superadmin"] },
      { to: "/staff", label: "Register Staff", roles: ["admin","superadmin"] },
      { to: "/admin", label: "Admin Panel", roles: ["admin","superadmin"] },
      { to: "/superadmin", label: "SuperAdmin", roles: ["superadmin"] },
    ];
    return base.filter(item => item.roles.includes(role));
  };
  