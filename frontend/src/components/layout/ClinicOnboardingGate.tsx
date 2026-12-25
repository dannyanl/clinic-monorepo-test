import { useEffect } from "react";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { getClinicOnboarding } from "../../services/tenants";
import { useAuthStore } from "../../store/authStore";
import { Spinner } from "../ui/Spinner";

export default function ClinicOnboardingGate() {
  const location = useLocation();
  const navigate = useNavigate();
  const user = useAuthStore((state) => state.user);
  const isClinicAdmin = user?.role === "admin";

  // Only clinic administrators need onboarding checks. React Query caches the
  // result so normal route changes do not trigger a request or full-screen loader.
  const onboarding = useQuery({
    queryKey: ["clinic-onboarding", user?.id],
    queryFn: getClinicOnboarding,
    enabled: isClinicAdmin,
    staleTime: 30_000,
    retry: 1,
  });

  useEffect(() => {
    if (!isClinicAdmin || !onboarding.data) return;
    if (!onboarding.data.onboarding_completed && location.pathname !== "/onboarding") {
      navigate("/onboarding", { replace: true });
    } else if (onboarding.data.onboarding_completed && location.pathname === "/onboarding") {
      navigate("/dashboard", { replace: true });
    }
  }, [isClinicAdmin, onboarding.data, location.pathname, navigate]);

  // Preserve the existing fail-open behavior for users whose account is not
  // associated with a clinic or when the onboarding endpoint is temporarily down.
  if (isClinicAdmin && onboarding.isLoading) {
    return <div className="flex items-center justify-center min-h-screen"><Spinner /></div>;
  }

  return <Outlet />;
}
