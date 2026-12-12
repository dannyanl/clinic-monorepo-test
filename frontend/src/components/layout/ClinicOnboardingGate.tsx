import { useEffect, useState } from "react";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import { getClinicOnboarding } from "../../services/tenants";
import { Spinner } from "../ui/Spinner";

export default function ClinicOnboardingGate() {
  const location = useLocation();
  const navigate = useNavigate();
  const [checked, setChecked] = useState(false);

  useEffect(() => {
    let active = true;
    setChecked(false);
    getClinicOnboarding()
      .then((status) => {
        if (!active) return;
        if (!status.onboarding_completed && location.pathname !== "/onboarding") {
          navigate("/onboarding", { replace: true });
        } else if (status.onboarding_completed && location.pathname === "/onboarding") {
          navigate("/dashboard", { replace: true });
        }
      })
      .catch(() => {
        // Non-clinic users receive 403 and continue normally. A temporary
        // onboarding lookup failure must not trap an already authenticated user.
      })
      .finally(() => {
        if (active) setChecked(true);
      });
    return () => { active = false; };
  }, [location.pathname, navigate]);

  if (!checked) {
    return <div className="flex items-center justify-center min-h-screen"><Spinner /></div>;
  }
  return <Outlet />;
}
